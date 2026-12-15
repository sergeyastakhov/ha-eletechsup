"""Setup, unload, the polling schedule and the unavailable threshold."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import ConfigEntryError, HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from modbus_connection import ModbusTimeoutError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.eletechsup import async_migrate_entry, async_setup_entry
from custom_components.eletechsup.const import (
    CONF_FAMILY,
    CONF_MESSAGE_SPACING_MS,
    CONF_MODEL,
    DOMAIN,
    ISSUE_AUTO_REPORT_ENABLED,
    MAX_CONSECUTIVE_FAILURES,
    SETTINGS_EVERY,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from modbus_connection.mock import MockModbusUnit

MODEL_10IOA08 = "10IOA08"
SETTINGS_BLOCK = 0x00F7
COORDINATOR_LOGGER = "custom_components.eletechsup.coordinator"


async def _load(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Add the entry and set it up, as Home Assistant does."""
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


def _records(caplog: pytest.LogCaptureFixture, level: int, text: str) -> list[logging.LogRecord]:
    """The coordinator's own records at one level that say one thing.

    The base coordinator logs through the same logger, so the message, not the
    level, tells our own line from its "error fetching data".
    """
    return [
        record
        for record in caplog.records
        if record.name == COORDINATOR_LOGGER
        and record.levelno == level
        and text in record.getMessage()
    ]


async def test_setup_reads_the_state_and_the_settings(
    hass: HomeAssistant, mock_entry: MockConfigEntry, patched_unit: MockModbusUnit
) -> None:
    """The first refresh reads both masks and the settings block, in that order."""
    await _load(hass, mock_entry)

    assert mock_entry.state is ConfigEntryState.LOADED
    assert [(event.address, event.count) for event in patched_unit.read_events] == [
        (0x0080, 1),
        (0x0090, 1),
        (0x00F7, 1),
        (0x00F7, 1),
        (0x00F7, 1),
        (SETTINGS_BLOCK, 9),
    ]


async def test_the_entry_keeps_the_coordinator(
    hass: HomeAssistant, mock_entry: MockConfigEntry
) -> None:
    """The runtime data is the coordinator, built from the profile of the entry."""
    await _load(hass, mock_entry)

    coordinator = mock_entry.runtime_data
    assert coordinator.device.profile.model == MODEL_10IOA08
    assert coordinator.device.profile.family.key == mock_entry.data[CONF_FAMILY]


async def test_message_spacing_is_passed_to_the_device(
    hass: HomeAssistant, mock_entry: MockConfigEntry, patched_unit: MockModbusUnit
) -> None:
    """A configured pause reaches the transport unit."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title=mock_entry.title,
        data={**mock_entry.data, CONF_MESSAGE_SPACING_MS: 100},
        unique_id=mock_entry.unique_id,
    )

    await _load(hass, entry)

    assert patched_unit.message_spacing == 0.1


async def test_an_old_entry_gets_no_message_spacing(
    hass: HomeAssistant, mock_entry: MockConfigEntry, patched_unit: MockModbusUnit
) -> None:
    """An entry created before the field existed loads with a zero pause."""
    await _load(hass, mock_entry)

    assert patched_unit.message_spacing == 0


async def test_a_silent_module_retries_later(
    hass: HomeAssistant, mock_entry: MockConfigEntry, patched_unit: MockModbusUnit
) -> None:
    """A module that is off when Home Assistant starts is retried, not dropped."""
    patched_unit.fail_requests(ModbusTimeoutError())
    mock_entry.add_to_hass(hass)

    assert not await hass.config_entries.async_setup(mock_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_entry.state is ConfigEntryState.SETUP_RETRY


async def test_a_link_conflict_is_an_entry_error(
    hass: HomeAssistant, mock_entry: MockConfigEntry
) -> None:
    """Link settings that clash with another entry are not retried: they need a fix."""
    mock_entry.add_to_hass(hass)

    with (
        patch(
            "custom_components.eletechsup.async_get_unit",
            side_effect=HomeAssistantError("different settings"),
        ),
        pytest.raises(ConfigEntryError) as error,
    ):
        await async_setup_entry(hass, mock_entry)

    assert error.value.translation_key == "connection_conflict"


async def test_an_unknown_model_is_an_entry_error(
    hass: HomeAssistant, entry_data: dict[str, object]
) -> None:
    """A model the family registry does not know cannot be served."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={**entry_data, CONF_MODEL: "10IOA99"},
        unique_id="tcp:192.168.1.50:502#1",
    )

    with pytest.raises(ConfigEntryError) as error:
        await async_setup_entry(hass, entry)

    assert error.value.translation_key == "unknown_model"
    assert error.value.translation_placeholders == {"model": "10IOA99"}


async def test_a_model_from_another_family_is_an_entry_error(
    hass: HomeAssistant, entry_data: dict[str, object]
) -> None:
    """The profile is looked up inside the entry's family, not by model alone."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={**entry_data, CONF_FAMILY: "ryr"},
        unique_id="tcp:192.168.1.50:502#1",
    )

    with pytest.raises(ConfigEntryError) as error:
        await async_setup_entry(hass, entry)

    assert error.value.translation_key == "unknown_model"


async def test_a_failed_settings_read_does_not_block_setup(
    hass: HomeAssistant, mock_entry: MockConfigEntry, patched_unit: MockModbusUnit
) -> None:
    """The state came through, so the module is alive even if its settings did not."""
    patched_unit.fail_read(SETTINGS_BLOCK, ModbusTimeoutError())

    await _load(hass, mock_entry)

    assert mock_entry.state is ConfigEntryState.LOADED
    assert mock_entry.runtime_data.last_update_success is True


async def test_one_lost_frame_keeps_the_last_state(
    hass: HomeAssistant, mock_entry: MockConfigEntry, patched_unit: MockModbusUnit
) -> None:
    """A single miss is retried quietly: no warning, no outage."""
    await _load(hass, mock_entry)
    coordinator = mock_entry.runtime_data

    patched_unit.fail_requests(ModbusTimeoutError())
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert coordinator.last_update_success is True

    patched_unit.fail_requests(None)
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert coordinator.last_update_success is True


async def test_three_failed_polls_make_it_unavailable(
    hass: HomeAssistant, mock_entry: MockConfigEntry, patched_unit: MockModbusUnit
) -> None:
    """A single lost frame is tolerated; a run of them is an outage."""
    await _load(hass, mock_entry)
    coordinator = mock_entry.runtime_data

    patched_unit.fail_requests(ModbusTimeoutError())
    for _ in range(MAX_CONSECUTIVE_FAILURES - 1):
        await coordinator.async_refresh()
        await hass.async_block_till_done()
    assert coordinator.last_update_success is True

    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert coordinator.last_update_success is False

    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert coordinator.last_update_success is False

    patched_unit.fail_requests(None)
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert coordinator.last_update_success is True


async def test_the_outage_is_logged_once(
    hass: HomeAssistant,
    mock_entry: MockConfigEntry,
    patched_unit: MockModbusUnit,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """One warning when the module goes, one info when it comes back."""
    await _load(hass, mock_entry)
    coordinator = mock_entry.runtime_data
    caplog.clear()
    patched_unit.fail_requests(ModbusTimeoutError())

    with caplog.at_level(logging.DEBUG):
        for _ in range(MAX_CONSECUTIVE_FAILURES):
            await coordinator.async_refresh()
    warnings = _records(caplog, logging.WARNING, "marking unavailable")
    assert len(warnings) == 1
    assert "marking unavailable" in warnings[0].getMessage()

    caplog.clear()
    patched_unit.fail_requests(None)
    with caplog.at_level(logging.DEBUG):
        await coordinator.async_refresh()
    infos = _records(caplog, logging.INFO, "answering again")
    assert len(infos) == 1
    assert "answering again" in infos[0].getMessage()


async def test_settings_are_read_once_a_minute(
    hass: HomeAssistant, mock_entry: MockConfigEntry, patched_unit: MockModbusUnit
) -> None:
    """The state is polled every time, the settings once in twelve polls."""
    await _load(hass, mock_entry)
    coordinator = mock_entry.runtime_data
    patched_unit.read_events.clear()

    for _ in range(SETTINGS_EVERY - 1):
        await coordinator.async_refresh()
        await hass.async_block_till_done()
    assert not any(event.address == SETTINGS_BLOCK for event in patched_unit.read_events)

    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert any(event.address == SETTINGS_BLOCK for event in patched_unit.read_events)


async def test_unload_stops_the_polling(
    hass: HomeAssistant, mock_entry: MockConfigEntry, patched_unit: MockModbusUnit
) -> None:
    """Unloading stops the coordinator and leaves the connection to modbus."""
    await _load(hass, mock_entry)

    assert await hass.config_entries.async_unload(mock_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_entry.state is ConfigEntryState.NOT_LOADED
    reads = len(patched_unit.read_events)
    await hass.async_block_till_done()
    assert len(patched_unit.read_events) == reads


async def test_unload_drops_the_repair_issue(
    hass: HomeAssistant, mock_entry: MockConfigEntry
) -> None:
    """A repair raised for this entry does not outlive it."""
    await _load(hass, mock_entry)
    issue_id = f"{ISSUE_AUTO_REPORT_ENABLED}_{mock_entry.entry_id}"
    ir.async_create_issue(
        hass,
        DOMAIN,
        issue_id,
        is_fixable=True,
        severity=ir.IssueSeverity.WARNING,
        translation_key=ISSUE_AUTO_REPORT_ENABLED,
    )

    assert await hass.config_entries.async_unload(mock_entry.entry_id)
    await hass.async_block_till_done()

    assert (DOMAIN, issue_id) not in ir.async_get(hass).issues


async def test_a_failed_unload_keeps_the_entry(
    hass: HomeAssistant, mock_entry: MockConfigEntry
) -> None:
    """When a platform refuses to unload, the entry stays loaded."""
    await _load(hass, mock_entry)

    with patch.object(
        hass.config_entries,
        "async_unload_platforms",
        AsyncMock(return_value=False),
    ):
        assert not await hass.config_entries.async_unload(mock_entry.entry_id)

    assert mock_entry.state is ConfigEntryState.FAILED_UNLOAD


async def test_migration_accepts_the_current_schema(
    hass: HomeAssistant, mock_entry: MockConfigEntry
) -> None:
    """The first release has one schema version, so nothing is converted."""
    mock_entry.add_to_hass(hass)

    assert await async_migrate_entry(hass, mock_entry)
