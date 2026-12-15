import os
import re
from pathlib import Path

from dotenv import dotenv_values

from vaguito.modules.ai.domain.provider_errors import (
    CredentialNotFoundError,
    ProviderConfigurationError,
)

CREDENTIAL_PATTERN = re.compile(r"^VAGUITO_SECRET_[A-Z0-9_]+$")


def validate_credential_reference(reference: str) -> None:
    if CREDENTIAL_PATTERN.fullmatch(reference) is None:
        raise ProviderConfigurationError("Invalid credential reference.")


class EnvironmentCredentialResolver:
    def __init__(
        self,
        secrets_file: Path | None = None,
    ) -> None:
        self._secrets_file = secrets_file.resolve() if secrets_file is not None else None

    def _read_file_credential(
        self,
        reference: str,
    ) -> str | None:
        if self._secrets_file is None:
            return None

        try:
            with self._secrets_file.open(
                mode="r",
                encoding="utf-8",
            ) as stream:
                values = dotenv_values(
                    stream=stream,
                    interpolate=False,
                )

        except FileNotFoundError:
            return None

        except (OSError, UnicodeError):
            raise ProviderConfigurationError("The credential file could not be read.") from None

        return values.get(reference)

    def resolve(self, reference: str) -> str:
        validate_credential_reference(reference)

        value = os.environ.get(reference)

        if value is None:
            value = self._read_file_credential(
                reference,
            )

        if value is None or not value.strip():
            raise CredentialNotFoundError(f"Credential '{reference}' is not available.")

        if value != value.strip():
            raise ProviderConfigurationError("The credential contains surrounding whitespace.")

        return value
