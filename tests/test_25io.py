"""25IO: field outputs, two command sets and the outputs named by their kind."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from modbus_connection import IllegalFunctionError, ModbusTimeoutError
from modbus_connection.mock import MockModbusConnection
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.eletechsup.const import (
    CONF_FAMILY,
    CONF_MODEL,
    CONF_TYPE,
    CONF_UNIT_ID,
    DOMAIN,
    TYPE_TCP,
)
from custom_components.eletechsup.diagnostics import async_get_config_entry_diagnostics
from custom_components.eletechsup.services import SERVICE_SEND_DIGITAL_OUTPUT_COMMAND

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from modbus_connection.mock import MockModbusUnit

MODEL = "25IOA08"
SETUP_UNIT = "custom_components.eletechsup.async_get_unit"


def _entry(model: str = MODEL) -> MockConfigEntry:
    """An entry for one 25IO model behind a TCP gateway."""
    return MockConfigEntry(
        domain=DOMAIN,
        title=f"{model} (192.168.1.50:502 #1)",
        data={
            CONF_TYPE: TYPE_TCP,
            CONF_FAMILY: "25io",
            CONF_HOST: "192.168.1.50",
            CONF_PORT: 502,
            CONF_UNIT_ID: 1,
            CONF_MODEL: model,
        },
        unique_id="tcp:192.168.1.50:502#1",
    )


def _unit(product_id: int = 2508) -> MockModbusUnit:
    """A 25IO unit with both sets of state and the settings window."""
    unit = MockModbusConnection().for_unit(1)
    unit.holding.update(
        {
            0x0070: 0,
            0x0071: 0,
            0x0080: 0,
            0x0081: 0,
            0x0090: 0,
            0x0091: 0,
            0x00C0: 0,
            0x00C1: 0,
            0x00F7: product_id,
            0x00F8: 0,
            0x00FA: 0,
            0x00FB: 0,
            0x00FC: 0,
            0x00FD: 1,
            0x00FE: 3,
            0x00FF: 0,
        }
    )
    return unit


def _command_set_unit() -> MockModbusUnit:
    """A 25IO with the M0 jumper open: FC01 is refused."""
    unit = _unit()
    unit.fail_read(0x0000, IllegalFunctionError(), register_type="coil")
    return unit


async def _setup(
    hass: HomeAssistant, entry: MockConfigEntry, unit: MockModbusUnit
) -> MockConfigEntry:
    """Add the entry and set it up against the seeded unit."""
    with patch(SETUP_UNIT, return_value=unit):
        entry.add_to_hass(hass)
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    return entry


def _unique_ids(hass: HomeAssistant, entry: MockConfigEntry, domain: str) -> list[str]:
    """The unique ids of one platform of an entry."""
    return [
        item.unique_id
        for item in er.async_get(hass).entities.get_entries_for_config_entry_id(entry.entry_id)
        if item.domain == domain
    ]


def _entity_id(hass: HomeAssistant, entry: MockConfigEntry, domain: str, key: str) -> str:
    """The entity id of one entity by its unique-id key."""
    found = er.async_get(hass).async_get_entity_id(domain, DOMAIN, f"{entry.entry_id}_{key}")
    assert found is not None
    return found


def _device_id(hass: HomeAssistant, entry: MockConfigEntry) -> str:
    """The device registry id of an entry."""
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, entry.entry_id), entry.entry_id
    )
    assert device is not None
    return device.id


async def _call_command(hass: HomeAssistant, device_id: str, **data: Any) -> None:
    """Call the command action for one device."""
    await hass.services.async_call(
        DOMAIN,
        SERVICE_SEND_DIGITAL_OUTPUT_COMMAND,
        {"device_id": device_id, **data},
        blocking=True,
    )


async def test_the_command_set_unit_creates_outputs_and_inputs(
    hass: HomeAssistant,
) -> None:
    """A 25IOA08 has eight switches named Output and eight inputs."""
    unit = _command_set_unit()
    entry = await _setup(hass, _entry(), unit)
    registry = er.async_get(hass)
    switches = [
        item
        for item in registry.entities.get_entries_for_config_entry_id(entry.entry_id)
        if item.domain == "switch"
    ]
    inputs = [
        item
        for item in registry.entities.get_entries_for_config_entry_id(entry.entry_id)
        if item.domain == "binary_sensor"
    ]

    assert {item.original_name for item in switches} == {
        f"Output {channel}" for channel in range(1, 9)
    }
    assert {item.original_name for item in inputs} == {
        f"Input {channel}" for channel in range(1, 9)
    }
    assert len(_unique_ids(hass, entry, "switch")) == 8
    assert len(_unique_ids(hass, entry, "binary_sensor")) == 8


async def test_a_switch_writes_a_command_in_the_command_set(hass: HomeAssistant) -> None:
    """In the command set one output is one command register write, verified by the mask."""
    unit = _command_set_unit()
    entry = await _setup(hass, _entry(), unit)
    entity_id = _entity_id(hass, entry, "switch", "relay_1")
    writes: list[Any] = []
    unit.on_write(writes.append)

    def apply(event: Any) -> None:
        if (
            event.register_type == "holding"
            and event.address == 0
            and event.function_code == 6
            and event.values == [0x0100]
        ):
            unit.holding[0x0070] = 1

    unit.on_write(apply)

    await hass.services.async_call("switch", "turn_on", {"entity_id": entity_id}, blocking=True)

    assert [(event.address, event.values) for event in writes] == [(0, [0x0100])]
    assert unit.holding[0x0070] == 1


async def test_the_command_set_is_detected_once(hass: HomeAssistant) -> None:
    """Later polls read the masks of the detected set without probing the bus again."""
    unit = _command_set_unit()
    entry = await _setup(hass, _entry(), unit)
    probe_reads = [event for event in unit.read_events if event.register_type == "coil"]
    assert len(probe_reads) == 1

    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    assert [event for event in unit.read_events if event.register_type == "coil"] == probe_reads
    assert entry.runtime_data.device.digital.command_set == "default"


async def test_a_probe_timeout_is_not_taken_for_a_command_set(hass: HomeAssistant) -> None:
    """A timeout means the module is unreachable, not that it speaks the command set."""
    unit = _unit()
    unit.fail_read(0x0000, ModbusTimeoutError(), register_type="coil")
    entry = _entry()

    with patch(SETUP_UNIT, return_value=unit):
        entry.add_to_hass(hass)
        assert not await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_a_switch_writes_a_coil_in_the_coil_set(hass: HomeAssistant) -> None:
    """With the M0 jumper closed the same switch writes the output coil."""
    unit = _unit()
    entry = await _setup(hass, _entry(), unit)
    entity_id = _entity_id(hass, entry, "switch", "relay_1")
    writes: list[Any] = []
    unit.on_write(writes.append)

    await hass.services.async_call("switch", "turn_on", {"entity_id": entity_id}, blocking=True)

    assert [(event.register_type, event.address, event.values) for event in writes] == [
        ("coil", 0, [True])
    ]
    assert unit.coil[0] is True


async def test_a_command_action_is_refused_in_the_coil_set(hass: HomeAssistant) -> None:
    """The coil set has no command registers, so the action fails before a frame."""
    unit = _unit()
    entry = await _setup(hass, _entry(), unit)
    writes: list[Any] = []
    unit.on_write(writes.append)

    with pytest.raises(ServiceValidationError) as error:
        await _call_command(
            hass,
            _device_id(hass, entry),
            channel=1,
            command="toggle",
        )

    assert error.value.translation_key == "commands_unsupported"
    assert writes == []


async def test_a_command_action_writes_a_command_in_the_command_set(
    hass: HomeAssistant,
) -> None:
    """In the command set the action writes the family-independent command code."""
    unit = _command_set_unit()
    entry = await _setup(hass, _entry(), unit)
    writes: list[Any] = []
    unit.on_write(writes.append)

    await _call_command(
        hass,
        _device_id(hass, entry),
        channel=3,
        command="toggle",
    )

    assert [(event.address, event.values) for event in writes] == [(2, [0x0300])]


@pytest.mark.parametrize(
    ("detected", "expected"),
    [
        pytest.param("default", "default", id="default"),
        pytest.param("m0_shorted", "m0_shorted", id="m0-shorted"),
    ],
)
async def test_the_command_set_sensor_is_diagnostic_and_disabled(
    hass: HomeAssistant, detected: str, expected: str
) -> None:
    """The detected set is a disabled diagnostic sensor showing the official value."""
    unit = _command_set_unit() if detected == "default" else _unit()
    entry = await _setup(hass, _entry(), unit)
    registry = er.async_get(hass)
    entity_id = _entity_id(hass, entry, "sensor", "command_set")
    record = registry.async_get(entity_id)
    assert record is not None
    assert record.entity_category == "diagnostic"
    assert record.disabled_by is not None
    assert (
        registry.async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_firmware_variant") is None
    )

    registry.async_update_entity(entity_id, disabled_by=None)
    with patch(SETUP_UNIT, return_value=unit):
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()

    assert hass.states.get(entity_id).state == expected


@pytest.mark.parametrize(
    ("command_set", "expected"),
    [
        pytest.param("default", "default", id="default"),
        pytest.param("m0_shorted", "m0_shorted", id="m0-shorted"),
    ],
)
async def test_diagnostics_shows_the_command_set(
    hass: HomeAssistant, command_set: str, expected: str
) -> None:
    """Diagnostics names the set the library detected, without asking the device again."""
    unit = _command_set_unit() if command_set == "default" else _unit()
    entry = await _setup(hass, _entry(), unit)

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)

    assert diagnostics["state"]["command_set"] == expected
    assert diagnostics["settings"]["message_spacing_ms"] == 0
