from collections.abc import Callable
from contextlib import AbstractAsyncContextManager

from vaguito.modules.ai.application.catalog_sync import (
    CatalogSyncService,
)
from vaguito.modules.ai.application.provider_registry import (
    ProviderRegistry,
)
from vaguito.modules.ai.domain.administration import (
    AuditEvent,
    CatalogAdministrationRepository,
)
from vaguito.modules.ai.domain.catalog import CatalogSyncResult
from vaguito.modules.ai.domain.credential_reference import (
    validate_credential_reference,
)
from vaguito.modules.ai.domain.entities import Model, Provider
from vaguito.modules.ai.domain.exceptions import (
    CatalogNotFoundError,
    DomainValidationError,
)
from vaguito.modules.ai.domain.unit_of_work import (
    CatalogUnitOfWork,
)
from vaguito.modules.ai.domain.validation import validate_text

type UnitOfWorkFactory = Callable[
    [],
    AbstractAsyncContextManager[CatalogUnitOfWork],
]


class CatalogAdminService:
    def __init__(
        self,
        unit_of_work_factory: UnitOfWorkFactory,
        registry: ProviderRegistry,
        synchronizer: CatalogSyncService,
        administration: CatalogAdministrationRepository,
    ) -> None:
        self._unit_of_work_factory = unit_of_work_factory
        self._registry = registry
        self._synchronizer = synchronizer
        self._administration = administration

    async def register_provider(
        self,
        *,
        slug: str,
        display_name: str,
        adapter: str,
        credential_ref: str,
    ) -> Provider:
        self._registry.get(adapter)

        validate_credential_reference(
            credential_ref,
        )

        provider = Provider(
            slug=slug,
            display_name=display_name,
            adapter=adapter,
            credential_ref=credential_ref,
            enabled=False,
        )

        return await self._administration.register_provider(
            provider,
        )

    async def list_providers(self) -> list[Provider]:
        async with self._unit_of_work_factory() as uow:
            return await uow.providers.list_all()

    async def list_models(
        self,
        provider_slug: str,
    ) -> list[Model]:
        async with self._unit_of_work_factory() as uow:
            provider = await uow.providers.get_by_slug(
                provider_slug,
            )

            if provider is None:
                raise CatalogNotFoundError(f"Provider '{provider_slug}' was not found.")

            return await uow.models.list_by_provider(
                provider.id,
            )

    async def synchronize(
        self,
        provider_slug: str,
    ) -> CatalogSyncResult:
        async with self._unit_of_work_factory() as uow:
            provider = await uow.providers.get_by_slug(
                provider_slug,
            )

            if provider is None:
                raise CatalogNotFoundError(f"Provider '{provider_slug}' was not found.")

            provider_id = provider.id

        return await self._synchronizer.synchronize(
            provider_id,
        )

    async def set_provider_enabled(
        self,
        provider_slug: str,
        enabled: bool,
    ) -> Provider:
        validate_text(
            provider_slug,
            "provider_slug",
            64,
        )

        return await self._administration.set_provider_enabled(
            provider_slug,
            enabled,
        )

    async def register_model(
        self,
        *,
        provider_slug: str,
        external_id: str,
        display_name: str,
    ) -> Model:
        validate_text(provider_slug, "provider_slug", 64)
        validate_text(external_id, "external_id", 255)
        validate_text(display_name, "display_name", 255)

        return await self._administration.register_model(
            provider_slug,
            external_id,
            display_name,
        )

    async def update_model_name(
        self,
        *,
        provider_slug: str,
        external_id: str,
        display_name: str,
    ) -> Model:
        validate_text(provider_slug, "provider_slug", 64)
        validate_text(external_id, "external_id", 255)
        validate_text(display_name, "display_name", 255)

        return await self._administration.update_model_name(
            provider_slug,
            external_id,
            display_name,
        )

    async def set_model_enabled(
        self,
        *,
        provider_slug: str,
        external_id: str,
        enabled: bool,
    ) -> Model:
        validate_text(provider_slug, "provider_slug", 64)
        validate_text(external_id, "external_id", 255)

        return await self._administration.set_model_enabled(
            provider_slug,
            external_id,
            enabled,
        )

    async def list_audit_events(
        self,
        provider_slug: str,
        limit: int,
    ) -> list[AuditEvent]:
        validate_text(
            provider_slug,
            "provider_slug",
            64,
        )

        if not 1 <= limit <= 1000:
            raise DomainValidationError("Audit limit must be between 1 and 1000.")

        return await self._administration.list_audit_events(
            provider_slug,
            limit,
        )
