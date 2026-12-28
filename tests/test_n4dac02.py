"""N4DAC02: two voltage setpoints, their coefficients and the analog-output link."""

from __future__ import annotations

import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Any
from unittest.mock import AsyncMock, patch

import pytest
from eletechsup_modbus_library import FAMILY_N4DAC02, family_for
from homeassistant import config_entries, data_entry_flow
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_PORT, STATE_UNAVAILABLE
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
from modbus_connection import ModbusExceptionError, ModbusTimeoutError
from modbus_connection.mock import MockModbusConnection
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.eletechsup.const import (
    CONF_BAUDRATE,
    CONF_FAMILY,
    CONF_MODEL,
    CONF_PARITY,
    CONF_TYPE,
    CONF_UNIT_ID,
    DOMAIN,
    SUPPORTED_FAMILIES,
    TYPE_SERIAL,
    TYPE_TCP,
)
from custom_components.eletechsup.diagnostics import async_get_config_entry_diagnostics
from custom_components.eletechsup.helpers import async_check_family

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from modbus_connection.mock import MockModbusUnit

FAMILY = "n4dac02"
MODEL = "N4DAC02"
OUTPUT_1 = 0x0000
OUTPUT_2 = 0x0001
COEFFICIENT_1 = 0x0007
COEFFICIENT_2 = 0x0008
ADDRESS_REGISTER = 0x000E
SPEED_REGISTER = 0x000F

SETUP_UNIT = "custom_components.eletechsup.async_get_unit"
CHECK_FAMILY = "custom_components.eletechsup.config_flow.async_check_family"
TEMPORARY_UNIT = "custom_components.eletechsup.helpers.async_get_temporary_unit"


@pytest.fixture
def n4dac02_unit() -> MockModbusUnit:
    """A live N4DAC02 with 5 V and 10 V setpoints and neutral coefficients."""
    unit = MockModbusConnection().for_unit(1)
    unit.holding.update(
        {
            OUTPUT_1: 500,
            OUTPUT_2: 1000,
            COEFFICIENT_1: 1000,
            COEFFICIENT_2: 1000,
            ADDRESS_REGISTER: 1,
            SPEED_REGISTER: 3,
        }
    )
    return unit


@pytest.fixture
def n4dac02_entry() -> MockConfigEntry:
    """An entry for one N4DAC02 behind a TCP gateway."""
    return MockConfigEntry(
        domain=DOMAIN,
        title=f"{MODEL} (192.168.1.50:502 #1)",
        data={
            CONF_TYPE: TYPE_TCP,
            CONF_FAMILY: FAMILY,
            CONF_HOST: "192.168.1.50",
            CONF_PORT: 502,
            CONF_UNIT_ID: 1,
            CONF_MODEL: MODEL,
        },
        unique_id="tcp:192.168.1.50:502#1",
    )


@pytest.fixture(autouse=True)
def patched_unit(n4dac02_unit: MockModbusUnit) -> Any:
    """Hand the integration this family's unit instead of the default 10IOA one."""
    with patch(SETUP_UNIT, return_value=n4dac02_unit):
        yield


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> MockConfigEntry:
    """Add the entry and run its first refresh."""
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _entity_id(
    hass: HomeAssistant, entry: MockConfigEntry, key: str, platform: str = "number"
) -> str:
    """Look an entity up by its stable unique id."""
    found = er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"{entry.entry_id}_{key}")
    assert found is not None
    return found


async def _enable_coefficients(hass: HomeAssistant, entry: MockConfigEntry) -> tuple[str, str]:
    """Enable both configuration numbers and reload the entry."""
    registry = er.async_get(hass)
    ids: list[str] = []
    for key in ("out_1", "out_2"):
        entity_id = registry.async_get_entity_id(
            "number", DOMAIN, f"{entry.entry_id}_output_coefficient_{key}"
        )
        assert entity_id is not None
        registry.async_update_entity(entity_id, disabled_by=None)
        ids.append(entity_id)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    return ids[0], ids[1]


async def _set(hass: HomeAssistant, entity_id: str, value: float) -> None:
    """Ask for a new number value and wait for Home Assistant to finish."""
    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": entity_id, "value": value},
        blocking=True,
    )
    await hass.async_block_till_done()


def _marker(schema: Any, key: str) -> Any:
    """The schema marker for one field."""
    return next(marker for marker in schema.schema if marker == key)


def _options(schema: Any, key: str) -> list[str]:
    """The choices a select field offers."""
    validator = schema.schema[_marker(schema, key)]
    for part in [validator, *getattr(validator, "validators", ())]:
        if hasattr(part, "config"):
            options = part.config["options"]
            return [
                option["value"] if isinstance(option, dict) else option
                for option in options
                if not (isinstance(option, dict) and option["value"] == "")
            ]
    message = f"no select in {validator!r}"
    raise AssertionError(message)


async def _open_link(hass: HomeAssistant, transport: str = TYPE_TCP) -> dict[str, Any]:
    """Start the flow, choose N4DAC02 and open the requested link form."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_FAMILY: FAMILY, CONF_TYPE: transport}
    )


def test_family_labels_exist_in_every_translation() -> None:
    """The new family must show its name instead of the raw key."""
    component = Path(__file__).resolve().parents[1] / "custom_components" / "eletechsup"

    for name in ("strings.json", "translations/en.json", "translations/ru.json"):
        labels = json.loads((component / name).read_text(encoding="utf-8"))["selector"]["family"][
            "options"
        ]
        assert labels[FAMILY], name

    assert FAMILY in SUPPORTED_FAMILIES
    assert FAMILY_N4DAC02.key == FAMILY


async def test_the_link_form_has_the_family_limits(hass: HomeAssistant) -> None:
    """Five rates, no parity and the 1..254 address range come from the family."""
    result = await _open_link(hass, TYPE_SERIAL)
    schema = result["data_schema"]

    assert _options(schema, CONF_BAUDRATE) == [str(rate) for rate in FAMILY_N4DAC02.baudrates]
    assert not any(marker == CONF_PARITY for marker in schema.schema)

    result = await _open_link(hass, TYPE_TCP)
    with pytest.raises(data_entry_flow.InvalidData):
        await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "192.168.1.50", CONF_PORT: 502, CONF_UNIT_ID: 255},
        )

    result = await _open_link(hass, TYPE_TCP)
    with patch(CHECK_FAMILY, new_callable=AsyncMock, return_value=None):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "192.168.1.50", CONF_PORT: 502, CONF_UNIT_ID: 254},
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_UNIT_ID] == 254


async def test_one_profile_creates_the_entry_without_a_model_step(
    hass: HomeAssistant,
) -> None:
    """The single profile and its missing Product ID skip the model choice."""
    with patch(CHECK_FAMILY, new_callable=AsyncMock, return_value=None) as check:
        result = await _open_link(hass, TYPE_TCP)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "192.168.1.50", CONF_PORT: 502, CONF_UNIT_ID: 1},
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_FAMILY] == FAMILY
    assert result["data"][CONF_MODEL] == MODEL
    check.assert_awaited_once()


async def test_family_check_reads_only_the_settings_window(
    hass: HomeAssistant, n4dac02_unit: MockModbusUnit
) -> None:
    """No Product ID register means the settings read proves the link."""

    @asynccontextmanager
    async def temporary_unit(*_args: Any, **_kwargs: Any):
        yield n4dac02_unit

    data = {
        CONF_TYPE: TYPE_TCP,
        CONF_HOST: "192.168.1.50",
        CONF_PORT: 502,
        CONF_UNIT_ID: 1,
    }
    with patch(TEMPORARY_UNIT, side_effect=temporary_unit):
        product_id = await async_check_family(hass, data, family_for(FAMILY))

    assert product_id is None
    assert [(event.address, event.count) for event in n4dac02_unit.read_events] == [
        (ADDRESS_REGISTER, 2),
    ]


async def test_two_voltage_setpoints_with_units_limits_and_ids(
    hass: HomeAssistant, n4dac02_entry: MockConfigEntry
) -> None:
    """Each output is a voltage number with profile bounds and an enabled default."""
    entry = await _setup(hass, n4dac02_entry)
    first = _entity_id(hass, entry, "output_voltage_out_1")
    second = _entity_id(hass, entry, "output_voltage_out_2")
    registry = er.async_get(hass)

    assert hass.states.get(first).state == "5.0"
    assert hass.states.get(second).state == "10.0"
    first_state = hass.states.get(first)
    second_state = hass.states.get(second)
    assert first_state.attributes["unit_of_measurement"] == "V"
    assert first_state.attributes["device_class"] == "voltage"
    assert (first_state.attributes["min"], first_state.attributes["max"]) == (0.05, 5.4)
    assert (second_state.attributes["min"], second_state.attributes["max"]) == (0.1, 10.25)
    assert (first_state.attributes["step"], first_state.attributes["mode"]) == (0.01, "box")
    assert "entity_category" not in first_state.attributes
    entry_first = registry.async_get(first)
    entry_second = registry.async_get(second)
    assert entry_first is not None
    assert entry_second is not None
    assert entry_first.disabled_by is None
    assert entry_second.disabled_by is None
    assert entry_first.original_name == "Voltage setpoint O1"
    assert entry_second.original_name == "Voltage setpoint O2"
    assert entry_first.unique_id == f"{entry.entry_id}_output_voltage_out_1"
    assert entry_second.unique_id == f"{entry.entry_id}_output_voltage_out_2"


async def test_output_coefficients_are_disabled_config_numbers(
    hass: HomeAssistant, n4dac02_entry: MockConfigEntry, n4dac02_unit: MockModbusUnit
) -> None:
    """Two coefficients are configuration numbers, disabled until enabled."""
    entry = await _setup(hass, n4dac02_entry)
    registry = er.async_get(hass)
    for key, name in (
        ("out_1", "Output coefficient O1"),
        ("out_2", "Output coefficient O2"),
    ):
        entity_id = _entity_id(hass, entry, f"output_coefficient_{key}")
        item = registry.async_get(entity_id)
        assert item is not None
        assert item.disabled_by is not None
        assert item.entity_category == "config"
        assert item.original_name == name
        assert item.unique_id == f"{entry.entry_id}_output_coefficient_{key}"

    first, second = await _enable_coefficients(hass, entry)
    assert hass.states.get(first).state == "1000.0"
    assert hass.states.get(second).state == "1000.0"
    state = hass.states.get(first)
    assert (state.attributes["min"], state.attributes["max"]) == (0, 65535)
    assert (state.attributes["step"], state.attributes["mode"]) == (1, "box")
    assert "unit_of_measurement" not in state.attributes
    assert "device_class" not in state.attributes


async def test_only_numbers_and_the_two_diagnostics_exist(
    hass: HomeAssistant, n4dac02_entry: MockConfigEntry
) -> None:
    """The family creates no switches, PWM, analog-input or measured-output entities."""
    entry = await _setup(hass, n4dac02_entry)
    registry = er.async_get(hass)
    entries = list(registry.entities.get_entries_for_config_entry_id(entry.entry_id))

    assert {item.domain for item in entries} == {"number", "sensor"}
    assert {item.unique_id for item in entries if item.domain == "number"} == {
        f"{entry.entry_id}_output_voltage_out_1",
        f"{entry.entry_id}_output_voltage_out_2",
        f"{entry.entry_id}_output_coefficient_out_1",
        f"{entry.entry_id}_output_coefficient_out_2",
    }
    assert {item.unique_id for item in entries if item.domain == "sensor"} == {
        f"{entry.entry_id}_bus_address",
        f"{entry.entry_id}_baudrate",
    }


async def test_first_poll_reads_outputs_coefficients_and_settings(
    hass: HomeAssistant,
    n4dac02_entry: MockConfigEntry,
    n4dac02_unit: MockModbusUnit,
) -> None:
    """The first cycle reads all three windows; the family has no other block."""
    await _setup(hass, n4dac02_entry)

    assert [
        (event.address, event.count, event.register_type) for event in n4dac02_unit.read_events
    ] == [
        (OUTPUT_1, 2, "holding"),
        (COEFFICIENT_1, 2, "holding"),
        (ADDRESS_REGISTER, 2, "holding"),
    ]


async def test_regular_poll_reads_setpoints_and_coefficients_only(
    hass: HomeAssistant,
    n4dac02_entry: MockConfigEntry,
    n4dac02_unit: MockModbusUnit,
) -> None:
    """A regular cycle leaves settings for the minute cadence and updates all four numbers."""
    entry = await _setup(hass, n4dac02_entry)
    first, second = await _enable_coefficients(hass, entry)
    n4dac02_unit.holding.update(
        {OUTPUT_1: 123, OUTPUT_2: 456, COEFFICIENT_1: 1010, COEFFICIENT_2: 990}
    )
    n4dac02_unit.read_events.clear()

    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    assert [(event.address, event.count) for event in n4dac02_unit.read_events] == [
        (OUTPUT_1, 2),
        (COEFFICIENT_1, 2),
    ]
    assert hass.states.get(_entity_id(hass, entry, "output_voltage_out_1")).state == "1.23"
    assert hass.states.get(_entity_id(hass, entry, "output_voltage_out_2")).state == "4.56"
    assert hass.states.get(first).state == "1010.0"
    assert hass.states.get(second).state == "990.0"


async def test_coefficient_failure_does_not_hide_setpoints(
    hass: HomeAssistant,
    n4dac02_entry: MockConfigEntry,
    n4dac02_unit: MockModbusUnit,
) -> None:
    """The auxiliary coefficient read does not affect liveness or voltage availability."""
    entry = await _setup(hass, n4dac02_entry)
    first, second = await _enable_coefficients(hass, entry)
    n4dac02_unit.holding.update({OUTPUT_1: 400, OUTPUT_2: 900})
    n4dac02_unit.fail_read(COEFFICIENT_1, ModbusTimeoutError())

    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    assert entry.runtime_data.last_update_success is True
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get(_entity_id(hass, entry, "output_voltage_out_1")).state == "4.0"
    assert hass.states.get(_entity_id(hass, entry, "output_voltage_out_2")).state == "9.0"
    assert hass.states.get(first).state == "1000.0"
    assert hass.states.get(second).state == "1000.0"

    n4dac02_unit.fail_read(COEFFICIENT_1, None)
    n4dac02_unit.holding.update({COEFFICIENT_1: 1010, COEFFICIENT_2: 990})
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    assert hass.states.get(first).state == "1010.0"
    assert hass.states.get(second).state == "990.0"


async def test_one_failed_output_poll_hides_numbers_but_keeps_entry(
    hass: HomeAssistant,
    n4dac02_entry: MockConfigEntry,
    n4dac02_unit: MockModbusUnit,
) -> None:
    """One failure hides both kinds of numbers while the entry stays loaded."""
    entry = await _setup(hass, n4dac02_entry)
    first, second = await _enable_coefficients(hass, entry)
    voltage = _entity_id(hass, entry, "output_voltage_out_1")
    n4dac02_unit.fail_read(OUTPUT_1, ModbusTimeoutError())

    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    assert entry.runtime_data.last_update_success is True
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get(voltage).state == STATE_UNAVAILABLE
    assert hass.states.get(first).state == STATE_UNAVAILABLE
    assert hass.states.get(second).state == STATE_UNAVAILABLE

    n4dac02_unit.fail_read(OUTPUT_1, None)
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    assert hass.states.get(voltage).state == "5.0"
    assert hass.states.get(first).state == "1000.0"


async def test_three_failed_polls_make_the_entry_unavailable(
    hass: HomeAssistant,
    n4dac02_entry: MockConfigEntry,
    n4dac02_unit: MockModbusUnit,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Three consecutive failures are an outage; success restores the numbers."""
    entry = await _setup(hass, n4dac02_entry)
    voltage = _entity_id(hass, entry, "output_voltage_out_1")
    n4dac02_unit.fail_requests(ModbusTimeoutError())
    caplog.clear()

    with caplog.at_level(logging.WARNING):
        for _ in range(3):
            await entry.runtime_data.async_refresh()
            await hass.async_block_till_done()

    assert entry.runtime_data.last_update_success is False
    assert hass.states.get(voltage).state == STATE_UNAVAILABLE
    warnings = [record for record in caplog.records if "marking unavailable" in record.getMessage()]
    assert len(warnings) == 1

    n4dac02_unit.fail_requests(None)
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(voltage).state == "5.0"


async def test_a_silent_module_at_setup_is_not_ready(
    hass: HomeAssistant, n4dac02_entry: MockConfigEntry
) -> None:
    """The first output poll proves the link, so silence keeps the entry in retry."""
    unit = MockModbusConnection().for_unit(1)
    unit.fail_requests(ModbusTimeoutError())
    n4dac02_entry.add_to_hass(hass)

    with patch(SETUP_UNIT, return_value=unit):
        assert not await hass.config_entries.async_setup(n4dac02_entry.entry_id)
        await hass.async_block_till_done()

    assert n4dac02_entry.state is ConfigEntryState.SETUP_RETRY


async def test_a_voltage_write_is_confirmed(
    hass: HomeAssistant,
    n4dac02_entry: MockConfigEntry,
    n4dac02_unit: MockModbusUnit,
) -> None:
    """One write goes to the channel's word, is read back, and leaves O2 alone."""
    entry = await _setup(hass, n4dac02_entry)
    entity_id = _entity_id(hass, entry, "output_voltage_out_1")
    writes: list[Any] = []
    n4dac02_unit.on_write(writes.append)

    await _set(hass, entity_id, 4.0)

    assert [(event.address, event.values, event.function_code) for event in writes] == [
        (OUTPUT_1, [400], 6),
    ]
    assert n4dac02_unit.holding[OUTPUT_1] == 400
    assert hass.states.get(entity_id).state == "4.0"
    assert hass.states.get(_entity_id(hass, entry, "output_voltage_out_2")).state == "10.0"


async def test_a_voltage_between_scale_steps_is_rounded(
    hass: HomeAssistant,
    n4dac02_entry: MockConfigEntry,
    n4dac02_unit: MockModbusUnit,
) -> None:
    """A value between 0.01 V counts is rounded to the nearest count, ties down."""
    entry = await _setup(hass, n4dac02_entry)
    entity_id = _entity_id(hass, entry, "output_voltage_out_1")

    await _set(hass, entity_id, 5.005)

    assert n4dac02_unit.holding[OUTPUT_1] == 500
    assert hass.states.get(entity_id).state == "5.0"


@pytest.mark.parametrize(
    "volts",
    [
        pytest.param(0.04, id="below"),
        pytest.param(5.41, id="above"),
    ],
)
async def test_a_voltage_outside_the_profile_is_refused_by_the_form(
    hass: HomeAssistant,
    n4dac02_entry: MockConfigEntry,
    n4dac02_unit: MockModbusUnit,
    volts: float,
) -> None:
    """The form rejects values outside the accepted profile range before a write."""
    entry = await _setup(hass, n4dac02_entry)
    entity_id = _entity_id(hass, entry, "output_voltage_out_1")
    writes: list[Any] = []
    n4dac02_unit.on_write(writes.append)

    with pytest.raises(ServiceValidationError):
        await _set(hass, entity_id, volts)

    assert writes == []


async def test_a_voltage_value_not_stored_is_reported(
    hass: HomeAssistant,
    n4dac02_entry: MockConfigEntry,
    n4dac02_unit: MockModbusUnit,
) -> None:
    """A read-back mismatch reports both raw words and shows the stored setpoint."""
    entry = await _setup(hass, n4dac02_entry)
    entity_id = _entity_id(hass, entry, "output_voltage_out_1")

    with (
        patch.object(n4dac02_unit, "write_register", new_callable=AsyncMock),
        pytest.raises(HomeAssistantError) as error,
    ):
        await _set(hass, entity_id, 4.0)

    assert error.value.translation_key == "not_stored"
    assert error.value.translation_placeholders == {"requested": "400", "stored": "500"}
    assert hass.states.get(entity_id).state == "5.0"


@pytest.mark.parametrize(
    ("failure", "key"),
    [
        pytest.param(ModbusTimeoutError(), "no_answer", id="no-answer"),
        pytest.param(
            ModbusExceptionError(3, "illegal data value"), "device_rejected", id="refused"
        ),
    ],
)
async def test_voltage_write_errors_are_translated(
    hass: HomeAssistant,
    n4dac02_entry: MockConfigEntry,
    n4dac02_unit: MockModbusUnit,
    failure: Exception,
    key: str,
) -> None:
    """A lost frame and a device refusal read differently to the user."""
    entry = await _setup(hass, n4dac02_entry)
    entity_id = _entity_id(hass, entry, "output_voltage_out_1")
    n4dac02_unit.fail_write(OUTPUT_1, failure)

    with pytest.raises(HomeAssistantError) as error:
        await _set(hass, entity_id, 4.0)

    assert error.value.translation_key == key


async def test_a_coefficient_write_is_confirmed(
    hass: HomeAssistant,
    n4dac02_entry: MockConfigEntry,
    n4dac02_unit: MockModbusUnit,
) -> None:
    """The coefficient is one word, confirmed by reading, and leaves the voltage alone."""
    entry = await _setup(hass, n4dac02_entry)
    first, _second = await _enable_coefficients(hass, entry)
    voltage = _entity_id(hass, entry, "output_voltage_out_1")
    writes: list[Any] = []
    n4dac02_unit.on_write(writes.append)

    await _set(hass, first, 2000)

    assert [(event.address, event.values, event.function_code) for event in writes] == [
        (COEFFICIENT_1, [2000], 6),
    ]
    assert n4dac02_unit.holding[COEFFICIENT_1] == 2000
    assert hass.states.get(first).state == "2000.0"
    assert hass.states.get(voltage).state == "5.0"


@pytest.mark.parametrize(
    "value",
    [
        pytest.param(-1, id="below"),
        pytest.param(65536, id="above"),
    ],
)
async def test_a_coefficient_outside_the_word_range_is_refused_by_the_form(
    hass: HomeAssistant,
    n4dac02_entry: MockConfigEntry,
    n4dac02_unit: MockModbusUnit,
    value: int,
) -> None:
    """The form enforces the coefficient's 16-bit range before a write."""
    entry = await _setup(hass, n4dac02_entry)
    first, _second = await _enable_coefficients(hass, entry)
    writes: list[Any] = []
    n4dac02_unit.on_write(writes.append)

    with pytest.raises(ServiceValidationError):
        await _set(hass, first, value)

    assert writes == []


async def test_a_coefficient_value_not_stored_is_reported(
    hass: HomeAssistant,
    n4dac02_entry: MockConfigEntry,
    n4dac02_unit: MockModbusUnit,
) -> None:
    """A coefficient mismatch reports both words and shows the confirmed value."""
    entry = await _setup(hass, n4dac02_entry)
    first, _second = await _enable_coefficients(hass, entry)

    with (
        patch.object(n4dac02_unit, "write_register", new_callable=AsyncMock),
        pytest.raises(HomeAssistantError) as error,
    ):
        await _set(hass, first, 2000)

    assert error.value.translation_key == "not_stored"
    assert error.value.translation_placeholders == {"requested": "2000", "stored": "1000"}
    assert hass.states.get(first).state == "1000.0"


async def test_coefficient_write_timeout_is_translated(
    hass: HomeAssistant,
    n4dac02_entry: MockConfigEntry,
    n4dac02_unit: MockModbusUnit,
) -> None:
    """A coefficient write with no answer is a link problem."""
    entry = await _setup(hass, n4dac02_entry)
    first, _second = await _enable_coefficients(hass, entry)
    n4dac02_unit.fail_write(COEFFICIENT_1, ModbusTimeoutError())

    with pytest.raises(HomeAssistantError) as error:
        await _set(hass, first, 2000)

    assert error.value.translation_key == "no_answer"


async def test_coefficient_change_does_not_change_the_voltage_number(
    hass: HomeAssistant,
    n4dac02_entry: MockConfigEntry,
    n4dac02_unit: MockModbusUnit,
) -> None:
    """The voltage number remains the stored setpoint; there is no measurement sensor."""
    entry = await _setup(hass, n4dac02_entry)
    first, _second = await _enable_coefficients(hass, entry)
    n4dac02_unit.holding[OUTPUT_1] = 200
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    voltage = _entity_id(hass, entry, "output_voltage_out_1")
    assert hass.states.get(voltage).state == "2.0"

    await _set(hass, first, 2000)

    assert hass.states.get(first).state == "2000.0"
    assert hass.states.get(voltage).state == "2.0"
    assert (
        er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_output_voltage")
        is None
    )


async def test_a_power_cycle_keeps_the_stored_values_without_writes(
    hass: HomeAssistant,
    n4dac02_entry: MockConfigEntry,
    n4dac02_unit: MockModbusUnit,
) -> None:
    """The device keeps setpoints and coefficients; the integration only reads them."""
    entry = await _setup(hass, n4dac02_entry)
    first, second = await _enable_coefficients(hass, entry)
    n4dac02_unit.holding.update(
        {OUTPUT_1: 123, OUTPUT_2: 456, COEFFICIENT_1: 1010, COEFFICIENT_2: 990}
    )
    writes: list[Any] = []
    n4dac02_unit.on_write(writes.append)

    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    assert hass.states.get(_entity_id(hass, entry, "output_voltage_out_1")).state == "1.23"
    assert hass.states.get(_entity_id(hass, entry, "output_voltage_out_2")).state == "4.56"
    assert hass.states.get(first).state == "1010.0"
    assert hass.states.get(second).state == "990.0"
    assert writes == []


async def test_a_reload_reads_the_device_without_restoring_saved_values(
    hass: HomeAssistant,
    n4dac02_entry: MockConfigEntry,
    n4dac02_unit: MockModbusUnit,
) -> None:
    """A Home Assistant reload never writes the last value back to the device."""
    entry = await _setup(hass, n4dac02_entry)
    voltage = _entity_id(hass, entry, "output_voltage_out_1")
    await _set(hass, voltage, 2.0)
    writes: list[Any] = []
    n4dac02_unit.on_write(writes.append)

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get(voltage).state == "2.0"
    assert writes == []


async def test_diagnostics_are_snapshotted(
    hass: HomeAssistant,
    n4dac02_entry: MockConfigEntry,
    n4dac02_unit: MockModbusUnit,
    snapshot: Any,
) -> None:
    """The diagnostic file contains the two output windows and the settings window."""
    entry = await _setup(hass, n4dac02_entry)

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    diagnostics.pop("versions")

    assert diagnostics["family"] == FAMILY
    assert diagnostics["model"] == MODEL
    assert diagnostics["settings"] == {
        "address": 1,
        "baudrate": 9600,
        "message_spacing_ms": 0,
    }
    for absent in ("product_id", "parity", "return_time_ms"):
        assert absent not in diagnostics["settings"]
    assert "state" not in diagnostics
    assert diagnostics["raw"]["holding"] == {
        OUTPUT_1: 500,
        OUTPUT_2: 1000,
        COEFFICIENT_1: 1000,
        COEFFICIENT_2: 1000,
        ADDRESS_REGISTER: 1,
        SPEED_REGISTER: 3,
    }
    assert diagnostics == snapshot
