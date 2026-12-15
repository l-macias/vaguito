from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from copy import deepcopy
from dataclasses import replace
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.domain.administration import (
    AuditAction,
    AuditEvent,
)
from vaguito.modules.ai.domain.entities import Model, Provider
from vaguito.modules.ai.domain.enums import ModelSource
from vaguito.modules.ai.domain.exceptions import (
    CatalogIntegrityError,
    CatalogNotFoundError,
    DomainValidationError,
)
from vaguito.modules.ai.infrastructure.mappers import (
    normalize_datetime,
    provider_to_domain,
)
from vaguito.modules.ai.infrastructure.models import AIProvider
from vaguito.modules.ai.infrastructure.models.audit import (
    AICatalogAudit,
)
from vaguito.modules.ai.infrastructure.repositories.model import (
    SQLAlchemyModelRepository,
)
from vaguito.modules.ai.infrastructure.repositories.provider import (
    SQLAlchemyProviderRepository,
)


class SQLAlchemyCatalogAdministrationRepository:
    def __init__(self, database: Database) -> None:
        self._database = database

    @asynccontextmanager
    async def _transaction(
        self,
    ) -> AsyncGenerator[AsyncSession, None]:
        try:
            async with self._database.session() as session, session.begin():
                yield session

        except IntegrityError:
            raise CatalogIntegrityError(
                "An administration operation violated a catalog integrity constraint."
            ) from None

    async def _claim_provider(
        self,
        session: AsyncSession,
        provider_slug: str,
    ) -> AIProvider:
        statement = (
            update(AIProvider)
            .where(
                AIProvider.slug == provider_slug,
            )
            .values(
                catalog_revision=AIProvider.catalog_revision + 1,
                updated_at=AIProvider.updated_at,
            )
            .returning(AIProvider)
        )

        result = await session.execute(statement)
        record = result.scalar_one_or_none()

        if record is None:
            raise CatalogNotFoundError(f"Provider '{provider_slug}' was not found.")

        return record

    def _record_audit(
        self,
        session: AsyncSession,
        *,
        provider_id: UUID,
        revision: int,
        action: AuditAction,
        details: dict[str, object],
        model_id: UUID | None = None,
    ) -> None:
        session.add(
            AICatalogAudit(
                provider_id=provider_id,
                model_id=model_id,
                action=action.value,
                revision=revision,
                details=deepcopy(details),
            )
        )

    async def _get_model(
        self,
        repository: SQLAlchemyModelRepository,
        provider_id: UUID,
        external_id: str,
    ) -> Model:
        model = await repository.get_by_external_id(
            provider_id,
            external_id,
        )

        if model is None:
            raise CatalogNotFoundError(f"Model '{external_id}' was not found.")

        return model

    async def register_provider(
        self,
        provider: Provider,
    ) -> Provider:
        async with self._transaction() as session:
            repository = SQLAlchemyProviderRepository(
                session,
            )

            created = await repository.add(provider)

            self._record_audit(
                session,
                provider_id=created.id,
                revision=0,
                action=AuditAction.PROVIDER_REGISTERED,
                details={
                    "slug": created.slug,
                    "adapter": created.adapter,
                    "enabled": created.enabled,
                },
            )

            return created

    async def set_provider_enabled(
        self,
        provider_slug: str,
        enabled: bool,
    ) -> Provider:
        async with self._transaction() as session:
            record = await self._claim_provider(
                session,
                provider_slug,
            )

            previous = record.enabled
            record.enabled = enabled

            await session.flush()
            await session.refresh(record)

            action = AuditAction.PROVIDER_ENABLED if enabled else AuditAction.PROVIDER_DISABLED

            self._record_audit(
                session,
                provider_id=record.id,
                revision=record.catalog_revision,
                action=action,
                details={
                    "previous_enabled": previous,
                    "enabled": enabled,
                },
            )

            return provider_to_domain(record)

    async def register_model(
        self,
        provider_slug: str,
        external_id: str,
        display_name: str,
    ) -> Model:
        async with self._transaction() as session:
            provider = await self._claim_provider(
                session,
                provider_slug,
            )

            repository = SQLAlchemyModelRepository(
                session,
            )

            model = Model(
                provider_id=provider.id,
                external_id=external_id,
                display_name=display_name,
                source=ModelSource.MANUAL,
                available=False,
                enabled=False,
            )

            created = await repository.add(model)

            self._record_audit(
                session,
                provider_id=provider.id,
                model_id=created.id,
                revision=provider.catalog_revision,
                action=AuditAction.MODEL_REGISTERED,
                details={
                    "external_id": created.external_id,
                    "source": created.source.value,
                    "enabled": created.enabled,
                    "available": created.available,
                },
            )

            return created

    async def update_model_name(
        self,
        provider_slug: str,
        external_id: str,
        display_name: str,
    ) -> Model:
        async with self._transaction() as session:
            provider = await self._claim_provider(
                session,
                provider_slug,
            )

            repository = SQLAlchemyModelRepository(
                session,
            )

            current = await self._get_model(
                repository,
                provider.id,
                external_id,
            )

            if current.source != ModelSource.MANUAL:
                raise DomainValidationError(
                    "Discovered model names are managed by catalog synchronization."
                )

            updated = await repository.update(
                replace(
                    current,
                    display_name=display_name,
                )
            )

            self._record_audit(
                session,
                provider_id=provider.id,
                model_id=updated.id,
                revision=provider.catalog_revision,
                action=AuditAction.MODEL_UPDATED,
                details={
                    "previous_display_name": current.display_name,
                    "display_name": updated.display_name,
                },
            )

            return updated

    async def set_model_enabled(
        self,
        provider_slug: str,
        external_id: str,
        enabled: bool,
    ) -> Model:
        async with self._transaction() as session:
            provider = await self._claim_provider(
                session,
                provider_slug,
            )

            repository = SQLAlchemyModelRepository(
                session,
            )

            current = await self._get_model(
                repository,
                provider.id,
                external_id,
            )

            updated = await repository.update(
                replace(
                    current,
                    enabled=enabled,
                )
            )

            action = AuditAction.MODEL_ENABLED if enabled else AuditAction.MODEL_DISABLED

            self._record_audit(
                session,
                provider_id=provider.id,
                model_id=updated.id,
                revision=provider.catalog_revision,
                action=action,
                details={
                    "previous_enabled": current.enabled,
                    "enabled": enabled,
                },
            )

            return updated

    async def list_audit_events(
        self,
        provider_slug: str,
        limit: int,
    ) -> list[AuditEvent]:
        async with self._database.session() as session:
            providers = SQLAlchemyProviderRepository(
                session,
            )

            provider = await providers.get_by_slug(
                provider_slug,
            )

            if provider is None:
                raise CatalogNotFoundError(f"Provider '{provider_slug}' was not found.")

            statement = (
                select(AICatalogAudit)
                .where(
                    AICatalogAudit.provider_id == provider.id,
                )
                .order_by(
                    AICatalogAudit.revision.desc(),
                    AICatalogAudit.id.desc(),
                )
                .limit(limit)
            )

            records = await session.scalars(statement)

            return [
                AuditEvent(
                    id=record.id,
                    provider_id=record.provider_id,
                    model_id=record.model_id,
                    action=AuditAction(record.action),
                    revision=record.revision,
                    details=deepcopy(record.details),
                    created_at=normalize_datetime(
                        record.created_at,
                    ),
                )
                for record in records
            ]
