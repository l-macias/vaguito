from dataclasses import replace
from uuid import uuid4

import pytest
from vaguito.modules.ai.domain.entities import (
    Model,
    Provider,
    Route,
)
from vaguito.modules.ai.domain.enums import (
    ModelCapability,
    RoutePurpose,
)
from vaguito.modules.ai.domain.exceptions import (
    DomainValidationError,
)


def test_provider_defaults() -> None:
    provider = Provider(
        slug="test",
        display_name="Test Provider",
        adapter="test",
    )

    assert provider.enabled is False
    assert provider.credential_ref is None
    assert provider.settings == {}


def test_provider_settings_are_independent() -> None:
    first = Provider(
        slug="first",
        display_name="First",
        adapter="test",
    )

    second = Provider(
        slug="second",
        display_name="Second",
        adapter="test",
    )

    first.settings["example"] = True

    assert second.settings == {}


@pytest.mark.parametrize(
    "slug",
    ["", "   ", " test", "test ", "x" * 65],
)
def test_invalid_provider_slug(slug: str) -> None:
    with pytest.raises(DomainValidationError):
        Provider(
            slug=slug,
            display_name="Test",
            adapter="test",
        )


def test_invalid_provider_settings() -> None:
    with pytest.raises(DomainValidationError):
        Provider(
            slug="test",
            display_name="Test",
            adapter="test",
            settings={"invalid": object()},
        )


def test_model_is_disabled_by_default() -> None:
    model = Model(
        provider_id=uuid4(),
        external_id="test-model",
        display_name="Test Model",
    )

    assert model.enabled is False
    assert model.available is False
    assert model.capabilities == ()


def test_duplicate_capabilities_are_rejected() -> None:
    with pytest.raises(DomainValidationError):
        Model(
            provider_id=uuid4(),
            external_id="test-model",
            display_name="Test Model",
            capabilities=("text", "text"),
        )


def test_model_capabilities_are_extensible() -> None:
    model = Model(
        provider_id=uuid4(),
        external_id="test-model",
        display_name="Test Model",
        capabilities=(
            ModelCapability.TEXT,
            "future_capability",
        ),
    )

    assert ModelCapability.TEXT in model.capabilities
    assert "future_capability" in model.capabilities


def test_negative_route_priority_is_rejected() -> None:
    with pytest.raises(DomainValidationError):
        Route(
            purpose=RoutePurpose.CONVERSATION,
            model_id=uuid4(),
            priority=-1,
        )


def test_entity_replacement_preserves_identity() -> None:
    provider = Provider(
        slug="test",
        display_name="Original",
        adapter="test",
    )

    updated = replace(
        provider,
        display_name="Updated",
        enabled=True,
    )

    assert updated.id == provider.id
    assert updated.enabled is True
    assert provider.enabled is False
    assert provider.display_name == "Original"


def test_entity_replacement_validates_changes() -> None:
    route = Route(
        purpose=RoutePurpose.VOICE,
        model_id=uuid4(),
        priority=0,
    )

    with pytest.raises(DomainValidationError):
        replace(route, priority=-1)
