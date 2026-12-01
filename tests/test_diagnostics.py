"""Diagnostics of one module: what the entry says and what the module answers."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from unittest.mock import patch

from eletechsup_modbus_library import (
    FAMILY_10IOAXX,
    DeviceFamily,
    DeviceProfile,
    MaskRegistersLayout,
)
from homeassistant.const import CONF_DEVICE
from modbus_connection import ModbusTimeoutError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.eletechsup.const import (
    CONF_BAUDRATE,
    CONF_FAMILY,
    CONF_MODEL,
    CONF_PARITY,
    CONF_STOPBITS,
    CONF_TYPE,
    CONF_UNIT_ID,
    DOMAIN,
)
from custom_components.eletechsup.diagnostics import (
    async_get_config_entry_diagnostics,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from modbus_connection.mock import MockModbusUnit


def _serial_data() -> dict[str, Any]:
    """A serial entry, the one whose diagnostics carries a port path to hide."""
    return {
        CONF_TYPE: "serial",
        CONF_DEVICE: "/dev/ttyUSB0",
        CONF_BAUDRATE: 9600,
        CONF_PARITY: "N",
        CONF_STOPBITS: 1,
        CONF_UNIT_ID: 1,
        CONF_FAMILY: FAMILY_10IOAXX.key,
        CONF_MODEL: "10IOA08",
    }


async def _setup_serial(hass: HomeAssistant) -> MockConfigEntry:
    """Add and set up a serial entry for a healthy module."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="10IOA08 (/dev/ttyUSB0 #1)",
        data=_serial_data(),
        unique_id="serial:/dev/ttyUSB0:9600:N:1#1",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_the_port_is_hidden_and_the_values_are_shown(
    hass: HomeAssistant, mock_unit: MockModbusUnit
) -> None:
    """A diagnostics file must never carry the serial port path."""
    entry = await _setup_serial(hass)

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)

    assert diagnostics["entry"][CONF_DEVICE] == "**REDACTED**"
    assert diagnostics["entry_title"] == "10IOA08 (**REDACTED** #1)"
    assert diagnostics["entry"][CONF_BAUDRATE] == 9600
    assert diagnostics["model"] == "10IOA08"
    assert diagnostics["settings"]["product_id"] == 1008
    assert diagnostics["state"] == {"outputs_mask": 0, "inputs_mask": 0}
    assert "holding" in diagnostics["raw"]


async def test_a_gateway_entry_title_is_not_redacted(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """A network entry carries no port path, so its title stays as it is."""
    diagnostics = await async_get_config_entry_diagnostics(hass, loaded_entry)

    assert diagnostics["entry_title"] == loaded_entry.title


async def test_the_dump_does_not_touch_the_entities(
    hass: HomeAssistant, mock_unit: MockModbusUnit
) -> None:
    """The raw registers are read aside; the entities keep the polled values."""
    entry = await _setup_serial(hass)
    before = entry.runtime_data.data

    await async_get_config_entry_diagnostics(hass, entry)

    assert entry.runtime_data.data == before


async def test_the_chosen_model_is_shown_next_to_the_device_one(
    hass: HomeAssistant, mock_unit: MockModbusUnit
) -> None:
    """A model picked by hand stays visible next to what the module reports."""
    manual = DeviceProfile(
        family=DeviceFamily(
            key=FAMILY_10IOAXX.key,
            name=FAMILY_10IOAXX.name,
            layout=MaskRegistersLayout,
            min_address=1,
            max_address=63,
        ),
        model="10IOA04",
        name="10IOA04 picked by hand",
        digital_inputs=4,
        digital_outputs=4,
        product_ids=(1004,),
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="10IOA04 (/dev/ttyUSB0 #1)",
        data={**_serial_data(), CONF_MODEL: "10IOA04"},
        unique_id="serial:/dev/ttyUSB0:9600:N:1#1",
    )
    entry.add_to_hass(hass)
    with patch(
        "custom_components.eletechsup.profile_for_model_in_family",
        return_value=manual,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)

    assert diagnostics["model"] == "10IOA04"
    assert diagnostics["settings"]["product_id"] == 1008


async def test_a_silent_module_still_produces_a_file(
    hass: HomeAssistant, mock_unit: MockModbusUnit
) -> None:
    """A module that stops answering leaves the link settings and the last error."""
    entry = await _setup_serial(hass)
    mock_unit.fail_requests(ModbusTimeoutError())
    for _ in range(3):
        await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)

    assert diagnostics["raw"] is None
    assert "ModbusTimeoutError" in diagnostics["raw_error"]
    assert "ModbusTimeoutError" in diagnostics["last_error"]
    assert diagnostics["entry"][CONF_UNIT_ID] == 1
    assert diagnostics["settings"]["baudrate"] == 9600


async def test_the_diagnostics_are_snapshotted(
    hass: HomeAssistant, mock_unit: MockModbusUnit, snapshot: Any
) -> None:
    """The shape of the file is the contract with the user who sends it to support."""
    entry = await _setup_serial(hass)

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    diagnostics.pop("versions")

    assert diagnostics == snapshot
