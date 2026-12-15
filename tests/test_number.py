"""The answer delay: a number entity that ships disabled."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import pytest
from eletechsup_modbus_library import Blocks, SettingsBlock
from eletechsup_modbus_library.families.family_10ioaxx.components import IOAXXSettings
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
from modbus_connection import ModbusProtocolError, ModbusTimeoutError

from conftest import make_family, make_profile
from custom_components.eletechsup.const import DOMAIN

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from modbus_connection.mock import MockModbusUnit
    from pytest_homeassistant_custom_component.common import MockConfigEntry

RETURN_TIME_REGISTER = 0x00FC


def _plain_settings(unit: Any, profile: Any) -> Blocks:
    """A family without the 10IOAXX firmware-aware settings block."""
    return Blocks(settings=SettingsBlock(unit, profile, IOAXXSettings(unit)))


def _entity_id(hass: HomeAssistant, entry: MockConfigEntry) -> str:
    """Look the answer delay up by its unique id."""
    found = er.async_get(hass).async_get_entity_id(
        "number", DOMAIN, f"{entry.entry_id}_return_time"
    )
    assert found is not None
    return found


async def _enable(hass: HomeAssistant, entry: MockConfigEntry) -> str:
    """Turn the entity on and reload, because a disabled entity is not added."""
    entity_id = _entity_id(hass, entry)
    er.async_get(hass).async_update_entity(entity_id, disabled_by=None)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    return entity_id


async def _set(hass: HomeAssistant, entity_id: str, value: float) -> None:
    """Ask for a new delay and wait for Home Assistant to finish."""
    await hass.services.async_call(
        "number", "set_value", {"entity_id": entity_id, "value": value}, blocking=True
    )


async def test_the_delay_is_disabled_by_default(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """It matters to the few who fight a long line, so it is off until switched on."""
    entry = er.async_get(hass).async_get(_entity_id(hass, loaded_entry))

    assert entry is not None
    assert entry.disabled_by is not None
    assert entry.entity_category == "config"
    assert entry.original_name == "Answer delay"


async def test_the_delay_shows_the_value_of_the_device(
    hass: HomeAssistant, mock_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """The value comes from the settings block the module answered with."""
    mock_unit.holding[RETURN_TIME_REGISTER] = 12
    mock_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_entry.entry_id)
    await hass.async_block_till_done()

    entity_id = await _enable(hass, mock_entry)

    assert hass.states.get(entity_id).state == "12.0"


async def test_writing_the_delay_confirms_it(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """The write is followed by a read-back, and the entity shows the result."""
    writes: list[Any] = []
    entity_id = await _enable(hass, loaded_entry)
    mock_unit.on_write(writes.append)

    await _set(hass, entity_id, 50)

    assert [(event.address, event.values) for event in writes] == [(RETURN_TIME_REGISTER, [50])]
    assert mock_unit.holding[RETURN_TIME_REGISTER] == 50
    assert hass.states.get(entity_id).state == "50.0"


async def test_a_value_above_the_limit_is_refused(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """The fast 10IOAXX reads back up to 1000 steps, so the form refuses more."""
    writes: list[Any] = []
    entity_id = await _enable(hass, loaded_entry)
    mock_unit.on_write(writes.append)

    with pytest.raises(ServiceValidationError):
        await _set(hass, entity_id, 1001)

    assert writes == []


async def test_a_device_that_keeps_the_value_is_reported(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """A read-only register on some modules fails honestly instead of silently."""

    def keep_old(event: Any) -> None:
        mock_unit.holding[event.address] = 0

    mock_unit.on_write(keep_old)
    entity_id = await _enable(hass, loaded_entry)

    with pytest.raises(HomeAssistantError) as error:
        await _set(hass, entity_id, 50)

    assert error.value.translation_key == "not_stored"


async def test_a_silent_module_is_reported(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """A timeout is a link problem, not a bad value."""
    mock_unit.fail_write(RETURN_TIME_REGISTER, ModbusTimeoutError())
    entity_id = await _enable(hass, loaded_entry)

    with pytest.raises(HomeAssistantError) as error:
        await _set(hass, entity_id, 50)

    assert error.value.translation_key == "no_answer"


async def test_a_family_with_a_coarser_step_scales_the_bounds(
    hass: HomeAssistant, mock_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """A 40 ms step with 25 steps is 0…1000 ms, as the family document says."""
    coarse = make_profile(
        make_family(
            build=_plain_settings,
            name="10IOAXX with a coarse step",
            bus_delay_step_ms=40,
            max_return_time_steps=25,
        ),
        name="10IOA08 with a 40 ms step",
    )
    mock_entry.add_to_hass(hass)
    with patch(
        "custom_components.eletechsup.profile_for_model_in_family",
        return_value=coarse,
    ):
        assert await hass.config_entries.async_setup(mock_entry.entry_id)
        await hass.async_block_till_done()
        entity_id = await _enable(hass, mock_entry)
        state = hass.states.get(entity_id)
        assert state.attributes["min"] == 0
        assert state.attributes["max"] == 1000
        assert state.attributes["step"] == 40

        await _set(hass, entity_id, 200)
        assert mock_unit.holding[RETURN_TIME_REGISTER] == 5
        assert hass.states.get(entity_id).state == "200.0"

        writes: list[Any] = []
        mock_unit.on_write(writes.append)
        with pytest.raises(ServiceValidationError):
            await _set(hass, entity_id, 1040)
        assert writes == []

        with pytest.raises(HomeAssistantError) as error:
            await _set(hass, entity_id, 210)
        assert error.value.translation_key == "invalid_step"
        assert error.value.translation_placeholders == {"step": "40"}


async def test_a_value_between_the_family_steps_is_refused(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
) -> None:
    """A value the register cannot express is reported as a step problem."""
    entity_id = await _enable(hass, loaded_entry)
    device = loaded_entry.runtime_data.device

    with (
        patch.object(device.settings, "set_return_time", side_effect=ValueError("multiple of 1")),
        pytest.raises(HomeAssistantError) as error,
    ):
        await _set(hass, entity_id, 210)

    assert error.value.translation_key == "invalid_step"
    assert error.value.translation_placeholders == {"step": "1"}


async def test_no_delay_without_a_settings_block(
    hass: HomeAssistant, mock_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """A family without the service block has no delav to write."""
    without_block = make_profile(
        make_family(with_settings=False), name="10IOA08 without the settings block"
    )
    mock_entry.add_to_hass(hass)

    with patch(
        "custom_components.eletechsup.profile_for_model_in_family",
        return_value=without_block,
    ):
        assert await hass.config_entries.async_setup(mock_entry.entry_id)
        await hass.async_block_till_done()

    assert (
        er.async_get(hass).async_get_entity_id(
            "number", DOMAIN, f"{mock_entry.entry_id}_return_time"
        )
        is None
    )


async def test_a_slow_firmware_sets_a_coarse_step(
    hass: HomeAssistant, mock_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """A slow 10IOAXX counts 40 ms steps, so 100 ms becomes 80 ms."""
    original = mock_unit.write_register

    async def slow_probe(address: int, value: int) -> None:
        await original(address, value)
        if address == 0x00FC and value == 26:
            mock_unit.holding[0x00FC] = 0
            raise ModbusProtocolError("Expected response to match request")

    mock_unit.write_register = slow_probe  # type: ignore[method-assign]
    mock_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_entry.entry_id)
    await hass.async_block_till_done()
    entity_id = await _enable(hass, mock_entry)

    state = hass.states.get(entity_id)
    assert state.attributes["step"] == 40
    assert state.attributes["max"] == 1000

    await _set(hass, entity_id, 100)
    assert mock_unit.holding[RETURN_TIME_REGISTER] == 2
    assert hass.states.get(entity_id).state == "80.0"
