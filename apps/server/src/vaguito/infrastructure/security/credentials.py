import os
import re

from vaguito.modules.ai.domain.provider_errors import (
    CredentialNotFoundError,
    ProviderConfigurationError,
)

CREDENTIAL_PATTERN = re.compile(r"^VAGUITO_SECRET_[A-Z0-9_]+$")


class EnvironmentCredentialResolver:
    def resolve(self, reference: str) -> str:
        if CREDENTIAL_PATTERN.fullmatch(reference) is None:
            raise ProviderConfigurationError("Invalid credential reference.")

        value = os.environ.get(reference)

        if value is None or not value.strip():
            raise CredentialNotFoundError(f"Credential '{reference}' is not available.")

        return value
