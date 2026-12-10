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


def _redacted_title(entry: EletechsupConfigEntry) -> str:
    """The entry title, with the serial port path hidden.

    The title carries the port as well ("10IOA04 (/dev/ttyAMA3 #1)"), so redacting
    the data alone would leave the same path in the file.
    """
    port = entry.data.get(CONF_DEVICE)
    if not port:
        return entry.title
    return entry.title.replace(str(port), "**REDACTED**")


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
        "entry_title": _redacted_title(entry),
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
            "auto_report_ai_seconds": snapshot.auto_report_ai_seconds,
            "auto_report_di_seconds": snapshot.auto_report_di_seconds,
            "return_time_ms": snapshot.return_time_ms,
            "relation": None if snapshot.relation is None else snapshot.relation.name,
            "temperature_unit": getattr(device.settings, "temperature_unit", None),
            "resolution": getattr(device.settings, "resolution", None),
            "timeout_seconds": getattr(device.settings, "timeout", None),
        },
        "state": {
            "outputs_mask": device.digital_outputs_mask,
            "inputs_mask": device.digital_inputs_mask,
        },
        "last_error": coordinator.last_error,
    }
    if device.profile.family.key == "ryr":
        # The family has neither a Product ID nor an auto-report nor inputs.
        for field in (
            "product_id",
            "auto_report_seconds",
            "auto_report_ai_seconds",
            "auto_report_di_seconds",
        ):
            diagnostics["settings"].pop(field, None)
        diagnostics["state"].pop("inputs_mask", None)
    try:
        diagnostics["raw"] = await device.async_read_raw()
    except ModbusError as err:
        diagnostics["raw"] = None
        diagnostics["raw_error"] = f"{type(err).__name__}: {err}"
    return diagnostics
