"""Local operator command for an isolated, temporary WiFi guest probe."""

import argparse
import asyncio
import contextlib
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from uuid import uuid4

from vaguito.infrastructure.database.engine import Database
from vaguito.modules.household.domain.identity import Channel
from vaguito.modules.household.infrastructure.models import HouseholdRecord
from vaguito.modules.household.infrastructure.sessions import LocalSessions
from vaguito.modules.terminal.infrastructure.link import PORT, Link, identity, local_address


async def serve(pc: str, htc: str, url: str) -> None:
    context, pin = identity(pc)
    db = Database(url)
    try:
        home = uuid4()
        async with db.session() as session, session.begin():
            session.add(HouseholdRecord(id=home))
        sessions = LocalSessions(db)
        device = await sessions.enroll(home, channel=Channel.SHARED)
        try:
            guest = await sessions.rotate(device, membership_id=None)
            link = Link(sessions, device, guest, htc)
            end = monotonic() + 900
            server = await asyncio.start_server(
                link.handle,
                pc,
                PORT,
                ssl=context,
                ssl_handshake_timeout=4,
                ssl_shutdown_timeout=2,
                limit=512,
                backlog=8,
            )
            async with server:
                print("Invitado temporal. Ctrl+C revoca. Base de ensayo aislada.")
                print("Con el primer campo del HTC seleccionado, ejecutá en otra consola:")
                print(f"C:/scrcpy/adb.exe -d shell input text {pc}x{pin}")
                print(
                    "Código de un uso para el segundo campo (3 minutos):", link.code(), flush=True
                )
                count = 0
                try:
                    while monotonic() < end and (link.paired or link.can_pair()):
                        await asyncio.sleep(0.5)
                        if link.accepted != count:
                            count = link.accepted
                            print("Ping autenticado. Total", count, flush=True)
                finally:
                    link.close()
        finally:
            await sessions.revoke_terminal(device.id)
            print("Terminal temporal revocada.")
    finally:
        await db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pc", type=local_address, required=True)
    parser.add_argument("--htc", type=local_address, required=True)
    args = parser.parse_args()
    if args.pc == args.htc:
        parser.error("Las dos IP deben ser diferentes.")
    with TemporaryDirectory(prefix="vaguito-link-") as temp:
        url = "sqlite+aiosqlite:///" + (Path(temp) / "guest.db").as_posix()
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            check=True,
            env={**os.environ, "VAGUITO_DATABASE_URL": url, "VAGUITO_ENVIRONMENT": "testing"},
        )
        with contextlib.suppress(KeyboardInterrupt):
            asyncio.run(serve(args.pc, args.htc, url))


if __name__ == "__main__":
    main()
