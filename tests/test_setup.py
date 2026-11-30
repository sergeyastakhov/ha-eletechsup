"""Entry point and config flow import cleanly without Home Assistant running."""

from __future__ import annotations

import json
from pathlib import Path

from custom_components.eletechsup import async_setup
from custom_components.eletechsup.config_flow import EletechsupConfigFlow
from custom_components.eletechsup.const import DOMAIN, MANUFACTURER, NAME, PLATFORMS

MANIFEST = (
    Path(__file__).resolve().parents[1] / "custom_components" / "eletechsup" / "manifest.json"
)


async def test_async_setup_succeeds() -> None:
    """YAML setup does nothing but must not fail: devices come from config entries."""
    assert await async_setup(None, {}) is True  # type: ignore[arg-type]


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
    assert manifest["requirements"] == ["eletechsup-modbus-library==0.3.0"]
