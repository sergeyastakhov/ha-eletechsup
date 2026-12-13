"""Relays and inputs: composition, writes, polling and error reporting."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import pytest
from eletechsup_modbus_library import UnsupportedOperationError
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from modbus_connection import ModbusExceptionError, ModbusTimeoutError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.eletechsup.const import CONF_MODEL, DOMAIN

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from modbus_connection.mock import MockModbusUnit

OUTPUT_MASK = 0x0080
INPUT_MASK = 0x0090


def _entity_id(hass: HomeAssistant, entry: MockConfigEntry, domain: str, key: str) -> str:
    """Look an entity up by its unique id, independent of the device name."""
    registry = er.async_get(hass)
    found = registry.async_get_entity_id(domain, DOMAIN, f"{entry.entry_id}_{key}")
    assert found is not None
    return found


def _entries(hass: HomeAssistant, entry: MockConfigEntry, domain: str) -> list[er.RegistryEntry]:
    """Every registered entity of one platform for this entry."""
    registry = er.async_get(hass)
    return [
        item
        for item in registry.entities.get_entries_for_config_entry_id(entry.entry_id)
        if item.domain == domain
    ]


async def _switch(hass: HomeAssistant, entity_id: str, service: str) -> None:
    """Call a switch service and wait for Home Assistant to finish."""
    await hass.services.async_call("switch", service, {"entity_id": entity_id}, blocking=True)


@pytest.mark.parametrize(
    ("model", "channels"),
    [("10IOA01", 1), ("10IOA02", 2), ("10IOA04", 4), ("10IOA08", 8), ("10IOA12", 12)],
)
async def test_every_channel_gets_a_relay_and_an_input(
    hass: HomeAssistant,
    entry_data: dict[str, Any],
    model: str,
    channels: int,
) -> None:
    """The entity set follows the profile, not the model name in the code."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title=f"{model} (192.168.1.50:502 #1)",
        data={**entry_data, CONF_MODEL: model},
        unique_id="tcp:192.168.1.50:502#1",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    relays = _entries(hass, entry, "switch")
    inputs = _entries(hass, entry, "binary_sensor")

    assert len(relays) == channels
    assert len(inputs) == channels
    assert {item.unique_id for item in relays} == {
        f"{entry.entry_id}_relay_{number}" for number in range(1, channels + 1)
    }
    assert {item.unique_id for item in inputs} == {
        f"{entry.entry_id}_input_{number}" for number in range(1, channels + 1)
    }


async def test_entity_names_and_ids_are_translated(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """Names come from the translations with the human channel number."""
    relay = er.async_get(hass).async_get(_entity_id(hass, loaded_entry, "switch", "relay_1"))
    sensor = er.async_get(hass).async_get(
        _entity_id(hass, loaded_entry, "binary_sensor", "input_1")
    )

    assert relay is not None
    assert sensor is not None
    assert relay.original_name == "Relay 1"
    assert sensor.original_name == "Input 1"
    assert hass.states.get(relay.entity_id).attributes.get("device_class") == "switch"
    assert hass.states.get(sensor.entity_id).attributes.get("device_class") is None


async def test_switching_one_relay_writes_one_coil(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """One coil write, one channel: the neighbours are not rewritten."""
    writes: list[Any] = []
    mock_unit.on_write(writes.append)
    relay_two = _entity_id(hass, loaded_entry, "switch", "relay_2")

    await _switch(hass, relay_two, "turn_on")

    assert [(event.register_type, event.address, event.values) for event in writes] == [
        ("coil", 1, [True])
    ]
    assert mock_unit.coil[1] is True
    assert set(mock_unit.coil) == {1}

    writes.clear()
    await _switch(hass, relay_two, "turn_off")
    assert [(event.register_type, event.address, event.values) for event in writes] == [
        ("coil", 1, [False])
    ]
    assert hass.states.get(relay_two).state == STATE_OFF


async def test_the_written_state_shows_before_the_poll(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """The user sees the result at once; the poll has not run yet."""
    relay = _entity_id(hass, loaded_entry, "switch", "relay_1")
    assert hass.states.get(relay).state == STATE_OFF

    await _switch(hass, relay, "turn_on")

    assert hass.states.get(relay).state == STATE_ON
    assert mock_unit.holding[OUTPUT_MASK] == 0


async def test_the_poll_is_the_truth_after_a_write(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """A relay returned by the input-output link shows its real position again."""
    relay = _entity_id(hass, loaded_entry, "switch", "relay_1")
    await _switch(hass, relay, "turn_on")
    assert hass.states.get(relay).state == STATE_ON

    mock_unit.holding[OUTPUT_MASK] = 0
    await loaded_entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    assert hass.states.get(relay).state == STATE_OFF


async def test_an_input_shows_the_level_of_the_last_poll(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """The input bit is the level, not an edge."""
    first = _entity_id(hass, loaded_entry, "binary_sensor", "input_1")
    second = _entity_id(hass, loaded_entry, "binary_sensor", "input_2")
    assert hass.states.get(first).state == STATE_OFF

    mock_unit.holding[INPUT_MASK] = 0b0010
    await loaded_entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    assert hass.states.get(first).state == STATE_OFF
    assert hass.states.get(second).state == STATE_ON


async def test_a_pulse_between_polls_is_not_seen(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """A pulse shorter than the poll interval leaves the entity as it was."""
    first = _entity_id(hass, loaded_entry, "binary_sensor", "input_1")

    mock_unit.holding[INPUT_MASK] = 0b0001
    mock_unit.holding[INPUT_MASK] = 0b0000
    await loaded_entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(first).state == STATE_OFF

    mock_unit.holding[INPUT_MASK] = 0b0001
    await loaded_entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(first).state == STATE_ON


async def test_a_rejected_write_is_explained(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """A Modbus exception from the module reaches the user as its own message."""
    relay = _entity_id(hass, loaded_entry, "switch", "relay_1")
    mock_unit.fail_write(
        0, ModbusExceptionError.from_code(2, "illegal address"), register_type="coil"
    )

    with pytest.raises(HomeAssistantError) as error:
        await _switch(hass, relay, "turn_on")

    assert error.value.translation_key == "device_rejected"
    assert hass.states.get(relay).state == STATE_OFF


async def test_a_silent_module_is_reported(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """A timeout is a link problem, not a rejection."""
    relay = _entity_id(hass, loaded_entry, "switch", "relay_1")
    mock_unit.fail_write(0, ModbusTimeoutError(), register_type="coil")

    with pytest.raises(HomeAssistantError) as error:
        await _switch(hass, relay, "turn_on")

    assert error.value.translation_key == "no_answer"


async def test_a_library_failure_is_reported(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """A library error without its own translation still names the channel."""
    relay = _entity_id(hass, loaded_entry, "switch", "relay_1")
    digital = loaded_entry.runtime_data.device.digital

    with (
        patch.object(
            digital,
            "write_output",
            side_effect=UnsupportedOperationError("10IOA08", "output"),
        ),
        pytest.raises(HomeAssistantError) as error,
    ):
        await _switch(hass, relay, "turn_on")

    assert error.value.translation_key == "library_error"


async def test_a_channel_outside_the_profile_is_a_library_error(
    loaded_entry: MockConfigEntry,
) -> None:
    """The coordinator guards the profile even when no entity asks for it."""
    with pytest.raises(HomeAssistantError) as error:
        await loaded_entry.runtime_data.async_set_output(99, on=True)

    assert error.value.translation_key == "invalid_channel"


async def test_entities_are_unavailable_when_the_module_goes_away(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """The threshold from the coordinator is what the entities show."""
    relay = _entity_id(hass, loaded_entry, "switch", "relay_1")
    sensor = _entity_id(hass, loaded_entry, "binary_sensor", "input_1")

    mock_unit.fail_requests(ModbusTimeoutError())
    for _ in range(3):
        await loaded_entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(relay).state == STATE_UNAVAILABLE
    assert hass.states.get(sensor).state == STATE_UNAVAILABLE

    mock_unit.fail_requests(None)
    await loaded_entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(relay).state == STATE_OFF
    assert hass.states.get(sensor).state == STATE_OFF


async def test_the_state_of_every_entity_is_snapshotted(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, snapshot: Any
) -> None:
    """A 10IOA04 has eight entities, and their names, icons and classes matter."""
    states = {
        state.entity_id: {
            "state": state.state,
            "friendly_name": state.attributes.get("friendly_name"),
            "device_class": state.attributes.get("device_class"),
        }
        for state in hass.states.async_all()
        if state.entity_id.startswith(("switch.", "binary_sensor."))
    }

    assert states == snapshot


async def test_a_reader_has_no_correction_to_write(loaded_entry: MockConfigEntry) -> None:
    """A family without analog channels refuses a correction before any frame."""
    with pytest.raises(HomeAssistantError) as error:
        await loaded_entry.runtime_data.async_set_correction(0, 1000)

    assert error.value.translation_key == "library_error"


async def test_a_relay_family_has_no_pwm_to_write(loaded_entry: MockConfigEntry) -> None:
    """A family without a PWM block refuses a setpoint before any frame."""
    with pytest.raises(HomeAssistantError) as error:
        await loaded_entry.runtime_data.async_set_pwm_frequency(0, 1000)

    assert error.value.translation_key == "library_error"
