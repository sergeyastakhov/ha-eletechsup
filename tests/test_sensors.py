"""Diagnostic sensors: what the module reports about itself."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import patch

from homeassistant.helpers import entity_registry as er
from modbus_connection import ModbusTimeoutError

from conftest import make_family, make_profile
from custom_components.eletechsup.const import DOMAIN

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from modbus_connection.mock import MockModbusUnit
    from pytest_homeassistant_custom_component.common import MockConfigEntry

BAUDRATE_REGISTER = 0x00FE
PARITY_REGISTER = 0x00FF
KEYS = ("auto_report", "baudrate", "bus_address", "parity", "product_id")


def _entity_id(hass: HomeAssistant, entry: MockConfigEntry, key: str) -> str:
    """Look one diagnostic sensor up by its unique id."""
    found = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_{key}")
    assert found is not None
    return found


async def _poll_settings(entry: MockConfigEntry) -> None:
    """Poll until the settings block is read again."""
    for _ in range(12):
        await entry.runtime_data.async_refresh()


async def test_the_card_shows_what_the_module_reports(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """The values come from the module: 1008, address 1, 9600, no parity, no reports."""
    assert hass.states.get(_entity_id(hass, loaded_entry, "product_id")).state == "1008"
    assert hass.states.get(_entity_id(hass, loaded_entry, "bus_address")).state == "1"
    assert hass.states.get(_entity_id(hass, loaded_entry, "baudrate")).state == "9600"
    assert hass.states.get(_entity_id(hass, loaded_entry, "parity")).state == "none"
    assert hass.states.get(_entity_id(hass, loaded_entry, "auto_report")).state == "0"


async def test_all_five_are_diagnostics(hass: HomeAssistant, loaded_entry: MockConfigEntry) -> None:
    """They sit under the device card as diagnostics and carry stable ids."""
    registry = er.async_get(hass)
    entries = [registry.async_get(_entity_id(hass, loaded_entry, key)) for key in KEYS]

    assert all(entry is not None and entry.entity_category == "diagnostic" for entry in entries)
    assert {entry.unique_id for entry in entries if entry is not None} == {
        f"{loaded_entry.entry_id}_{key}" for key in KEYS
    }


async def test_an_unknown_code_shows_no_value(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """A code the library does not know leaves the state unknown, as the entry does."""
    mock_unit.holding[BAUDRATE_REGISTER] = 9
    mock_unit.holding[PARITY_REGISTER] = 7

    await _poll_settings(loaded_entry)
    await hass.async_block_till_done()

    assert hass.states.get(_entity_id(hass, loaded_entry, "baudrate")).state == "unknown"
    assert hass.states.get(_entity_id(hass, loaded_entry, "parity")).state == "unknown"


async def test_no_diagnostics_without_the_settings_block(
    hass: HomeAssistant, mock_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """A family without the service block has none of these values to report."""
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

    registry = er.async_get(hass)
    assert [
        item
        for item in registry.entities.get_entries_for_config_entry_id(mock_entry.entry_id)
        if item.domain == "sensor"
    ] == []


async def test_the_firmware_variant_is_a_disabled_diagnostic_sensor(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """The detected firmware variant is present but disabled until the user enables it."""
    registry = er.async_get(hass)
    entity_id = _entity_id(hass, loaded_entry, "firmware_variant")
    record = registry.async_get(entity_id)
    assert record is not None
    assert record.entity_category == "diagnostic"
    assert record.disabled_by is not None
    assert (
        registry.async_get_entity_id("sensor", DOMAIN, f"{loaded_entry.entry_id}_command_set")
        is None
    )

    registry.async_update_entity(entity_id, disabled_by=None)
    assert await hass.config_entries.async_reload(loaded_entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get(entity_id).state == "fast"


async def test_a_value_arrives_with_the_next_settings_read(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """The auto-report period is a poll value, so it follows the settings read."""
    mock_unit.holding[0x00F8] = 30

    await _poll_settings(loaded_entry)
    await hass.async_block_till_done()

    assert hass.states.get(_entity_id(hass, loaded_entry, "auto_report")).state == "30"


async def test_a_failed_settings_read_keeps_the_entities(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """The entity set follows the block type, so a lost window removes no entity."""
    entity_id = _entity_id(hass, loaded_entry, "bus_address")
    mock_unit.fail_read(0x00F7, ModbusTimeoutError())

    for _ in range(12):
        await loaded_entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    assert hass.states.get(entity_id) is not None
    assert hass.states.get(entity_id).state == "1"
