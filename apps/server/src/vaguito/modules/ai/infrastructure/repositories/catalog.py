from dataclasses import replace
from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.domain.catalog import (
    CatalogConflictError,
    CatalogSnapshot,
    CatalogSyncResult,
)
from vaguito.modules.ai.domain.discovery import DiscoveredModel
from vaguito.modules.ai.domain.entities import Model
from vaguito.modules.ai.domain.enums import ModelSource
from vaguito.modules.ai.domain.exceptions import (
    CatalogIntegrityError,
    CatalogNotFoundError,
)
from vaguito.modules.ai.domain.provider_errors import (
    ProviderResponseError,
)
from vaguito.modules.ai.domain.validation import (
    validate_aware_datetime,
)
from vaguito.modules.ai.infrastructure.mappers import (
    model_to_domain,
    provider_to_domain,
)
from vaguito.modules.ai.infrastructure.models import (
    AIModel,
    AIProvider,
)
from vaguito.modules.ai.infrastructure.repositories.model import (
    apply_model_metadata,
    create_model_record,
)


class SQLAlchemyCatalogSyncRepository:
    def __init__(self, database: Database) -> None:
        self._database = database

    async def get_snapshot(
        self,
        provider_id: UUID,
    ) -> CatalogSnapshot:
        async with self._database.session() as session:
            record = await session.get(
                AIProvider,
                provider_id,
            )

            if record is None:
                raise CatalogNotFoundError(f"Provider {provider_id} was not found.")

            return CatalogSnapshot(
                provider=provider_to_domain(record),
                revision=record.catalog_revision,
            )

    async def _claim_revision(
        self,
        session: AsyncSession,
        snapshot: CatalogSnapshot,
    ) -> int:
        provider_id = snapshot.provider.id

        statement = (
            update(AIProvider)
            .where(
                AIProvider.id == provider_id,
                AIProvider.catalog_revision == snapshot.revision,
            )
            .values(
                catalog_revision=AIProvider.catalog_revision + 1,
                updated_at=AIProvider.updated_at,
            )
            .returning(AIProvider.catalog_revision)
        )

        result = await session.execute(statement)
        revision = result.scalar_one_or_none()

        if revision is None:
            raise CatalogConflictError("The catalog revision has changed.")

        record = await session.get(
            AIProvider,
            provider_id,
        )

        if record is None:
            raise CatalogNotFoundError(f"Provider {provider_id} was not found.")

        current = provider_to_domain(record)

        if current != snapshot.provider:
            raise CatalogConflictError("Provider configuration changed during discovery.")

        return revision

    async def synchronize(
        self,
        snapshot: CatalogSnapshot,
        discovered: tuple[DiscoveredModel, ...],
        synchronized_at: datetime,
    ) -> CatalogSyncResult:
        validate_aware_datetime(
            synchronized_at,
            "synchronized_at",
        )

        incoming = {model.external_id: model for model in discovered}

        if not incoming:
            raise ProviderResponseError("Cannot synchronize an empty catalog.")

        if len(incoming) != len(discovered):
            raise ProviderResponseError("The discovered catalog contains duplicate models.")

        try:
            async with self._database.session() as session:
                async with session.begin():
                    revision = await self._claim_revision(
                        session,
                        snapshot,
                    )

                    result = await self._apply_catalog(
                        session,
                        snapshot.provider.id,
                        revision,
                        incoming,
                        synchronized_at,
                    )

                return result

        except IntegrityError:
            raise CatalogIntegrityError(
                "Catalog synchronization violated an integrity constraint."
            ) from None

    async def _apply_catalog(
        self,
        session: AsyncSession,
        provider_id: UUID,
        revision: int,
        incoming: dict[str, DiscoveredModel],
        synchronized_at: datetime,
    ) -> CatalogSyncResult:
        records = await session.scalars(
            select(AIModel).where(
                AIModel.provider_id == provider_id,
            )
        )

        existing = {record.external_id: record for record in records}

        inserted = 0
        updated = 0
        unchanged = 0
        unavailable = 0
        reactivated = 0
        manual_preserved = 0

        new_records: list[AIModel] = []

        for external_id, discovered in incoming.items():
            record = existing.get(external_id)

            if record is None:
                model = Model(
                    provider_id=provider_id,
                    external_id=external_id,
                    display_name=discovered.display_name,
                    capabilities=discovered.capabilities,
                    supported_operations=discovered.supported_operations,
                    input_token_limit=discovered.input_token_limit,
                    output_token_limit=discovered.output_token_limit,
                    source=ModelSource.DISCOVERED,
                    available=True,
                    discovered_at=synchronized_at,
                    last_seen_at=synchronized_at,
                )

                new_records.append(
                    create_model_record(model),
                )

                inserted += 1
                continue

            current = model_to_domain(record)

            capabilities = tuple(sorted(set(current.capabilities) | set(discovered.capabilities)))

            candidate = replace(
                current,
                display_name=discovered.display_name,
                capabilities=capabilities,
                supported_operations=discovered.supported_operations,
                input_token_limit=discovered.input_token_limit,
                output_token_limit=discovered.output_token_limit,
                available=True,
                discovered_at=(current.discovered_at or synchronized_at),
            )

            if candidate == current:
                unchanged += 1
            else:
                updated += 1

            if not current.available:
                reactivated += 1

            candidate = replace(
                candidate,
                last_seen_at=synchronized_at,
            )

            apply_model_metadata(record, candidate)

        for external_id, record in existing.items():
            if external_id in incoming:
                continue

            if record.source == ModelSource.MANUAL.value:
                manual_preserved += 1
                continue

            if record.available:
                record.available = False
                unavailable += 1

        session.add_all(new_records)

        await session.flush()

        return CatalogSyncResult(
            provider_id=provider_id,
            revision=revision,
            discovered=len(incoming),
            inserted=inserted,
            updated=updated,
            unchanged=unchanged,
            unavailable=unavailable,
            reactivated=reactivated,
            manual_preserved=manual_preserved,
            synchronized_at=synchronized_at,
        )
