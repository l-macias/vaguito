import asyncio
import hashlib
import shutil
import ssl
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from test_local_sessions import setup
from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.household.application.authorization import AccessDenied
from vaguito.modules.household.domain.identity import Channel
from vaguito.modules.terminal.domain.probe import ping, verify_reply
from vaguito.modules.terminal.infrastructure.link import Link, identity, local_address

ANDROID = Path(__file__).resolve().parents[3] / "android"
HOST = "127.0.0.1"


@pytest.mark.parametrize("host", ["0.0.0.0", "127.0.0.1", "8.8.8.8", "::", "224.0.0.1"])
def test_private_bind_only(host: str) -> None:
    with pytest.raises(ValueError):
        local_address(host)
    assert local_address("192.168.1.2") == "192.168.1.2"


async def test_pair_and_revoke(migrated_database: None, monkeypatch: pytest.MonkeyPatch) -> None:
    db = Database(get_settings().database_url)
    try:
        sessions, _, member = await setup(db, channel=Channel.SHARED)
        guest = await sessions.rotate(member.terminal, membership_id=None)
        link = Link(sessions, member.terminal, guest, HOST)
        context, pin = identity(HOST)
        server = await asyncio.start_server(link.handle, HOST, 0, ssl=context)
        port = server.sockets[0].getsockname()[1]
        async with server:

            async def send(frame: bytes) -> bytes:
                # Simulator checks the exact certificate before transmitting.

                client = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
                client.check_hostname = False
                client.verify_mode = ssl.CERT_NONE
                reader, writer = await asyncio.open_connection(HOST, port, ssl=client)
                try:
                    cert = writer.get_extra_info("ssl_object").getpeercert(True)
                    assert hashlib.sha256(cert).hexdigest() == pin
                    writer.write(frame)
                    size = int.from_bytes(await reader.readexactly(2))
                    return await reader.readexactly(size)
                finally:
                    writer.close()
                    await writer.wait_closed()

            code = b"VP1" + link.code().encode()
            assert not await send(b"VG1" + bytes(96))
            assert not await send(b"VP1" + b"x" * 12)
            pair = await asyncio.gather(send(code), send(code))
            assert sorted(map(len, pair)) == [0, 96]
            raw = max(pair, key=len)

            def packet() -> bytes:
                uid = uuid4()
                body = ping(uid)
                return b"VG1" + raw + uid.bytes + len(body).to_bytes(2) + body

            frame = packet()
            assert not await send(b"VG1" + bytes(96) + frame[99:])
            assert not await send(frame[:115] + b"\x01\x01")

            verify_reply(await send(frame), UUID(bytes=frame[99:115]))
            assert not await send(frame)
            assert await send(packet())
            await sessions.revoke_terminal(member.terminal.id)
            assert not await send(packet())
            assert link.accepted == 2
            link.close()

        expired = Link(sessions, member.terminal, guest, HOST)
        with monkeypatch.context() as patch:
            patch.setattr(
                "vaguito.modules.terminal.infrastructure.link.monotonic", lambda: float("inf")
            )
            with pytest.raises(AccessDenied):
                expired.claim(expired.code().encode())
        locked = Link(sessions, member.terminal, guest, HOST)
        for _ in range(5):
            with pytest.raises(AccessDenied):
                locked.claim(b"wrong")
        with pytest.raises(AccessDenied):
            locked.claim(locked.code().encode())
    finally:
        await db.close()


async def test_java_client(migrated_database: None, tmp_path: Path) -> None:
    if not shutil.which("java"):
        pytest.skip("JDK 17 required")
    src = ANDROID / "app/src"
    command = [
        "java",
        "-m",
        "jdk.compiler/com.sun.tools.javac.Main",
        "-source",
        "17",
        "-target",
        "17",
        "-d",
        str(tmp_path),
        str(src / "main/java/dev/vaguito/terminal/Probe.java"),
        str(src / "release/java/dev/vaguito/terminal/GuestLink.java"),
        str(ANDROID / "checks/LinkCheck.java"),
    ]
    compiler = await asyncio.create_subprocess_exec(*command)
    assert await compiler.wait() == 0
    db = Database(get_settings().database_url)
    try:
        sessions, _, member = await setup(db, channel=Channel.SHARED)
        guest = await sessions.rotate(member.terminal, membership_id=None)
        link = Link(sessions, member.terminal, guest, HOST)
        context, pin = identity(HOST)
        server = await asyncio.start_server(link.handle, HOST, 0, ssl=context)
        port = server.sockets[0].getsockname()[1]
        async with server:
            proc = await asyncio.create_subprocess_exec(
                "java",
                "-cp",
                str(tmp_path),
                "dev.vaguito.terminal.LinkCheck",
                stdin=asyncio.subprocess.PIPE,
            )
            await asyncio.wait_for(
                proc.communicate(f"{HOST}x{pin}\n{port}\n{link.code()}\n".encode()), 20
            )
            assert proc.returncode == 0
            assert link.accepted == 2
            link.close()
    finally:
        await db.close()
