"""Helpers shared by the config flow, setup and diagnostics."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from eletechsup_modbus_library import (
    HOLDING_PRODUCT_ID,
    DeviceFamily,
    EletechsupDevice,
    profiles_for_family,
)
from homeassistant.components.modbus import async_get_temporary_unit
from homeassistant.const import CONF_DEVICE, CONF_HOST, CONF_PORT

from .const import (
    CONF_BAUDRATE,
    CONF_PARITY,
    CONF_STOPBITS,
    CONF_TYPE,
    CONF_UNIT_ID,
    TYPE_SERIAL,
)
from .transports import TRANSPORTS

if TYPE_CHECKING:
    from collections.abc import Mapping

    from homeassistant.core import HomeAssistant
    from modbus_connection import ModbusSerialParams, ModbusTcpParams

# Where the modbus component keeps the connections it shares. Its own config flow
# would report a clash, but only when the path string matches exactly, so a port
# reached through two spellings of the same device looks free until the open fails.
CONNECTIONS_STORE = "modbus_connections"

# A `modbus:` setup in configuration.yaml is served by the legacy hub, which opens
# the port through its own client and lives in a different place. Those hubs are
# what a config flow cannot share with, and the reason a YAML-owned UART reports
# "could not open" while another integration is happily polling it.
YAML_HUBS_STORE = "modbus"


def create_modbus_params(data: Mapping[str, Any]) -> ModbusTcpParams | ModbusSerialParams:
    """Build the link parameters the ``modbus`` integration shares by."""
    return TRANSPORTS[data[CONF_TYPE]].create_params(data)


async def async_read_product_id(hass: HomeAssistant, data: Mapping[str, Any]) -> int:
    """Read the identification register through a unit nobody holds yet.

    The device object of the library is built from a profile, and the profile is
    what this read has to find, so the single register is read straight from the
    link with the address the library exports.
    """
    async with async_get_temporary_unit(
        hass, create_modbus_params(data), data[CONF_UNIT_ID]
    ) as unit:
        values = await unit.read_holding_registers(HOLDING_PRODUCT_ID, 1)
    return values[0]


async def async_check_family(
    hass: HomeAssistant,
    data: Mapping[str, Any],
    family: DeviceFamily,
) -> None:
    """Prove that the module at the address answers for a family without Product ID.

    The first profile of the family describes the same layout as every other one,
    so its readable block is enough to tell a live module from silence. Product ID
    is not read: the family says the register does not exist.
    """
    profiles = profiles_for_family(family.key)
    if not profiles:
        message = f"family {family.key!r} has no profiles"
        raise ValueError(message)
    async with async_get_temporary_unit(
        hass, create_modbus_params(data), data[CONF_UNIT_ID]
    ) as unit:
        device = EletechsupDevice(unit, profiles[0])
        if profiles[0].analog_inputs:
            await device.async_update_analog()
        elif device.settings is not None:
            await device.async_update_settings()
        else:
            await device.async_update_state()


def create_unique_id(data: Mapping[str, Any]) -> str:
    """Identify the module by its link settings and bus address.

    The family exposes no serial number, so the link plus the bus address is what
    makes one physical module unique. Neither the family nor the model is part of
    it: the same port and address are the same device, however it was named.
    """
    if data[CONF_TYPE] == TYPE_SERIAL:
        link = (
            f"serial:{data[CONF_DEVICE]}:{data[CONF_BAUDRATE]}:"
            f"{data[CONF_PARITY]}:{data[CONF_STOPBITS]}"
        )
    else:
        link = f"tcp:{data[CONF_HOST]}:{data[CONF_PORT]}"
    return f"{link}#{data[CONF_UNIT_ID]}"


def create_title(model: str, data: Mapping[str, Any]) -> str:
    """Name the entry after the model, the link and the bus address."""
    return f"{model} ({create_link_label(data)} #{data[CONF_UNIT_ID]})"


def create_link_label(data: Mapping[str, Any]) -> str:
    """What went wrong with, in the words the user typed."""
    if data[CONF_TYPE] == TYPE_SERIAL:
        return str(data[CONF_DEVICE])
    return f"{data[CONF_HOST]}:{data[CONF_PORT]}"


def serial_port_exists(data: Mapping[str, Any]) -> bool:
    """Whether the serial device the user picked is present.

    A path in ``/dev`` that does not exist is a different story from a port that
    exists but will not open: the first is usually a wrong choice in the list, the
    second is a port taken by another program or a permission problem.
    """
    if data[CONF_TYPE] != TYPE_SERIAL:
        return True
    return Path(str(data[CONF_DEVICE])).exists()


def present_serial_ports() -> list[str]:
    """Serial devices worth naming when a port will not open.

    A stable name appears under ``/dev/serial/by-id``; the same device is also
    reachable as ``ttyUSB*``, ``ttyACM*`` or a board UART such as ``ttyAMA*``. All
    of them are listed, because picking one of the other names of the same port is
    a common mistake.
    """
    patterns = ("serial/by-id/*", "ttyUSB*", "ttyACM*", "ttyAMA*")
    found: set[str] = set()
    for pattern in patterns:
        found.update(
            f"/dev/{path.name}" if "by-id" not in pattern else str(path)
            for path in Path("/dev").glob(pattern)
        )
    return sorted(found)


# A connection key and a hub endpoint are two-item tuples: the kind of link and
# the name the modbus component was given for it.
_ENDPOINT_LENGTH: Final = 2


def _serial_endpoint(entry: object) -> str | None:
    """The serial device named by a connection key or a hub endpoint, if it is one."""
    if not isinstance(entry, tuple) or len(entry) != _ENDPOINT_LENGTH:
        return None
    kind, name = entry
    return str(name) if kind == TYPE_SERIAL else None


def held_serial_links(hass: HomeAssistant) -> list[str]:
    """Serial devices the modbus component already has a connection for."""
    connections = hass.data.get(CONNECTIONS_STORE) or {}
    found = (port for port in map(_serial_endpoint, connections) if port is not None)
    return sorted(found)


def same_device_under_another_path(hass: HomeAssistant, data: Mapping[str, Any]) -> str | None:
    """A path the modbus component holds for the same device as the one submitted.

    ``/dev/serial/by-id/...`` and ``/dev/ttyUSB0`` are the same port under two
    names. The modbus component keys connections by the name it was given, so the
    port looks free here and then fails to open.
    """
    if data[CONF_TYPE] != TYPE_SERIAL:
        return None
    wanted = Path(str(data[CONF_DEVICE]))
    try:
        wanted_device = wanted.resolve()
    except OSError:
        return None
    for held in held_serial_links(hass):
        if held == str(data[CONF_DEVICE]):
            continue
        try:
            if Path(held).resolve() == wanted_device:
                return held
        except OSError:
            continue
    return None


def yaml_hubs_using(hass: HomeAssistant) -> list[tuple[str, str]]:
    """Serial ports a `modbus:` setup in configuration.yaml holds, with the hub name.

    The hub keeps its port open for itself and is not part of the shared registry,
    so a config flow can neither see it as taken nor share it.
    """
    hubs = hass.data.get(YAML_HUBS_STORE) or {}
    return sorted(
        (str(name), port)
        for name, hub in hubs.items()
        if (port := _serial_endpoint(getattr(hub, "endpoint", None))) is not None
    )


def yaml_hub_for(hass: HomeAssistant, data: Mapping[str, Any]) -> str | None:
    """The hub name that already holds this device, under any of its names.

    ``/dev/serial0`` is usually a link to ``/dev/ttyAMA0``, and the hub keeps the
    name it was configured with, so comparing the strings alone misses the clash
    that then shows up as a failed open.
    """
    if data[CONF_TYPE] != TYPE_SERIAL:
        return None
    device = Path(str(data[CONF_DEVICE]))
    try:
        wanted = device.resolve()
    except OSError:
        wanted = device
    for name, port in yaml_hubs_using(hass):
        if port == str(data[CONF_DEVICE]):
            return name
        try:
            if Path(port).resolve() == wanted:
                return name
        except OSError:
            continue
    return None
