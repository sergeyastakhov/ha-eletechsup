"""Diagnostics of one module: what the entry says and what the module answers."""

from __future__ import annotations

from enum import IntEnum
from typing import TYPE_CHECKING, Any

from eletechsup_modbus_library import Block
from eletechsup_modbus_library import (
    __version__ as library_version,
)
from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_DEVICE
from homeassistant.loader import async_get_integration
from modbus_connection import ModbusError

from .const import DOMAIN

if TYPE_CHECKING:
    from eletechsup_modbus_library import SettingsBlock
    from homeassistant.core import HomeAssistant

    from . import EletechsupConfigEntry

#: The serial port path is the one identifier a diagnostics file must not carry.
TO_REDACT = {CONF_DEVICE}


def _redacted_title(entry: EletechsupConfigEntry) -> str:
    """The entry title, with the serial port path hidden.

    The title carries the port as well ("10IOA04 (/dev/ttyAMA3 #1)"), so redacting
    the data alone would leave the same path in the file.
    """
    port = entry.data.get(CONF_DEVICE)
    if not port:
        return entry.title
    return entry.title.replace(str(port), "**REDACTED**")


def _without_none(values: dict[str, Any]) -> dict[str, Any]:
    """Drop fields the family does not report instead of writing null."""
    return {key: value for key, value in values.items() if value is not None}


def _settings_values(settings: SettingsBlock) -> dict[str, Any]:
    """Every value the settings block reports, whatever its subclass.

    Diagnostics is the one place that wants the whole block rather than the part a
    platform happens to use, so the values are read from the class itself: a family
    that adds a setting appears in the file without a change here. Properties of
    ``Block`` are skipped — they describe the object, not the device.
    """
    classes = []
    for klass in type(settings).__mro__:
        if klass is Block:
            break
        classes.append(klass)
    values: dict[str, Any] = {}
    for klass in reversed(classes):
        for name, member in vars(klass).items():
            if not isinstance(member, property) or name.startswith("_"):
                continue
            value = getattr(settings, name)
            values[name] = int(value) if isinstance(value, IntEnum) else value
    return values


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: EletechsupConfigEntry,
) -> dict[str, Any]:
    """Return the diagnostics of one module, even when it stops answering.

    The raw dump is read straight from the unit, so it never replaces the values
    the entities show; a module that is off leaves the connection settings, the
    last exchange error and the note that the dump is missing.
    """
    coordinator = entry.runtime_data
    device = coordinator.device
    integration = await async_get_integration(hass, DOMAIN)
    settings = device.settings
    assert settings is not None  # noqa: S101 - every offered family builds one
    digital = device.digital
    settings_values = _without_none(_settings_values(settings))
    # These come from probing the firmware, not from a settings register.
    firmware = settings_values.pop("firmware", None)
    return_time_step_ms = settings_values.pop("return_time_step_ms", None)
    max_return_time_steps = settings_values.pop("max_return_time_steps", None)
    max_return_time_ms = settings_values.pop("max_return_time_ms", None)
    state = _without_none(
        {
            "outputs_mask": None if digital is None else digital.outputs_mask,
            "inputs_mask": None if digital is None else digital.inputs_mask,
            "firmware": firmware,
            "return_time_step_ms": return_time_step_ms,
            "max_return_time_steps": max_return_time_steps,
            "max_return_time_ms": max_return_time_ms,
            "command_set": None if digital is None else getattr(digital, "command_set", None),
        }
    )
    diagnostics: dict[str, Any] = {
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "entry_title": _redacted_title(entry),
        "family": device.profile.family.key,
        "model": device.profile.model,
        "profile": device.profile.name,
        "versions": {
            "integration": integration.version,
            "library": library_version,
        },
        "settings": settings_values,
        "state": state,
        "last_error": coordinator.last_error,
    }
    if not state:
        diagnostics.pop("state")
    try:
        diagnostics["raw"] = await device.async_read_raw()
    except ModbusError as err:
        diagnostics["raw_error"] = f"{type(err).__name__}: {err}"
    return {key: value for key, value in diagnostics.items() if value is not None}
