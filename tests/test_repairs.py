"""The repair that appears when the module stores settings the entry does not use."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest
from eletechsup_modbus_library import FAMILY_10IOAXX
from homeassistant.const import CONF_DEVICE, STATE_UNAVAILABLE
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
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
    ISSUE_LINK_SETTINGS_MISMATCH,
    MAX_CONSECUTIVE_FAILURES,
    SETTINGS_EVERY,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from modbus_connection.mock import MockModbusUnit

BAUDRATE_REGISTER = 0x00FE
PARITY_REGISTER = 0x00FF
UNRELATED = "unrelated"


def _serial_data() -> dict[str, Any]:
    """A serial entry: the only kind with link settings of its own to compare with."""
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


def _issue(entry: MockConfigEntry) -> tuple[str, str]:
    """Domain and id of this entry's mismatch repair."""
    return (DOMAIN, f"{ISSUE_LINK_SETTINGS_MISMATCH}_{entry.entry_id}")


def _has_issue(hass: HomeAssistant, entry: MockConfigEntry) -> bool:
    """Whether the mismatch repair of this entry is registered."""
    return _issue(entry) in ir.async_get(hass).issues


async def _poll_settings(entry: MockConfigEntry) -> None:
    """Poll as the interval would, until the settings block is read again."""
    for _ in range(SETTINGS_EVERY):
        await entry.runtime_data.async_refresh()


@pytest.mark.parametrize(
    ("register", "value"),
    [
        pytest.param(BAUDRATE_REGISTER, 4, id="other-baudrate"),
        pytest.param(PARITY_REGISTER, 2, id="other-parity"),
    ],
)
async def test_a_mismatch_creates_the_repair(
    hass: HomeAssistant, mock_unit: MockModbusUnit, register: int, value: int
) -> None:
    """Whatever the module stores must match the entry, or the user is told."""
    entry = await _setup_serial(hass)
    assert not _has_issue(hass, entry)

    mock_unit.holding[register] = value
    await _poll_settings(entry)
    await hass.async_block_till_done()

    assert _has_issue(hass, entry)
    issue = ir.async_get(hass).issues[_issue(entry)]
    assert issue.translation_placeholders["entry_baudrate"] == "9600"
    assert issue.translation_placeholders["device_parity"] in ("N", "E", "O")


async def test_going_back_to_the_same_values_removes_the_repair(
    hass: HomeAssistant, mock_unit: MockModbusUnit
) -> None:
    """Writing the old values back before the power cycle fixes the entry by itself."""
    entry = await _setup_serial(hass)
    mock_unit.holding[BAUDRATE_REGISTER] = 4
    await _poll_settings(entry)
    await hass.async_block_till_done()
    assert _has_issue(hass, entry)

    mock_unit.holding[BAUDRATE_REGISTER] = 3
    await _poll_settings(entry)
    await hass.async_block_till_done()

    assert not _has_issue(hass, entry)


async def test_the_power_cycle_keeps_the_repair_and_hides_the_entities(
    hass: HomeAssistant, mock_unit: MockModbusUnit
) -> None:
    """After the cycle the module answers on values the entry does not know."""
    entry = await _setup_serial(hass)
    relay = er.async_get(hass).async_get_entity_id("switch", DOMAIN, f"{entry.entry_id}_relay_1")
    assert relay is not None
    mock_unit.holding[BAUDRATE_REGISTER] = 4
    await _poll_settings(entry)
    await hass.async_block_till_done()

    mock_unit.fail_requests(ModbusTimeoutError())
    for _ in range(MAX_CONSECUTIVE_FAILURES):
        await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    assert _has_issue(hass, entry)
    assert hass.states.get(relay).state == STATE_UNAVAILABLE


async def test_unloading_removes_the_repair(hass: HomeAssistant, mock_unit: MockModbusUnit) -> None:
    """A repair does not outlive the entry that raised it."""
    entry = await _setup_serial(hass)
    mock_unit.holding[BAUDRATE_REGISTER] = 4
    await _poll_settings(entry)
    await hass.async_block_till_done()
    assert _has_issue(hass, entry)

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()

    assert not _has_issue(hass, entry)


async def test_a_gateway_entry_has_nothing_to_compare(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """The module's serial settings do not decide a TCP link, so no repair appears."""
    mock_unit.holding[BAUDRATE_REGISTER] = 4
    await _poll_settings(loaded_entry)
    await hass.async_block_till_done()

    assert not _has_issue(hass, loaded_entry)
