class AIDomainError(Exception):
    """Base exception for the AI domain."""


class DomainValidationError(AIDomainError):
    """A domain rule has been violated."""


class CatalogNotFoundError(AIDomainError):
    """A requested catalog entity does not exist."""


class CatalogIntegrityError(AIDomainError):
    """A catalog persistence constraint has been violated."""
