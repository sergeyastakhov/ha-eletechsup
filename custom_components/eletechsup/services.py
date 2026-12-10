"""The action that sends a command to one digital output."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

import probatio
from eletechsup_modbus_library import DOControlCommand, UnsupportedOperationError
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.service import async_get_device_and_config_entry

from .const import DOMAIN, MAX_DELAY_SECONDS

if TYPE_CHECKING:
    from homeassistant.core import ServiceCall

    from . import EletechsupConfigEntry

SERVICE_SEND_DIGITAL_OUTPUT_COMMAND = "send_digital_output_command"

#: The schema keeps the bounds loose enough for the action to translate its own
#: errors; the profile and the library still validate the actual values.
SERVICE_SCHEMA = probatio.Schema(
    {
        probatio.Optional("device_id"): probatio.Any(str, [str]),
        probatio.Required("channel"): probatio.All(probatio.Coerce(int), probatio.Range(min=0)),
        probatio.Required("command"): probatio.Coerce(str),
        probatio.Optional("delay_seconds"): probatio.All(
            probatio.Coerce(int), probatio.Range(min=0)
        ),
    }
)


def _device_id(call: ServiceCall) -> str:
    """Return the one device targeted by the call, or explain why there is none."""
    raw = call.data.get("device_id")
    if isinstance(raw, str):
        device_ids = [raw]
    elif isinstance(raw, (list, tuple)):
        device_ids = [item for item in raw if isinstance(item, str)]
    else:
        device_ids = []
    if len(device_ids) != 1:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="one_device_required",
            translation_placeholders={"count": str(len(device_ids))},
        )
    return device_ids[0]


def _command(value: object) -> DOControlCommand:
    """Convert the service value to the public command enum."""
    try:
        return DOControlCommand(str(value).lower())
    except ValueError as err:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="invalid_command",
            translation_placeholders={"command": str(value)},
        ) from err


async def async_send_digital_output_command(call: ServiceCall) -> None:
    """Send one command to a digital output of the targeted module."""
    _device, entry = async_get_device_and_config_entry(call.hass, DOMAIN, _device_id(call))
    coordinator = cast("EletechsupConfigEntry", entry).runtime_data
    profile = coordinator.device.profile
    channel = int(call.data["channel"])
    if not 1 <= channel <= profile.digital_outputs:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="invalid_channel",
            translation_placeholders={
                "channel": str(channel),
                "limit": str(profile.digital_outputs),
            },
        )
    command = _command(call.data["command"])
    delay_seconds = call.data.get("delay_seconds")
    if command is DOControlCommand.DELAY:
        if delay_seconds is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="delay_required",
            )
        delay_seconds = int(delay_seconds)
        if not 0 <= delay_seconds <= MAX_DELAY_SECONDS:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_delay",
                translation_placeholders={"delay": str(delay_seconds)},
            )
    elif delay_seconds is not None:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="delay_not_allowed",
        )
    try:
        await coordinator.async_send_digital_output_command(
            channel - 1,
            command,
            delay_seconds=delay_seconds,
        )
    except UnsupportedOperationError as err:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="commands_unsupported",
            translation_placeholders={"family": profile.family.key},
        ) from err


__all__ = [
    "SERVICE_SCHEMA",
    "SERVICE_SEND_DIGITAL_OUTPUT_COMMAND",
    "async_send_digital_output_command",
]
