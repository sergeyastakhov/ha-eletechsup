"""N43VD04: four voltage sensors, no state block and the marking-based model step."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Any
from unittest.mock import AsyncMock, patch

import pytest
from eletechsup_modbus_library import family_for
from homeassistant import config_entries, data_entry_flow
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_PORT, STATE_UNAVAILABLE
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from modbus_connection import ModbusTimeoutError
from modbus_connection.mock import MockModbusConnection
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.eletechsup.const import (
    CONF_BAUDRATE,
    CONF_FAMILY,
    CONF_MODEL,
    CONF_TYPE,
    CONF_UNIT_ID,
    CONF_VARIANT,
    DOMAIN,
    TYPE_TCP,
)
from custom_components.eletechsup.diagnostics import async_get_config_entry_diagnostics
from custom_components.eletechsup.helpers import async_check_family
from custom_components.eletechsup.services import SERVICE_SEND_DIGITAL_OUTPUT_COMMAND

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from modbus_connection.mock import MockModbusUnit

SETUP_UNIT = "custom_components.eletechsup.async_get_unit"
CHECK_FAMILY = "custom_components.eletechsup.config_flow.async_check_family"
TEMPORARY_UNIT = "custom_components.eletechsup.helpers.async_get_temporary_unit"
MODEL = "N43VD04 10 V"


@pytest.fixture
def n43_unit() -> MockModbusUnit:
    """A unit holding one N43VD04 with four voltages and its settings."""
    unit = MockModbusConnection().for_unit(1)
    unit.holding.update(
        {
            0x0000: 498,
            0x0001: 499,
            0x0002: 500,
            0x0003: 497,
            0x0070: 1000,
            0x0071: 1000,
            0x0072: 1000,
            0x0073: 1000,
            0x00FB: 0,
            0x00FC: 0,
            0x00FD: 1,
            0x00FE: 3,
        }
    )
    return unit


@pytest.fixture
def n43_entry() -> MockConfigEntry:
    """An entry of the voltage-only family."""
    return MockConfigEntry(
        domain=DOMAIN,
        title=f"{MODEL} (192.168.1.50:502 #1)",
        data={
            CONF_TYPE: TYPE_TCP,
            CONF_FAMILY: "n43vd04",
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


def _entity_id(hass: HomeAssistant, entry: MockConfigEntry, platform: str, key: str) -> str | None:
    """Look one entity up by its stable unique id."""
    return er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"{entry.entry_id}_{key}")


def _options(schema: Any, key: str) -> list[str]:
    """The choices a select field offers, also when wrapped in ``All``."""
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


async def test_four_voltage_sensors(
    hass: HomeAssistant, n43_entry: MockConfigEntry, n43_unit: MockModbusUnit
) -> None:
    """Four V sensors, with the units and the nominal 10 V limit."""
    await _setup(hass, n43_entry, n43_unit)

    expected = {
        "analog_voltage_1": ("4.98", 498),
        "analog_voltage_2": ("4.99", 499),
        "analog_voltage_3": ("5.0", 500),
        "analog_voltage_4": ("4.97", 497),
    }
    for key, (value, _raw) in expected.items():
        entity_id = _entity_id(hass, n43_entry, "sensor", key)
        assert entity_id is not None
        state = hass.states.get(entity_id)
        assert state is not None
        assert float(state.state) == pytest.approx(float(value))
        assert state.attributes["unit_of_measurement"] == "V"
        assert state.attributes["device_class"] == "voltage"
        assert state.attributes["state_class"] == "measurement"
        assert state.attributes["nominal_max"] == 10.0
        assert state.attributes["out_of_range"] is False

    registry = er.async_get(hass)
    entities = registry.entities.get_entries_for_config_entry_id(n43_entry.entry_id)
    assert not [item for item in entities if item.domain in ("switch", "binary_sensor")]
    assert _entity_id(hass, n43_entry, "sensor", "product_id") is None
    assert _entity_id(hass, n43_entry, "sensor", "parity") is None
    assert _entity_id(hass, n43_entry, "sensor", "auto_report") is None
    assert _entity_id(hass, n43_entry, "sensor", "bus_address") is not None
    assert _entity_id(hass, n43_entry, "sensor", "baudrate") is not None


async def test_value_above_nominal_is_not_clamped(
    hass: HomeAssistant, n43_entry: MockConfigEntry, n43_unit: MockModbusUnit
) -> None:
    """13.22 V is shown with out_of_range, not replaced by 10 V."""
    n43_unit.holding[0x0000] = 1322
    await _setup(hass, n43_entry, n43_unit)

    entity_id = _entity_id(hass, n43_entry, "sensor", "analog_voltage_1")
    assert entity_id is not None
    state = hass.states.get(entity_id)
    assert float(state.state) == pytest.approx(13.22)
    assert state.attributes["out_of_range"] is True


async def test_reverse_polarity_is_shown_as_positive(
    hass: HomeAssistant, n43_entry: MockConfigEntry, n43_unit: MockModbusUnit
) -> None:
    """The unsigned word is not turned into a negative value."""
    n43_unit.holding[0x0000] = 1228
    await _setup(hass, n43_entry, n43_unit)

    entity_id = _entity_id(hass, n43_entry, "sensor", "analog_voltage_1")
    assert entity_id is not None
    state = hass.states.get(entity_id)
    assert float(state.state) == pytest.approx(12.28)
    assert state.attributes["out_of_range"] is True


async def test_correction_numbers_are_per_channel(
    hass: HomeAssistant, n43_entry: MockConfigEntry, n43_unit: MockModbusUnit
) -> None:
    """Four readable coefficients are configuration numbers, disabled by default."""
    await _setup(hass, n43_entry, n43_unit)
    registry = er.async_get(hass)
    numbers = [
        item
        for item in registry.entities.get_entries_for_config_entry_id(n43_entry.entry_id)
        if item.domain == "number"
        and item.unique_id.startswith(f"{n43_entry.entry_id}_correction_")
    ]
    assert len(numbers) == 4
    assert all(item.disabled_by is not None for item in numbers)

    entity_id = _entity_id(hass, n43_entry, "number", "correction_voltage_1")
    assert entity_id is not None
    registry.async_update_entity(entity_id, disabled_by=None)
    with patch(SETUP_UNIT, return_value=n43_unit):
        assert await hass.config_entries.async_reload(n43_entry.entry_id)
        await hass.async_block_till_done()

    await hass.services.async_call(
        "number", "set_value", {"entity_id": entity_id, "value": 1250}, blocking=True
    )
    await hass.async_block_till_done()

    assert n43_unit.holding[0x0070] == 1250
    assert float(hass.states.get(entity_id).state) == pytest.approx(1250.0)


async def test_diagnostics_are_minimal(
    hass: HomeAssistant, n43_entry: MockConfigEntry, n43_unit: MockModbusUnit
) -> None:
    """Diagnostics show address, speed and raw registers but no absent fields."""
    await _setup(hass, n43_entry, n43_unit)

    diagnostics = await async_get_config_entry_diagnostics(hass, n43_entry)

    assert diagnostics["family"] == "n43vd04"
    assert diagnostics["model"] == MODEL
    assert set(diagnostics["settings"]) == {"bus_address", "baudrate", "return_time_ms"}
    assert "state" not in diagnostics
    assert diagnostics["raw"]["holding"][0x0000] == 498


async def test_bus_settings_have_address_and_speed_but_no_parity(
    hass: HomeAssistant, n43_entry: MockConfigEntry, n43_unit: MockModbusUnit
) -> None:
    """The options form shows address and speed; address alone is immediate."""
    await _setup(hass, n43_entry, n43_unit)
    result = await hass.config_entries.options.async_init(n43_entry.entry_id)

    assert result["step_id"] == "init"
    fields = list(result["data_schema"].schema)
    assert CONF_BAUDRATE in fields
    assert CONF_UNIT_ID in fields
    assert "parity" not in fields

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_BAUDRATE: "9600", CONF_UNIT_ID: 2}
    )
    assert result["step_id"] == "confirm_immediate"
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"confirm": True})
    await hass.async_block_till_done()

    assert result["type"] is data_entry_flow.FlowResultType.CREATE_ENTRY
    assert n43_unit.holding[0x00FD] == 2
    assert n43_unit.holding[0x00FE] == 3


async def test_bus_settings_mixed_warning(
    hass: HomeAssistant, n43_entry: MockConfigEntry, n43_unit: MockModbusUnit
) -> None:
    """Changing address and speed together uses the mixed warning."""
    await _setup(hass, n43_entry, n43_unit)
    result = await hass.config_entries.options.async_init(n43_entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_BAUDRATE: "19200", CONF_UNIT_ID: 2}
    )

    assert result["step_id"] == "confirm_mixed"
    assert n43_unit.holding[0x00FD] == 1


async def test_analog_poll_is_the_liveness_check(
    hass: HomeAssistant, n43_entry: MockConfigEntry, n43_unit: MockModbusUnit
) -> None:
    """One failed poll hides sensors; three make the entry unavailable; success restores."""
    await _setup(hass, n43_entry, n43_unit)
    sensor = _entity_id(hass, n43_entry, "sensor", "analog_voltage_1")
    assert sensor is not None

    n43_unit.fail_read(0x0000, ModbusTimeoutError("timeout"))
    await n43_entry.runtime_data.async_refresh()
    await n43_entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert n43_entry.runtime_data.last_update_success is True
    assert hass.states.get(sensor).state == STATE_UNAVAILABLE

    await n43_entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert n43_entry.runtime_data.last_update_success is False
    assert hass.states.get(sensor).state == STATE_UNAVAILABLE

    n43_unit.fail_read(0x0000, None)
    await n43_entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert n43_entry.runtime_data.last_update_success is True
    assert hass.states.get(sensor).state == "4.98"


async def test_setup_is_not_ready_when_the_module_is_silent(
    hass: HomeAssistant, n43_entry: MockConfigEntry, n43_unit: MockModbusUnit
) -> None:
    """The first analog poll is the setup check."""
    n43_unit.fail_read(0x0000, ModbusTimeoutError("timeout"))

    with patch(SETUP_UNIT, return_value=n43_unit):
        n43_entry.add_to_hass(hass)
        assert await hass.config_entries.async_setup(n43_entry.entry_id) is False
        await hass.async_block_till_done()

    assert n43_entry.state is ConfigEntryState.SETUP_RETRY


async def test_action_is_refused_for_n43vd04(
    hass: HomeAssistant, n43_entry: MockConfigEntry, n43_unit: MockModbusUnit
) -> None:
    """A voltage-only family rejects the digital-output action before a frame."""
    await _setup(hass, n43_entry, n43_unit)
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, n43_entry.entry_id), n43_entry.entry_id
    )
    assert device is not None

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_SEND_DIGITAL_OUTPUT_COMMAND,
            {"device_id": device.id, "channel": 1, "command": "on"},
            blocking=True,
        )


async def test_config_flow_offers_three_marking_models(hass: HomeAssistant) -> None:
    """N43VD04 has no Product ID, so the model is chosen by its marking."""
    with patch(CHECK_FAMILY, new_callable=AsyncMock):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_FAMILY: "n43vd04", CONF_TYPE: TYPE_TCP}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "192.168.1.50", CONF_PORT: 502, CONF_UNIT_ID: 1},
        )

        assert result["step_id"] == "model_by_marking"
        assert _options(result["data_schema"], CONF_MODEL) == [
            "N43VD04 5 V",
            "N43VD04 10 V",
            "N43VD04 20 V",
        ]
        assert CONF_VARIANT not in list(result["data_schema"].schema)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_MODEL: MODEL}
        )

    assert result["type"] is data_entry_flow.FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_FAMILY] == "n43vd04"
    assert result["data"][CONF_MODEL] == MODEL


async def test_family_check_reads_the_voltage_window(
    hass: HomeAssistant, n43_unit: MockModbusUnit
) -> None:
    """The no-Product-ID check reads the four voltage words."""

    @asynccontextmanager
    async def temporary_unit(*_args: Any, **_kwargs: Any):
        yield n43_unit

    data = {
        CONF_TYPE: TYPE_TCP,
        CONF_HOST: "192.168.1.50",
        CONF_PORT: 502,
        CONF_UNIT_ID: 1,
    }
    with patch(TEMPORARY_UNIT, side_effect=temporary_unit):
        await async_check_family(hass, data, family_for("n43vd04"))

    assert [(event.address, event.count) for event in n43_unit.read_events] == [(0x0000, 4)]
