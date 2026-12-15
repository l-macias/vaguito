from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from vaguito.modules.ai.domain.entities import Model
from vaguito.modules.ai.domain.exceptions import (
    CatalogNotFoundError,
    DomainValidationError,
)
from vaguito.modules.ai.infrastructure.mappers import (
    model_to_domain,
)
from vaguito.modules.ai.infrastructure.models import AIModel


def apply_model_metadata(
    record: AIModel,
    model: Model,
) -> None:
    record.display_name = model.display_name
    record.capabilities = list(model.capabilities)
    record.enabled = model.enabled
    record.available = model.available
    record.source = model.source.value

    record.supported_operations = list(
        model.supported_operations,
    )

    record.input_token_limit = model.input_token_limit
    record.output_token_limit = model.output_token_limit
    record.discovered_at = model.discovered_at
    record.last_seen_at = model.last_seen_at
    record.last_verified_at = model.last_verified_at


def create_model_record(model: Model) -> AIModel:
    record = AIModel(
        id=model.id,
        provider_id=model.provider_id,
        external_id=model.external_id,
    )

    apply_model_metadata(record, model)

    return record


class SQLAlchemyModelRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, model_id: UUID) -> Model | None:
        record = await self._session.get(
            AIModel,
            model_id,
        )

        if record is None:
            return None

        return model_to_domain(record)

    async def get_by_external_id(
        self,
        provider_id: UUID,
        external_id: str,
    ) -> Model | None:
        statement = select(AIModel).where(
            AIModel.provider_id == provider_id,
            AIModel.external_id == external_id,
        )

        result = await self._session.execute(statement)
        record = result.scalar_one_or_none()

        if record is None:
            return None

        return model_to_domain(record)

    async def list_by_provider(
        self,
        provider_id: UUID,
    ) -> list[Model]:
        statement = (
            select(AIModel)
            .where(
                AIModel.provider_id == provider_id,
            )
            .order_by(
                AIModel.external_id,
            )
        )

        result = await self._session.scalars(statement)

        return [model_to_domain(record) for record in result]

    async def add(self, model: Model) -> Model:
        record = create_model_record(model)

        self._session.add(record)

        await self._session.flush()
        await self._session.refresh(record)

        return model_to_domain(record)

    async def update(self, model: Model) -> Model:
        record = await self._session.get(
            AIModel,
            model.id,
        )

        if record is None:
            raise CatalogNotFoundError(f"Model {model.id} was not found.")

        if record.provider_id != model.provider_id or record.external_id != model.external_id:
            raise DomainValidationError("Model identity cannot be changed.")

        apply_model_metadata(record, model)

        await self._session.flush()
        await self._session.refresh(record)

        return model_to_domain(record)
