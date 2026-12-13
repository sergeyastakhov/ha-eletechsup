"""R4D7G04: analog sensors, corrections, auto-report and setup without Product ID."""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING, Any
from unittest.mock import AsyncMock, patch

import pytest
from eletechsup_modbus_library import (
    Blocks,
    EletechsupDevice,
    SettingsBlock,
)
from eletechsup_modbus_library.families.family_n43vd04 import N43VD04Settings
from homeassistant.components.repairs import repairs_flow_manager
from homeassistant.const import CONF_HOST, CONF_PORT, STATE_UNAVAILABLE
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component
from modbus_connection import ModbusExceptionError, ModbusTimeoutError
from modbus_connection.mock import MockModbusConnection
from pytest_homeassistant_custom_component.common import MockConfigEntry

from conftest import make_family, make_profile
from custom_components.eletechsup import number as number_platform
from custom_components.eletechsup import select as select_platform
from custom_components.eletechsup.const import (
    CONF_CONFIRM,
    CONF_FAMILY,
    CONF_MODEL,
    CONF_TYPE,
    CONF_UNIT_ID,
    DOMAIN,
    ISSUE_AUTO_REPORT_ENABLED,
)
from custom_components.eletechsup.diagnostics import async_get_config_entry_diagnostics

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from modbus_connection.mock import MockModbusUnit

FAMILY = "r4d7g04"
MODEL = "R4D7G04"
ANALOG_REGISTER = 0x00A0
AUTO_REPORT_AI_REGISTER = 0x00F6
AUTO_REPORT_DI_REGISTER = 0x00F8
RETURN_TIME_REGISTER = 0x00FC


@pytest.fixture
def mock_unit() -> MockModbusUnit:
    """A unit holding the R4D7G04 factory state and three analog readings."""
    unit = MockModbusConnection().for_unit(1)
    unit.holding.update(
        {
            0x0080: 0b0000,
            0x0090: 0b0000,
            0x00A0: 1004,  # 10.04 mA
            0x00A1: 500,  # 5.00 V
            0x00A2: 1194,  # 11.94 V
            0x00C0: 1000,
            0x00C1: 1000,
            0x00C2: 1000,
            0x00F6: 0,
            0x00F7: 0,
            0x00F8: 0,
            0x00F9: 0,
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
def r4d7g04_entry() -> MockConfigEntry:
    """An entry for one R4D7G04 behind a TCP gateway."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="R4D7G04 (192.168.1.50:502 #1)",
        data={
            CONF_TYPE: "tcp",
            CONF_FAMILY: FAMILY,
            CONF_HOST: "192.168.1.50",
            CONF_PORT: 502,
            CONF_UNIT_ID: 1,
            CONF_MODEL: MODEL,
        },
        unique_id="tcp:192.168.1.50:502#1",
    )


@pytest.fixture
async def loaded_r4d7g04(hass: HomeAssistant, r4d7g04_entry: MockConfigEntry) -> MockConfigEntry:
    """Set up the entry with the R4D7G04 unit patched in by the autouse fixture."""
    r4d7g04_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(r4d7g04_entry.entry_id)
    await hass.async_block_till_done()
    return r4d7g04_entry


def _entity_id(hass: HomeAssistant, entry: MockConfigEntry, domain: str, key: str) -> str:
    """Look an entity up by its stable unique id."""
    found = er.async_get(hass).async_get_entity_id(domain, DOMAIN, f"{entry.entry_id}_{key}")
    assert found is not None
    return found


async def test_a_bare_settings_block_adds_no_dead_entities() -> None:
    """A settings block whose type declares no setting must not become an entity."""
    family = make_family(
        has_return_time=False,
        build=lambda unit, profile: Blocks(
            settings=SettingsBlock(unit, profile, N43VD04Settings(unit))
        ),
    )
    profile = make_profile(family)
    device = EletechsupDevice(MockModbusConnection().for_unit(1), profile)
    entry = SimpleNamespace(runtime_data=SimpleNamespace(device=device))
    added: list[Any] = []

    await select_platform.async_setup_entry(None, entry, added.extend)
    await number_platform.async_setup_entry(None, entry, added.extend)

    assert added == []


async def test_a_family_without_product_id_skips_the_model_step(hass: HomeAssistant) -> None:
    """R4D7G04 has one profile, so confirming a single option would be a click for nothing."""
    with (
        patch(
            "custom_components.eletechsup.config_flow.async_check_family",
            new_callable=AsyncMock,
        ) as check,
    ):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_FAMILY: FAMILY, CONF_TYPE: "tcp"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "192.168.1.50", CONF_PORT: 502, CONF_UNIT_ID: 1},
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_MODEL] == MODEL
    assert result["data"][CONF_FAMILY] == FAMILY
    assert result["title"] == "R4D7G04 (192.168.1.50:502 #1)"
    check.assert_awaited_once()


@pytest.mark.parametrize(
    ("error", "key"),
    [
        pytest.param(ModbusTimeoutError(), "cannot_connect", id="no-answer"),
        pytest.param(
            ModbusExceptionError(2, "illegal data address"),
            "device_refused_check",
            id="refused-read",
        ),
    ],
)
async def test_a_family_without_product_id_still_reports_link_failures(
    hass: HomeAssistant, error: Exception, key: str
) -> None:
    """The fallback read must prove the module answers; its failures map like any other read."""
    with patch(
        "custom_components.eletechsup.config_flow.async_check_family",
        new_callable=AsyncMock,
        side_effect=error,
    ):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_FAMILY: FAMILY, CONF_TYPE: "tcp"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "192.168.1.50", CONF_PORT: 502, CONF_UNIT_ID: 1},
        )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": key}


async def test_three_analog_sensors_with_units(
    hass: HomeAssistant, loaded_r4d7g04: MockConfigEntry
) -> None:
    """Each profile channel is one sensor with its unit and device class."""
    current = _entity_id(hass, loaded_r4d7g04, "sensor", "analog_i1")
    voltage = _entity_id(hass, loaded_r4d7g04, "sensor", "analog_v1")
    current_state = hass.states.get(current)
    voltage_state = hass.states.get(voltage)

    assert current_state is not None
    assert current_state.state == "10.04"
    assert current_state.attributes["unit_of_measurement"] == "mA"
    assert current_state.attributes["device_class"] == "current"
    assert current_state.attributes["state_class"] == "measurement"
    assert voltage_state is not None
    assert voltage_state.state == "5.0"
    assert voltage_state.attributes["unit_of_measurement"] == "V"
    assert voltage_state.attributes["device_class"] == "voltage"


async def test_an_analog_channel_shows_its_nominal_limits(
    hass: HomeAssistant,
    loaded_r4d7g04: MockConfigEntry,
    mock_unit: MockModbusUnit,
) -> None:
    """The limits come from the channel, not from a temperature-specific rule."""
    current = _entity_id(hass, loaded_r4d7g04, "sensor", "analog_i1")
    attributes = hass.states.get(current).attributes

    assert attributes["nominal_min"] is None
    assert attributes["nominal_max"] == 20
    assert attributes["out_of_range"] is False

    mock_unit.holding[ANALOG_REGISTER] = 2500  # 25.0 mA, above the 20 mA limit
    await loaded_r4d7g04.runtime_data.async_refresh()
    await hass.async_block_till_done()

    assert hass.states.get(current).attributes["out_of_range"] is True


async def test_analog_failure_does_not_hide_the_relays(
    hass: HomeAssistant,
    loaded_r4d7g04: MockConfigEntry,
    mock_unit: MockModbusUnit,
) -> None:
    """A failed analog block marks only the analog entities unavailable."""
    relay = _entity_id(hass, loaded_r4d7g04, "switch", "relay_1")
    sensor = _entity_id(hass, loaded_r4d7g04, "sensor", "analog_i1")
    mock_unit.fail_read(ANALOG_REGISTER, ModbusTimeoutError())

    await loaded_r4d7g04.runtime_data.async_refresh()
    await hass.async_block_till_done()

    assert hass.states.get(sensor).state == STATE_UNAVAILABLE
    assert hass.states.get(relay).state != STATE_UNAVAILABLE

    mock_unit.fail_read(ANALOG_REGISTER, None)
    await loaded_r4d7g04.runtime_data.async_refresh()
    await hass.async_block_till_done()

    assert hass.states.get(sensor).state == "10.04"


async def test_a_failed_correction_read_keeps_the_entities(
    hass: HomeAssistant,
    loaded_r4d7g04: MockConfigEntry,
    mock_unit: MockModbusUnit,
) -> None:
    """A corrections read that fails must not turn the module into an outage."""
    relay = _entity_id(hass, loaded_r4d7g04, "switch", "relay_1")
    sensor = _entity_id(hass, loaded_r4d7g04, "sensor", "analog_i1")
    mock_unit.fail_read(0x00C0, ModbusTimeoutError())

    await loaded_r4d7g04.runtime_data.async_refresh()
    await hass.async_block_till_done()

    assert hass.states.get(relay).state != STATE_UNAVAILABLE
    assert hass.states.get(sensor).state == "10.04"


async def test_correction_number_is_disabled_and_confirms_the_write(
    hass: HomeAssistant,
    loaded_r4d7g04: MockConfigEntry,
    mock_unit: MockModbusUnit,
) -> None:
    """The coefficient is readable, so the number can show the confirmed value."""
    registry = er.async_get(hass)
    entity_id = _entity_id(hass, loaded_r4d7g04, "number", "correction_i1")
    entry = registry.async_get(entity_id)
    assert entry is not None
    assert entry.disabled_by is not None
    assert entry.entity_category == "config"
    assert entry.original_name == "Correction I1"

    registry.async_update_entity(entity_id, disabled_by=None)
    assert await hass.config_entries.async_reload(loaded_r4d7g04.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == "1000.0"

    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": entity_id, "value": 1250},
        blocking=True,
    )

    assert mock_unit.holding[0x00C0] == 1250
    assert hass.states.get(entity_id).state == "1250.0"


async def test_return_time_uses_the_family_step(
    hass: HomeAssistant,
    loaded_r4d7g04: MockConfigEntry,
    mock_unit: MockModbusUnit,
) -> None:
    """R4D7G04 counts 40 ms steps; 200 ms is five register units."""
    entity_id = _entity_id(hass, loaded_r4d7g04, "number", "return_time")
    registry = er.async_get(hass)
    registry.async_update_entity(entity_id, disabled_by=None)
    assert await hass.config_entries.async_reload(loaded_r4d7g04.entry_id)
    await hass.async_block_till_done()

    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": entity_id, "value": 200},
        blocking=True,
    )

    assert mock_unit.holding[RETURN_TIME_REGISTER] == 5
    assert hass.states.get(entity_id).state == "200.0"


async def test_10ioaxx_gets_no_analog_or_correction_entities(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """A family that declares neither channels nor readable corrections gets neither entity."""
    unique_ids = {
        entity.unique_id
        for entity in er.async_get(hass).entities.get_entries_for_config_entry_id(
            loaded_entry.entry_id
        )
    }
    assert not {
        key
        for key in unique_ids
        if "analog_" in key or "correction_" in key or "temperature" in key or "resistance" in key
    }


async def test_a_correction_the_module_ignores_is_reported(
    hass: HomeAssistant,
    loaded_r4d7g04: MockConfigEntry,
    mock_unit: MockModbusUnit,
) -> None:
    """A write the module does not keep must surface as a refusal, not as a new value."""
    registry = er.async_get(hass)
    entity_id = _entity_id(hass, loaded_r4d7g04, "number", "correction_i1")
    registry.async_update_entity(entity_id, disabled_by=None)
    assert await hass.config_entries.async_reload(loaded_r4d7g04.entry_id)
    await hass.async_block_till_done()

    def keep_the_old_value(_: object) -> None:
        mock_unit.holding[0x00C0] = 1000

    mock_unit.on_write(keep_the_old_value)

    with pytest.raises(HomeAssistantError) as raised:
        await hass.services.async_call(
            "number",
            "set_value",
            {"entity_id": entity_id, "value": 1250},
            blocking=True,
        )

    assert raised.value.translation_key == "not_stored"
    assert hass.states.get(entity_id).state == "1000.0"


async def test_a_correction_write_that_loses_the_link_is_reported(
    hass: HomeAssistant,
    loaded_r4d7g04: MockConfigEntry,
    mock_unit: MockModbusUnit,
) -> None:
    """A silent bus is an error the user can act on, not a number that pretends to be set."""
    registry = er.async_get(hass)
    entity_id = _entity_id(hass, loaded_r4d7g04, "number", "correction_i1")
    registry.async_update_entity(entity_id, disabled_by=None)
    assert await hass.config_entries.async_reload(loaded_r4d7g04.entry_id)
    await hass.async_block_till_done()
    mock_unit.fail_write(0x00C0, ModbusTimeoutError())

    with pytest.raises(HomeAssistantError) as raised:
        await hass.services.async_call(
            "number",
            "set_value",
            {"entity_id": entity_id, "value": 1250},
            blocking=True,
        )

    assert raised.value.translation_key == "no_answer"
    assert hass.states.get(entity_id).state == "1000.0"


@pytest.fixture(autouse=True)
async def repairs_component(hass: HomeAssistant) -> None:
    """The repairs component owns the flow manager."""
    assert await async_setup_component(hass, "repairs", {})


async def test_both_auto_report_periods_get_sensors_and_one_repair(
    hass: HomeAssistant,
    r4d7g04_entry: MockConfigEntry,
    mock_unit: MockModbusUnit,
) -> None:
    """The periods are separate values, but one unsolicited stream is enough for the repair."""
    mock_unit.holding[AUTO_REPORT_AI_REGISTER] = 30
    mock_unit.holding[AUTO_REPORT_DI_REGISTER] = 60
    r4d7g04_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(r4d7g04_entry.entry_id)
    await hass.async_block_till_done()

    ai = _entity_id(hass, r4d7g04_entry, "sensor", "auto_report_ai")
    di = _entity_id(hass, r4d7g04_entry, "sensor", "auto_report_di")
    assert hass.states.get(ai).state == "30"
    assert hass.states.get(di).state == "60"
    issues = ir.async_get(hass).issues
    issue_id = f"{ISSUE_AUTO_REPORT_ENABLED}_{r4d7g04_entry.entry_id}"
    assert (DOMAIN, issue_id) in issues
    assert [key for key in issues if key[0] == DOMAIN and "auto_report" in key[1]] == [
        (DOMAIN, issue_id)
    ]
    assert "auto_report" not in {
        entity.unique_id.rsplit("_", 1)[-1]
        for entity in er.async_get(hass).entities.get_entries_for_config_entry_id(
            r4d7g04_entry.entry_id
        )
        if entity.domain == "sensor"
    }


async def test_the_fix_switches_every_period_off(
    hass: HomeAssistant,
    r4d7g04_entry: MockConfigEntry,
    mock_unit: MockModbusUnit,
) -> None:
    """One confirmation zeroes both periods and removes the single repair."""
    mock_unit.holding[AUTO_REPORT_AI_REGISTER] = 30
    mock_unit.holding[AUTO_REPORT_DI_REGISTER] = 60
    r4d7g04_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(r4d7g04_entry.entry_id)
    await hass.async_block_till_done()

    manager = repairs_flow_manager(hass)
    assert manager is not None
    issue_id = f"{ISSUE_AUTO_REPORT_ENABLED}_{r4d7g04_entry.entry_id}"
    flow = await manager.async_init(DOMAIN, context={"issue_id": issue_id})
    result = await manager.async_configure(flow["flow_id"], {CONF_CONFIRM: True})
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert mock_unit.holding[AUTO_REPORT_AI_REGISTER] == 0
    assert mock_unit.holding[AUTO_REPORT_DI_REGISTER] == 0
    assert (DOMAIN, issue_id) not in ir.async_get(hass).issues


async def test_one_active_period_is_enough_and_the_fix_writes_all(
    hass: HomeAssistant,
    r4d7g04_entry: MockConfigEntry,
    mock_unit: MockModbusUnit,
) -> None:
    """A single analog period raises the repair, and the fix still writes both fields."""
    mock_unit.holding[AUTO_REPORT_AI_REGISTER] = 30
    r4d7g04_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(r4d7g04_entry.entry_id)
    await hass.async_block_till_done()

    issue_id = f"{ISSUE_AUTO_REPORT_ENABLED}_{r4d7g04_entry.entry_id}"
    assert (DOMAIN, issue_id) in ir.async_get(hass).issues
    written: list[int] = []
    mock_unit.on_write(lambda event: written.append(event.address))

    manager = repairs_flow_manager(hass)
    assert manager is not None
    flow = await manager.async_init(DOMAIN, context={"issue_id": issue_id})
    result = await manager.async_configure(flow["flow_id"], {CONF_CONFIRM: True})
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert AUTO_REPORT_AI_REGISTER in written
    assert AUTO_REPORT_DI_REGISTER in written
    assert mock_unit.holding[AUTO_REPORT_AI_REGISTER] == 0
    assert mock_unit.holding[AUTO_REPORT_DI_REGISTER] == 0
    assert (DOMAIN, issue_id) not in ir.async_get(hass).issues


async def test_the_diagnostics_carry_both_report_periods(
    hass: HomeAssistant, mock_unit: MockModbusUnit, r4d7g04_entry: MockConfigEntry
) -> None:
    """The two periods of the block type appear as two fields of the file."""
    mock_unit.holding[AUTO_REPORT_AI_REGISTER] = 5
    r4d7g04_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(r4d7g04_entry.entry_id)
    await hass.async_block_till_done()

    diagnostics = await async_get_config_entry_diagnostics(hass, r4d7g04_entry)
    settings = diagnostics["settings"]

    assert settings["auto_report_ai_seconds"] == 5
    assert settings["auto_report_di_seconds"] == 0
    assert "auto_report_seconds" not in settings
