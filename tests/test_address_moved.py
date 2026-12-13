"""The marker of a moved bus address: the repair, the closed dialog and its clearing."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import issue_registry as ir
from modbus_connection import ModbusTimeoutError

from conftest import make_family, make_profile
from custom_components.eletechsup.const import (
    CONF_ADDRESS_MOVED,
    CONF_BAUDRATE,
    CONF_CONFIRM,
    CONF_PARITY,
    CONF_UNIT_ID,
    DOMAIN,
    ISSUE_ADDRESS_MOVED,
)

if TYPE_CHECKING:
    from eletechsup_modbus_library import DeviceProfile
    from homeassistant.core import HomeAssistant
    from modbus_connection.mock import MockModbusUnit
    from pytest_homeassistant_custom_component.common import MockConfigEntry

ADDRESS_REGISTER = 0x00FD
BAUDRATE_REGISTER = 0x00FE
PARITY_REGISTER = 0x00FF

PROFILE = "custom_components.eletechsup.profile_for_model_in_family"


def _writable_profile() -> DeviceProfile:
    """A 10IOA08 whose family writes the address instead of using switches."""
    family = make_family(
        max_address=247,
        address_writable=True,
        address_applies_immediately=True,
    )
    return make_profile(family, name="10IOA08 with a written address")


def _issue_id(entry: MockConfigEntry) -> tuple[str, str]:
    """Domain and id of this entry's moved-address repair."""
    return (DOMAIN, f"{ISSUE_ADDRESS_MOVED}_{entry.entry_id}")


async def _setup(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    *,
    add: bool = True,
    profile: DeviceProfile | None = None,
) -> bool:
    """Set the entry up on the writable-address profile and the seeded unit."""
    if add:
        entry.add_to_hass(hass)
    with patch(PROFILE, return_value=profile or _writable_profile()):
        loaded = await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    return loaded


async def test_a_written_address_marks_the_entry(
    hass: HomeAssistant, mock_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """The write moves the module, so the entry remembers where it went."""
    assert await _setup(hass, mock_entry)

    result = await hass.config_entries.options.async_init(mock_entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_BAUDRATE: "9600", CONF_PARITY: "N", CONF_UNIT_ID: 5}
    )
    assert result["step_id"] == "confirm_immediate"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_CONFIRM: True}
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert mock_unit.holding[ADDRESS_REGISTER] == 5
    assert mock_entry.data[CONF_ADDRESS_MOVED] == 5
    assert mock_entry.data[CONF_UNIT_ID] == 1
    issue = ir.async_get(hass).issues[_issue_id(mock_entry)]
    assert issue.is_fixable is False
    assert issue.translation_placeholders == {
        "name": mock_entry.title,
        "moved_address": "5",
        "entry_address": "1",
    }


async def test_the_same_address_is_not_written(
    hass: HomeAssistant, mock_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """Only the speed changed, so no address frame goes out and nothing is marked."""
    assert await _setup(hass, mock_entry)
    writes: list[Any] = []
    mock_unit.on_write(writes.append)

    result = await hass.config_entries.options.async_init(mock_entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_BAUDRATE: "19200", CONF_PARITY: "N", CONF_UNIT_ID: 1}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_CONFIRM: True}
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert [event.address for event in writes] == [BAUDRATE_REGISTER, PARITY_REGISTER]
    assert CONF_ADDRESS_MOVED not in mock_entry.data
    assert _issue_id(mock_entry) not in ir.async_get(hass).issues


async def test_the_dialog_refuses_while_the_address_moved(
    hass: HomeAssistant, mock_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """Writing parameters again would only hit the old, silent address."""
    assert await _setup(hass, mock_entry)
    hass.config_entries.async_update_entry(
        mock_entry, data={**mock_entry.data, CONF_ADDRESS_MOVED: 5}
    )
    reads = list(mock_unit.read_events)
    writes: list[Any] = []
    mock_unit.on_write(writes.append)

    result = await hass.config_entries.options.async_init(mock_entry.entry_id)

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "address_moved"
    assert mock_unit.read_events == reads
    assert writes == []


async def test_the_first_successful_poll_clears_the_marker(
    hass: HomeAssistant, mock_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """A working link means the user already reconfigured; the repair clears itself."""
    mock_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        mock_entry, data={**mock_entry.data, CONF_ADDRESS_MOVED: 5}
    )

    assert await _setup(hass, mock_entry, add=False)

    assert CONF_ADDRESS_MOVED not in mock_entry.data
    assert _issue_id(mock_entry) not in ir.async_get(hass).issues


async def test_a_restart_with_a_silent_module_keeps_the_repair(
    hass: HomeAssistant, mock_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """The entry cannot start, but the reason stays in the repairs list."""
    mock_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        mock_entry, data={**mock_entry.data, CONF_ADDRESS_MOVED: 5}
    )
    mock_unit.fail_requests(ModbusTimeoutError())

    assert not await _setup(hass, mock_entry, add=False)

    assert mock_entry.state is ConfigEntryState.SETUP_RETRY
    assert mock_entry.data[CONF_ADDRESS_MOVED] == 5
    assert _issue_id(mock_entry) in ir.async_get(hass).issues


async def test_a_reconfigure_clears_the_marker(
    hass: HomeAssistant, mock_entry: MockConfigEntry
) -> None:
    """The user enters the new address, so the marker and the repair are gone."""
    mock_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        mock_entry, data={**mock_entry.data, CONF_ADDRESS_MOVED: 5}
    )
    ir.async_create_issue(
        hass,
        DOMAIN,
        _issue_id(mock_entry)[1],
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key=ISSUE_ADDRESS_MOVED,
    )

    with patch.object(hass.config_entries, "async_schedule_reload") as reload:
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={
                "source": config_entries.SOURCE_RECONFIGURE,
                "entry_id": mock_entry.entry_id,
            },
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "192.168.1.50", CONF_PORT: 502, CONF_UNIT_ID: 5},
        )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert mock_entry.data[CONF_UNIT_ID] == 5
    assert CONF_ADDRESS_MOVED not in mock_entry.data
    assert _issue_id(mock_entry) not in ir.async_get(hass).issues
    reload.assert_called_once_with(mock_entry.entry_id)
