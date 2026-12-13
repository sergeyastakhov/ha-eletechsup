"""RYR: relay-only family, marking-based model step and the command action."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Any
from unittest.mock import AsyncMock, patch

import pytest
from eletechsup_modbus_library import family_for
from homeassistant import config_entries, data_entry_flow
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from modbus_connection import ModbusExceptionError, ModbusTimeoutError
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
MODEL = "RYR416C"


@pytest.fixture
def ryr_unit() -> MockModbusUnit:
    """A unit holding a live 416C with factory settings and relays off."""
    unit = MockModbusConnection().for_unit(1)
    unit.holding.update(
        {
            0x0080: 0,
            0x0081: 0,
            0x00FB: 0,
            0x00FC: 0,
            0x00FD: 1,
            0x00FE: 0,
            0x00FF: 0,
        }
    )
    return unit


def _entry(model: str, unit_id: int = 1) -> MockConfigEntry:
    """An entry for one RYR model."""
    return MockConfigEntry(
        domain=DOMAIN,
        title=f"{model} (192.168.1.50:502 #{unit_id})",
        data={
            CONF_TYPE: TYPE_TCP,
            CONF_FAMILY: "ryr",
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


def _unique_ids(hass: HomeAssistant, entry: MockConfigEntry, domain: str) -> list[str]:
    """The unique ids of one platform of an entry."""
    return [
        item.unique_id
        for item in er.async_get(hass).entities.get_entries_for_config_entry_id(entry.entry_id)
        if item.domain == domain
    ]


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


def _device_id(hass: HomeAssistant, entry: MockConfigEntry) -> str:
    """The device registry id of an entry."""
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, entry.entry_id), entry.entry_id
    )
    assert device is not None
    return device.id


async def _call_command(hass: HomeAssistant, device_id: str, **data: Any) -> None:
    """Call the command action for one device."""
    await hass.services.async_call(
        DOMAIN,
        SERVICE_SEND_DIGITAL_OUTPUT_COMMAND,
        {"device_id": device_id, **data},
        blocking=True,
    )


async def test_config_flow_offers_the_four_marking_models(hass: HomeAssistant) -> None:
    """RYR has no Product ID, so the user picks one of four markings."""
    with patch(CHECK_FAMILY, new_callable=AsyncMock):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_FAMILY: "ryr", CONF_TYPE: TYPE_TCP}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "192.168.1.50", CONF_PORT: 502, CONF_UNIT_ID: 1},
        )

        assert result["step_id"] == "model_by_marking"
        assert _options(result["data_schema"], CONF_MODEL) == [
            "RYR404A",
            "RYR408B",
            "RYR416C",
            "RYR432D",
        ]

        with pytest.raises(data_entry_flow.InvalidData):
            await hass.config_entries.flow.async_configure(result["flow_id"], {})

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_MODEL: MODEL}
        )

    assert result["type"] is data_entry_flow.FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_FAMILY] == "ryr"
    assert result["data"][CONF_MODEL] == MODEL


async def test_the_family_check_reads_the_settings_block(
    hass: HomeAssistant, ryr_unit: MockModbusUnit
) -> None:
    """A RYR without Product ID is proved by its five-register settings block."""

    @asynccontextmanager
    async def temporary_unit(*_args: Any, **_kwargs: Any):
        yield ryr_unit

    data = {
        CONF_TYPE: TYPE_TCP,
        CONF_HOST: "192.168.1.50",
        CONF_PORT: 502,
        CONF_UNIT_ID: 1,
    }
    with patch(TEMPORARY_UNIT, side_effect=temporary_unit):
        await async_check_family(hass, data, family_for("ryr"))

    assert [(event.address, event.count) for event in ryr_unit.read_events] == [(0x00FB, 5)]


async def test_416c_has_switches_and_no_inputs(
    hass: HomeAssistant, ryr_unit: MockModbusUnit
) -> None:
    """The family creates one switch per relay and never a binary sensor."""
    entry = await _setup(hass, _entry(MODEL), ryr_unit)

    switches = _unique_ids(hass, entry, "switch")
    assert len(switches) == 16
    assert _unique_ids(hass, entry, "binary_sensor") == []


async def test_432d_has_thirty_two_switches(hass: HomeAssistant, ryr_unit: MockModbusUnit) -> None:
    """The 32-channel profile reads both mask registers and creates 32 switches."""
    entry = await _setup(hass, _entry("RYR432D"), ryr_unit)

    assert len(_unique_ids(hass, entry, "switch")) == 32
    assert _unique_ids(hass, entry, "binary_sensor") == []
    first_read = ryr_unit.read_events[0]
    assert (first_read.address, first_read.count) == (0x0080, 2)


async def test_switch_writes_one_coil_and_keeps_neighbours(
    hass: HomeAssistant, ryr_unit: MockModbusUnit
) -> None:
    """Turning on one relay is one coil write, not a mask rewrite."""
    entry = await _setup(hass, _entry(MODEL), ryr_unit)
    entity_id = er.async_get(hass).async_get_entity_id(
        "switch", DOMAIN, f"{entry.entry_id}_relay_3"
    )
    assert entity_id is not None
    writes = []
    ryr_unit.on_write(writes.append)

    await hass.services.async_call("switch", "turn_on", {"entity_id": entity_id}, blocking=True)
    await hass.async_block_till_done()

    assert [(event.register_type, event.address, event.values) for event in writes] == [
        ("coil", 2, [True])
    ]
    assert ryr_unit.holding[0x0080] == 0


async def test_ryr_settings_entities(hass: HomeAssistant, ryr_unit: MockModbusUnit) -> None:
    """RYR has the answer delay and three diagnostics, but no relation or Product ID."""
    entry = await _setup(hass, _entry(MODEL), ryr_unit)

    assert _unique_ids(hass, entry, "number") == [f"{entry.entry_id}_return_time"]
    assert _unique_ids(hass, entry, "select") == []
    sensors = set(_unique_ids(hass, entry, "sensor"))
    assert f"{entry.entry_id}_bus_address" in sensors
    assert f"{entry.entry_id}_baudrate" in sensors
    assert f"{entry.entry_id}_parity" in sensors
    assert f"{entry.entry_id}_product_id" not in sensors
    assert f"{entry.entry_id}_auto_report" not in sensors

    number_id = er.async_get(hass).async_get_entity_id(
        "number", DOMAIN, f"{entry.entry_id}_return_time"
    )
    assert number_id is not None
    er.async_get(hass).async_update_entity(number_id, disabled_by=None)
    with patch(SETUP_UNIT, return_value=ryr_unit):
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
    state = hass.states.get(number_id)
    assert state is not None
    assert float(state.attributes["max"]) == 1000
    assert float(state.attributes["step"]) == 40


async def test_bus_dialog_for_ryr_has_only_parity(
    hass: HomeAssistant, ryr_unit: MockModbusUnit
) -> None:
    """The DIP speed and address are not offered for writing."""
    entry = await _setup(hass, _entry(MODEL), ryr_unit)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is data_entry_flow.FlowResultType.FORM
    markers = list(result["data_schema"].schema)
    assert not any(marker == CONF_BAUDRATE for marker in markers)
    assert not any(marker == CONF_UNIT_ID for marker in markers)
    assert any(marker == CONF_PARITY for marker in markers)


async def test_ryr_confirms_only_parity(hass: HomeAssistant, ryr_unit: MockModbusUnit) -> None:
    """Confirming the RYR dialog writes one parity register and no speed frame."""
    entry = await _setup(hass, _entry(MODEL), ryr_unit)
    writes = []
    ryr_unit.on_write(writes.append)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_PARITY: "E"}
    )
    assert result["step_id"] == "confirm"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_CONFIRM: True}
    )

    assert result["type"] is data_entry_flow.FlowResultType.CREATE_ENTRY
    assert [(event.address, event.values) for event in writes] == [(0x00FF, [1])]


async def test_ryr_cancel_writes_nothing(hass: HomeAssistant, ryr_unit: MockModbusUnit) -> None:
    """Refusing the confirmation keeps the form open and the bus untouched."""
    entry = await _setup(hass, _entry(MODEL), ryr_unit)
    writes = []
    ryr_unit.on_write(writes.append)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_PARITY: "E"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_CONFIRM: False}
    )

    assert result["type"] is data_entry_flow.FlowResultType.FORM
    assert result["errors"] == {"base": "not_confirmed"}
    assert writes == []


@pytest.mark.parametrize(
    ("command", "value"),
    [
        ("on", 0x0100),
        ("off", 0x0200),
        ("toggle", 0x0300),
        ("interlock", 0x0400),
        ("momentary", 0x0500),
    ],
)
async def test_action_writes_each_plain_command(
    hass: HomeAssistant, ryr_unit: MockModbusUnit, command: str, value: int
) -> None:
    """Every plain command goes to the selected channel register."""
    entry = await _setup(hass, _entry(MODEL), ryr_unit)
    writes = []
    ryr_unit.on_write(writes.append)

    await _call_command(hass, _device_id(hass, entry), channel=3, command=command)

    assert [(event.address, event.values) for event in writes] == [(2, [value])]


async def test_action_writes_delay(hass: HomeAssistant, ryr_unit: MockModbusUnit) -> None:
    """A delayed command packs the seconds into the low byte."""
    entry = await _setup(hass, _entry(MODEL), ryr_unit)
    writes = []
    ryr_unit.on_write(writes.append)

    await _call_command(
        hass,
        _device_id(hass, entry),
        channel=2,
        command="delay",
        delay_seconds=2,
    )

    assert [(event.address, event.values) for event in writes] == [(1, [0x0602])]


@pytest.mark.parametrize(("seconds", "value"), [(0, 0x0600), (255, 0x06FF)])
async def test_action_writes_delay_boundaries(
    hass: HomeAssistant, ryr_unit: MockModbusUnit, seconds: int, value: int
) -> None:
    """The low byte accepts both ends of the documented delay range."""
    entry = await _setup(hass, _entry(MODEL), ryr_unit)
    writes = []
    ryr_unit.on_write(writes.append)

    await _call_command(
        hass,
        _device_id(hass, entry),
        channel=1,
        command="delay",
        delay_seconds=seconds,
    )

    assert [(event.address, event.values) for event in writes] == [(0, [value])]


@pytest.mark.parametrize(("command", "value"), [("all_on", 0x0700), ("all_off", 0x0800)])
async def test_action_global_command_uses_the_chosen_channel(
    hass: HomeAssistant, ryr_unit: MockModbusUnit, command: str, value: int
) -> None:
    """The caller chooses the register that carries the global command."""
    entry = await _setup(hass, _entry(MODEL), ryr_unit)
    writes = []
    ryr_unit.on_write(writes.append)

    await _call_command(hass, _device_id(hass, entry), channel=5, command=command)

    assert [(event.address, event.values) for event in writes] == [(4, [value])]


@pytest.mark.parametrize(
    "data",
    [
        {"channel": 0, "command": "on"},
        {"channel": 33, "command": "on"},
        {"channel": 1, "command": "no_such_command"},
        {"channel": 1, "command": "delay"},
        {"channel": 1, "command": "toggle", "delay_seconds": 2},
        {"channel": 1, "command": "delay", "delay_seconds": 256},
    ],
)
async def test_action_rejects_bad_input(
    hass: HomeAssistant, ryr_unit: MockModbusUnit, data: dict[str, Any]
) -> None:
    """Bad values are translated service errors before a frame is sent."""
    entry = await _setup(hass, _entry(MODEL), ryr_unit)
    writes = []
    ryr_unit.on_write(writes.append)

    with pytest.raises(ServiceValidationError):
        await _call_command(hass, _device_id(hass, entry), **data)

    assert writes == []


async def test_action_requires_one_device(hass: HomeAssistant, ryr_unit: MockModbusUnit) -> None:
    """A call without a target cannot guess which module to command."""
    await _setup(hass, _entry(MODEL), ryr_unit)

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_SEND_DIGITAL_OUTPUT_COMMAND,
            {"channel": 1, "command": "on"},
            blocking=True,
        )


async def test_action_rejects_multiple_devices(
    hass: HomeAssistant, ryr_unit: MockModbusUnit
) -> None:
    """A target that resolves to two modules is ambiguous."""
    first = await _setup(hass, _entry("RYR404A", 1), ryr_unit)
    second_unit = MockModbusConnection().for_unit(2)
    second_unit.holding.update({0x0080: 0, 0x00FB: 0, 0x00FC: 0, 0x00FD: 2, 0x00FE: 0, 0x00FF: 0})
    second = await _setup(hass, _entry("RYR404A", 2), second_unit)

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_SEND_DIGITAL_OUTPUT_COMMAND,
            {
                "device_id": [_device_id(hass, first), _device_id(hass, second)],
                "channel": 1,
                "command": "on",
            },
            blocking=True,
        )


async def test_action_rejects_a_family_without_commands(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """The action is shared, but a mask-only family cannot execute it."""
    with pytest.raises(ServiceValidationError):
        await _call_command(hass, _device_id(hass, loaded_entry), channel=1, command="toggle")


async def test_diagnostics_of_ryr(hass: HomeAssistant, ryr_unit: MockModbusUnit) -> None:
    """Diagnostics carry RYR settings and masks without a Product ID or auto-report."""
    entry = await _setup(hass, _entry(MODEL), ryr_unit)

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)

    assert diagnostics["family"] == "ryr"
    assert diagnostics["model"] == MODEL
    assert "product_id" not in diagnostics["settings"]
    assert "auto_report_seconds" not in diagnostics["settings"]
    assert diagnostics["settings"]["address"] == 1
    assert diagnostics["settings"]["baudrate"] == 9600
    assert diagnostics["state"] == {"outputs_mask": 0}
    assert 0x00FB in diagnostics["raw"]["holding"]
    assert 0x00FF in diagnostics["raw"]["holding"]


async def test_the_service_is_registered(hass: HomeAssistant, ryr_unit: MockModbusUnit) -> None:
    """The action is registered when the integration is set up."""
    await _setup(hass, _entry(MODEL), ryr_unit)

    assert hass.services.has_service(DOMAIN, SERVICE_SEND_DIGITAL_OUTPUT_COMMAND)


async def test_a_family_without_periods_disables_nothing(
    hass: HomeAssistant, ryr_unit: MockModbusUnit
) -> None:
    """The repair writes no frame for a family whose block declares no period."""
    entry = await _setup(hass, _entry(MODEL), ryr_unit)
    writes: list[Any] = []
    ryr_unit.on_write(writes.append)

    await entry.runtime_data.async_disable_auto_report()

    assert writes == []


@pytest.mark.parametrize(
    ("failure", "key"),
    [
        pytest.param(ModbusTimeoutError(), "no_answer", id="no-answer"),
        pytest.param(
            ModbusExceptionError(3, "illegal data value"), "device_rejected", id="refused"
        ),
    ],
)
async def test_a_failed_command_is_reported(
    hass: HomeAssistant, ryr_unit: MockModbusUnit, failure: Exception, key: str
) -> None:
    """A command the module refused and one that never arrived read differently."""
    entry = await _setup(hass, _entry(MODEL), ryr_unit)
    ryr_unit.fail_write(0x0000, failure)

    with pytest.raises(HomeAssistantError) as error:
        await _call_command(hass, _device_id(hass, entry), channel=1, command="toggle")

    assert error.value.translation_key == key
