"""The repair that appears when the module stores settings the entry does not use."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest
from eletechsup_modbus_library import FAMILY_10IOAXX
from homeassistant.components.repairs import repairs_flow_manager
from homeassistant.const import CONF_DEVICE, STATE_UNAVAILABLE
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component
from modbus_connection import ModbusTimeoutError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.eletechsup.const import (
    CONF_BAUDRATE,
    CONF_CONFIRM,
    CONF_FAMILY,
    CONF_MODEL,
    CONF_PARITY,
    CONF_STOPBITS,
    CONF_TYPE,
    CONF_UNIT_ID,
    DOMAIN,
    ISSUE_AUTO_REPORT_ENABLED,
    ISSUE_LINK_SETTINGS_MISMATCH,
    ISSUE_UNKNOWN_MODEL,
    MAX_CONSECUTIVE_FAILURES,
    SETTINGS_EVERY,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from modbus_connection.mock import MockModbusUnit

AUTO_REPORT_REGISTER = 0x00F8
BAUDRATE_REGISTER = 0x00FE
PARITY_REGISTER = 0x00FF
UNRELATED = "unrelated"


@pytest.fixture(autouse=True)
async def repairs_component(hass: HomeAssistant) -> None:
    """The repairs component owns the flow manager these tests drive."""
    assert await async_setup_component(hass, "repairs", {})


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


async def _start_auto_report_flow(hass: HomeAssistant, entry: MockConfigEntry):
    """Create the issue for a non-zero period and open its fix flow."""
    manager = repairs_flow_manager(hass)
    assert manager is not None
    issue_id = f"{ISSUE_AUTO_REPORT_ENABLED}_{entry.entry_id}"
    flow = await manager.async_init(DOMAIN, context={"issue_id": issue_id})
    assert flow["type"] is FlowResultType.FORM, flow
    return manager, issue_id, flow


async def test_a_non_zero_auto_report_creates_a_repair(
    hass: HomeAssistant, mock_unit: MockModbusUnit
) -> None:
    """The unsolicited reports take the bus, so they are worth a fixable repair."""
    mock_unit.holding[AUTO_REPORT_REGISTER] = 30
    entry = await _setup_serial(hass)
    issue_id = f"{ISSUE_AUTO_REPORT_ENABLED}_{entry.entry_id}"

    issue = ir.async_get(hass).issues[(DOMAIN, issue_id)]

    assert issue.is_fixable is True
    assert issue.data["entry_id"] == entry.entry_id
    assert issue.translation_placeholders["name"] == entry.title


async def test_the_fix_flow_switches_the_reports_off(
    hass: HomeAssistant, mock_unit: MockModbusUnit
) -> None:
    """The repair promises one command, and that is what the flow sends."""
    mock_unit.holding[AUTO_REPORT_REGISTER] = 30
    entry = await _setup_serial(hass)
    manager, issue_id, flow = await _start_auto_report_flow(hass, entry)

    result = await manager.async_configure(flow["flow_id"], {CONF_CONFIRM: True})
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert mock_unit.holding[AUTO_REPORT_REGISTER] == 0
    assert (DOMAIN, issue_id) not in ir.async_get(hass).issues


async def test_the_fix_flow_sends_nothing_without_confirmation(
    hass: HomeAssistant, mock_unit: MockModbusUnit
) -> None:
    """A repair that writes to the bus asks before it sends anything."""
    mock_unit.holding[AUTO_REPORT_REGISTER] = 30
    entry = await _setup_serial(hass)
    manager, issue_id, flow = await _start_auto_report_flow(hass, entry)

    result = await manager.async_configure(flow["flow_id"], {CONF_CONFIRM: False})

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "not_confirmed"
    assert mock_unit.holding[AUTO_REPORT_REGISTER] == 30
    assert (DOMAIN, issue_id) in ir.async_get(hass).issues


async def test_the_fix_flow_aborts_when_the_entry_is_gone(
    hass: HomeAssistant, mock_unit: MockModbusUnit
) -> None:
    """The flow is opened from the repairs list, so the entry may be gone by then."""
    mock_unit.holding[AUTO_REPORT_REGISTER] = 30
    entry = await _setup_serial(hass)
    manager, _, flow = await _start_auto_report_flow(hass, entry)

    await hass.config_entries.async_remove(entry.entry_id)
    result = await manager.async_configure(flow["flow_id"], {CONF_CONFIRM: True})

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "entry_unavailable"


async def test_an_unknown_model_creates_a_repair(
    hass: HomeAssistant, entry_data: dict[str, Any]
) -> None:
    """A setup error alone is easy to miss, so the entry says it in the repairs list."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="10IOA99 (192.168.1.50:502 #1)",
        data={**entry_data, CONF_MODEL: "10IOA99"},
        unique_id="tcp:192.168.1.50:502#1",
    )
    entry.add_to_hass(hass)

    assert not await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    issue = ir.async_get(hass).issues[(DOMAIN, f"{ISSUE_UNKNOWN_MODEL}_{entry.entry_id}")]
    assert issue.is_fixable is False
    assert issue.severity is ir.IssueSeverity.ERROR
    assert issue.translation_placeholders["model"] == "10IOA99"


async def test_a_known_model_removes_the_repair(
    hass: HomeAssistant, mock_entry: MockConfigEntry
) -> None:
    """A repair left by a previous version goes away once the entry loads."""
    issue_id = f"{ISSUE_UNKNOWN_MODEL}_{mock_entry.entry_id}"
    ir.async_create_issue(
        hass,
        DOMAIN,
        issue_id,
        is_fixable=False,
        severity=ir.IssueSeverity.ERROR,
        translation_key=ISSUE_UNKNOWN_MODEL,
        translation_placeholders={"model": "10IOA99", "family": FAMILY_10IOAXX.key},
    )
    assert (DOMAIN, issue_id) in ir.async_get(hass).issues

    mock_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_entry.entry_id)
    await hass.async_block_till_done()

    assert (DOMAIN, issue_id) not in ir.async_get(hass).issues


async def test_removing_the_entry_drops_the_repairs(
    hass: HomeAssistant, entry_data: dict[str, Any]
) -> None:
    """A repair does not outlive the entry the user deleted."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="10IOA99 (192.168.1.50:502 #1)",
        data={**entry_data, CONF_MODEL: "10IOA99"},
        unique_id="tcp:192.168.1.50:502#1",
    )
    entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    await hass.config_entries.async_remove(entry.entry_id)

    left = [
        key for key in ir.async_get(hass).issues if key[0] == DOMAIN and entry.entry_id in key[1]
    ]
    assert left == []


async def test_the_fix_flow_reports_a_write_that_failed(
    hass: HomeAssistant, mock_unit: MockModbusUnit
) -> None:
    """A module that does not answer keeps the repair and the dialog open."""
    mock_unit.holding[AUTO_REPORT_REGISTER] = 30
    entry = await _setup_serial(hass)
    manager, issue_id, flow = await _start_auto_report_flow(hass, entry)
    mock_unit.fail_write(AUTO_REPORT_REGISTER, ModbusTimeoutError())

    result = await manager.async_configure(flow["flow_id"], {CONF_CONFIRM: True})

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_write"}
    assert (DOMAIN, issue_id) in ir.async_get(hass).issues
