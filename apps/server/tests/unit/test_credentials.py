import pytest
from vaguito.infrastructure.security.credentials import (
    EnvironmentCredentialResolver,
)
from vaguito.modules.ai.domain.provider_errors import (
    CredentialNotFoundError,
    ProviderConfigurationError,
)


def test_resolve_existing_credential(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "VAGUITO_SECRET_TEST",
        "test-secret",
    )

    resolver = EnvironmentCredentialResolver()

    assert (
        resolver.resolve(
            "VAGUITO_SECRET_TEST",
        )
        == "test-secret"
    )


def test_missing_credential(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(
        "VAGUITO_SECRET_TEST",
        raising=False,
    )

    resolver = EnvironmentCredentialResolver()

    with pytest.raises(CredentialNotFoundError):
        resolver.resolve("VAGUITO_SECRET_TEST")


def test_empty_credential(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "VAGUITO_SECRET_TEST",
        " ",
    )

    resolver = EnvironmentCredentialResolver()

    with pytest.raises(CredentialNotFoundError):
        resolver.resolve("VAGUITO_SECRET_TEST")


@pytest.mark.parametrize(
    "reference",
    ["PATH", "HOME", "USERNAME", "", "invalid-reference"],
)
def test_unrestricted_environment_access_is_rejected(
    reference: str,
) -> None:
    resolver = EnvironmentCredentialResolver()

    with pytest.raises(ProviderConfigurationError):
        resolver.resolve(reference)
