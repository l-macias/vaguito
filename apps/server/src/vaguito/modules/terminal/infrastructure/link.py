"""Single-guest diagnostic listener. No web API, enrollment or private routes."""

import asyncio
import ssl
from collections import deque
from datetime import UTC, datetime, timedelta
from ipaddress import IPv4Address, IPv4Network
from pathlib import Path
from secrets import compare_digest, randbelow, token_hex
from tempfile import TemporaryDirectory
from time import monotonic
from uuid import UUID

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from vaguito.modules.household.application.authorization import AccessDenied
from vaguito.modules.household.application.credentials import Credential, LocalRequest
from vaguito.modules.terminal.application.probe import GuestAdmission, exchange

PORT = 38443


def local_address(value: str) -> str:
    address = IPv4Address(value)
    if not any(
        address in IPv4Network(net) for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
    ):
        raise ValueError("Se requiere una IPv4 de la red privada.")
    return str(address)


def identity(host: str) -> tuple[ssl.SSLContext, str]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "Vaguito probe")])
    now = datetime.now(UTC)
    cert = (
        x509.CertificateBuilder()
        .issuer_name(name)
        .subject_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(minutes=30))
        .add_extension(
            x509.SubjectAlternativeName([x509.IPAddress(IPv4Address(host))]), critical=False
        )
        .sign(key, hashes.SHA256())
    )
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    password = token_hex(32).encode()
    with TemporaryDirectory() as temp:
        path = Path(temp) / "chain.pem"
        path.write_bytes(
            cert.public_bytes(serialization.Encoding.PEM)
            + key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.BestAvailableEncryption(password),
            )
        )
        context.load_cert_chain(path, password=password)
    return context, cert.fingerprint(hashes.SHA256()).hex()


class Link:
    def __init__(
        self, admission: GuestAdmission, terminal: Credential, guest: Credential, peer: str
    ):
        self.admission = admission
        self.peer = peer
        self._credentials = b"".join(c.id.bytes + c.secret for c in (terminal, guest))
        self._code = f"{randbelow(10**12):012d}".encode()
        self._until = monotonic() + 180
        self._tries = 5
        self.paired = False
        self._starts: deque[float] = deque()
        self._clients: set[asyncio.StreamWriter] = set()
        self.closed = False
        self.accepted = 0

    def code(self) -> str:
        return self._code.decode()

    def close(self) -> None:
        self.closed = True
        for writer in self._clients:
            writer.close()

    def can_pair(self) -> bool:
        return not self.closed and not self.paired and self._tries > 0 and monotonic() < self._until

    def claim(self, code: bytes) -> bytes:
        if not self.can_pair():
            raise AccessDenied()
        self._tries -= 1
        if not compare_digest(self._code, code):
            raise AccessDenied()
        self.paired = True
        self._code = b""
        return self._credentials

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            now = monotonic()
            while self._starts and self._starts[0] <= now - 60:
                self._starts.popleft()
            if (
                self.closed
                or writer.get_extra_info("peername")[0] != self.peer
                or len(self._starts) >= 24
                or len(self._clients) >= 3
            ):
                return
            self._starts.append(now)
            self._clients.add(writer)
            async with asyncio.timeout(6):
                op = await reader.readexactly(3)
                if op == b"VP1":
                    response = self.claim(await reader.readexactly(12))
                elif op == b"VG1" and self.paired:
                    raw = await reader.readexactly(96)
                    if not compare_digest(raw, self._credentials):
                        raise AccessDenied()
                    request = LocalRequest(
                        terminal=Credential(UUID(bytes=raw[:16]), raw[16:48]),
                        session=Credential(UUID(bytes=raw[48:64]), raw[64:]),
                        request_id=UUID(bytes=await reader.readexactly(16)),
                    )
                    size = int.from_bytes(await reader.readexactly(2))
                    if not 1 <= size <= 256:
                        raise AccessDenied()
                    response = await exchange(
                        self.admission, request, await reader.readexactly(size)
                    )
                    self.accepted += 1
                else:
                    raise AccessDenied()
                if not self.closed:
                    writer.write(len(response).to_bytes(2) + response)
                    await writer.drain()
        except (AccessDenied, ValueError, asyncio.IncompleteReadError, OSError):
            if not writer.is_closing():
                writer.write(b"\0\0")
        finally:
            self._clients.discard(writer)
            writer.close()
