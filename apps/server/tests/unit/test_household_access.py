from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from vaguito.modules.household.application.authorization import (
    AccessDenied,
    Authorization,
    Binding,
    Snapshot,
)
from vaguito.modules.household.domain.access import Boundary, Operation, Resource, Scope, permits
from vaguito.modules.household.domain.identity import (
    Channel,
    Household,
    Identity,
    Membership,
    Person,
    Session,
    Terminal,
)

NOW = datetime(2026, 12, 17, 12, tzinfo=UTC)
HOME = Household(id=uuid4())
A = Person(id=uuid4())
B = Person(id=uuid4())


def actor(
    person: Person | None = A, *, home: Household = HOME, channel: Channel = Channel.PRIVATE
) -> Identity:
    m = (
        Membership(id=uuid4(), household_id=home.id, person_id=person.id, active=True)
        if person
        else None
    )
    session = Session(
        id=uuid4(),
        household_id=home.id,
        terminal_id=uuid4(),
        membership_id=m.id if m else None,
        issued_at=NOW,
        expires_at=NOW + timedelta(minutes=5),
        revoked=False,
    )
    terminal = Terminal(
        id=session.terminal_id,
        household_id=home.id,
        current_session_id=session.id,
        channel=channel,
        revoked=False,
    )
    return Identity(home=home, terminal=terminal, session=session, person=person, membership=m)


def personal(person: Person = A, home: Household = HOME) -> Resource:
    return Resource(
        id=uuid4(),
        boundary=Boundary(scope=Scope.PERSONAL, household_id=home.id, owner_id=person.id),
    )


def shared(*ops: Operation) -> Resource:
    return Resource(
        id=uuid4(),
        boundary=Boundary(scope=Scope.SHARED, household_id=HOME.id, owner_id=None),
        shared_permissions=frozenset(ops),
    )


@pytest.mark.parametrize("op", list(Operation))
def test_owner_other_guest_shared_channel_and_legacy(op: Operation) -> None:
    data = personal()
    assert permits(actor(), data, op, now=NOW) == (op is not Operation.CONTROL)
    for caller in [
        actor(B),
        actor(None),
        actor(home=Household(id=uuid4())),
        actor(channel=Channel.SHARED),
    ]:
        assert not permits(caller, data, op, now=NOW)
    legacy = Resource(
        id=uuid4(), boundary=Boundary(scope=Scope.LEGACY, household_id=None, owner_id=None)
    )
    assert not permits(actor(), legacy, op, now=NOW)


@pytest.mark.parametrize("op", list(Operation))
def test_shared_requires_explicit_grant(op: Operation) -> None:
    device = shared(Operation.READ, Operation.CONTROL)
    caller = actor(B, channel=Channel.SHARED)
    assert permits(caller, device, op, now=NOW) == (op in {Operation.READ, Operation.CONTROL})
    assert not permits(caller, shared(), op, now=NOW)
    assert not permits(actor(None), device, op, now=NOW)
    assert not permits(actor(home=Household(id=uuid4())), device, op, now=NOW)


def test_namespaces_include_home_and_owner() -> None:
    other = Household(id=uuid4())
    data = [personal(), personal(B), personal(A, other), shared(Operation.READ)]
    values = {(r.boundary, "nombre"): i for i, r in enumerate(data)}
    assert len(values) == 4
    for i, caller in enumerate([actor(), actor(B), actor(A, home=other)]):
        visible = [
            values[r.boundary, "nombre"]
            for r in data
            if permits(caller, r, Operation.READ, now=NOW)
        ]
        assert visible == ([i, 3] if i < 2 else [i])


def test_reject_invalid_links_and_identifiers() -> None:
    who = actor()
    assert who.membership
    with pytest.raises(ValueError):
        replace(who, person=B)
    with pytest.raises(ValueError):
        replace(who, membership=replace(who.membership, household_id=uuid4()))
    with pytest.raises(ValueError):
        replace(who, terminal=replace(who.terminal, id=uuid4()))
    with pytest.raises(ValueError):
        replace(actor(None), person=A)
    with pytest.raises(ValueError):
        Person(id=UUID(int=0))
    with pytest.raises(ValueError):
        replace(who.session, issued_at=NOW.replace(tzinfo=None))
    with pytest.raises(ValueError):
        replace(who.session, expires_at=NOW)
    with pytest.raises(ValueError):
        replace(personal().boundary, owner_id=None)
    with pytest.raises(ValueError):
        replace(shared().boundary, owner_id=A.id)
    with pytest.raises(ValueError):
        replace(personal().boundary, scope=Scope.LEGACY)
    with pytest.raises(ValueError):
        shared(Operation.LEARN)
    with pytest.raises(ValueError):
        replace(personal(), shared_permissions=frozenset({Operation.READ}))


def test_inclusive_start_exclusive_expiry_and_disabled_membership() -> None:
    who = actor()
    assert who.membership
    assert who.active_at(NOW)
    assert not who.active_at(NOW - timedelta(microseconds=1))
    assert not who.active_at(who.session.expires_at)
    assert not replace(who, membership=replace(who.membership, active=False)).active_at(NOW)
    assert not replace(who, session=replace(who.session, revoked=True)).active_at(NOW)
    assert not replace(who, terminal=replace(who.terminal, current_session_id=None)).active_at(NOW)


class Reader:
    def __init__(self, identity: Identity, resource: Resource) -> None:
        self.current: Snapshot | None = Snapshot(identity, resource)
        self.reads = 0

    async def resolve(self, binding: Binding, resource_id: UUID) -> Snapshot | None:
        self.reads += 1
        return self.current


def bind(who: Identity) -> Binding:
    return Binding(terminal_id=who.terminal.id, session_id=who.session.id)


async def test_missing_wrong_id_and_cross_owner_look_identical() -> None:
    who = actor(B)
    data = personal()
    reader = Reader(who, data)
    auth = Authorization(reader, clock=lambda: NOW)
    for item in [Snapshot(who, data), Snapshot(who, personal(B)), Snapshot(actor(), data), None]:
        reader.current = item
        with pytest.raises(AccessDenied) as error:
            await auth.check(bind(who), data.id, Operation.READ)
        assert str(error.value) == "Acceso denegado."


@pytest.mark.parametrize(
    "change", ["terminal", "speaker", "expiry", "permission", "owner", "session", "removed"]
)
async def test_recheck_prevents_stale_use(change: str) -> None:
    who = actor()
    data = shared(Operation.CONTROL) if change == "permission" else personal()
    reader = Reader(who, data)
    now = NOW
    auth = Authorization(reader, clock=lambda: now)
    checked = await auth.check(
        bind(who), data.id, Operation.CONTROL if change == "permission" else Operation.LEARN
    )
    await auth.recheck(checked)
    if change == "terminal":
        who = replace(who, terminal=replace(who.terminal, revoked=True))
    elif change == "speaker":
        who = replace(who, terminal=replace(who.terminal, current_session_id=uuid4()))
    elif change == "expiry":
        now = who.session.expires_at
    elif change == "permission":
        data = replace(data, shared_permissions=frozenset())
    elif change == "owner":
        data = replace(data, boundary=personal(B).boundary)
    elif change == "session":
        who = replace(who, session=replace(who.session, revoked=True))
    reader.current = None if change == "removed" else Snapshot(who, data)
    with pytest.raises(AccessDenied):
        await auth.recheck(checked)
    assert reader.reads == 3


async def test_changed_membership_requires_fresh_authorization() -> None:
    who = actor()
    assert who.membership
    data = personal()
    reader = Reader(who, data)
    auth = Authorization(reader, clock=lambda: NOW)
    approval = await auth.check(bind(who), data.id, Operation.READ)
    replacement = replace(who.membership, id=uuid4())
    changed = replace(
        who,
        membership=replacement,
        session=replace(who.session, membership_id=replacement.id),
    )
    reader.current = Snapshot(changed, data)
    assert permits(changed, data, Operation.READ, now=NOW)
    with pytest.raises(AccessDenied):
        await auth.recheck(approval)


async def test_channel_change_prevents_private_output() -> None:
    who = actor()
    data = personal()
    reader = Reader(who, data)
    auth = Authorization(reader, clock=lambda: NOW)
    approval = await auth.check(bind(who), data.id, Operation.OUTPUT)
    speaker = replace(who.terminal, channel=Channel.SHARED)
    reader.current = Snapshot(replace(who, terminal=speaker), data)
    with pytest.raises(AccessDenied):
        await auth.recheck(approval)
