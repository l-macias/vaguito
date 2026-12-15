from typing import Protocol
from uuid import UUID

from vaguito.modules.ai.domain.entities import (
    Model,
    Provider,
    Route,
)


class ProviderRepository(Protocol):
    async def get(self, provider_id: UUID) -> Provider | None: ...

    async def get_by_slug(self, slug: str) -> Provider | None: ...

    async def list_all(self) -> list[Provider]: ...

    async def add(self, provider: Provider) -> Provider: ...

    async def update(self, provider: Provider) -> Provider: ...


class ModelRepository(Protocol):
    async def get(self, model_id: UUID) -> Model | None: ...

    async def get_by_external_id(
        self,
        provider_id: UUID,
        external_id: str,
    ) -> Model | None: ...

    async def list_by_provider(
        self,
        provider_id: UUID,
    ) -> list[Model]: ...

    async def add(self, model: Model) -> Model: ...

    async def update(self, model: Model) -> Model: ...


class RouteRepository(Protocol):
    async def get(self, route_id: UUID) -> Route | None: ...

    async def list_by_purpose(
        self,
        purpose: str,
    ) -> list[Route]: ...

    async def add(self, route: Route) -> Route: ...

    async def update(self, route: Route) -> Route: ...
