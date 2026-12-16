from datetime import datetime, timedelta

from sqlalchemy import Integer, case, func, type_coerce
from sqlalchemy.sql.elements import ColumnElement

from vaguito.modules.ai.domain.economics import ReservationStatus
from vaguito.modules.ai.infrastructure.models.economics import AIUsageReservation

MINUTE_WINDOW = timedelta(minutes=1)
DAILY_WINDOW = timedelta(hours=24)


def consumption_filters(now: datetime) -> tuple[ColumnElement[bool], ...]:
    return (
        AIUsageReservation.status != ReservationStatus.CANCELLED.value,
        AIUsageReservation.accounted_at > now - DAILY_WINDOW,
    )


def consumption_columns(
    now: datetime,
) -> tuple[ColumnElement[int], ColumnElement[int], ColumnElement[int]]:
    recent = AIUsageReservation.accounted_at > now - MINUTE_WINDOW
    return (
        type_coerce(func.coalesce(func.sum(case((recent, 1), else_=0)), 0), Integer).label(
            "minute_requests"
        ),
        type_coerce(
            func.coalesce(
                func.sum(case((recent, AIUsageReservation.accounted_tokens), else_=0)), 0
            ),
            Integer,
        ).label("minute_tokens"),
        type_coerce(func.count(AIUsageReservation.id), Integer).label("daily_requests"),
    )


def stale_dispatch_filters(now: datetime) -> tuple[ColumnElement[bool], ...]:
    return (
        AIUsageReservation.status == ReservationStatus.DISPATCHED.value,
        AIUsageReservation.dispatched_at <= now - MINUTE_WINDOW,
    )
