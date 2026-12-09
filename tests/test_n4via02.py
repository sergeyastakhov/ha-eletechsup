"""N4VIA02: four analog channels, no digital state and the marking-based model step."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Any
from unittest.mock import AsyncMock, patch

import pytest
from eletechsup_modbus_library import family_for
from homeassistant import config_entries, data_entry_flow
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import (
    CONF_HOST,
    CONF_PORT,
    STATE_UNAVAILABLE,
)
from homeassistant.helpers import entity_registry as er
from modbus_connection import ModbusTimeoutError
from modbus_connection.mock import MockModbusConnection
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.eletechsup.const import (
    CONF_FAMILY,
    CONF_MODEL,
    CONF_TYPE,
    CONF_UNIT_ID,
    DOMAIN,
    TYPE_TCP,
)
from custom_components.eletechsup.diagnostics import async_get_config_entry_diagnostics
from custom_components.eletechsup.helpers import async_check_family

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from modbus_connection.mock import MockModbusUnit

SETUP_UNIT = "custom_components.eletechsup.async_get_unit"
CHECK_FAMILY = "custom_components.eletechsup.config_flow.async_check_family"
TEMPORARY_UNIT = "custom_components.eletechsup.helpers.async_get_temporary_unit"
MODEL = "N4VIA02 2 A"


@pytest.fixture
def n4via02_unit() -> MockModbusUnit:
    """A unit holding a live 0-2 A module at 1 A on the first channel."""
    unit = MockModbusConnection().for_unit(1)
    unit.holding.update(
        {
            0x0000: 1000,
            0x0001: 500,
            0x0020: 1200,
            0x0021: 2400,
            0x00FA: 0,
            0x00FB: 0,
            0x00FC: 0,
            0x00FD: 1,
            0x00FE: 3,
            0x00FF: 0,
        }
    )
    return unit


@pytest.fixture
def n4via02_entry() -> MockConfigEntry:
    """An entry of the measurement-only family."""
    return MockConfigEntry(
        domain=DOMAIN,
        title=f"{MODEL} (192.168.1.50:502 #1)",
        data={
            CONF_TYPE: TYPE_TCP,
            CONF_FAMILY: "n4via02",
            CONF_HOST: "192.168.1.50",
            CONF_PORT: 502,
            CONF_UNIT_ID: 1,
            CONF_MODEL: MODEL,
        },
        unique_id="tcp:192.168.1.50:502#1",
    )


async def _setup(
    hass: HomeAssistant, entry: MockConfigEntry, unit: MockModbusUnit
) -> MockConfigEntry:
    """Add the entry and set it up against the seeded unit."""
    with patch(SETUP_UNIT, return_value=unit):
        entry.add_to_hass(hass)
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    return entry


def _entity_id(hass: HomeAssistant, entry: MockConfigEntry, key: str) -> str:
    """Look a sensor up by its stable unique id."""
    found = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_{key}")
    assert found is not None
    return found


def _options(schema: Any, key: str) -> list[str]:
    """The choices a select field offers, also when it is wrapped in ``All``."""
    marker = next(marker for marker in schema.schema if marker == key)
    validator = schema.schema[marker]
    for part in [validator, *getattr(validator, "validators", ())]:
        if hasattr(part, "config"):
            return [
                option["value"] if isinstance(option, dict) else option
                for option in part.config["options"]
                if not (isinstance(option, dict) and option["value"] == "")
            ]
    message = f"no select in {validator!r}"
    raise AssertionError(message)


async def test_four_analog_sensors(
    hass: HomeAssistant, n4via02_entry: MockConfigEntry, n4via02_unit: MockModbusUnit
) -> None:
    """Two currents and two voltages, with the units and limits of the profile."""
    await _setup(hass, n4via02_entry, n4via02_unit)

    expected = {
        "analog_current_1": ("1000.0", "mA", "current", 2000.0),
        "analog_current_2": ("500.0", "mA", "current", 2000.0),
        "analog_voltage_1": ("12.0", "V", "voltage", 30.0),
        "analog_voltage_2": ("24.0", "V", "voltage", 30.0),
    }
    for key, (value, unit, device_class, maximum) in expected.items():
        state = hass.states.get(_entity_id(hass, n4via02_entry, key))
        assert state is not None
        assert float(state.state) == pytest.approx(float(value))
        assert state.attributes["unit_of_measurement"] == unit
        assert state.attributes["device_class"] == device_class
        assert state.attributes["state_class"] == "measurement"
        assert state.attributes["nominal_max"] == maximum
        assert state.attributes["out_of_range"] is False


async def test_no_corrections_select_or_product_id(
    hass: HomeAssistant, n4via02_entry: MockConfigEntry, n4via02_unit: MockModbusUnit
) -> None:
    """Write-only calibration gets no number; there is no relation and no Product ID."""
    await _setup(hass, n4via02_entry, n4via02_unit)

    registry = er.async_get(hass)
    numbers = [
        item
        for item in registry.entities.get_entries_for_config_entry_id(n4via02_entry.entry_id)
        if item.domain == "number"
    ]
    selectors = [
        item
        for item in registry.entities.get_entries_for_config_entry_id(n4via02_entry.entry_id)
        if item.domain == "select"
    ]
    sensors = [
        item
        for item in registry.entities.get_entries_for_config_entry_id(n4via02_entry.entry_id)
        if item.domain == "sensor"
    ]

    assert [item.unique_id for item in numbers] == [f"{n4via02_entry.entry_id}_return_time"]
    assert selectors == []
    assert f"{n4via02_entry.entry_id}_product_id" not in {item.unique_id for item in sensors}
    assert f"{n4via02_entry.entry_id}_auto_report" in {item.unique_id for item in sensors}


async def test_return_time_is_a_number(
    hass: HomeAssistant, n4via02_entry: MockConfigEntry, n4via02_unit: MockModbusUnit
) -> None:
    """The answer delay is written to the settings block and confirmed by a read-back."""
    await _setup(hass, n4via02_entry, n4via02_unit)
    entity_id = er.async_get(hass).async_get_entity_id(
        "number", DOMAIN, f"{n4via02_entry.entry_id}_return_time"
    )
    assert entity_id is not None
    er.async_get(hass).async_update_entity(entity_id, disabled_by=None)
    with patch(SETUP_UNIT, return_value=n4via02_unit):
        assert await hass.config_entries.async_reload(n4via02_entry.entry_id)
        await hass.async_block_till_done()

    await hass.services.async_call(
        "number", "set_value", {"entity_id": entity_id, "value": 100}, blocking=True
    )
    await hass.async_block_till_done()

    assert n4via02_unit.holding[0x00FC] == 100
    assert float(hass.states.get(entity_id).state) == pytest.approx(100.0)


async def test_analog_poll_is_the_liveness_check(
    hass: HomeAssistant, n4via02_entry: MockConfigEntry, n4via02_unit: MockModbusUnit
) -> None:
    """Three failed analog polls make the entry unavailable; a successful one restores it."""
    await _setup(hass, n4via02_entry, n4via02_unit)
    sensor = _entity_id(hass, n4via02_entry, "analog_current_1")

    n4via02_unit.fail_read(0x0000, ModbusTimeoutError("timeout"))
    n4via02_unit.fail_read(0x0020, ModbusTimeoutError("timeout"))

    await n4via02_entry.runtime_data.async_refresh()
    await n4via02_entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert n4via02_entry.runtime_data.last_update_success is True
    assert hass.states.get(sensor).state == STATE_UNAVAILABLE

    await n4via02_entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert n4via02_entry.runtime_data.last_update_success is False
    assert hass.states.get(sensor).state == STATE_UNAVAILABLE

    n4via02_unit.fail_read(0x0000, None)
    n4via02_unit.fail_read(0x0020, None)
    await n4via02_entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert n4via02_entry.runtime_data.last_update_success is True
    assert hass.states.get(sensor).state == "1000.0"


async def test_setup_is_not_ready_when_the_module_is_silent(
    hass: HomeAssistant, n4via02_entry: MockConfigEntry, n4via02_unit: MockModbusUnit
) -> None:
    """The first poll proves the analog block; a silent module is retried, not loaded."""
    n4via02_unit.fail_read(0x0000, ModbusTimeoutError("timeout"))
    n4via02_unit.fail_read(0x0020, ModbusTimeoutError("timeout"))

    with patch(SETUP_UNIT, return_value=n4via02_unit):
        n4via02_entry.add_to_hass(hass)
        assert await hass.config_entries.async_setup(n4via02_entry.entry_id) is False
        await hass.async_block_till_done()

    assert n4via02_entry.state is ConfigEntryState.SETUP_RETRY


async def test_config_flow_offers_the_three_marking_models(hass: HomeAssistant) -> None:
    """N4VIA02 has no Product ID, so the model is chosen by its marking."""
    with patch(CHECK_FAMILY, new_callable=AsyncMock):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_FAMILY: "n4via02", CONF_TYPE: TYPE_TCP}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "192.168.1.50", CONF_PORT: 502, CONF_UNIT_ID: 1},
        )

        assert result["step_id"] == "model_by_marking"
        assert _options(result["data_schema"], CONF_MODEL) == [
            "N4VIA02 1 A",
            "N4VIA02 2 A",
            "N4VIA02 5 A",
        ]

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_MODEL: MODEL}
        )

    assert result["type"] is data_entry_flow.FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_FAMILY] == "n4via02"
    assert result["data"][CONF_MODEL] == MODEL


async def test_family_check_reads_the_analog_block(
    hass: HomeAssistant, n4via02_unit: MockModbusUnit
) -> None:
    """The no-Product-ID check proves the family by reading its two measurement windows."""

    @asynccontextmanager
    async def temporary_unit(*_args: Any, **_kwargs: Any):
        yield n4via02_unit

    data = {
        CONF_TYPE: TYPE_TCP,
        CONF_HOST: "192.168.1.50",
        CONF_PORT: 502,
        CONF_UNIT_ID: 1,
    }
    with patch(TEMPORARY_UNIT, side_effect=temporary_unit):
        await async_check_family(hass, data, family_for("n4via02"))

    assert [(event.address, event.count) for event in n4via02_unit.read_events] == [
        (0x0000, 2),
        (0x0020, 2),
    ]


async def test_diagnostics_are_snapshotted(
    hass: HomeAssistant,
    n4via02_entry: MockConfigEntry,
    n4via02_unit: MockModbusUnit,
    snapshot: Any,
) -> None:
    """The shape of the diagnostics file is the contract with support."""
    await _setup(hass, n4via02_entry, n4via02_unit)

    diagnostics = await async_get_config_entry_diagnostics(hass, n4via02_entry)
    diagnostics.pop("versions")

    assert diagnostics == snapshot


async def test_diagnostics_of_a_measurement_only_module(
    hass: HomeAssistant, n4via02_entry: MockConfigEntry, n4via02_unit: MockModbusUnit
) -> None:
    """Diagnostics carry the profile, the settings and the analog dump without a Product ID."""
    await _setup(hass, n4via02_entry, n4via02_unit)

    diagnostics = await async_get_config_entry_diagnostics(hass, n4via02_entry)

    assert diagnostics["family"] == "n4via02"
    assert diagnostics["model"] == MODEL
    assert diagnostics["settings"]["product_id"] is None
    assert diagnostics["state"] == {"outputs_mask": None, "inputs_mask": None}
    assert diagnostics["raw"]["holding"][0x0000] == 1000
    assert diagnostics["raw"]["holding"][0x0020] == 1200
