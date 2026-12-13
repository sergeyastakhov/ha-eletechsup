"""PWM8A04: six numbers for three PWM channels, and the poll that proves the link."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_PORT, STATE_UNAVAILABLE
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from modbus_connection import ModbusExceptionError, ModbusTimeoutError
from modbus_connection.mock import MockModbusConnection, MockModbusUnit
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.eletechsup.const import (
    CONF_FAMILY,
    CONF_MODEL,
    CONF_TYPE,
    CONF_UNIT_ID,
    DOMAIN,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

FAMILY = "pwm8a04"
MODEL = "PWM8A04"

FREQUENCY_1 = 0x0000
DUTY_1 = 0x0070
RETURN_TIME_REGISTER = 0x00FC

SETUP_UNIT = "custom_components.eletechsup.async_get_unit"


def _entry() -> MockConfigEntry:
    """An entry for one PWM8A04 behind a TCP gateway."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="PWM8A04 (192.168.1.50:502 #1)",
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
def pwm_unit() -> MockModbusUnit:
    """A PWM8A04 generating 1000 Hz and 50 % on every channel, as after a power-up."""
    unit = MockModbusConnection().for_unit(1)
    unit.holding.update(
        {
            FREQUENCY_1: 1000,
            FREQUENCY_1 + 1: 1000,
            FREQUENCY_1 + 2: 1000,
            DUTY_1: 50,
            DUTY_1 + 1: 50,
            DUTY_1 + 2: 50,
            0x00FB: 0,
            RETURN_TIME_REGISTER: 0,
            0x00FD: 1,
            0x00FE: 3,
            0x00FF: 0,
        }
    )
    return unit


@pytest.fixture(autouse=True)
def patched_unit(pwm_unit: MockModbusUnit) -> Any:
    """Hand the integration this module's unit."""
    with patch(SETUP_UNIT, return_value=pwm_unit):
        yield


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> MockConfigEntry:
    """Set up the entry."""
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _entity_id(hass: HomeAssistant, entry: MockConfigEntry, key: str) -> str:
    """Look an entity up by its stable unique id."""
    found = er.async_get(hass).async_get_entity_id("number", DOMAIN, f"{entry.entry_id}_{key}")
    assert found is not None
    return found


async def test_six_numbers_with_units_and_limits(
    hass: HomeAssistant, pwm_unit: MockModbusUnit
) -> None:
    """Two numbers per channel, one in hertz and one in percent, both enabled."""
    entry = await _setup(hass, _entry())

    frequencies = [_entity_id(hass, entry, f"frequency_pwm_{number}") for number in (1, 2, 3)]
    duties = [_entity_id(hass, entry, f"duty_pwm_{number}") for number in (1, 2, 3)]

    assert frequencies == [
        "number.pwm8a04_192_168_1_50_502_1_frequency_p1",
        "number.pwm8a04_192_168_1_50_502_1_frequency_p2",
        "number.pwm8a04_192_168_1_50_502_1_frequency_p3",
    ]
    assert duties == [
        "number.pwm8a04_192_168_1_50_502_1_duty_cycle_p1",
        "number.pwm8a04_192_168_1_50_502_1_duty_cycle_p2",
        "number.pwm8a04_192_168_1_50_502_1_duty_cycle_p3",
    ]
    frequency = hass.states.get(frequencies[0])
    duty = hass.states.get(duties[0])
    assert frequency.state == "1000.0"
    assert frequency.attributes["unit_of_measurement"] == "Hz"
    assert (frequency.attributes["min"], frequency.attributes["max"]) == (0, 20000)
    assert (frequency.attributes["step"], frequency.attributes["mode"]) == (1, "box")
    assert duty.state == "50.0"
    assert duty.attributes["unit_of_measurement"] == "%"
    assert (duty.attributes["min"], duty.attributes["max"]) == (0, 100)
    assert (duty.attributes["step"], duty.attributes["mode"]) == (1, "slider")
    assert "entity_category" not in frequency.attributes
    assert "device_class" not in duty.attributes


async def test_no_relay_input_or_analog_entities(
    hass: HomeAssistant, pwm_unit: MockModbusUnit
) -> None:
    """The family has no other subsystem, so nothing else is created."""
    entry = await _setup(hass, _entry())

    registry = er.async_get(hass)
    domains = {
        item.domain for item in registry.entities.get_entries_for_config_entry_id(entry.entry_id)
    }

    assert domains == {"number", "sensor"}
    assert [
        item.entity_id
        for item in registry.entities.get_entries_for_config_entry_id(entry.entry_id)
        if item.domain == "sensor"
    ] == [
        "sensor.pwm8a04_192_168_1_50_502_1_bus_address",
        "sensor.pwm8a04_192_168_1_50_502_1_baud_rate",
        "sensor.pwm8a04_192_168_1_50_502_1_parity",
    ]


async def test_the_poll_reads_frequencies_and_duties(
    hass: HomeAssistant, pwm_unit: MockModbusUnit
) -> None:
    """One poll is two requests: the frequencies and the duty cycles."""
    entry = await _setup(hass, _entry())
    pwm_unit.read_events.clear()

    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    assert [(event.address, event.count) for event in pwm_unit.read_events] == [
        (FREQUENCY_1, 3),
        (DUTY_1, 3),
    ]


async def test_a_frequency_write_is_confirmed(
    hass: HomeAssistant, pwm_unit: MockModbusUnit
) -> None:
    """One write, then the block is read back and the number shows the value kept."""
    entry = await _setup(hass, _entry())
    entity_id = _entity_id(hass, entry, "frequency_pwm_1")
    writes: list[Any] = []
    pwm_unit.on_write(writes.append)

    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": entity_id, "value": 432},
        blocking=True,
    )
    await hass.async_block_till_done()

    assert [(event.address, event.values) for event in writes] == [(FREQUENCY_1, [432])]
    assert pwm_unit.holding[FREQUENCY_1] == 432
    assert hass.states.get(entity_id).state == "432.0"


async def test_a_duty_write_is_confirmed(hass: HomeAssistant, pwm_unit: MockModbusUnit) -> None:
    """The duty cycle goes to its own block and is confirmed the same way."""
    entry = await _setup(hass, _entry())
    entity_id = _entity_id(hass, entry, "duty_pwm_2")
    writes: list[Any] = []
    pwm_unit.on_write(writes.append)

    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": entity_id, "value": 25},
        blocking=True,
    )
    await hass.async_block_till_done()

    assert [(event.address, event.values) for event in writes] == [(DUTY_1 + 1, [25])]
    assert hass.states.get(entity_id).state == "25.0"


async def test_a_failed_duty_write_is_reported(
    hass: HomeAssistant, pwm_unit: MockModbusUnit
) -> None:
    """The duty block reports a lost frame like the frequency block does."""
    entry = await _setup(hass, _entry())
    entity_id = _entity_id(hass, entry, "duty_pwm_1")
    pwm_unit.fail_write(DUTY_1, ModbusTimeoutError())

    with pytest.raises(HomeAssistantError) as error:
        await hass.services.async_call(
            "number",
            "set_value",
            {"entity_id": entity_id, "value": 25},
            blocking=True,
        )

    assert error.value.translation_key == "no_answer"


async def test_zero_hertz_switches_the_channel_off(
    hass: HomeAssistant, pwm_unit: MockModbusUnit
) -> None:
    """Zero is a value the device accepts: it holds the channel low."""
    entry = await _setup(hass, _entry())
    entity_id = _entity_id(hass, entry, "frequency_pwm_3")

    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": entity_id, "value": 0},
        blocking=True,
    )
    await hass.async_block_till_done()

    assert pwm_unit.holding[FREQUENCY_1 + 2] == 0
    assert hass.states.get(entity_id).state == "0.0"
    assert (
        er.async_get(hass).async_get_entity_id("switch", DOMAIN, f"{entry.entry_id}_relay_1")
        is None
    )


@pytest.mark.parametrize(
    ("failure", "key"),
    [
        pytest.param(ModbusTimeoutError(), "no_answer", id="no-answer"),
        pytest.param(
            ModbusExceptionError(3, "illegal data value"), "device_rejected", id="refused"
        ),
    ],
)
async def test_a_failed_write_is_reported(
    hass: HomeAssistant, pwm_unit: MockModbusUnit, failure: Exception, key: str
) -> None:
    """A lost frame and a refusal read differently to the user."""
    entry = await _setup(hass, _entry())
    entity_id = _entity_id(hass, entry, "frequency_pwm_1")
    pwm_unit.fail_write(FREQUENCY_1, failure)

    with pytest.raises(HomeAssistantError) as error:
        await hass.services.async_call(
            "number",
            "set_value",
            {"entity_id": entity_id, "value": 432},
            blocking=True,
        )

    assert error.value.translation_key == key


async def test_a_value_the_device_does_not_keep_is_reported(
    hass: HomeAssistant, pwm_unit: MockModbusUnit
) -> None:
    """A module that acknowledges the write and keeps another word is not trusted."""
    entry = await _setup(hass, _entry())
    entity_id = _entity_id(hass, entry, "frequency_pwm_1")

    with (
        patch.object(pwm_unit, "write_register", new_callable=AsyncMock),
        pytest.raises(HomeAssistantError) as error,
    ):
        await hass.services.async_call(
            "number",
            "set_value",
            {"entity_id": entity_id, "value": 432},
            blocking=True,
        )

    assert error.value.translation_key == "not_stored"
    assert error.value.translation_placeholders == {"requested": "432", "stored": "1000"}


async def test_one_lost_poll_hides_the_numbers(
    hass: HomeAssistant, pwm_unit: MockModbusUnit
) -> None:
    """The block is the only subsystem, so a failed read makes the numbers unknown."""
    entry = await _setup(hass, _entry())
    entity_id = _entity_id(hass, entry, "frequency_pwm_1")
    pwm_unit.fail_requests(ModbusTimeoutError())

    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    assert hass.states.get(entity_id).state == STATE_UNAVAILABLE
    assert entry.state is ConfigEntryState.LOADED


async def test_three_lost_polls_make_the_entry_unavailable(
    hass: HomeAssistant, pwm_unit: MockModbusUnit
) -> None:
    """A module that stays silent loses the whole entry, and comes back by itself."""
    entry = await _setup(hass, _entry())
    entity_id = _entity_id(hass, entry, "duty_pwm_1")

    pwm_unit.fail_requests(ModbusTimeoutError())
    for _ in range(3):
        await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == STATE_UNAVAILABLE

    pwm_unit.fail_requests(None)
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == "50.0"


async def test_a_silent_module_at_setup_is_not_ready(hass: HomeAssistant) -> None:
    """The first poll proves the link, so a silent module keeps the entry unloaded."""
    unit = MockModbusConnection().for_unit(1)
    unit.fail_requests(ModbusTimeoutError())
    entry = _entry()
    entry.add_to_hass(hass)

    with patch(SETUP_UNIT, return_value=unit):
        assert not await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_setpoints_survive_neither_power_nor_a_restart(
    hass: HomeAssistant, pwm_unit: MockModbusUnit
) -> None:
    """The numbers always show the device: nothing is written or restored at start."""
    entry = await _setup(hass, _entry())
    writes: list[Any] = []
    pwm_unit.on_write(writes.append)
    entity_id = _entity_id(hass, entry, "frequency_pwm_1")

    # A power cycle brings the module back on its own defaults.
    pwm_unit.holding[FREQUENCY_1] = 1000
    pwm_unit.holding[DUTY_1] = 50
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    assert hass.states.get(entity_id).state == "1000.0"
    assert writes == []


async def test_a_restart_does_not_restore_a_value(
    hass: HomeAssistant, pwm_unit: MockModbusUnit
) -> None:
    """Reloading the entry reads the device instead of writing the last value back."""
    entry = await _setup(hass, _entry())
    entity_id = _entity_id(hass, entry, "frequency_pwm_1")
    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": entity_id, "value": 432},
        blocking=True,
    )
    await hass.async_block_till_done()

    pwm_unit.holding[FREQUENCY_1] = 1000
    writes: list[Any] = []
    pwm_unit.on_write(writes.append)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get(entity_id).state == "1000.0"
    assert writes == []


async def test_the_family_needs_no_model_step(hass: HomeAssistant) -> None:
    """One profile and no Product ID: the entry is created right after the link."""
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
    check.assert_awaited_once()


def _labels() -> dict[str, dict[str, str]]:
    """The family labels of every translation file, by file name."""
    component = Path(__file__).resolve().parents[1] / "custom_components" / "eletechsup"
    return {
        name: json.loads((component / name).read_text("utf-8"))["selector"]["family"]["options"]
        for name in ("strings.json", "translations/en.json", "translations/ru.json")
    }


def test_the_family_has_a_label_in_every_language() -> None:
    """A family without a label would show its key in the wizard."""
    for name, options in _labels().items():
        assert options.get(FAMILY), name


async def test_the_wizard_offers_the_family(hass: HomeAssistant) -> None:
    """The selector lists the family, so the entry can be created from the UI."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    family_field = next(iter(result["data_schema"].schema.values()))
    options = [
        option["value"] if isinstance(option, dict) else option
        for option in family_field.config["options"]
    ]

    assert FAMILY in options


async def test_the_diagnostics_carry_the_pwm_registers(
    hass: HomeAssistant, pwm_unit: MockModbusUnit, snapshot: Any
) -> None:
    """The raw dump reads every block, so the frequencies and duties are in the file."""
    from custom_components.eletechsup.diagnostics import (  # noqa: PLC0415 - one test needs it
        async_get_config_entry_diagnostics,
    )

    entry = await _setup(hass, _entry())

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    diagnostics.pop("versions")

    assert diagnostics["family"] == FAMILY
    assert diagnostics["settings"]["return_time_ms"] == 0
    assert "product_id" not in diagnostics["settings"]
    assert "state" not in diagnostics
    assert diagnostics["raw"]["holding"][FREQUENCY_1] == 1000
    assert diagnostics["raw"]["holding"][DUTY_1] == 50
    assert diagnostics == snapshot
