"""The master: link choice, family, the model read from the device and reconfiguration."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any
from unittest.mock import AsyncMock, patch

import pytest
from eletechsup_modbus_library import (
    FAMILY_10IOAXX,
    Blocks,
    DeviceFamily,
    DeviceProfile,
    families,
    profiles_for_family,
)
from homeassistant import config_entries, data_entry_flow
from homeassistant.const import CONF_DEVICE, CONF_HOST, CONF_PORT
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from modbus_connection import ModbusConnectionError, ModbusExceptionError, ModbusTimeoutError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.eletechsup.const import (
    CONF_BAUDRATE,
    CONF_FAMILY,
    CONF_MESSAGE_SPACING_MS,
    CONF_MODEL,
    CONF_PARITY,
    CONF_STOPBITS,
    CONF_TYPE,
    CONF_UNIT_ID,
    DOMAIN,
    SUPPORTED_FAMILIES,
    TYPE_SERIAL,
    TYPE_TCP,
)
from custom_components.eletechsup.helpers import YAML_HUBS_STORE
from custom_components.eletechsup.transports import TRANSPORTS

if TYPE_CHECKING:
    import probatio
    from homeassistant.core import HomeAssistant

FLOW = "custom_components.eletechsup.config_flow"
MODEL_10IOA08 = "10IOA08"
PROFILE_PATHS = {
    "profile_for_product_id": f"{FLOW}.profile_for_product_id",
    "profiles_for_family": f"{FLOW}.profiles_for_family",
    "require_profile": f"{FLOW}.require_profile",
}


def _marker(schema: probatio.Schema, key: str) -> probatio.Marker:
    """The schema marker for one field."""
    return next(marker for marker in schema.schema if marker == key)


def _default(schema: probatio.Schema, key: str) -> Any:
    """The value a field starts with, or ``None`` when it has no default."""
    default = getattr(_marker(schema, key), "default", None)
    return default() if callable(default) else None


def _options(schema: probatio.Schema, key: str) -> Any:
    """The choices a select field offers, also when it is wrapped in ``All``."""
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


async def _open_link(
    hass: HomeAssistant, step: str, family: str = FAMILY_10IOAXX.key
) -> dict[str, Any]:
    """Start the flow, name the family and the transport, open the link form."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_FAMILY: family, CONF_TYPE: step}
    )


async def _open_reconfigure(hass: HomeAssistant, entry: MockConfigEntry) -> dict[str, Any]:
    """Start the reconfigure flow of an entry."""
    return await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": entry.entry_id},
    )


def _profile(model: str, product_id: int) -> DeviceProfile:
    """A profile of the family, as the wizard sees it."""
    return DeviceProfile(
        family=FAMILY_10IOAXX,
        model=model,
        name=f"{model} test profile",
        digital_inputs=4,
        digital_outputs=4,
        product_ids=(product_id,),
    )


async def test_the_first_step_asks_the_family_and_the_link(hass: HomeAssistant) -> None:
    """The family decides the baud rates, so it is asked before the link form."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    schema = result["data_schema"]

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert _options(schema, CONF_FAMILY) == list(SUPPORTED_FAMILIES)
    # An explicit empty default: without it the front end preselects the first option.
    assert _default(schema, CONF_FAMILY) == ""
    assert _options(schema, CONF_TYPE) == [TYPE_SERIAL, TYPE_TCP]
    assert _default(schema, CONF_TYPE) == TYPE_SERIAL


async def test_the_first_step_without_a_family_is_rejected(hass: HomeAssistant) -> None:
    """The standard schema validation keeps the form on this step."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    with pytest.raises(data_entry_flow.InvalidData):
        await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_TYPE: TYPE_TCP})

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_FAMILY: FAMILY_10IOAXX.key, CONF_TYPE: TYPE_TCP}
    )
    assert result["step_id"] == TYPE_TCP


async def test_the_empty_family_entry_is_rejected(hass: HomeAssistant) -> None:
    """The empty entry only keeps the field blank; it is not a family to configure."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    with pytest.raises(data_entry_flow.InvalidData):
        await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_FAMILY: "", CONF_TYPE: TYPE_TCP}
        )

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_FAMILY: FAMILY_10IOAXX.key, CONF_TYPE: TYPE_TCP}
    )
    assert result["step_id"] == TYPE_TCP


async def test_the_model_step_follows_a_successful_read(
    hass: HomeAssistant, read_product_id: AsyncMock, tcp_form: dict[str, Any]
) -> None:
    """The product ID is read once and the found model is pre-filled."""
    result = await _open_link(hass, TYPE_TCP)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], tcp_form)

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "model"
    assert result["description_placeholders"] == {"product_id": "1008"}
    assert _default(result["data_schema"], CONF_MODEL) == MODEL_10IOA08
    assert _options(result["data_schema"], CONF_MODEL) == [
        profile.model for profile in profiles_for_family(FAMILY_10IOAXX.key)
    ]
    read_product_id.assert_awaited_once()


async def test_the_entry_is_created_from_the_link_and_the_model(
    hass: HomeAssistant, tcp_form: dict[str, Any]
) -> None:
    """Confirming the model creates the entry, titled after the model and the link."""
    result = await _open_link(hass, TYPE_TCP)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], tcp_form)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_MODEL: MODEL_10IOA08}
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "10IOA08 (192.168.1.50:502 #1)"
    assert result["data"] == {
        CONF_TYPE: TYPE_TCP,
        CONF_FAMILY: FAMILY_10IOAXX.key,
        CONF_HOST: "192.168.1.50",
        CONF_PORT: 502,
        CONF_UNIT_ID: 1,
        CONF_MODEL: MODEL_10IOA08,
        CONF_MESSAGE_SPACING_MS: 0,
    }
    assert result["result"].unique_id == "tcp:192.168.1.50:502#1"


async def test_message_spacing_is_stored_without_changing_the_unique_id(
    hass: HomeAssistant, tcp_form: dict[str, Any]
) -> None:
    """A link parameter is saved in the entry but does not name the device."""
    result = await _open_link(hass, TYPE_TCP)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**tcp_form, CONF_MESSAGE_SPACING_MS: 100}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_MODEL: MODEL_10IOA08}
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_MESSAGE_SPACING_MS] == 100
    assert result["result"].unique_id == "tcp:192.168.1.50:502#1"


async def test_message_spacing_above_the_limit_is_rejected(
    hass: HomeAssistant, tcp_form: dict[str, Any]
) -> None:
    """The selector refuses a value the library would refuse before a frame."""
    result = await _open_link(hass, TYPE_TCP)

    with pytest.raises(data_entry_flow.InvalidData):
        await hass.config_entries.flow.async_configure(
            result["flow_id"], {**tcp_form, CONF_MESSAGE_SPACING_MS: 60001}
        )


@pytest.mark.parametrize(
    ("product_id", "model"),
    [
        (2508, "25IOA08"),
        (2516, "25IOB16"),
        (2532, "25IOC32"),
    ],
)
async def test_25io_models_come_from_the_product_id(
    hass: HomeAssistant,
    read_product_id: AsyncMock,
    tcp_form: dict[str, Any],
    product_id: int,
    model: str,
) -> None:
    """The 25IO family has three profiles and the Product ID picks one."""
    read_product_id.return_value = product_id

    result = await _open_link(hass, TYPE_TCP, family="25io")
    result = await hass.config_entries.flow.async_configure(result["flow_id"], tcp_form)

    assert result["step_id"] == "model"
    assert _default(result["data_schema"], CONF_MODEL) == model
    assert _options(result["data_schema"], CONF_MODEL) == [
        profile.model for profile in profiles_for_family("25io")
    ]


async def test_the_serial_form_starts_from_the_factory_link(
    hass: HomeAssistant,
) -> None:
    """An untouched form submits 9600, no parity, one stop bit and address 1."""
    result = await _open_link(hass, TYPE_SERIAL)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_DEVICE: "/dev/ttyUSB0"},
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_MODEL: MODEL_10IOA08}
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_BAUDRATE] == 9600
    assert result["data"][CONF_PARITY] == "N"
    assert result["data"][CONF_STOPBITS] == 1
    assert result["data"][CONF_UNIT_ID] == 1
    assert result["result"].unique_id == "serial:/dev/ttyUSB0:9600:N:1#1"


async def test_the_baud_rate_is_a_choice_from_the_family(hass: HomeAssistant) -> None:
    """A number box invited 9601; the family says which rates exist at all."""
    result = await _open_link(hass, TYPE_SERIAL)
    schema = result["data_schema"]

    assert _options(schema, CONF_BAUDRATE) == [str(rate) for rate in FAMILY_10IOAXX.baudrates]
    assert _default(schema, CONF_BAUDRATE) == "9600"


async def test_a_baud_rate_outside_the_family_is_rejected(hass: HomeAssistant) -> None:
    """The selector refuses a rate the family does not declare, before any frame."""
    result = await _open_link(hass, TYPE_SERIAL)

    with pytest.raises(data_entry_flow.InvalidData):
        await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_DEVICE: "/dev/ttyUSB0", CONF_BAUDRATE: "9601"}
        )


@pytest.mark.parametrize("unit_id", [0, 64])
async def test_an_address_outside_the_family_range_is_rejected(
    hass: HomeAssistant, unit_id: int
) -> None:
    """The family's range, not a fixed limit, bounds the address field."""
    result = await _open_link(hass, TYPE_TCP)

    with pytest.raises(data_entry_flow.InvalidData):
        await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_HOST: "192.168.1.50", CONF_UNIT_ID: unit_id}
        )


async def test_a_wider_family_range_is_accepted(
    hass: HomeAssistant, tcp_form: dict[str, Any]
) -> None:
    """A family with a wider range accepts an address the built-in one refuses."""
    wide = DeviceFamily(
        key=FAMILY_10IOAXX.key,
        name="10IOAXX",
        build=lambda unit, profile: Blocks(),
        min_address=1,
        max_address=247,
        max_return_time_steps=1000,
    )
    with patch(f"{FLOW}.family_for", return_value=wide):
        result = await _open_link(hass, TYPE_TCP)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {**tcp_form, CONF_UNIT_ID: 200}
        )

    assert result["step_id"] == "model"


@pytest.mark.parametrize(
    "baudrate",
    [
        pytest.param("19200", id="string-from-the-selector"),
        pytest.param(19200, id="number-from-the-frontend"),
    ],
)
async def test_the_baud_rate_is_stored_as_a_number(
    hass: HomeAssistant, baudrate: str | int
) -> None:
    """Both forms of the value end up as the integer the transport needs."""
    result = await _open_link(hass, TYPE_SERIAL)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_DEVICE: "/dev/ttyUSB0", CONF_BAUDRATE: baudrate}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_MODEL: MODEL_10IOA08}
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_BAUDRATE] == 19200
    assert result["result"].unique_id == "serial:/dev/ttyUSB0:19200:N:1#1"


@pytest.mark.parametrize(
    "stopbits",
    [
        pytest.param("1", id="string-from-the-selector"),
        pytest.param(1, id="number-from-the-frontend"),
    ],
)
async def test_stop_bits_are_accepted_in_either_form(
    hass: HomeAssistant, stopbits: str | int
) -> None:
    """A browser sends the option as a string, a test or a script may send a number."""
    result = await _open_link(hass, TYPE_SERIAL)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_DEVICE: "/dev/ttyUSB0",
            CONF_STOPBITS: stopbits,
        },
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_MODEL: MODEL_10IOA08}
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_STOPBITS] == 1


async def test_an_unknown_product_id_leaves_the_model_empty(
    hass: HomeAssistant, read_product_id: AsyncMock, tcp_form: dict[str, Any]
) -> None:
    """A value the family does not know is shown, but never turned into a model."""
    read_product_id.return_value = 4242
    result = await _open_link(hass, TYPE_TCP)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], tcp_form)

    assert result["step_id"] == "model"
    assert result["description_placeholders"] == {"product_id": "4242"}
    assert _default(result["data_schema"], CONF_MODEL) == ""

    with pytest.raises(data_entry_flow.InvalidData):
        await hass.config_entries.flow.async_configure(result["flow_id"], {})

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_MODEL: "10IOA04"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_MODEL] == "10IOA04"


async def test_another_model_can_be_chosen(hass: HomeAssistant, tcp_form: dict[str, Any]) -> None:
    """A compatible module may report a known ID and still be another model."""
    result = await _open_link(hass, TYPE_TCP)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], tcp_form)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_MODEL: "10IOA04"}
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_MODEL] == "10IOA04"
    assert result["title"] == "10IOA04 (192.168.1.50:502 #1)"


@pytest.mark.parametrize(
    ("error", "key"),
    [
        pytest.param(ModbusTimeoutError(), "cannot_connect", id="no-answer"),
        pytest.param(
            ModbusExceptionError(2, "illegal data address"),
            "device_refused_read",
            id="refused-read",
        ),
        pytest.param(HomeAssistantError("taken"), "connection_conflict", id="link-taken"),
    ],
)
async def test_link_failures_have_their_own_messages(
    hass: HomeAssistant,
    read_product_id: AsyncMock,
    tcp_form: dict[str, Any],
    error: Exception,
    key: str,
) -> None:
    """A silent module, a foreign device and a taken link are different problems."""
    read_product_id.side_effect = error
    result = await _open_link(hass, TYPE_TCP)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], tcp_form)

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": key}
    assert not hass.config_entries.async_entries(DOMAIN)


async def test_a_missing_serial_device_says_it_is_missing(
    hass: HomeAssistant, read_product_id: AsyncMock
) -> None:
    """A path that does not exist is not the same as a port that will not open."""
    read_product_id.side_effect = ModbusConnectionError("could not open serial port")
    result = await _open_link(hass, TYPE_SERIAL)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_DEVICE: "/dev/ttyAMA99"},
    )

    assert result["errors"] == {"base": "port_missing"}
    assert result["description_placeholders"]["link"] == "/dev/ttyAMA99"


async def test_a_port_that_will_not_open_is_named(
    hass: HomeAssistant, read_product_id: AsyncMock, tmp_path: Path
) -> None:
    """An existing path that cannot be opened is not reported as missing."""
    device = tmp_path / "ttyUSB0"
    device.write_text("", encoding="utf-8")
    read_product_id.side_effect = ModbusConnectionError("permission denied")
    result = await _open_link(hass, TYPE_SERIAL)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_DEVICE: str(device)}
    )

    assert result["errors"] == {"base": "cannot_open_link"}


async def test_a_port_open_under_another_name_is_reported(
    hass: HomeAssistant, read_product_id: AsyncMock
) -> None:
    """The same device under two spellings looks free until the open fails."""
    read_product_id.side_effect = ModbusConnectionError("could not open")
    with patch(f"{FLOW}.same_device_under_another_path", return_value="/dev/serial/by-id/x"):
        result = await _open_link(hass, TYPE_SERIAL)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_DEVICE: "/dev/ttyUSB0"},
        )

    assert result["errors"] == {"base": "port_held_elsewhere"}
    assert result["description_placeholders"]["held"] == "/dev/serial/by-id/x"


async def test_a_port_held_by_a_yaml_setup_is_named(
    hass: HomeAssistant, read_product_id: AsyncMock
) -> None:
    """A `modbus:` entry in configuration.yaml keeps its port to itself."""
    hass.data[YAML_HUBS_STORE] = {"default": SimpleNamespace(endpoint=("serial", "/dev/ttyAMA0"))}
    read_product_id.side_effect = ModbusConnectionError("could not open")
    result = await _open_link(hass, TYPE_SERIAL)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_DEVICE: "/dev/ttyAMA0"},
    )

    assert result["errors"] == {"base": "port_used_by_yaml_hub"}
    assert result["description_placeholders"]["hub"] == "default"
    assert result["description_placeholders"]["link"] == "/dev/ttyAMA0"


async def test_a_failed_check_keeps_what_the_user_typed(
    hass: HomeAssistant, read_product_id: AsyncMock, tcp_form: dict[str, Any]
) -> None:
    """After a failure the form comes back with the settings, not the defaults."""
    submitted = {**tcp_form, CONF_UNIT_ID: 9}
    read_product_id.side_effect = ModbusTimeoutError()
    result = await _open_link(hass, TYPE_TCP)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], submitted)

    suggested = {
        marker.schema: marker.description["suggested_value"]
        for marker in result["data_schema"].schema
        if getattr(marker, "description", None)
    }
    assert suggested[CONF_UNIT_ID] == 9
    assert suggested[CONF_HOST] == submitted[CONF_HOST]


async def test_adding_the_same_module_twice_aborts(
    hass: HomeAssistant,
    read_product_id: AsyncMock,
    mock_entry: MockConfigEntry,
    tcp_form: dict[str, Any],
) -> None:
    """One module on one link is one entry, and no frame is sent to find that out."""
    mock_entry.add_to_hass(hass)

    result = await _open_link(hass, TYPE_TCP)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], tcp_form)

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    read_product_id.assert_not_awaited()


async def test_a_reloaded_page_does_not_block_a_new_attempt(hass: HomeAssistant) -> None:
    """A form abandoned by a page reload leaves nothing that refuses the next one."""
    abandoned = await _open_link(hass, "tcp")
    assert abandoned["type"] is FlowResultType.FORM

    retry = await _open_link(hass, "tcp")
    retry = await hass.config_entries.flow.async_configure(
        retry["flow_id"], {CONF_HOST: "192.168.1.50", CONF_PORT: 502, CONF_UNIT_ID: 1}
    )
    retry = await hass.config_entries.flow.async_configure(
        retry["flow_id"], {CONF_MODEL: MODEL_10IOA08}
    )

    assert retry["type"] is FlowResultType.CREATE_ENTRY


async def test_reconfigure_changes_the_address_and_keeps_the_rest(
    hass: HomeAssistant, mock_entry: MockConfigEntry
) -> None:
    """The family and the model stay; only the link and the address move."""
    mock_entry.add_to_hass(hass)
    new_form = {CONF_HOST: "192.168.1.51", CONF_PORT: 502, CONF_UNIT_ID: 5}

    with patch.object(hass.config_entries, "async_schedule_reload") as reload:
        result = await _open_reconfigure(hass, mock_entry)
        assert CONF_FAMILY not in result["data_schema"].schema
        assert CONF_MODEL not in result["data_schema"].schema
        result = await hass.config_entries.flow.async_configure(result["flow_id"], new_form)

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert mock_entry.data[CONF_UNIT_ID] == 5
    assert mock_entry.data[CONF_FAMILY] == FAMILY_10IOAXX.key
    assert mock_entry.data[CONF_MODEL] == MODEL_10IOA08
    assert mock_entry.unique_id == "tcp:192.168.1.51:502#5"
    assert mock_entry.title == "10IOA08 (192.168.1.51:502 #5)"
    reload.assert_called_once_with(mock_entry.entry_id)


async def test_reconfigure_sets_the_message_spacing(
    hass: HomeAssistant, mock_entry: MockConfigEntry
) -> None:
    """The link dialog can change the pause without renaming the device."""
    mock_entry.add_to_hass(hass)
    new_form = {
        CONF_HOST: "192.168.1.50",
        CONF_PORT: 502,
        CONF_UNIT_ID: 1,
        CONF_MESSAGE_SPACING_MS: 100,
    }

    with patch.object(hass.config_entries, "async_schedule_reload") as reload:
        result = await _open_reconfigure(hass, mock_entry)
        assert CONF_MESSAGE_SPACING_MS in result["data_schema"].schema
        result = await hass.config_entries.flow.async_configure(result["flow_id"], new_form)

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert mock_entry.data[CONF_MESSAGE_SPACING_MS] == 100
    assert mock_entry.unique_id == "tcp:192.168.1.50:502#1"
    reload.assert_called_once_with(mock_entry.entry_id)


async def test_a_failed_reconfigure_keeps_the_typed_address(
    hass: HomeAssistant, read_product_id: AsyncMock, mock_entry: MockConfigEntry
) -> None:
    """The edited address is shown again, not the stored one."""
    mock_entry.add_to_hass(hass)
    read_product_id.side_effect = ModbusTimeoutError()

    result = await _open_reconfigure(hass, mock_entry)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "192.168.1.50", CONF_PORT: 502, CONF_UNIT_ID: 9}
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}
    suggested = {
        marker.schema: marker.description["suggested_value"]
        for marker in result["data_schema"].schema
        if getattr(marker, "description", None)
    }
    assert suggested[CONF_UNIT_ID] == 9


async def test_reconfigure_refuses_a_module_another_entry_has(
    hass: HomeAssistant,
    read_product_id: AsyncMock,
    mock_entry: MockConfigEntry,
    tcp_form: dict[str, Any],
) -> None:
    """Two entries must not describe the same module on the bus, and no frame is sent."""
    mock_entry.add_to_hass(hass)
    MockConfigEntry(
        domain=DOMAIN,
        title="10IOA04 (192.168.1.50:502 #2)",
        data={CONF_TYPE: TYPE_TCP, **tcp_form, CONF_UNIT_ID: 2, CONF_MODEL: "10IOA04"},
        unique_id="tcp:192.168.1.50:502#2",
    ).add_to_hass(hass)

    result = await _open_reconfigure(hass, mock_entry)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "192.168.1.50", CONF_PORT: 502, CONF_UNIT_ID: 2}
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert mock_entry.data[CONF_UNIT_ID] == 1
    read_product_id.assert_not_awaited()


FAMILY_LABEL_FILES = ("strings.json", "translations/en.json", "translations/ru.json")


@pytest.mark.parametrize("name", FAMILY_LABEL_FILES)
def test_every_family_has_a_label(name: str) -> None:
    """A family without a label shows its key in the dropdown."""
    source = Path(__file__).resolve().parent.parent / "custom_components" / "eletechsup" / name
    payload = json.loads(source.read_text(encoding="utf-8"))
    labels = payload.get("selector", {}).get("family", {}).get("options", {})

    assert set(labels) == set(families()), f"{name}: family labels do not match the registry"
    assert all(labels.values()), f"{name}: an empty family label"


def test_the_registry_offers_one_connection_per_transport() -> None:
    """The type select comes from the registry, so a transport cannot be forgotten."""
    assert list(TRANSPORTS) == [TYPE_SERIAL, TYPE_TCP]


async def test_an_unknown_product_id_falls_back_to_the_only_model(
    hass: HomeAssistant, read_product_id: AsyncMock, tcp_form: dict[str, Any]
) -> None:
    """One profile needs no choice, whatever value the module reports."""
    profile = _profile("10IOA04", 1004)
    read_product_id.return_value = 4242
    with (
        patch(PROFILE_PATHS["profiles_for_family"], return_value=(profile,)),
        patch(PROFILE_PATHS["profile_for_product_id"], return_value=None),
    ):
        result = await _open_link(hass, TYPE_TCP)
        result = await hass.config_entries.flow.async_configure(result["flow_id"], tcp_form)

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_MODEL] == "10IOA04"
