from typing import Protocol

from vaguito.modules.ai.domain.repositories import (
    ModelRepository,
    ProviderRepository,
    RouteRepository,
)


class CatalogUnitOfWork(Protocol):
    @property
    def providers(self) -> ProviderRepository: ...

    @property
    def models(self) -> ModelRepository: ...

    @property
    def routes(self) -> RouteRepository: ...

    async def commit(self) -> None: ...

    async def rollback(self) -> None: ...
