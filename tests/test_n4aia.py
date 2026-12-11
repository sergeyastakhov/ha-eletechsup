"""N4AIA: analog-only entities, Product ID models and bus settings."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant import config_entries, data_entry_flow
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import (
    CONF_HOST,
    CONF_PORT,
    STATE_UNAVAILABLE,
)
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
    CONF_PARITY,
    CONF_TYPE,
    CONF_UNIT_ID,
    CONF_VARIANT,
    DOMAIN,
    TYPE_TCP,
)
from custom_components.eletechsup.diagnostics import async_get_config_entry_diagnostics
from custom_components.eletechsup.services import SERVICE_SEND_DIGITAL_OUTPUT_COMMAND

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from modbus_connection.mock import MockModbusUnit

SETUP_UNIT = "custom_components.eletechsup.async_get_unit"
READ_PRODUCT_ID = "custom_components.eletechsup.config_flow.async_read_product_id"
MODEL = "N4AIA08"


@pytest.fixture
def n4aia_unit() -> MockModbusUnit:
    """A unit holding one N4AIA08 with eight currents and its settings."""
    unit = MockModbusConnection().for_unit(1)
    for offset, value in enumerate((100, 200, 300, 400, 500, 600, 700, 800)):
        unit.input[offset] = value
    unit.holding.update(
        {
            0x00C0: 1000,
            0x00C1: 1000,
            0x00C2: 1000,
            0x00C3: 1000,
            0x00C4: 1000,
            0x00C5: 1000,
            0x00C6: 1000,
            0x00C7: 1000,
            0x00F6: 0,
            0x00F7: 2508,
            0x00FB: 0,
            0x00FC: 0,
            0x00FD: 1,
            0x00FE: 3,
            0x00FF: 0,
        }
    )
    return unit


def _entry(model: str, unit_id: int = 1) -> MockConfigEntry:
    """An entry for one N4AIA model."""
    return MockConfigEntry(
        domain=DOMAIN,
        title=f"{model} (192.168.1.50:502 #{unit_id})",
        data={
            CONF_TYPE: TYPE_TCP,
            CONF_FAMILY: "n4aia",
            CONF_HOST: "192.168.1.50",
            CONF_PORT: 502,
            CONF_UNIT_ID: unit_id,
            CONF_MODEL: model,
        },
        unique_id=f"tcp:192.168.1.50:502#{unit_id}",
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
    """The choices a select field offers, including a wrapped validator."""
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


async def test_eight_current_sensors(hass: HomeAssistant, n4aia_unit: MockModbusUnit) -> None:
    """N4AIA08 has eight current sensors and no digital entities."""
    entry = await _setup(hass, _entry(MODEL), n4aia_unit)

    expected = {f"analog_current_{number}": float(number * 100) for number in range(1, 9)}
    for key, value in expected.items():
        entity_id = _entity_id(hass, entry, "sensor", key)
        assert entity_id is not None
        state = hass.states.get(entity_id)
        assert state is not None
        assert float(state.state) == pytest.approx(value / 100)
        assert state.attributes["unit_of_measurement"] == "mA"
        assert state.attributes["device_class"] == "current"
        assert state.attributes["state_class"] == "measurement"
        assert state.attributes["nominal_max"] == 20.0
        assert state.attributes["out_of_range"] is False

    registry = er.async_get(hass)
    entities = registry.entities.get_entries_for_config_entry_id(entry.entry_id)
    assert not [item for item in entities if item.domain in ("switch", "binary_sensor")]
    assert _entity_id(hass, entry, "sensor", "product_id") is not None
    assert _entity_id(hass, entry, "sensor", "auto_report") is not None
    assert _entity_id(hass, entry, "select", "relation") is None


@pytest.mark.parametrize(
    ("model", "currents", "voltages"),
    [("N4AIA08", 8, 0), ("N4AIB16", 15, 1), ("N4AIC24", 22, 2)],
)
async def test_entity_counts_follow_the_profile(
    hass: HomeAssistant, model: str, currents: int, voltages: int
) -> None:
    """The profile decides how many current and voltage sensors exist."""
    unit = MockModbusConnection().for_unit(1)
    unit.holding.update(
        {
            0x00F6: 0,
            0x00F7: {"N4AIA08": 2508, "N4AIB16": 2516, "N4AIC24": 2524}[model],
            0x00FB: 0,
            0x00FC: 0,
            0x00FD: 1,
            0x00FE: 3,
            0x00FF: 0,
        }
    )
    entry = await _setup(hass, _entry(model), unit)

    registry = er.async_get(hass)
    sensors = [
        item
        for item in registry.entities.get_entries_for_config_entry_id(entry.entry_id)
        if item.domain == "sensor"
    ]
    assert len([item for item in sensors if "_analog_current_" in item.unique_id]) == currents
    assert len([item for item in sensors if "_analog_voltage_" in item.unique_id]) == voltages
    if voltages:
        assert _entity_id(hass, entry, "sensor", "analog_voltage_1") is not None
    if voltages == 2:
        assert _entity_id(hass, entry, "sensor", "analog_voltage_2") is not None


async def test_correction_numbers_are_per_channel(
    hass: HomeAssistant, n4aia_unit: MockModbusUnit
) -> None:
    """Eight readable coefficients are numbers and one writes back to I1."""
    entry = await _setup(hass, _entry(MODEL), n4aia_unit)
    registry = er.async_get(hass)
    numbers = [
        item
        for item in registry.entities.get_entries_for_config_entry_id(entry.entry_id)
        if item.domain == "number" and item.unique_id.startswith(f"{entry.entry_id}_correction_")
    ]
    assert len(numbers) == 8
    assert all(item.disabled_by is not None for item in numbers)

    entity_id = _entity_id(hass, entry, "number", "correction_current_1")
    assert entity_id is not None
    registry.async_update_entity(entity_id, disabled_by=None)
    with patch(SETUP_UNIT, return_value=n4aia_unit):
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()

    await hass.services.async_call(
        "number", "set_value", {"entity_id": entity_id, "value": 1250}, blocking=True
    )
    await hass.async_block_till_done()

    assert n4aia_unit.holding[0x00C0] == 1250
    assert float(hass.states.get(entity_id).state) == pytest.approx(1250.0)


async def test_diagnostics_include_product_and_input(
    hass: HomeAssistant, n4aia_unit: MockModbusUnit
) -> None:
    """Diagnostics show the profile, Product ID and the FC04 dump."""
    entry = await _setup(hass, _entry(MODEL), n4aia_unit)

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)

    assert diagnostics["family"] == "n4aia"
    assert diagnostics["model"] == MODEL
    assert diagnostics["settings"]["product_id"] == 2508
    assert "auto_report_ai_seconds" not in diagnostics["settings"]
    assert diagnostics["raw"]["input"][0x0000] == 100
    assert "state" not in diagnostics


async def test_bus_settings_show_address_speed_and_parity(
    hass: HomeAssistant, n4aia_unit: MockModbusUnit
) -> None:
    """All three link fields are editable; address applies immediately."""
    entry = await _setup(hass, _entry(MODEL), n4aia_unit)
    result = await hass.config_entries.options.async_init(entry.entry_id)

    assert result["step_id"] == "init"
    fields = list(result["data_schema"].schema)
    assert CONF_BAUDRATE in fields
    assert CONF_PARITY in fields
    assert CONF_UNIT_ID in fields

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_BAUDRATE: "19200", CONF_PARITY: "E", CONF_UNIT_ID: 2},
    )
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"confirm": True})
    await hass.async_block_till_done()

    assert result["type"] is data_entry_flow.FlowResultType.CREATE_ENTRY
    assert n4aia_unit.holding[0x00FE] == 4
    assert n4aia_unit.holding[0x00FF] == 1
    assert n4aia_unit.holding[0x00FD] == 2


async def test_analog_poll_is_the_liveness_check(
    hass: HomeAssistant, n4aia_unit: MockModbusUnit
) -> None:
    """Three failed FC04 polls make the entry unavailable; success restores it."""
    entry = await _setup(hass, _entry(MODEL), n4aia_unit)
    sensor = _entity_id(hass, entry, "sensor", "analog_current_1")
    assert sensor is not None

    n4aia_unit.fail_read(0x0000, ModbusTimeoutError("timeout"), register_type="input")
    await entry.runtime_data.async_refresh()
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert entry.runtime_data.last_update_success is True
    assert hass.states.get(sensor).state == STATE_UNAVAILABLE

    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert entry.runtime_data.last_update_success is False
    assert hass.states.get(sensor).state == STATE_UNAVAILABLE

    n4aia_unit.fail_read(0x0000, None, register_type="input")
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert entry.runtime_data.last_update_success is True
    assert hass.states.get(sensor).state == "1.0"


async def test_setup_is_not_ready_when_the_module_is_silent(
    hass: HomeAssistant, n4aia_unit: MockModbusUnit
) -> None:
    """The first analog poll is the setup check."""
    entry = _entry(MODEL)
    n4aia_unit.fail_read(0x0000, ModbusTimeoutError("timeout"), register_type="input")

    with patch(SETUP_UNIT, return_value=n4aia_unit):
        entry.add_to_hass(hass)
        assert await hass.config_entries.async_setup(entry.entry_id) is False
        await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_action_is_refused_for_n4aia(hass: HomeAssistant, n4aia_unit: MockModbusUnit) -> None:
    """A measurement-only family rejects the digital-output action before a frame."""
    entry = await _setup(hass, _entry(MODEL), n4aia_unit)
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, entry.entry_id), entry.entry_id
    )
    assert device is not None

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_SEND_DIGITAL_OUTPUT_COMMAND,
            {"device_id": device.id, "channel": 1, "command": "on"},
            blocking=True,
        )


async def test_config_flow_uses_product_id_for_the_model(
    hass: HomeAssistant, read_product_id: AsyncMock
) -> None:
    """Known IDs preselect N4AIA08/B16/C24; the user confirms the model."""
    read_product_id.return_value = 2508
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_FAMILY: "n4aia", CONF_TYPE: TYPE_TCP}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "192.168.1.50", CONF_PORT: 502, CONF_UNIT_ID: 1}
    )

    assert result["step_id"] == "model"
    assert result["description_placeholders"]["product_id"] == "2508"
    assert _options(result["data_schema"], CONF_MODEL) == [
        "N4AIA08",
        "N4AIB16",
        "N4AIC24",
    ]
    assert CONF_VARIANT not in list(result["data_schema"].schema)

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_MODEL: MODEL})
    assert result["type"] is data_entry_flow.FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_MODEL] == MODEL


async def test_config_flow_requires_a_model_for_unknown_id(
    hass: HomeAssistant, read_product_id: AsyncMock
) -> None:
    """An unknown Product ID leaves the model empty until the user picks one."""
    read_product_id.return_value = 9999
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_FAMILY: "n4aia", CONF_TYPE: TYPE_TCP}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "192.168.1.50", CONF_PORT: 502, CONF_UNIT_ID: 1}
    )

    with pytest.raises(data_entry_flow.InvalidData):
        await hass.config_entries.flow.async_configure(result["flow_id"], {})

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_MODEL: MODEL})
    assert result["type"] is data_entry_flow.FlowResultType.CREATE_ENTRY
