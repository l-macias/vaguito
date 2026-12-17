import sqlite3
import subprocess
import sys
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.household.domain.access import Boundary, Scope
from vaguito.modules.household.domain.identity import Membership
from vaguito.modules.household.infrastructure.models import PersonRecord
from vaguito.modules.household.infrastructure.repository import (
    MembershipConflict,
    SQLAlchemyHouseholds,
)
from vaguito.modules.memory.application.service import MemoryService
from vaguito.modules.memory.domain.entry import MemoryConflict
from vaguito.modules.memory.infrastructure.repository import SQLAlchemyMemoryRepository

CONFIG = Path(__file__).resolve().parents[4] / "alembic.ini"
OLD = "81d4b76c02fa"
NEW = "b649e1af308d"


def migrate(*args: str, blocked: bool = False) -> None:
    run = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", str(CONFIG), *args],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if blocked:
        assert run.returncode and "Downgrade blocked" in run.stderr, run.stderr
    else:
        assert run.returncode == 0, run.stderr


def storage(db: Database, home: UUID, owner: UUID | None) -> SQLAlchemyMemoryRepository:
    return SQLAlchemyMemoryRepository(
        db,
        boundary=Boundary(
            scope=Scope.SHARED if owner is None else Scope.PERSONAL,
            household_id=home,
            owner_id=owner,
        ),
    )


async def test_namespaces_and_cross_scope_writes(migrated_database: None) -> None:
    db = Database(get_settings().database_url)
    home, other, a, b = uuid4(), uuid4(), uuid4(), uuid4()
    registry = SQLAlchemyHouseholds(db)
    try:
        for house, person in ((home, a), (home, b), (other, a)):
            member = Membership(id=uuid4(), household_id=house, person_id=person, active=True)
            await registry.register(member)
            assert await registry.get(member.id) == member
        stores = [
            SQLAlchemyMemoryRepository(db),
            storage(db, home, a),
            storage(db, home, b),
            storage(db, other, a),
            storage(db, home, None),
            storage(db, other, None),
        ]
        services = [MemoryService(repo) for repo in stores]
        entries = [await service.remember("nombre", str(i)) for i, service in enumerate(services)]
        for i, service in enumerate(services):
            own = entries[i]
            foreign = entries[i - 1]
            assert await service.find_keys(("nombre",)) == (own,)
            assert await service.page(limit=1) == (own,)
            assert not await service.page(after="nombre")
            assert await stores[i].read((foreign.version, own.version)) == (own,)
            with pytest.raises(MemoryConflict):
                await service.remember("nombre", "duplicate")
            with pytest.raises(MemoryConflict):
                await service.prefix((own.version, foreign.version))
            with pytest.raises(MemoryConflict):
                await stores[i].save(
                    replace(foreign, version=uuid4(), value="bad"), expected=foreign.version
                )
            with pytest.raises(MemoryConflict):
                await service.forget(foreign.version)
        await services[1].remember("alias", "private")
        assert await services[1].page(after="alias", limit=1) == (entries[1],)
        assert not await services[2].find_keys(("alias",))
        changed = await services[1].change(entries[1].version, "new")
        await services[1].forget(changed.version)
        for i, service in enumerate(services):
            assert await service.find_keys(("nombre",)) == (() if i == 1 else (entries[i],))
        for invalid in (storage(db, other, b), storage(db, uuid4(), None)):
            with pytest.raises(MemoryConflict):
                await MemoryService(invalid).remember("alias", "invalid")
    finally:
        await db.close()


async def test_membership_conflicts_are_atomic(migrated_database: None) -> None:
    db = Database(get_settings().database_url)
    registry = SQLAlchemyHouseholds(db)
    initial = Membership(id=uuid4(), household_id=uuid4(), person_id=uuid4(), active=False)
    extra = uuid4()
    try:
        await registry.register(initial)
        with pytest.raises(MembershipConflict):
            await registry.register(replace(initial, id=uuid4(), active=True))
        with pytest.raises(MembershipConflict):
            await registry.register(replace(initial, person_id=extra))
        assert await registry.get(initial.id) == initial
        async with db.session() as session:
            assert await session.get(PersonRecord, extra) is None
    finally:
        await db.close()


def seed(db: sqlite3.Connection) -> None:
    db.execute("PRAGMA foreign_keys=ON")
    now = "2026-12-17 10:00:00.000000"
    version = uuid4().hex
    db.execute("INSERT INTO memory_entries VALUES (?,?,?,?)", ("nombre", version, "Ámbar", now))
    turns = [uuid4().hex, uuid4().hex]
    for turn in turns:
        conversation, user, assistant = uuid4().hex, uuid4().hex, uuid4().hex
        db.execute(
            "INSERT INTO conversations (id,status,revision,message_count,created_at,updated_at) "
            "VALUES (?,'active',2,2,?,?)",
            (conversation, now, now),
        )
        db.executemany(
            "INSERT INTO conversation_messages "
            "(id,conversation_id,sequence,role,content,created_at,execution_id) "
            "VALUES (?,?,?,?,?,?,?)",
            [
                (user, conversation, 1, "user", "Ámbar", now, None),
                (assistant, conversation, 2, "assistant", "ok", now, uuid4().hex),
            ],
        )
        db.execute(
            "INSERT INTO conversation_turns "
            "(id,conversation_id,user_message_id,assistant_message_id,"
            "status,created_at,updated_at) "
            "VALUES (?,?,?,?,'completed',?,?)",
            (turn, conversation, user, assistant, now, now),
        )
    db.execute("INSERT INTO memory_origins VALUES (?,?,?,?)", (version, *turns, now))
    db.commit()


def test_preserve_history_and_restore(tmp_path: Path) -> None:
    migrate("upgrade", OLD)
    path = tmp_path / "test.db"
    copy = tmp_path / "backup.db"
    with closing(sqlite3.connect(path)) as db, closing(sqlite3.connect(copy)) as backup:
        seed(db)
        db.backup(backup)
        assert backup.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    for target in (NEW, OLD, NEW):
        migrate("downgrade" if target == OLD else "upgrade", target)
        with closing(sqlite3.connect(path)) as db, closing(sqlite3.connect(copy)) as backup:
            assert not db.execute("PRAGMA foreign_key_check").fetchall()
            for query in (
                "SELECT key,version,value,updated_at FROM memory_entries",
                "SELECT * FROM memory_origins",
                "SELECT * FROM conversation_turns ORDER BY id",
                "SELECT * FROM conversation_messages ORDER BY id",
                "SELECT * FROM conversations ORDER BY id",
            ):
                assert db.execute(query).fetchall() == backup.execute(query).fetchall()
            if target == NEW:
                assert db.execute(
                    "SELECT household_id,owner_id FROM memory_entries"
                ).fetchall() == [(None, None)]
    with closing(sqlite3.connect(path)) as db:
        home = uuid4().hex
        db.execute("INSERT INTO households VALUES (?)", (home,))
        db.execute(
            "INSERT INTO memory_entries (key,version,value,updated_at,household_id) "
            "SELECT key,?,value,updated_at,? FROM memory_entries",
            (uuid4().hex, home),
        )
        db.commit()
    migrate("downgrade", OLD, blocked=True)
    with closing(sqlite3.connect(path)) as db, closing(sqlite3.connect(copy)) as backup:
        assert db.execute("SELECT count(*) FROM memory_entries").fetchone() == (2,)
        assert db.execute("SELECT version_num FROM alembic_version").fetchone() == (NEW,)
        backup.backup(db)
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert db.execute("SELECT version_num FROM alembic_version").fetchone() == (OLD,)
        assert (
            db.execute("SELECT * FROM memory_entries").fetchall()
            == backup.execute("SELECT * FROM memory_entries").fetchall()
        )
