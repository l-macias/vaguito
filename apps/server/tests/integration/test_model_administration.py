from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from unittest.mock import patch

import pytest
from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.application.catalog_admin import (
    CatalogAdminService,
)
from vaguito.modules.ai.domain.administration import AuditAction
from vaguito.modules.ai.domain.catalog import CatalogConflictError
from vaguito.modules.ai.domain.discovery import DiscoveredModel
from vaguito.modules.ai.domain.entities import Model, Provider
from vaguito.modules.ai.domain.enums import ModelSource
from vaguito.modules.ai.domain.exceptions import (
    CatalogIntegrityError,
    CatalogNotFoundError,
    DomainValidationError,
)
from vaguito.modules.ai.domain.provider_errors import (
    ProviderConfigurationError,
)
from vaguito.modules.ai.infrastructure.composition import (
    build_catalog_admin,
)
from vaguito.modules.ai.infrastructure.repositories.administration import (
    SQLAlchemyCatalogAdministrationRepository,
)
from vaguito.modules.ai.infrastructure.repositories.catalog import (
    SQLAlchemyCatalogSyncRepository,
)

PROVIDER_SLUG = "test-provider"
MODEL_ID = "models/test-manual"


@pytest.fixture
async def database(
    migrated_database: None,
) -> AsyncGenerator[Database, None]:
    instance = Database(
        get_settings().database_url,
    )

    try:
        yield instance
    finally:
        await instance.close()


@pytest.fixture
async def admin(
    database: Database,
) -> CatalogAdminService:
    service = build_catalog_admin(
        database,
        get_settings(),
    )

    await service.register_provider(
        slug=PROVIDER_SLUG,
        display_name="Test Provider",
        adapter="gemini",
        credential_ref="VAGUITO_SECRET_TEST",
    )

    return service


async def get_provider(
    admin: CatalogAdminService,
) -> Provider:
    providers = await admin.list_providers()

    return next(provider for provider in providers if provider.slug == PROVIDER_SLUG)


async def register_model(
    admin: CatalogAdminService,
) -> Model:
    return await admin.register_model(
        provider_slug=PROVIDER_SLUG,
        external_id=MODEL_ID,
        display_name="Manual Model",
    )


async def test_manual_model_defaults(
    admin: CatalogAdminService,
) -> None:
    model = await register_model(admin)

    assert model.source == ModelSource.MANUAL
    assert model.enabled is False
    assert model.available is False
    assert model.capabilities == ()
    assert model.supported_operations == ()
    assert model.last_verified_at is None
    assert model.discovered_at is None

    assert await admin.list_models(PROVIDER_SLUG) == [
        model,
    ]


async def test_provider_authorization(
    admin: CatalogAdminService,
) -> None:
    enabled = await admin.set_provider_enabled(
        PROVIDER_SLUG,
        True,
    )

    assert enabled.enabled is True

    disabled = await admin.set_provider_enabled(
        PROVIDER_SLUG,
        False,
    )

    assert disabled.enabled is False
    assert disabled.id == enabled.id


async def test_model_authorization_is_independent(
    admin: CatalogAdminService,
) -> None:
    original = await register_model(admin)

    enabled = await admin.set_model_enabled(
        provider_slug=PROVIDER_SLUG,
        external_id=MODEL_ID,
        enabled=True,
    )

    assert enabled.enabled is True
    assert enabled.available is False
    assert enabled.id == original.id
    assert enabled.capabilities == ()
    assert enabled.last_verified_at is None

    provider = await get_provider(admin)

    assert provider.enabled is False


async def test_provider_disable_preserves_model_authorization(
    admin: CatalogAdminService,
) -> None:
    await register_model(admin)

    await admin.set_provider_enabled(
        PROVIDER_SLUG,
        True,
    )

    await admin.set_model_enabled(
        provider_slug=PROVIDER_SLUG,
        external_id=MODEL_ID,
        enabled=True,
    )

    await admin.set_provider_enabled(
        PROVIDER_SLUG,
        False,
    )

    models = await admin.list_models(
        PROVIDER_SLUG,
    )

    assert models[0].enabled is True

    provider = await get_provider(admin)

    assert provider.enabled is False


async def test_manual_model_name_can_change(
    admin: CatalogAdminService,
) -> None:
    original = await register_model(admin)

    updated = await admin.update_model_name(
        provider_slug=PROVIDER_SLUG,
        external_id=MODEL_ID,
        display_name="Updated Manual Model",
    )

    assert updated.id == original.id
    assert updated.provider_id == original.provider_id
    assert updated.external_id == original.external_id
    assert updated.display_name == "Updated Manual Model"
    assert updated.enabled is False
    assert updated.available is False


async def test_duplicate_model_rolls_back_revision(
    admin: CatalogAdminService,
    database: Database,
) -> None:
    await register_model(admin)

    provider = await get_provider(admin)

    repository = SQLAlchemyCatalogSyncRepository(
        database,
    )

    before = await repository.get_snapshot(
        provider.id,
    )

    with pytest.raises(CatalogIntegrityError):
        await register_model(admin)

    after = await repository.get_snapshot(
        provider.id,
    )

    assert after.revision == before.revision

    assert len(await admin.list_models(PROVIDER_SLUG)) == 1

    assert (
        len(
            await admin.list_audit_events(
                PROVIDER_SLUG,
                100,
            )
        )
        == 2
    )


async def test_administration_invalidates_sync_snapshot(
    admin: CatalogAdminService,
    database: Database,
) -> None:
    provider = await get_provider(admin)

    repository = SQLAlchemyCatalogSyncRepository(
        database,
    )

    snapshot = await repository.get_snapshot(
        provider.id,
    )

    await register_model(admin)

    with pytest.raises(CatalogConflictError):
        await repository.synchronize(
            snapshot,
            (
                DiscoveredModel(
                    external_id="models/stale",
                    display_name="Stale Model",
                ),
            ),
            datetime.now(UTC),
        )

    models = await admin.list_models(
        PROVIDER_SLUG,
    )

    assert len(models) == 1
    assert models[0].external_id == MODEL_ID


async def test_discovered_model_rename_is_rejected(
    admin: CatalogAdminService,
    database: Database,
) -> None:
    provider = await get_provider(admin)

    repository = SQLAlchemyCatalogSyncRepository(
        database,
    )

    await repository.synchronize(
        await repository.get_snapshot(provider.id),
        (
            DiscoveredModel(
                external_id="models/discovered",
                display_name="Discovered Model",
            ),
        ),
        datetime.now(UTC),
    )

    before = await repository.get_snapshot(
        provider.id,
    )

    with pytest.raises(DomainValidationError):
        await admin.update_model_name(
            provider_slug=PROVIDER_SLUG,
            external_id="models/discovered",
            display_name="Invalid Override",
        )

    after = await repository.get_snapshot(
        provider.id,
    )

    assert before.revision == after.revision

    models = await admin.list_models(
        PROVIDER_SLUG,
    )

    assert models[0].display_name == "Discovered Model"


async def test_manual_model_survives_discovery(
    admin: CatalogAdminService,
    database: Database,
) -> None:
    manual = await register_model(admin)

    repository = SQLAlchemyCatalogSyncRepository(
        database,
    )

    result = await repository.synchronize(
        await repository.get_snapshot(
            manual.provider_id,
        ),
        (
            DiscoveredModel(
                external_id="models/discovered",
                display_name="Discovered Model",
            ),
        ),
        datetime.now(UTC),
    )

    assert result.inserted == 1
    assert result.manual_preserved == 1

    models = await admin.list_models(
        PROVIDER_SLUG,
    )

    assert manual in models


async def test_audit_history_is_ordered(
    admin: CatalogAdminService,
) -> None:
    model = await register_model(admin)

    await admin.set_model_enabled(
        provider_slug=PROVIDER_SLUG,
        external_id=MODEL_ID,
        enabled=True,
    )

    await admin.set_model_enabled(
        provider_slug=PROVIDER_SLUG,
        external_id=MODEL_ID,
        enabled=False,
    )

    events = await admin.list_audit_events(
        PROVIDER_SLUG,
        100,
    )

    assert [event.revision for event in events] == [
        3,
        2,
        1,
        0,
    ]

    assert [event.action for event in events] == [
        AuditAction.MODEL_DISABLED,
        AuditAction.MODEL_ENABLED,
        AuditAction.MODEL_REGISTERED,
        AuditAction.PROVIDER_REGISTERED,
    ]

    assert events[0].model_id == model.id
    assert events[0].details["previous_enabled"] is True
    assert events[0].details["enabled"] is False


async def test_audit_failure_rolls_back_operation(
    admin: CatalogAdminService,
    database: Database,
) -> None:
    provider = await get_provider(admin)

    repository = SQLAlchemyCatalogSyncRepository(
        database,
    )

    before = await repository.get_snapshot(
        provider.id,
    )

    with (
        patch.object(
            SQLAlchemyCatalogAdministrationRepository,
            "_record_audit",
            side_effect=RuntimeError(
                "Simulated audit failure.",
            ),
        ),
        pytest.raises(RuntimeError),
    ):
        await register_model(admin)

    after = await repository.get_snapshot(
        provider.id,
    )

    assert after.revision == before.revision

    assert (
        await admin.list_models(
            PROVIDER_SLUG,
        )
        == []
    )


async def test_invalid_credential_reference_is_rejected(
    admin: CatalogAdminService,
) -> None:
    with pytest.raises(ProviderConfigurationError):
        await admin.register_provider(
            slug="unsafe-provider",
            display_name="Unsafe Provider",
            adapter="gemini",
            credential_ref="PATH",
        )

    assert len(await admin.list_providers()) == 1


async def test_unknown_provider_cannot_be_enabled(
    admin: CatalogAdminService,
) -> None:
    with pytest.raises(CatalogNotFoundError):
        await admin.set_provider_enabled(
            "missing",
            True,
        )


@pytest.mark.parametrize("limit", [0, 1001])
async def test_invalid_audit_limit(
    admin: CatalogAdminService,
    limit: int,
) -> None:
    with pytest.raises(DomainValidationError):
        await admin.list_audit_events(
            PROVIDER_SLUG,
            limit,
        )


async def test_audit_is_scoped_to_provider(
    admin: CatalogAdminService,
) -> None:
    await register_model(admin)

    await admin.register_provider(
        slug="another-provider",
        display_name="Another Provider",
        adapter="gemini",
        credential_ref="VAGUITO_SECRET_OTHER",
    )

    events = await admin.list_audit_events(
        "another-provider",
        100,
    )

    assert len(events) == 1
    assert events[0].action == AuditAction.PROVIDER_REGISTERED
    assert events[0].details["slug"] == "another-provider"
