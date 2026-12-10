"""Entry point and config flow import cleanly without Home Assistant running."""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import TYPE_CHECKING

from custom_components.eletechsup import CONFIG_SCHEMA, async_setup
from custom_components.eletechsup.config_flow import EletechsupConfigFlow
from custom_components.eletechsup.const import DOMAIN, MANUFACTURER, NAME, PLATFORMS

if TYPE_CHECKING:
    import pytest
    from homeassistant.core import HomeAssistant

COMPONENT = Path(__file__).resolve().parents[1] / "custom_components" / "eletechsup"
MANIFEST = COMPONENT / "manifest.json"


async def test_async_setup_succeeds(hass: HomeAssistant) -> None:
    """YAML setup does nothing but must not fail: devices come from config entries."""
    assert await async_setup(hass, {}) is True


def test_yaml_configuration_is_reported(caplog: pytest.LogCaptureFixture) -> None:
    """The declared schema tells Home Assistant the domain is set up from entries only."""
    with caplog.at_level(logging.ERROR):
        assert CONFIG_SCHEMA({DOMAIN: {}}) == {DOMAIN: {}}

    assert "does not support YAML setup" in caplog.text


def test_constants_are_stable() -> None:
    """The domain is the contract with the manifest and with the repository name."""
    assert DOMAIN == "eletechsup"
    assert NAME == "Eletechsup"
    assert MANUFACTURER == "Eletechsup"
    assert isinstance(PLATFORMS, list)


def test_config_flow_is_declared() -> None:
    """The flow exists so the manifest may declare ``config_flow: true``."""
    assert EletechsupConfigFlow.VERSION == 1
    assert EletechsupConfigFlow.MINOR_VERSION == 1


def test_manifest_requirement_matches_the_library() -> None:
    """The pinned library version is the one the integration was written against."""
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert manifest["requirements"] == ["eletechsup-modbus-library==0.10.0"]


def test_manifest_categories_follow_the_schema() -> None:
    """One to three distinct categories, a parent never next to its subcategory.

    The catalog groups integrations by these values, and HACS checks them against
    the list generated from Home Assistant's own strings; the shape is what the
    manifest schema allows, and hassfest does not validate it outside core.
    """
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    categories: list[str] = manifest["categories"]

    assert 1 <= len(categories) <= 3
    assert len(set(categories)) == len(categories)
    assert all(re.fullmatch(r"[a-z0-9_]+(\.[a-z0-9_]+)?", item) for item in categories)
    assert not any(
        parent in categories
        for parent, _, child in (item.partition(".") for item in categories)
        if child
    )


def test_every_entity_translation_has_an_icon() -> None:
    """Every translated entity name comes with an icon, as hassfest expects."""
    icons = json.loads((COMPONENT / "icons.json").read_text(encoding="utf-8"))["entity"]
    strings = json.loads((COMPONENT / "strings.json").read_text(encoding="utf-8"))["entity"]

    for platform, keys in strings.items():
        assert set(icons[platform]) == set(keys)
