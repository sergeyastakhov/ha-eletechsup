"""The bus settings dialog: what it shows, when it confirms and what it writes."""

from __future__ import annotations

from types import MappingProxyType
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import pytest
from eletechsup_modbus_library import DeviceProfile, Parity
from homeassistant import data_entry_flow
from homeassistant.config_entries import ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from modbus_connection import ModbusExceptionError, ModbusTimeoutError

from conftest import make_family, make_profile
from custom_components.eletechsup.const import (
    CONF_ADDRESS_MOVED,
    CONF_BAUDRATE,
    CONF_CONFIRM,
    CONF_PARITY,
    CONF_UNIT_ID,
)

if TYPE_CHECKING:
    import probatio
    from homeassistant.core import HomeAssistant
    from modbus_connection.mock import MockModbusUnit
    from pytest_homeassistant_custom_component.common import MockConfigEntry

BAUDRATE_REGISTER = 0x00FE
PARITY_REGISTER = 0x00FF
ADDRESS_REGISTER = 0x00FD


def _marker(schema: probatio.Schema, key: str) -> probatio.Marker:
    """The schema marker for one field."""
    return next(marker for marker in schema.schema if marker == key)


def _suggested(schema: probatio.Schema, key: str) -> Any:
    """The value the form suggests for a field."""
    description = getattr(_marker(schema, key), "description", None) or {}
    assert isinstance(description, dict)
    return description.get("suggested_value")


def _writable_address_profile(*, immediate: bool = True) -> DeviceProfile:
    """A 10IOA08 whose family writes the address instead of using switches."""
    family = make_family(
        max_address=247,
        address_writable=True,
        address_applies_immediately=immediate,
    )
    return make_profile(family, name="10IOA08 with a written address")


async def _open(hass: HomeAssistant, entry: MockConfigEntry) -> dict[str, Any]:
    """Start the dialog of one entry."""
    return await hass.config_entries.options.async_init(entry.entry_id)


async def test_the_form_shows_what_the_device_reports(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """The form is filled from the module, not from the entry."""
    mock_unit.holding[BAUDRATE_REGISTER] = 4
    mock_unit.holding[PARITY_REGISTER] = 2
    await loaded_entry.runtime_data.async_refresh()
    for _ in range(12):
        await loaded_entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    result = await _open(hass, loaded_entry)

    assert result["type"] is FlowResultType.FORM
    assert _suggested(result["data_schema"], CONF_BAUDRATE) == "19200"
    assert _suggested(result["data_schema"], CONF_PARITY) == "E"


async def test_the_address_field_is_hidden_for_a_switch_address_family(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """10IOAXX takes the address from switches, so there is nothing to write."""
    result = await _open(hass, loaded_entry)

    assert CONF_UNIT_ID not in list(result["data_schema"].schema)


async def test_the_address_field_appears_when_the_family_writes_it(
    hass: HomeAssistant, mock_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """A family with a writable address gets the field, filled from the module."""
    mock_entry.add_to_hass(hass)
    with patch(
        "custom_components.eletechsup.profile_for_model_in_family",
        return_value=_writable_address_profile(),
    ):
        assert await hass.config_entries.async_setup(mock_entry.entry_id)
        await hass.async_block_till_done()

    result = await _open(hass, mock_entry)

    assert CONF_UNIT_ID in list(result["data_schema"].schema)
    assert _suggested(result["data_schema"], CONF_UNIT_ID) == 1


async def test_a_new_value_asks_for_confirmation(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """The write is behind a second step, because the module needs a power cycle."""
    result = await _open(hass, loaded_entry)

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_BAUDRATE: "19200", CONF_PARITY: "N"}
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "confirm"


async def test_a_missing_confirmation_keeps_the_form_open(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """The warning is not decoration: without the switch the form stays and the bus is untouched."""
    writes: list[Any] = []
    mock_unit.on_write(writes.append)
    result = await _open(hass, loaded_entry)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_BAUDRATE: "19200", CONF_PARITY: "N"}
    )

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_CONFIRM: False}
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "confirm"
    assert result["errors"] == {"base": "not_confirmed"}
    assert writes == []
    assert mock_unit.holding[BAUDRATE_REGISTER] == 3


def test_the_confirmation_starts_without_a_value() -> None:
    """No default: the form cannot be submitted until the switch is turned on."""
    import probatio  # noqa: PLC0415 - compares against the library marker

    from custom_components.eletechsup.config_flow import (  # noqa: PLC0415 - one test needs it
        CONFIRM_SCHEMA,
    )

    (marker,) = CONFIRM_SCHEMA.schema
    assert marker.default is probatio.UNDEFINED


async def test_confirming_writes_the_settings_without_touching_the_entry(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """The device stores the new values; the entry keeps the working link."""
    before = dict(loaded_entry.data)
    writes: list[Any] = []
    mock_unit.on_write(writes.append)
    result = await _open(hass, loaded_entry)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_BAUDRATE: "19200", CONF_PARITY: "E"}
    )

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_CONFIRM: True}
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert mock_unit.holding[BAUDRATE_REGISTER] == 4
    assert mock_unit.holding[PARITY_REGISTER] == 2
    assert [(event.address, event.values) for event in writes] == [
        (BAUDRATE_REGISTER, [4]),
        (PARITY_REGISTER, [2]),
    ]
    assert loaded_entry.data == before
    assert loaded_entry.state is ConfigEntryState.LOADED


async def test_the_same_values_finish_without_a_confirmation(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """Nothing to write means nothing to confirm and nothing on the bus."""
    writes: list[Any] = []
    mock_unit.on_write(writes.append)
    result = await _open(hass, loaded_entry)

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_BAUDRATE: "9600", CONF_PARITY: "N"}
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert writes == []


async def test_a_value_outside_the_family_is_rejected(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """The selector refuses a rate the family does not declare."""
    result = await _open(hass, loaded_entry)

    with pytest.raises(data_entry_flow.InvalidData):
        await hass.config_entries.options.async_configure(
            result["flow_id"], {CONF_BAUDRATE: "9601", CONF_PARITY: "N"}
        )


async def test_a_rejected_write_is_shown_on_the_confirmation(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """A Modbus exception is a refusal, and the dialog stays open."""
    mock_unit.fail_write(BAUDRATE_REGISTER, ModbusExceptionError.from_code(2, "illegal address"))
    result = await _open(hass, loaded_entry)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_BAUDRATE: "19200", CONF_PARITY: "N"}
    )

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_CONFIRM: True}
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "device_rejected"}


async def test_a_silent_module_is_shown_on_the_confirmation(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """A timeout is a link problem, not a refusal."""
    mock_unit.fail_write(BAUDRATE_REGISTER, ModbusTimeoutError())
    result = await _open(hass, loaded_entry)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_BAUDRATE: "19200", CONF_PARITY: "N"}
    )

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_CONFIRM: True}
    )

    assert result["errors"] == {"base": "no_answer"}


async def test_a_changed_parity_asks_for_confirmation(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """The parity alone is enough of a change to warn about the power cycle."""
    result = await _open(hass, loaded_entry)

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_BAUDRATE: "9600", CONF_PARITY: "E"}
    )

    assert result["step_id"] == "confirm"


async def test_a_rate_outside_the_family_is_reported_by_the_library(
    loaded_entry: MockConfigEntry,
) -> None:
    """The dialog offers only family rates; the coordinator still explains a foreign one."""
    with pytest.raises(HomeAssistantError) as error:
        await loaded_entry.runtime_data.async_write_link_settings(
            baudrate=12345, parity=Parity.NONE
        )

    assert error.value.translation_key == "unsupported_value"
    assert "115200" in str(error.value.translation_placeholders["supported"])


async def test_a_writable_address_that_is_not_stored_is_reported(
    hass: HomeAssistant, mock_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """An address the device keeps as it was is a mismatch, not a success."""
    mock_entry.add_to_hass(hass)
    with patch(
        "custom_components.eletechsup.profile_for_model_in_family",
        return_value=_writable_address_profile(immediate=False),
    ):
        assert await hass.config_entries.async_setup(mock_entry.entry_id)
        await hass.async_block_till_done()

    def keep_old(event: Any) -> None:
        if event.address == ADDRESS_REGISTER:
            mock_unit.holding[event.address] = 1

    mock_unit.on_write(keep_old)
    result = await _open(hass, mock_entry)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_BAUDRATE: "9600", CONF_PARITY: "N", CONF_UNIT_ID: 5}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_CONFIRM: True}
    )

    assert result["errors"] == {"base": "not_stored"}
    assert mock_unit.holding[ADDRESS_REGISTER] == 1


async def test_a_written_address_reaches_the_device(
    hass: HomeAssistant, mock_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """A family with a writable address writes it, and the entry keeps its own."""
    mock_entry.add_to_hass(hass)
    with patch(
        "custom_components.eletechsup.profile_for_model_in_family",
        return_value=_writable_address_profile(),
    ):
        assert await hass.config_entries.async_setup(mock_entry.entry_id)
        await hass.async_block_till_done()
    before = dict(mock_entry.data)

    result = await _open(hass, mock_entry)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_BAUDRATE: "9600", CONF_PARITY: "N", CONF_UNIT_ID: 5}
    )
    assert result["step_id"] == "confirm_immediate"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_CONFIRM: True}
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert mock_unit.holding[ADDRESS_REGISTER] == 5
    assert mock_entry.data == {**before, CONF_ADDRESS_MOVED: 5}


async def test_address_and_link_changes_use_the_mixed_warning(
    hass: HomeAssistant, mock_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """The address is immediate while the link needs a power cycle."""
    mock_entry.add_to_hass(hass)
    with patch(
        "custom_components.eletechsup.profile_for_model_in_family",
        return_value=_writable_address_profile(),
    ):
        assert await hass.config_entries.async_setup(mock_entry.entry_id)
        await hass.async_block_till_done()

    result = await _open(hass, mock_entry)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_BAUDRATE: "19200", CONF_PARITY: "N", CONF_UNIT_ID: 5}
    )

    assert result["step_id"] == "confirm_mixed"
    assert mock_unit.holding[ADDRESS_REGISTER] == 1


async def test_a_form_that_changed_only_the_address_writes_no_link_frame(
    hass: HomeAssistant, mock_entry: MockConfigEntry, mock_unit: MockModbusUnit
) -> None:
    """The address is enough on its own: no speed or parity frame is sent."""
    family = make_family(
        max_address=247,
        address_writable=True,
        address_applies_immediately=True,
        baudrate_writable=False,
        parity_codes=MappingProxyType({}),
    )
    profile = make_profile(family, name="10IOA08 with an address on the wire")
    mock_entry.add_to_hass(hass)
    with patch(
        "custom_components.eletechsup.profile_for_model_in_family",
        return_value=profile,
    ):
        assert await hass.config_entries.async_setup(mock_entry.entry_id)
        await hass.async_block_till_done()
        result = await _open(hass, mock_entry)
        assert list(result["data_schema"].schema) == [CONF_UNIT_ID]
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            {CONF_UNIT_ID: 5},
        )
        assert result["step_id"] == "confirm_immediate"

        written: list[Any] = []
        mock_unit.on_write(written.append)
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {CONF_CONFIRM: True}
        )

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert [(event.address, event.values) for event in written] == [(ADDRESS_REGISTER, [5])]
    assert mock_unit.holding[ADDRESS_REGISTER] == 5
