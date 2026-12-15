from copy import deepcopy
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from vaguito.modules.ai.domain.entities import Provider
from vaguito.modules.ai.domain.exceptions import (
    CatalogNotFoundError,
    DomainValidationError,
)
from vaguito.modules.ai.infrastructure.mappers import (
    provider_to_domain,
)
from vaguito.modules.ai.infrastructure.models import AIProvider


class SQLAlchemyProviderRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, provider_id: UUID) -> Provider | None:
        record = await self._session.get(
            AIProvider,
            provider_id,
        )

        if record is None:
            return None

        return provider_to_domain(record)

    async def get_by_slug(self, slug: str) -> Provider | None:
        statement = select(AIProvider).where(
            AIProvider.slug == slug,
        )

        result = await self._session.execute(statement)
        record = result.scalar_one_or_none()

        if record is None:
            return None

        return provider_to_domain(record)

    async def list_all(self) -> list[Provider]:
        statement = select(AIProvider).order_by(
            AIProvider.slug,
        )

        result = await self._session.scalars(statement)

        return [provider_to_domain(record) for record in result]

    async def add(self, provider: Provider) -> Provider:
        record = AIProvider(
            id=provider.id,
            slug=provider.slug,
            display_name=provider.display_name,
            adapter=provider.adapter,
            credential_ref=provider.credential_ref,
            enabled=provider.enabled,
            settings=deepcopy(provider.settings),
        )

        self._session.add(record)

        await self._session.flush()
        await self._session.refresh(record)

        return provider_to_domain(record)

    async def update(self, provider: Provider) -> Provider:
        record = await self._session.get(
            AIProvider,
            provider.id,
        )

        if record is None:
            raise CatalogNotFoundError(f"Provider {provider.id} was not found.")

        if record.slug != provider.slug or record.adapter != provider.adapter:
            raise DomainValidationError("Provider identity cannot be changed.")

        record.display_name = provider.display_name
        record.credential_ref = provider.credential_ref
        record.enabled = provider.enabled
        record.settings = deepcopy(provider.settings)

        await self._session.flush()
        await self._session.refresh(record)

        return provider_to_domain(record)
