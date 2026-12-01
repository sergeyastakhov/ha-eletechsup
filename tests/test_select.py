"""The input-output relation: the mode the device reports and the write of a new one."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import pytest
from eletechsup_modbus_library import (
    FAMILY_10IOAXX,
    DeviceFamily,
    DeviceProfile,
    MaskRegistersLayout,
    UnsupportedOperationError,
)
from homeassistant.const import STATE_ON
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from modbus_connection import ModbusExceptionError, ModbusTimeoutError

from custom_components.eletechsup.const import DOMAIN
from custom_components.eletechsup.select import OPTIONS

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from modbus_connection.mock import MockModbusUnit
    from pytest_homeassistant_custom_component.common import MockConfigEntry

RELATION = 0x00FA
OUTPUT_MASK = 0x0080


def _entity_id(hass: HomeAssistant, entry: MockConfigEntry, key: str) -> str:
    """Look the relation select up by its unique id."""
    found = er.async_get(hass).async_get_entity_id("select", DOMAIN, f"{entry.entry_id}_{key}")
    assert found is not None
    return found


async def _setup(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    unit: MockModbusUnit,
    relation: int,
) -> None:
    """Seed the mode register and set the entry up, as Home Assistant does on start."""
    unit.holding[RELATION] = relation
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def _choose(hass: HomeAssistant, entity_id: str, option: str) -> None:
    """Select one mode and wait for Home Assistant to finish."""
    await hass.services.async_call(
        "select", "select_option", {"entity_id": entity_id, "option": option}, blocking=True
    )


@pytest.mark.parametrize(
    ("code", "option"),
    [
        pytest.param(0, "unrelated", id="factory-reset-batch"),
        pytest.param(1, "self_locking", id="documented-batch"),
    ],
)
async def test_the_select_shows_the_mode_of_the_device(
    hass: HomeAssistant,
    mock_entry: MockConfigEntry,
    mock_unit: MockModbusUnit,
    code: int,
    option: str,
) -> None:
    """Both batches exist, so the entity never assumes a factory value."""
    await _setup(hass, mock_entry, mock_unit, code)

    assert hass.states.get(_entity_id(hass, mock_entry, "relation")).state == option


async def test_the_select_is_a_configuration_entity_with_six_options(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """The mode is a setting, so it sits under configuration, and all six modes are offered."""
    relation = _entity_id(hass, loaded_entry, "relation")
    entry = er.async_get(hass).async_get(relation)
    state = hass.states.get(relation)

    assert entry is not None
    assert entry.entity_category == "config"
    assert entry.original_name == "Input-output relation"
    assert state.attributes["options"] == list(OPTIONS)


async def test_choosing_a_mode_writes_and_confirms_it(
    hass: HomeAssistant,
    mock_entry: MockConfigEntry,
    mock_unit: MockModbusUnit,
) -> None:
    """The write goes to the register, and the settings block is read back after it."""
    await _setup(hass, mock_entry, mock_unit, 1)
    relation = _entity_id(hass, mock_entry, "relation")
    writes: list[Any] = []
    mock_unit.on_write(writes.append)

    await _choose(hass, relation, "unrelated")

    assert [(event.address, event.values) for event in writes] == [(RELATION, [0])]
    assert mock_unit.holding[RELATION] == 0
    assert hass.states.get(relation).state == "unrelated"


async def test_a_device_that_keeps_its_mode_is_reported(
    hass: HomeAssistant,
    mock_entry: MockConfigEntry,
    mock_unit: MockModbusUnit,
) -> None:
    """The user sees both values instead of a silent success."""

    def keep_old(event: Any) -> None:
        mock_unit.holding[event.address] = 1

    await _setup(hass, mock_entry, mock_unit, 1)
    mock_unit.on_write(keep_old)
    relation = _entity_id(hass, mock_entry, "relation")

    with pytest.raises(HomeAssistantError) as error:
        await _choose(hass, relation, "interlocking")

    assert error.value.translation_key == "not_stored"
    assert error.value.translation_placeholders == {"requested": "2", "stored": "1"}
    assert hass.states.get(relation).state == "self_locking"


async def test_a_rejected_mode_write_is_explained(
    hass: HomeAssistant,
    mock_entry: MockConfigEntry,
    mock_unit: MockModbusUnit,
) -> None:
    """A Modbus exception is a refusal, not a missing link."""
    await _setup(hass, mock_entry, mock_unit, 1)
    mock_unit.fail_write(RELATION, ModbusExceptionError.from_code(2, "illegal address"))

    with pytest.raises(HomeAssistantError) as error:
        await _choose(hass, _entity_id(hass, mock_entry, "relation"), "interlocking")

    assert error.value.translation_key == "device_rejected"


async def test_a_silent_mode_write_is_reported(
    hass: HomeAssistant,
    mock_entry: MockConfigEntry,
    mock_unit: MockModbusUnit,
) -> None:
    """A timeout is a link problem, not a refusal."""
    await _setup(hass, mock_entry, mock_unit, 1)
    mock_unit.fail_write(RELATION, ModbusTimeoutError())

    with pytest.raises(HomeAssistantError) as error:
        await _choose(hass, _entity_id(hass, mock_entry, "relation"), "interlocking")

    assert error.value.translation_key == "no_answer"


async def test_an_unknown_mode_code_shows_no_option(
    hass: HomeAssistant,
    mock_entry: MockConfigEntry,
    mock_unit: MockModbusUnit,
) -> None:
    """A code from another firmware leaves the state unknown and the device usable."""
    mock_unit.holding[OUTPUT_MASK] = 0b0001
    await _setup(hass, mock_entry, mock_unit, 7)
    relation = _entity_id(hass, mock_entry, "relation")
    relay = er.async_get(hass).async_get_entity_id(
        "switch", DOMAIN, f"{mock_entry.entry_id}_relay_1"
    )

    assert hass.states.get(relation).state == "unknown"
    assert relay is not None
    assert hass.states.get(relay).state == STATE_ON


async def test_a_library_failure_is_reported(
    hass: HomeAssistant,
    mock_entry: MockConfigEntry,
    mock_unit: MockModbusUnit,
) -> None:
    """A library error without its own translation still reaches the user."""
    await _setup(hass, mock_entry, mock_unit, 1)
    device = mock_entry.runtime_data.device

    with (
        patch.object(
            device,
            "async_set_relation",
            side_effect=UnsupportedOperationError("10IOA08", "relation"),
        ),
        pytest.raises(HomeAssistantError) as error,
    ):
        await _choose(hass, _entity_id(hass, mock_entry, "relation"), "interlocking")

    assert error.value.translation_key == "library_error"


async def test_no_relation_without_a_settings_block(
    hass: HomeAssistant, mock_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """A family without the service block has no mode to show."""
    without_block = DeviceProfile(
        family=DeviceFamily(
            key=FAMILY_10IOAXX.key,
            name=FAMILY_10IOAXX.name,
            layout=MaskRegistersLayout,
            min_address=1,
            max_address=63,
            has_service_block=False,
        ),
        model="10IOA08",
        name="10IOA08 without the settings block",
        digital_inputs=8,
        digital_outputs=8,
        product_ids=(1008,),
    )
    mock_unit.holding[OUTPUT_MASK] = 0b0001
    mock_entry.add_to_hass(hass)

    with patch(
        "custom_components.eletechsup.profile_for_model_in_family",
        return_value=without_block,
    ):
        assert await hass.config_entries.async_setup(mock_entry.entry_id)
        await hass.async_block_till_done()

    assert (
        er.async_get(hass).async_get_entity_id("select", DOMAIN, f"{mock_entry.entry_id}_relation")
        is None
    )
    relay = er.async_get(hass).async_get_entity_id(
        "switch", DOMAIN, f"{mock_entry.entry_id}_relay_1"
    )
    assert relay is not None
    assert hass.states.get(relay).state == STATE_ON
