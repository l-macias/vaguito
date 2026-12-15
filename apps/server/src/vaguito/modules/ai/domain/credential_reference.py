import re

from vaguito.modules.ai.domain.provider_errors import (
    ProviderConfigurationError,
)

CREDENTIAL_PATTERN = re.compile(r"^VAGUITO_SECRET_[A-Z0-9_]+$")


def validate_credential_reference(reference: str) -> None:
    if len(reference) > 128 or CREDENTIAL_PATTERN.fullmatch(reference) is None:
        raise ProviderConfigurationError("Invalid credential reference.")
