from collections.abc import Callable
from contextlib import AbstractAsyncContextManager

from vaguito.modules.ai.application.catalog_sync import (
    CatalogSyncService,
)
from vaguito.modules.ai.application.provider_registry import (
    ProviderRegistry,
)
from vaguito.modules.ai.domain.catalog import CatalogSyncResult
from vaguito.modules.ai.domain.entities import Model, Provider
from vaguito.modules.ai.domain.exceptions import (
    CatalogIntegrityError,
    CatalogNotFoundError,
)
from vaguito.modules.ai.domain.unit_of_work import (
    CatalogUnitOfWork,
)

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
    ) -> None:
        self._unit_of_work_factory = unit_of_work_factory
        self._registry = registry
        self._synchronizer = synchronizer

    async def register_provider(
        self,
        *,
        slug: str,
        display_name: str,
        adapter: str,
        credential_ref: str,
    ) -> Provider:
        self._registry.get(adapter)

        provider = Provider(
            slug=slug,
            display_name=display_name,
            adapter=adapter,
            credential_ref=credential_ref,
            enabled=False,
        )

        async with self._unit_of_work_factory() as uow:
            existing = await uow.providers.get_by_slug(slug)

            if existing is not None:
                raise CatalogIntegrityError(f"Provider '{slug}' already exists.")

            created = await uow.providers.add(provider)

            await uow.commit()

            return created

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
