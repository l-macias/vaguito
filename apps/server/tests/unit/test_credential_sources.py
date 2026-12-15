import os
from pathlib import Path

import pytest
from vaguito.infrastructure.security.credentials import (
    EnvironmentCredentialResolver,
)
from vaguito.modules.ai.domain.provider_errors import (
    CredentialNotFoundError,
    ProviderConfigurationError,
)

REFERENCE = "VAGUITO_SECRET_TEST"


def test_resolve_from_file(
    tmp_path: Path,
) -> None:
    secrets_file = tmp_path / ".env.secrets"

    secrets_file.write_text(
        f"{REFERENCE}=file-secret\n",
        encoding="utf-8",
    )

    resolver = EnvironmentCredentialResolver(
        secrets_file=secrets_file,
    )

    assert resolver.resolve(REFERENCE) == "file-secret"


def test_environment_has_priority(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secrets_file = tmp_path / ".env.secrets"

    secrets_file.write_text(
        f"{REFERENCE}=file-secret\n",
        encoding="utf-8",
    )

    monkeypatch.setenv(
        REFERENCE,
        "environment-secret",
    )

    resolver = EnvironmentCredentialResolver(
        secrets_file=secrets_file,
    )

    assert resolver.resolve(REFERENCE) == "environment-secret"


def test_empty_environment_does_not_fallback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secrets_file = tmp_path / ".env.secrets"

    secrets_file.write_text(
        f"{REFERENCE}=file-secret\n",
        encoding="utf-8",
    )

    monkeypatch.setenv(REFERENCE, "")

    resolver = EnvironmentCredentialResolver(
        secrets_file=secrets_file,
    )

    with pytest.raises(CredentialNotFoundError):
        resolver.resolve(REFERENCE)


def test_missing_file_is_supported(
    tmp_path: Path,
) -> None:
    resolver = EnvironmentCredentialResolver(
        secrets_file=tmp_path / "missing.secrets",
    )

    with pytest.raises(CredentialNotFoundError):
        resolver.resolve(REFERENCE)


def test_file_does_not_modify_environment(
    tmp_path: Path,
) -> None:
    secrets_file = tmp_path / ".env.secrets"

    secrets_file.write_text(
        f"{REFERENCE}=file-secret\n",
        encoding="utf-8",
    )

    resolver = EnvironmentCredentialResolver(
        secrets_file=secrets_file,
    )

    assert resolver.resolve(REFERENCE) == "file-secret"
    assert REFERENCE not in os.environ


def test_variable_interpolation_is_disabled(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secrets_file = tmp_path / ".env.secrets"

    monkeypatch.setenv(
        "PRIVATE_TEST_VALUE",
        "must-not-be-expanded",
    )

    secrets_file.write_text(
        f"{REFERENCE}=${{PRIVATE_TEST_VALUE}}\n",
        encoding="utf-8",
    )

    resolver = EnvironmentCredentialResolver(
        secrets_file=secrets_file,
    )

    assert resolver.resolve(REFERENCE) == "${PRIVATE_TEST_VALUE}"


def test_arbitrary_file_variables_are_rejected(
    tmp_path: Path,
) -> None:
    secrets_file = tmp_path / ".env.secrets"

    secrets_file.write_text(
        "PRIVATE_VALUE=private-data\n",
        encoding="utf-8",
    )

    resolver = EnvironmentCredentialResolver(
        secrets_file=secrets_file,
    )

    with pytest.raises(ProviderConfigurationError):
        resolver.resolve("PRIVATE_VALUE")


def test_credential_rotation_is_supported(
    tmp_path: Path,
) -> None:
    secrets_file = tmp_path / ".env.secrets"

    secrets_file.write_text(
        f"{REFERENCE}=original-secret\n",
        encoding="utf-8",
    )

    resolver = EnvironmentCredentialResolver(
        secrets_file=secrets_file,
    )

    assert resolver.resolve(REFERENCE) == "original-secret"

    secrets_file.write_text(
        f"{REFERENCE}=rotated-secret\n",
        encoding="utf-8",
    )

    assert resolver.resolve(REFERENCE) == "rotated-secret"


def test_whitespace_in_credential_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        REFERENCE,
        " secret ",
    )

    resolver = EnvironmentCredentialResolver()

    with pytest.raises(ProviderConfigurationError):
        resolver.resolve(REFERENCE)


def test_invalid_encoding_is_sanitized(
    tmp_path: Path,
) -> None:
    secrets_file = tmp_path / ".env.secrets"

    secrets_file.write_bytes(b"\xff\xfe")

    resolver = EnvironmentCredentialResolver(
        secrets_file=secrets_file,
    )

    with pytest.raises(
        ProviderConfigurationError,
        match="credential file could not be read",
    ):
        resolver.resolve(REFERENCE)


def test_secret_is_not_in_resolver_representation(
    tmp_path: Path,
) -> None:
    secrets_file = tmp_path / ".env.secrets"

    secrets_file.write_text(
        f"{REFERENCE}=private-secret\n",
        encoding="utf-8",
    )

    resolver = EnvironmentCredentialResolver(
        secrets_file=secrets_file,
    )

    resolver.resolve(REFERENCE)

    assert "private-secret" not in repr(resolver)
