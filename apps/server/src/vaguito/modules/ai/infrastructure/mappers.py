from copy import deepcopy
from datetime import UTC, datetime

from vaguito.modules.ai.domain.entities import (
    Model,
    Provider,
    Route,
)
from vaguito.modules.ai.infrastructure.models import (
    AIModel,
    AIProvider,
    AIRoute,
)


def normalize_datetime(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)

    return value.astimezone(UTC)


def provider_to_domain(record: AIProvider) -> Provider:
    return Provider(
        id=record.id,
        slug=record.slug,
        display_name=record.display_name,
        adapter=record.adapter,
        credential_ref=record.credential_ref,
        enabled=record.enabled,
        settings=deepcopy(record.settings),
        created_at=normalize_datetime(record.created_at),
        updated_at=normalize_datetime(record.updated_at),
    )


def model_to_domain(record: AIModel) -> Model:
    return Model(
        id=record.id,
        provider_id=record.provider_id,
        external_id=record.external_id,
        display_name=record.display_name,
        capabilities=tuple(record.capabilities),
        enabled=record.enabled,
        available=record.available,
        created_at=normalize_datetime(record.created_at),
        updated_at=normalize_datetime(record.updated_at),
    )


def route_to_domain(record: AIRoute) -> Route:
    return Route(
        id=record.id,
        purpose=record.purpose,
        model_id=record.model_id,
        priority=record.priority,
        enabled=record.enabled,
        created_at=normalize_datetime(record.created_at),
        updated_at=normalize_datetime(record.updated_at),
    )
