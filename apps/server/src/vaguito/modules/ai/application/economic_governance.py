from uuid import UUID

from vaguito.modules.ai.domain.economics import (
    EconomicOperation,
    EconomicPolicy,
    EconomicRepository,
    PolicyDecision,
    QuotaGroup,
    QuotaLimits,
    UsageRequest,
    UsageReservation,
)
from vaguito.modules.ai.domain.validation import validate_text


class EconomicGovernanceService:
    def __init__(
        self,
        repository: EconomicRepository,
    ) -> None:
        self._repository = repository

    def _validate_model_identity(
        self,
        provider_slug: str,
        external_id: str,
    ) -> None:
        validate_text(provider_slug, "provider_slug", 64)
        validate_text(external_id, "external_id", 255)

    async def configure_group(
        self,
        *,
        provider_slug: str,
        group_slug: str,
        limits: QuotaLimits,
        acknowledge_block: bool = False,
    ) -> QuotaGroup:
        validate_text(provider_slug, "provider_slug", 64)
        validate_text(group_slug, "group_slug", 64)

        return await self._repository.configure_group(
            provider_slug,
            group_slug,
            limits,
            acknowledge_block,
        )

    async def configure_policy(
        self,
        *,
        provider_slug: str,
        external_id: str,
        group_slug: str,
        operation: EconomicOperation,
        decision: PolicyDecision,
    ) -> EconomicPolicy:
        self._validate_model_identity(
            provider_slug,
            external_id,
        )

        validate_text(group_slug, "group_slug", 64)

        return await self._repository.configure_policy(
            provider_slug,
            external_id,
            group_slug,
            operation,
            decision,
        )

    async def list_groups(
        self,
        provider_slug: str,
    ) -> list[QuotaGroup]:
        validate_text(provider_slug, "provider_slug", 64)

        return await self._repository.list_groups(
            provider_slug,
        )

    async def list_policies(
        self,
        provider_slug: str,
        external_id: str,
    ) -> list[EconomicPolicy]:
        self._validate_model_identity(
            provider_slug,
            external_id,
        )

        return await self._repository.list_policies(
            provider_slug,
            external_id,
        )

    async def reserve(
        self,
        *,
        provider_slug: str,
        external_id: str,
        request: UsageRequest,
    ) -> UsageReservation:
        self._validate_model_identity(
            provider_slug,
            external_id,
        )

        return await self._repository.reserve(
            provider_slug,
            external_id,
            request,
        )

    async def dispatch(
        self,
        reservation_id: UUID,
    ) -> UsageReservation:
        return await self._repository.dispatch(
            reservation_id,
        )

    async def finalize(
        self,
        reservation_id: UUID,
        actual_tokens: int | None,
    ) -> UsageReservation:
        return await self._repository.finalize(
            reservation_id,
            actual_tokens,
        )

    async def cancel(
        self,
        reservation_id: UUID,
    ) -> UsageReservation:
        return await self._repository.cancel(
            reservation_id,
        )
