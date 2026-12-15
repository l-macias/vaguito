from sqlalchemy import select

from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.domain.exceptions import CatalogNotFoundError
from vaguito.modules.ai.domain.inference import ExecutionTarget
from vaguito.modules.ai.infrastructure.mappers import (
    model_to_domain,
    provider_to_domain,
)
from vaguito.modules.ai.infrastructure.models import (
    AIModel,
    AIProvider,
)


class SQLAlchemyExecutionTargetRepository:
    def __init__(
        self,
        database: Database,
    ) -> None:
        self._database = database

    async def resolve(
        self,
        provider_slug: str,
        external_id: str,
    ) -> ExecutionTarget:
        async with self._database.session() as session:
            statement = (
                select(AIProvider, AIModel)
                .join(
                    AIModel,
                    AIModel.provider_id == AIProvider.id,
                )
                .where(
                    AIProvider.slug == provider_slug,
                    AIModel.external_id == external_id,
                )
            )

            result = await session.execute(statement)
            row = result.one_or_none()

            if row is None:
                raise CatalogNotFoundError("Execution target was not found.")

            provider, model = row

            return ExecutionTarget(
                provider=provider_to_domain(provider),
                model=model_to_domain(model),
                catalog_revision=provider.catalog_revision,
            )
