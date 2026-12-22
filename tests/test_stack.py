"""The declared Home Assistant version matches the stack the tests actually run on."""

from __future__ import annotations

import json
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

HACS = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))
REQUIREMENTS = (ROOT / "requirements_test.txt").read_text(encoding="utf-8")


def _pinned(name: str) -> str:
    """The exact version of one requirement, or a failure naming what is missing."""
    for line in REQUIREMENTS.splitlines():
        entry = line.strip()
        if entry.startswith(f"{name}=="):
            return entry.split("==", 1)[1]
    message = f"{name} is not pinned in requirements_test.txt"
    raise AssertionError(message)


def test_the_declared_home_assistant_version_is_the_tested_one() -> None:
    """hacs.json promises the version the harness runs, so drift would mislead users."""
    assert HACS["homeassistant"] == version("homeassistant")


def test_the_harness_pin_is_the_installed_version() -> None:
    """A pin that differs from the installed harness means CI and a laptop test two stacks."""
    assert _pinned("pytest-homeassistant-custom-component") == version(
        "pytest-homeassistant-custom-component"
    )


def test_the_habluetooth_pin_is_the_installed_version() -> None:
    """The harness needs the recover_adapter attribute from its pinned Bluetooth stack."""
    assert _pinned("habluetooth") == version("habluetooth")
