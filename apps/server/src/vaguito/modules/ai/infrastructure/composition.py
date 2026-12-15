from functools import partial

from vaguito.core.config import Settings
from vaguito.infrastructure.database.engine import Database
from vaguito.infrastructure.security.credentials import (
    EnvironmentCredentialResolver,
)
from vaguito.modules.ai.application.capability_governance import (
    CapabilityGovernanceService,
)
from vaguito.modules.ai.application.catalog_admin import (
    CatalogAdminService,
)
from vaguito.modules.ai.application.catalog_sync import (
    CatalogSyncService,
)
from vaguito.modules.ai.application.economic_governance import (
    EconomicGovernanceService,
)
from vaguito.modules.ai.application.provider_registry import (
    ProviderRegistry,
)
from vaguito.modules.ai.infrastructure.providers.gemini.adapter import (
    GeminiDiscoveryAdapter,
)
from vaguito.modules.ai.infrastructure.repositories.administration import (
    SQLAlchemyCatalogAdministrationRepository,
)
from vaguito.modules.ai.infrastructure.repositories.capabilities import (
    SQLAlchemyCapabilityRepository,
)
from vaguito.modules.ai.infrastructure.repositories.catalog import (
    SQLAlchemyCatalogSyncRepository,
)
from vaguito.modules.ai.infrastructure.repositories.economics import (
    SQLAlchemyEconomicRepository,
)
from vaguito.modules.ai.infrastructure.unit_of_work import (
    catalog_unit_of_work,
)


def build_provider_registry(
    settings: Settings,
) -> ProviderRegistry:
    credentials = EnvironmentCredentialResolver(
        secrets_file=settings.ai_secrets_file,
    )

    registry = ProviderRegistry()

    registry.register(
        GeminiDiscoveryAdapter(
            credentials=credentials,
            timeout_seconds=settings.ai_discovery_timeout_seconds,
        )
    )

    return registry


def build_catalog_admin(
    database: Database,
    settings: Settings,
) -> CatalogAdminService:
    registry = build_provider_registry(settings)

    repository = SQLAlchemyCatalogSyncRepository(
        database,
    )

    administration = SQLAlchemyCatalogAdministrationRepository(
        database,
    )

    synchronizer = CatalogSyncService(
        repository=repository,
        registry=registry,
    )

    return CatalogAdminService(
        unit_of_work_factory=partial(
            catalog_unit_of_work,
            database,
        ),
        registry=registry,
        synchronizer=synchronizer,
        administration=administration,
    )


def build_capability_governance(
    database: Database,
) -> CapabilityGovernanceService:
    return CapabilityGovernanceService(
        repository=SQLAlchemyCapabilityRepository(
            database,
        ),
    )


def build_economic_governance(
    database: Database,
) -> EconomicGovernanceService:
    return EconomicGovernanceService(
        repository=SQLAlchemyEconomicRepository(
            database,
        ),
    )
