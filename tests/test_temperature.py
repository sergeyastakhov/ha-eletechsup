"""Temperature readers: PT21A01/PT22B01, PTDNC04, PTA9B01 and its clone."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from unittest.mock import AsyncMock, patch

import pytest
from eletechsup_modbus_library import SettingsBlock, profiles_for_family
from homeassistant.components.repairs import repairs_flow_manager
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import (
    CONF_HOST,
    CONF_PORT,
    STATE_UNAVAILABLE,
    Platform,
)
from homeassistant.data_entry_flow import FlowResultType, InvalidData
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component
from modbus_connection import ModbusExceptionError, ModbusTimeoutError, ReadBlock
from modbus_connection.mock import MockModbusConnection
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.eletechsup.const import (
    CONF_BAUDRATE,
    CONF_CONFIRM,
    CONF_FAMILY,
    CONF_MODEL,
    CONF_PARITY,
    CONF_TYPE,
    CONF_UNIT_ID,
    DOMAIN,
    ISSUE_AUTO_REPORT_ENABLED,
)
from custom_components.eletechsup.diagnostics import async_get_config_entry_diagnostics

if TYPE_CHECKING:
    from collections.abc import Generator

    from homeassistant.core import HomeAssistant
    from modbus_connection.mock import MockModbusUnit

PT21A01 = "pt21a01"
PT21A01_MODEL = "PT21A01 A"
PTDNC04 = "ptdnc04"
PTDNC04_MODEL = "PTDNC04 A"
PTA9B01 = "pta9b01"
PTA9B01_MODEL = "PTA9B01 B"
PTA9B01_CLONE = "pta9b01_clone"

TEMP_REGISTER = 0x0000
RESISTANCE_REGISTER = 0x0020
TEMPERATURE_UNIT_REGISTER = 0x00F9
AUTO_REPORT_REGISTER = 0x00FA
RETURN_TIME_REGISTER = 0x00FC
TIMEOUT_REGISTER = 0x00F3
RESOLUTION_REGISTER = 0x00F5
PARITY_REGISTER = 0x00FF


def _entry(family: str, model: str) -> MockConfigEntry:
    """An entry for one temperature reader behind a TCP gateway."""
    data: dict[str, Any] = {
        CONF_TYPE: "tcp",
        CONF_FAMILY: family,
        CONF_HOST: "192.168.1.50",
        CONF_PORT: 502,
        CONF_UNIT_ID: 1,
        CONF_MODEL: model,
    }
    return MockConfigEntry(
        domain=DOMAIN,
        title=f"{model} (192.168.1.50:502 #1)",
        data=data,
        unique_id="tcp:192.168.1.50:502#1",
    )


@pytest.fixture
def pt21a01_unit() -> MockModbusUnit:
    """A PT21A01 reporting 23.5 °C and 100.1 Ω with factory settings."""
    unit = MockModbusConnection().for_unit(1)
    unit.holding.update(
        {
            TEMP_REGISTER: 235,
            RESISTANCE_REGISTER: 1001,
            TEMPERATURE_UNIT_REGISTER: 0,
            AUTO_REPORT_REGISTER: 0,
            0x00FB: 0,
            RETURN_TIME_REGISTER: 0,
            0x00FD: 1,
            0x00FE: 3,
            PARITY_REGISTER: 0,
        }
    )
    return unit


@pytest.fixture
def ptdnc04_unit() -> MockModbusUnit:
    """A PTDNC04 with four temperatures and four resistances."""
    unit = MockModbusConnection().for_unit(1)
    unit.holding.update(
        {
            TEMP_REGISTER: 235,
            TEMP_REGISTER + 1: 301,
            TEMP_REGISTER + 2: 0xFF38,  # -20.0 °C
            TEMP_REGISTER + 3: 1000,
            RESISTANCE_REGISTER: 1001,
            RESISTANCE_REGISTER + 1: 1102,
            RESISTANCE_REGISTER + 2: 1203,
            RESISTANCE_REGISTER + 3: 1304,
            TIMEOUT_REGISTER: 0,
            RESOLUTION_REGISTER: 0,
            AUTO_REPORT_REGISTER: 0,
            0x00FB: 0,
            RETURN_TIME_REGISTER: 0,
            0x00FD: 1,
            0x00FE: 3,
            PARITY_REGISTER: 0,
        }
    )
    return unit


@pytest.fixture
def pta9b01_unit() -> MockModbusUnit:
    """A PTA9B01: one compact block with temperature, resistance and settings."""
    unit = MockModbusConnection().for_unit(1)
    unit.holding.update(
        {
            0x0000: 235,
            0x0001: 1001,
            0x0002: 1,
            0x0003: 3,
            0x0006: 0,
        }
    )
    return unit


def _entity_id(hass: HomeAssistant, entry: MockConfigEntry, domain: str, key: str) -> str:
    """Look an entity up by its stable unique id."""
    found = er.async_get(hass).async_get_entity_id(domain, DOMAIN, f"{entry.entry_id}_{key}")
    assert found is not None
    return found


SETUP_UNIT = "custom_components.eletechsup.async_get_unit"

#: The unit the patched setup returns; ``_load`` points it at the family's unit.
_UNIT: dict[str, MockModbusUnit] = {}


@pytest.fixture(autouse=True)
def patched_unit() -> Generator[None]:
    """Hand the integration the unit of this test, including on reload."""
    with patch(SETUP_UNIT, side_effect=lambda *args, **kwargs: _UNIT["unit"]):
        yield


async def _load(
    hass: HomeAssistant, entry: MockConfigEntry, unit: MockModbusUnit
) -> MockConfigEntry:
    """Set up the entry on a unit seeded with this family's registers."""
    _UNIT["unit"] = unit
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _entity(hass: HomeAssistant, entity_id: str) -> Any:
    """The entity object behind a state, for properties states do not carry."""
    return hass.data["entity_components"][Platform.SENSOR].get_entity(entity_id)


async def test_pt21a01_has_two_sensors_per_quantity(
    hass: HomeAssistant, pt21a01_unit: MockModbusUnit
) -> None:
    """One enabled temperature sensor in °C and one disabled resistance sensor in Ω."""
    entry = await _load(hass, _entry(PT21A01, PT21A01_MODEL), pt21a01_unit)

    temperature = _entity_id(hass, entry, "sensor", "analog_t")
    resistance = _entity_id(hass, entry, "sensor", "analog_r")
    state = hass.states.get(temperature)
    assert state.state == "23.5"
    assert state.attributes["unit_of_measurement"] == "°C"
    assert state.attributes["device_class"] == "temperature"
    assert state.attributes["state_class"] == "measurement"
    assert state.attributes["friendly_name"] == "PT21A01 A (192.168.1.50:502 #1) Temperature"

    registry = er.async_get(hass)
    assert registry.async_get(temperature).disabled_by is None
    resistance_entry = registry.async_get(resistance)
    assert resistance_entry is not None
    assert resistance_entry.disabled_by is not None
    assert resistance_entry.original_name == "Resistance"


async def test_pt21a01_has_no_relay_or_input_entities(
    hass: HomeAssistant, pt21a01_unit: MockModbusUnit
) -> None:
    """A reader is not an IO module: it must not inherit the relay platforms."""
    entry = await _load(hass, _entry(PT21A01, PT21A01_MODEL), pt21a01_unit)
    domains = {
        item.domain
        for item in er.async_get(hass).entities.get_entries_for_config_entry_id(entry.entry_id)
    }

    assert domains == {"sensor", "select", "number"}


async def test_pt21a01_temperature_follows_the_device_unit(
    hass: HomeAssistant, pt21a01_unit: MockModbusUnit
) -> None:
    """The library decodes in the unit the device is set to; the sensor shows that unit."""
    pt21a01_unit.holding[TEMPERATURE_UNIT_REGISTER] = 1
    pt21a01_unit.holding[TEMP_REGISTER] = 795
    entry = await _load(hass, _entry(PT21A01, PT21A01_MODEL), pt21a01_unit)
    temperature = _entity_id(hass, entry, "sensor", "analog_t")
    unit = _entity_id(hass, entry, "select", "temperature_unit")

    assert _entity(hass, temperature).native_value == 79.5
    assert _entity(hass, temperature).native_unit_of_measurement == "°F"
    assert float(hass.states.get(temperature).state) == pytest.approx(26.39, abs=0.01)
    assert hass.states.get(unit).state == "fahrenheit"

    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": unit, "option": "celsius"},
        blocking=True,
    )
    pt21a01_unit.holding[TEMP_REGISTER] = 235
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    assert pt21a01_unit.holding[TEMPERATURE_UNIT_REGISTER] == 0
    assert hass.states.get(unit).state == "celsius"
    assert hass.states.get(temperature).attributes["unit_of_measurement"] == "°C"
    assert hass.states.get(temperature).state == "23.5"


async def test_pt21a01_return_time_is_a_number(
    hass: HomeAssistant, pt21a01_unit: MockModbusUnit
) -> None:
    """The family declares the delay field, so the number exists and confirms a write."""
    entry = await _load(hass, _entry(PT21A01, PT21A01_MODEL), pt21a01_unit)
    delay = _entity_id(hass, entry, "number", "return_time")
    er.async_get(hass).async_update_entity(delay, disabled_by=None)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": delay, "value": 50},
        blocking=True,
    )

    assert pt21a01_unit.holding[RETURN_TIME_REGISTER] == 50
    assert hass.states.get(delay).state == "50.0"


async def test_pt21a01_auto_report_sensor_and_repair(
    hass: HomeAssistant, pt21a01_unit: MockModbusUnit
) -> None:
    """A non-zero period is shown and raises the one repair, whose fix zeroes it."""
    assert await async_setup_component(hass, "repairs", {})
    pt21a01_unit.holding[AUTO_REPORT_REGISTER] = 5
    entry = await _load(hass, _entry(PT21A01, PT21A01_MODEL), pt21a01_unit)
    sensor = _entity_id(hass, entry, "sensor", "auto_report")
    issue_id = f"{ISSUE_AUTO_REPORT_ENABLED}_{entry.entry_id}"

    assert hass.states.get(sensor).state == "5"
    assert (DOMAIN, issue_id) in ir.async_get(hass).issues

    manager = repairs_flow_manager(hass)
    assert manager is not None
    flow = await manager.async_init(DOMAIN, context={"issue_id": issue_id})
    result = await manager.async_configure(flow["flow_id"], {CONF_CONFIRM: True})
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert pt21a01_unit.holding[AUTO_REPORT_REGISTER] == 0
    assert hass.states.get(sensor).state == "0"
    assert (DOMAIN, issue_id) not in ir.async_get(hass).issues


async def test_ptdnc04_has_eight_numbered_channels(
    hass: HomeAssistant, ptdnc04_unit: MockModbusUnit
) -> None:
    """Four temperatures and four resistances, numbered from one, resistance disabled."""
    entry = await _load(hass, _entry(PTDNC04, PTDNC04_MODEL), ptdnc04_unit)
    registry = er.async_get(hass)

    for channel, expected in enumerate(("23.5", "30.1", "-20.0", "100.0"), start=1):
        temperature = _entity_id(hass, entry, "sensor", f"analog_t{channel - 1}")
        assert hass.states.get(temperature).state == expected
        assert registry.async_get(temperature).original_name == f"Temperature {channel}"
        assert registry.async_get(temperature).disabled_by is None
        resistance = _entity_id(hass, entry, "sensor", f"analog_r{channel - 1}")
        assert registry.async_get(resistance).original_name == f"Resistance {channel}"
        assert registry.async_get(resistance).disabled_by is not None


async def test_ptdnc04_resolution_changes_the_scale(
    hass: HomeAssistant, ptdnc04_unit: MockModbusUnit
) -> None:
    """0.01 °C changes both the decoded value and the digits the entity asks for."""
    entry = await _load(hass, _entry(PTDNC04, PTDNC04_MODEL), ptdnc04_unit)
    resolution = _entity_id(hass, entry, "select", "temperature_resolution")
    temperature = _entity_id(hass, entry, "sensor", "analog_t1")
    resistance = _entity_id(hass, entry, "sensor", "analog_r0")
    er.async_get(hass).async_update_entity(resistance, disabled_by=None)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get(resolution).state == "0_1"
    assert _entity(hass, temperature).suggested_display_precision == 1

    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": resolution, "option": "0_01"},
        blocking=True,
    )
    ptdnc04_unit.holding[TEMP_REGISTER + 1] = 3010
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    assert ptdnc04_unit.holding[RESOLUTION_REGISTER] == 1
    assert hass.states.get(temperature).state == "30.1"
    assert _entity(hass, temperature).suggested_display_precision == 2
    assert _entity(hass, resistance).suggested_display_precision == 1


async def test_ptdnc04_has_no_calibration_entities(
    hass: HomeAssistant, ptdnc04_unit: MockModbusUnit
) -> None:
    """Calibration is out of scope, so no correction numbers appear."""
    entry = await _load(hass, _entry(PTDNC04, PTDNC04_MODEL), ptdnc04_unit)
    keys = {
        item.unique_id.removeprefix(f"{entry.entry_id}_")
        for item in er.async_get(hass).entities.get_entries_for_config_entry_id(entry.entry_id)
    }

    assert not {key for key in keys if key.startswith("correction_")}


async def test_ptdnc04_restart_timeout_number(
    hass: HomeAssistant, ptdnc04_unit: MockModbusUnit
) -> None:
    """The timeout is a disabled config number that writes and confirms seconds."""
    entry = await _load(hass, _entry(PTDNC04, PTDNC04_MODEL), ptdnc04_unit)
    timeout = _entity_id(hass, entry, "number", "restart_timeout")
    registry = er.async_get(hass)
    record = registry.async_get(timeout)
    assert record is not None
    assert record.disabled_by is not None
    assert record.entity_category == "config"
    assert record.original_name == "Restart timeout"

    registry.async_update_entity(timeout, disabled_by=None)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    state = hass.states.get(timeout)
    assert state.state == "0.0"
    assert (state.attributes["min"], state.attributes["max"]) == (0, 65535)
    assert (state.attributes["step"], state.attributes["unit_of_measurement"]) == (1, "s")

    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": timeout, "value": 30},
        blocking=True,
    )
    assert ptdnc04_unit.holding[TIMEOUT_REGISTER] == 30
    assert hass.states.get(timeout).state == "30.0"

    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": timeout, "value": 0},
        blocking=True,
    )
    assert ptdnc04_unit.holding[TIMEOUT_REGISTER] == 0
    assert hass.states.get(timeout).state == "0.0"


async def test_the_timeout_entity_requires_a_public_setting_description(
    hass: HomeAssistant, ptdnc04_unit: MockModbusUnit
) -> None:
    """The restart timeout follows the timeout field in writable_fields()."""
    entry = _entry(PTDNC04, PTDNC04_MODEL)
    with patch.object(SettingsBlock, "writable_fields", return_value=()):
        entry = await _load(hass, entry, ptdnc04_unit)

    assert (
        er.async_get(hass).async_get_entity_id(
            "number", DOMAIN, f"{entry.entry_id}_restart_timeout"
        )
        is None
    )


async def test_a_timeout_above_the_limit_is_refused(
    hass: HomeAssistant, ptdnc04_unit: MockModbusUnit
) -> None:
    """The timeout form refuses the first value above the SettingSpec maximum."""
    entry = await _load(hass, _entry(PTDNC04, PTDNC04_MODEL), ptdnc04_unit)
    timeout = _entity_id(hass, entry, "number", "restart_timeout")
    registry = er.async_get(hass)
    registry.async_update_entity(timeout, disabled_by=None)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    writes: list[Any] = []
    ptdnc04_unit.on_write(writes.append)

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            "number",
            "set_value",
            {"entity_id": timeout, "value": 65536},
            blocking=True,
        )

    assert writes == []


async def test_pta9b01_has_only_the_entities_its_profile_declares(
    hass: HomeAssistant, pta9b01_unit: MockModbusUnit
) -> None:
    """No relays, no relation, no delay, no unit or resolution select — but the reports."""
    entry = await _load(hass, _entry(PTA9B01, PTA9B01_MODEL), pta9b01_unit)
    registry = er.async_get(hass)
    domains = {
        item.domain for item in registry.entities.get_entries_for_config_entry_id(entry.entry_id)
    }
    keys = {
        item.unique_id.removeprefix(f"{entry.entry_id}_")
        for item in registry.entities.get_entries_for_config_entry_id(entry.entry_id)
    }

    assert domains == {"sensor"}
    assert {"analog_t", "analog_r", "auto_report"} <= keys
    assert "relation" not in keys
    assert "return_time" not in keys
    assert "temperature_unit" not in keys
    assert "temperature_resolution" not in keys
    assert hass.states.get(_entity_id(hass, entry, "sensor", "analog_t")).state == "23.5"


async def test_pta9b01_clone_is_its_own_family(
    hass: HomeAssistant, pta9b01_unit: MockModbusUnit
) -> None:
    """The clone answers like the original but is configured as its own family."""
    entry = await _load(hass, _entry(PTA9B01_CLONE, "PTA9B01 clone"), pta9b01_unit)
    domains = {
        item.domain
        for item in er.async_get(hass).entities.get_entries_for_config_entry_id(entry.entry_id)
    }

    assert hass.states.get(_entity_id(hass, entry, "sensor", "analog_t")).state == "23.5"
    assert entry.runtime_data.device.profile.family.key == PTA9B01_CLONE
    assert domains == {"sensor"}


async def test_an_analog_failure_hides_only_the_sensors(
    hass: HomeAssistant, pt21a01_unit: MockModbusUnit
) -> None:
    """The entry stays loaded; the sensors return with the next successful poll."""
    entry = await _load(hass, _entry(PT21A01, PT21A01_MODEL), pt21a01_unit)
    temperature = _entity_id(hass, entry, "sensor", "analog_t")
    pt21a01_unit.fail_read(TEMP_REGISTER, ModbusTimeoutError())

    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    assert hass.states.get(temperature).state == STATE_UNAVAILABLE
    assert hass.config_entries.async_get_entry(entry.entry_id).state is ConfigEntryState.LOADED

    pt21a01_unit.fail_read(TEMP_REGISTER, None)
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    assert hass.states.get(temperature).state == "23.5"


async def test_the_diagnostics_carry_the_temperature_settings(
    hass: HomeAssistant, ptdnc04_unit: MockModbusUnit
) -> None:
    """The dump shows the resolution and the timeout next to the shared settings."""
    entry = await _load(hass, _entry(PTDNC04, PTDNC04_MODEL), ptdnc04_unit)

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    settings = diagnostics["settings"]

    assert settings["resolution"] == 0
    assert settings["timeout"] == 0
    assert "temperature_unit" not in settings
    assert diagnostics["model"] == PTDNC04_MODEL


async def test_a_family_without_product_id_reports_a_check_refusal(
    hass: HomeAssistant,
) -> None:
    """The refusal names the verification read, not a Product ID the family lacks."""
    with patch(
        "custom_components.eletechsup.config_flow.async_check_family",
        new_callable=AsyncMock,
        side_effect=ModbusExceptionError(
            2,
            "illegal data address",
            block=ReadBlock(space="holding", address=0x0020, count=1),
        ),
    ):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_FAMILY: PT21A01, CONF_TYPE: "tcp"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "192.168.1.50", CONF_PORT: 502, CONF_UNIT_ID: 1},
        )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "device_refused_check"}
    assert result["description_placeholders"]["register"] == "0x0020"
    assert not hass.config_entries.async_entries(DOMAIN)


async def test_a_stale_link_flow_does_not_block_a_retry(hass: HomeAssistant) -> None:
    """A failed attempt left in the flow manager is replaced by the retry."""
    with patch(
        "custom_components.eletechsup.config_flow.async_check_family",
        new_callable=AsyncMock,
        side_effect=[ModbusExceptionError(2, "illegal data address"), None],
    ):
        first = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
        first = await hass.config_entries.flow.async_configure(
            first["flow_id"], {CONF_FAMILY: PTA9B01_CLONE, CONF_TYPE: "tcp"}
        )
        first = await hass.config_entries.flow.async_configure(
            first["flow_id"],
            {CONF_HOST: "192.168.1.50", CONF_PORT: 502, CONF_UNIT_ID: 1},
        )
        assert first["type"] is FlowResultType.FORM

        second = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
        second = await hass.config_entries.flow.async_configure(
            second["flow_id"], {CONF_FAMILY: PTA9B01_CLONE, CONF_TYPE: "tcp"}
        )
        second = await hass.config_entries.flow.async_configure(
            second["flow_id"],
            {CONF_HOST: "192.168.1.50", CONF_PORT: 502, CONF_UNIT_ID: 1},
        )

    assert second["type"] is FlowResultType.CREATE_ENTRY
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


async def test_a_stale_flow_for_another_link_survives(hass: HomeAssistant) -> None:
    """A flow for another port is a different device and must not be aborted."""
    with patch(
        "custom_components.eletechsup.config_flow.async_check_family",
        new_callable=AsyncMock,
        side_effect=[ModbusExceptionError(2, "illegal data address"), None],
    ):
        first = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
        first = await hass.config_entries.flow.async_configure(
            first["flow_id"], {CONF_FAMILY: PTA9B01_CLONE, CONF_TYPE: "tcp"}
        )
        first = await hass.config_entries.flow.async_configure(
            first["flow_id"],
            {CONF_HOST: "192.168.1.50", CONF_PORT: 502, CONF_UNIT_ID: 1},
        )
        assert first["type"] is FlowResultType.FORM

        second = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
        second = await hass.config_entries.flow.async_configure(
            second["flow_id"], {CONF_FAMILY: PTA9B01_CLONE, CONF_TYPE: "tcp"}
        )
        second = await hass.config_entries.flow.async_configure(
            second["flow_id"],
            {CONF_HOST: "192.168.1.50", CONF_PORT: 503, CONF_UNIT_ID: 1},
        )

    assert second["type"] is FlowResultType.CREATE_ENTRY
    progress = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert first["flow_id"] in {flow["flow_id"] for flow in progress}


async def test_a_single_model_without_hardware_choices_skips_the_model_step(
    hass: HomeAssistant,
) -> None:
    """The clone has a single model, so there is nothing to ask."""
    with (
        patch(
            "custom_components.eletechsup.config_flow.async_check_family",
            new_callable=AsyncMock,
        ),
    ):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_FAMILY: PTA9B01_CLONE, CONF_TYPE: "tcp"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "192.168.1.50", CONF_PORT: 502, CONF_UNIT_ID: 1},
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_MODEL] == "PTA9B01 clone"
    assert result["data"][CONF_FAMILY] == PTA9B01_CLONE


async def test_ptdnc04_asks_for_the_range_and_nothing_else(hass: HomeAssistant) -> None:
    """PTDNC04 has one profile per range, and the sensor type is not a choice."""
    with (
        patch(
            "custom_components.eletechsup.config_flow.async_check_family",
            new_callable=AsyncMock,
        ),
    ):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_FAMILY: PTDNC04, CONF_TYPE: "tcp"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "192.168.1.50", CONF_PORT: 502, CONF_UNIT_ID: 1},
        )

        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "model_by_marking"
        assert [profile.model for profile in profiles_for_family(PTDNC04)] == [
            "PTDNC04 A",
            "PTDNC04 B",
        ]

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_MODEL: PTDNC04_MODEL}
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_MODEL] == PTDNC04_MODEL


async def test_a_family_with_two_ranges_asks_for_the_model(hass: HomeAssistant) -> None:
    """PTA9B01 has two range profiles, so the range is the model to pick."""
    with (
        patch(
            "custom_components.eletechsup.config_flow.async_check_family",
            new_callable=AsyncMock,
        ),
    ):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_FAMILY: PTA9B01, CONF_TYPE: "tcp"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "192.168.1.50", CONF_PORT: 502, CONF_UNIT_ID: 1},
        )

        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "model_by_marking"
        marker = next(item for item in result["data_schema"].schema if item == CONF_MODEL)
        default = getattr(marker, "default", None)
        assert (default() if callable(default) else default) == ""
        assert [profile.model for profile in profiles_for_family(PTA9B01)] == [
            "PTA9B01 A",
            "PTA9B01 B",
        ]

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_MODEL: "PTA9B01 A"}
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_MODEL] == "PTA9B01 A"


async def test_the_model_step_requires_an_explicit_choice(hass: HomeAssistant) -> None:
    """The empty default is rejected, so no entry is created without a model."""
    with (
        patch(
            "custom_components.eletechsup.config_flow.async_check_family",
            new_callable=AsyncMock,
        ),
    ):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_FAMILY: PTA9B01, CONF_TYPE: "tcp"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "192.168.1.50", CONF_PORT: 502, CONF_UNIT_ID: 1},
        )
        with pytest.raises(InvalidData):
            await hass.config_entries.flow.async_configure(result["flow_id"], {})

    assert not hass.config_entries.async_entries(DOMAIN)


async def test_pt21a01_asks_which_range_and_model_the_reader_is(hass: HomeAssistant) -> None:
    """Two boards times two ranges are four profiles of one family."""
    with (
        patch(
            "custom_components.eletechsup.config_flow.async_check_family",
            new_callable=AsyncMock,
        ),
    ):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_FAMILY: PT21A01, CONF_TYPE: "tcp"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "192.168.1.50", CONF_PORT: 502, CONF_UNIT_ID: 1},
        )

        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "model_by_marking"
        assert [profile.model for profile in profiles_for_family(PT21A01)] == [
            "PT21A01 A",
            "PT21A01 B",
            "PT22B01 A",
            "PT22B01 B",
        ]

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_MODEL: "PT22B01 B"}
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_MODEL] == "PT22B01 B"


async def test_pt21a01_unknown_unit_keeps_the_sensors_available(
    hass: HomeAssistant, pt21a01_unit: MockModbusUnit
) -> None:
    """A code outside °C/°F leaves the select unknown instead of failing the poll."""
    pt21a01_unit.holding[TEMPERATURE_UNIT_REGISTER] = 7
    entry = await _load(hass, _entry(PT21A01, PT21A01_MODEL), pt21a01_unit)

    assert hass.states.get(_entity_id(hass, entry, "select", "temperature_unit")).state == (
        "unknown"
    )
    assert hass.states.get(_entity_id(hass, entry, "sensor", "analog_t")).state == "23.5"


async def test_ptdnc04_unknown_resolution_shows_no_option(
    hass: HomeAssistant, ptdnc04_unit: MockModbusUnit
) -> None:
    """The same rule for the resolution register."""
    ptdnc04_unit.holding[RESOLUTION_REGISTER] = 7
    entry = await _load(hass, _entry(PTDNC04, PTDNC04_MODEL), ptdnc04_unit)

    assert hass.states.get(_entity_id(hass, entry, "select", "temperature_resolution")).state == (
        "unknown"
    )


async def test_a_failed_settings_write_is_reported(
    hass: HomeAssistant, pt21a01_unit: MockModbusUnit
) -> None:
    """A silent module is a link error, and the select keeps the old option."""
    entry = await _load(hass, _entry(PT21A01, PT21A01_MODEL), pt21a01_unit)
    unit = _entity_id(hass, entry, "select", "temperature_unit")
    pt21a01_unit.fail_write(TEMPERATURE_UNIT_REGISTER, ModbusTimeoutError())

    with pytest.raises(HomeAssistantError) as raised:
        await hass.services.async_call(
            "select",
            "select_option",
            {"entity_id": unit, "option": "fahrenheit"},
            blocking=True,
        )

    assert raised.value.translation_key == "no_answer"
    assert hass.states.get(unit).state == "celsius"


async def test_a_unit_the_device_keeps_is_reported(
    hass: HomeAssistant, pt21a01_unit: MockModbusUnit
) -> None:
    """A write the device ignores is not shown as a success."""

    def keep_celsius(event: Any) -> None:
        pt21a01_unit.holding[event.address] = 0

    entry = await _load(hass, _entry(PT21A01, PT21A01_MODEL), pt21a01_unit)
    unit = _entity_id(hass, entry, "select", "temperature_unit")
    pt21a01_unit.on_write(keep_celsius)

    with pytest.raises(HomeAssistantError) as raised:
        await hass.services.async_call(
            "select",
            "select_option",
            {"entity_id": unit, "option": "fahrenheit"},
            blocking=True,
        )

    assert raised.value.translation_key == "not_stored"
    assert raised.value.translation_placeholders == {"requested": "1", "stored": "0"}
    assert hass.states.get(unit).state == "celsius"


async def test_pta9b01_confirm_form_has_no_parity_field(hass: HomeAssistant) -> None:
    """The family has no parity register, so the link form must not ask for it."""
    with (
        patch(
            "custom_components.eletechsup.config_flow.async_check_family",
            new_callable=AsyncMock,
        ),
        patch(
            "custom_components.eletechsup.config_flow.serial_port_exists",
            return_value=True,
        ),
    ):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_FAMILY: PTA9B01, CONF_TYPE: "serial"}
        )

        assert result["type"] is FlowResultType.FORM
        assert CONF_PARITY not in list(result["data_schema"].schema)

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {"device": "/dev/ttyUSB0", "baudrate": "9600", "stopbits": "1", CONF_UNIT_ID: 1},
        )
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "model_by_marking"
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_MODEL: "PTA9B01 B"}
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_PARITY] == "N"


async def test_pta9b01_bus_settings_dialog_has_no_parity_and_writes_none(
    hass: HomeAssistant, pta9b01_unit: MockModbusUnit
) -> None:
    """The dialog offers the speed and the address, and the write sends no parity frame."""
    entry = await _load(hass, _entry(PTA9B01, PTA9B01_MODEL), pta9b01_unit)
    result = await hass.config_entries.options.async_init(entry.entry_id)

    assert result["type"] is FlowResultType.FORM
    assert CONF_PARITY not in list(result["data_schema"].schema)
    assert CONF_UNIT_ID in list(result["data_schema"].schema)

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_BAUDRATE: "9600", CONF_UNIT_ID: 1}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY

    result = await hass.config_entries.options.async_init(entry.entry_id)
    written: list[int] = []
    pta9b01_unit.on_write(lambda event: written.append(event.address))

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_BAUDRATE: "19200", CONF_UNIT_ID: 2}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "confirm_mixed"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_CONFIRM: True}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert written == [0x0003, 0x0002]
    assert pta9b01_unit.holding[0x0003] == 4
    assert pta9b01_unit.holding[0x0002] == 2
    assert 0x00FF not in written


async def test_pta9b01_reconfigure_keeps_the_fixed_parity(
    hass: HomeAssistant, pta9b01_unit: MockModbusUnit
) -> None:
    """Reconfigure changes the link without asking for a parity the family lacks."""
    entry = await _load(hass, _entry(PTA9B01, PTA9B01_MODEL), pta9b01_unit)

    with patch(
        "custom_components.eletechsup.config_flow.async_check_family",
        new_callable=AsyncMock,
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": "reconfigure", "entry_id": entry.entry_id},
        )
        assert result["type"] is FlowResultType.FORM
        assert CONF_PARITY not in list(result["data_schema"].schema)

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "192.168.1.51", CONF_PORT: 502, CONF_UNIT_ID: 1},
        )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data[CONF_PARITY] == "N"
    assert entry.data[CONF_HOST] == "192.168.1.51"


async def test_a_temperature_sensor_reports_the_nominal_range(
    hass: HomeAssistant, pt21a01_unit: MockModbusUnit
) -> None:
    """The documented range of the profile becomes an attribute, not a new entity."""
    entry = await _load(hass, _entry(PT21A01, PT21A01_MODEL), pt21a01_unit)
    attributes = hass.states.get(_entity_id(hass, entry, "sensor", "analog_t")).attributes

    assert attributes["nominal_min"] == -40.0
    assert attributes["nominal_max"] == 220.0
    assert attributes["out_of_range"] is False


async def test_a_value_outside_the_range_is_flagged_but_stays_available(
    hass: HomeAssistant, pt21a01_unit: MockModbusUnit
) -> None:
    """An open input clamps below the range: the state is shown, only the flag changes."""
    pt21a01_unit.holding[TEMP_REGISTER] = 0xFE38  # -45.6 °C
    entry = await _load(hass, _entry(PT21A01, PT21A01_MODEL), pt21a01_unit)
    temperature = _entity_id(hass, entry, "sensor", "analog_t")

    assert hass.states.get(temperature).state == "-45.6"
    assert hass.states.get(temperature).attributes["out_of_range"] is True
    assert ir.async_get(hass).issues == {}


@pytest.mark.parametrize("raw", [0xFE70, 0x0898])
async def test_a_boundary_value_is_inside_the_range(
    hass: HomeAssistant, pt21a01_unit: MockModbusUnit, raw: int
) -> None:
    """The values -40 and +220 are the documented limits, so equality is inside."""
    pt21a01_unit.holding[TEMP_REGISTER] = raw
    entry = await _load(hass, _entry(PT21A01, PT21A01_MODEL), pt21a01_unit)
    attributes = hass.states.get(_entity_id(hass, entry, "sensor", "analog_t")).attributes

    assert attributes["out_of_range"] is False


async def test_a_profile_without_limits_gets_no_range_attributes(
    hass: HomeAssistant, pta9b01_unit: MockModbusUnit
) -> None:
    """The clone's channel declares no limits, so there is nothing to show."""
    entry = await _load(hass, _entry(PTA9B01_CLONE, "PTA9B01 clone"), pta9b01_unit)
    attributes = hass.states.get(_entity_id(hass, entry, "sensor", "analog_t")).attributes

    assert "nominal_min" not in attributes
    assert "out_of_range" not in attributes


async def test_a_reader_refuses_a_relay_write(
    hass: HomeAssistant, pt21a01_unit: MockModbusUnit
) -> None:
    """A family without a digital block has no relay to switch."""
    entry = await _load(hass, _entry(PT21A01, PT21A01_MODEL), pt21a01_unit)

    with pytest.raises(HomeAssistantError) as error:
        await entry.runtime_data.async_set_output(0, on=True)

    assert error.value.translation_key == "library_error"


async def test_a_reader_without_relation_has_no_mode_entity(
    hass: HomeAssistant, pt21a01_unit: MockModbusUnit
) -> None:
    """A family whose block declares no relation gets no select for it."""
    entry = await _load(hass, _entry(PT21A01, PT21A01_MODEL), pt21a01_unit)

    assert (
        er.async_get(hass).async_get_entity_id("select", DOMAIN, f"{entry.entry_id}_relation")
        is None
    )


async def test_a_reader_without_resolution_has_no_entity(
    hass: HomeAssistant, pt21a01_unit: MockModbusUnit
) -> None:
    """PT21A01 has no resolution register, so there is no select to write it from."""
    entry = await _load(hass, _entry(PT21A01, PT21A01_MODEL), pt21a01_unit)

    assert (
        er.async_get(hass).async_get_entity_id(
            "select", DOMAIN, f"{entry.entry_id}_temperature_resolution"
        )
        is None
    )


async def test_a_reader_without_a_unit_has_no_entity(
    hass: HomeAssistant, ptdnc04_unit: MockModbusUnit
) -> None:
    """PTDNC04 reports no unit register, so there is no select to write it from."""
    entry = await _load(hass, _entry(PTDNC04, PTDNC04_MODEL), ptdnc04_unit)

    assert (
        er.async_get(hass).async_get_entity_id(
            "select", DOMAIN, f"{entry.entry_id}_temperature_unit"
        )
        is None
    )


async def test_a_failed_resolution_write_is_reported(
    hass: HomeAssistant, ptdnc04_unit: MockModbusUnit
) -> None:
    """A resolution the module never acknowledged reads like any other lost link."""
    entry = await _load(hass, _entry(PTDNC04, PTDNC04_MODEL), ptdnc04_unit)
    entity_id = _entity_id(hass, entry, "select", "temperature_resolution")
    ptdnc04_unit.fail_write(RESOLUTION_REGISTER, ModbusTimeoutError())

    with pytest.raises(HomeAssistantError) as error:
        await hass.services.async_call(
            "select", "select_option", {"entity_id": entity_id, "option": "0_01"}, blocking=True
        )

    assert error.value.translation_key == "no_answer"


async def test_a_failed_timeout_write_is_reported(
    hass: HomeAssistant, ptdnc04_unit: MockModbusUnit
) -> None:
    """The restart timeout reports a device refusal as a refusal, not as a loss."""
    entry = await _load(hass, _entry(PTDNC04, PTDNC04_MODEL), ptdnc04_unit)
    entity_id = _entity_id(hass, entry, "number", "restart_timeout")
    er.async_get(hass).async_update_entity(entity_id, disabled_by=None)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    ptdnc04_unit.fail_write(TIMEOUT_REGISTER, ModbusExceptionError(3, "illegal data value"))

    with pytest.raises(HomeAssistantError) as error:
        await hass.services.async_call(
            "number", "set_value", {"entity_id": entity_id, "value": 30}, blocking=True
        )

    assert error.value.translation_key == "device_rejected"


async def test_the_diagnostics_carry_the_reported_unit(
    hass: HomeAssistant, pt21a01_unit: MockModbusUnit
) -> None:
    """The unit the device reports is part of the settings block, so it is dumped."""
    pt21a01_unit.holding[TEMPERATURE_UNIT_REGISTER] = 1
    entry = await _load(hass, _entry(PT21A01, PT21A01_MODEL), pt21a01_unit)

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)

    assert diagnostics["settings"]["temperature_unit"] == 1
