"""Diagnostics of one module: what the entry says and what the module answers."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from eletechsup_modbus_library import __version__ as library_version
from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_DEVICE
from homeassistant.loader import async_get_integration
from modbus_connection import ModbusError

from .const import DOMAIN

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from . import EletechsupConfigEntry

#: The serial port path is the one identifier a diagnostics file must not carry.
TO_REDACT = {CONF_DEVICE}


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
    snapshot = device.settings_snapshot
    diagnostics: dict[str, Any] = {
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "entry_title": entry.title,
        "family": device.profile.family.key,
        "model": device.profile.model,
        "profile": device.profile.name,
        "variant": device.variant,
        "versions": {
            "integration": integration.version,
            "library": library_version,
        },
        "settings": {
            "product_id": snapshot.product_id,
            "bus_address": snapshot.address,
            "baudrate": snapshot.baudrate,
            "parity": None if snapshot.parity is None else snapshot.parity.name,
            "auto_report_seconds": snapshot.auto_report_seconds,
            "return_time_ms": snapshot.return_time_ms,
            "relation": None if snapshot.relation is None else snapshot.relation.name,
        },
        "state": {
            "outputs_mask": device.digital_outputs_mask,
            "inputs_mask": device.digital_inputs_mask,
        },
        "last_error": coordinator.last_error,
    }
    try:
        diagnostics["raw"] = await device.async_read_raw()
    except ModbusError as err:
        diagnostics["raw"] = None
        diagnostics["raw_error"] = f"{type(err).__name__}: {err}"
    return diagnostics
