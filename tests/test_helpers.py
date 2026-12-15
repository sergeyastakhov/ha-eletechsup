"""Unit tests for the small helpers the flow leans on."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import pytest
from eletechsup_modbus_library import (
    FAMILY_10IOAXX,
    FAMILY_N4AIA,
    FAMILY_R4D7G04,
    Blocks,
    family_for,
)
from homeassistant.const import CONF_DEVICE, CONF_HOST, CONF_PORT
from modbus_connection import ModbusTimeoutError
from modbus_connection.mock import MockModbusConnection, MockModbusUnit

from conftest import make_family, make_profile
from custom_components.eletechsup.const import (
    CONF_BAUDRATE,
    CONF_FAMILY,
    CONF_PARITY,
    CONF_STOPBITS,
    CONF_TYPE,
    CONF_UNIT_ID,
    TYPE_SERIAL,
    TYPE_TCP,
)
from custom_components.eletechsup.helpers import (
    CONNECTIONS_STORE,
    YAML_HUBS_STORE,
    async_check_family,
    create_link_label,
    create_modbus_params,
    create_title,
    create_unique_id,
    held_serial_links,
    present_serial_ports,
    same_device_under_another_path,
    serial_port_exists,
    yaml_hub_for,
    yaml_hubs_using,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Mapping

    from homeassistant.core import HomeAssistant


def serial(device: str) -> dict[str, Any]:
    """Form data for a serial link."""
    return {
        CONF_TYPE: TYPE_SERIAL,
        CONF_DEVICE: device,
        CONF_BAUDRATE: 9600,
        CONF_PARITY: "N",
        CONF_STOPBITS: 1,
        CONF_UNIT_ID: 1,
    }


def network() -> dict[str, Any]:
    """Form data for a network link."""
    return {CONF_TYPE: TYPE_TCP, CONF_HOST: "192.168.1.50", CONF_PORT: 502, CONF_UNIT_ID: 3}


def test_the_link_parameters_follow_the_transport() -> None:
    """Serial and network links build the parameter types the modbus component shares by."""
    serial_params = create_modbus_params(serial("/dev/ttyUSB0"))
    tcp_params = create_modbus_params(network())

    assert serial_params.device == "/dev/ttyUSB0"
    assert serial_params.baudrate == 9600
    assert serial_params.parity == "N"
    assert serial_params.stopbits == 1
    assert (tcp_params.host, tcp_params.port) == ("192.168.1.50", 502)


def test_the_unique_id_is_the_link_and_the_address() -> None:
    """Two devices on one link differ by their bus address, not by their model."""
    assert create_unique_id(serial("/dev/ttyUSB0")) == "serial:/dev/ttyUSB0:9600:N:1#1"
    assert create_unique_id(network()) == "tcp:192.168.1.50:502#3"


def test_the_title_names_the_model_the_link_and_the_address() -> None:
    """A user with two modules of one model tells them apart by the entry title."""
    assert create_title("10IOA08", network()) == "10IOA08 (192.168.1.50:502 #3)"
    assert create_title("10IOA04", serial("/dev/ttyUSB0")) == "10IOA04 (/dev/ttyUSB0 #1)"


def test_the_link_label_is_what_the_user_typed() -> None:
    """Errors name the port or the gateway, not a made-up label."""
    assert create_link_label(serial("/dev/ttyUSB0")) == "/dev/ttyUSB0"
    assert create_link_label(network()) == "192.168.1.50:502"


def test_a_network_link_has_no_serial_port(tmp_path: Path) -> None:
    """The port checks only apply to serial links."""
    assert serial_port_exists(network())
    assert not serial_port_exists(serial(str(tmp_path / "missing")))


def test_the_present_serial_ports_are_listed() -> None:
    """The debug log names the ports that exist, so a typo is visible at once."""
    ports = present_serial_ports()

    assert ports == sorted(ports)


def test_only_serial_links_are_listed(hass: HomeAssistant) -> None:
    """Network connections say nothing about a serial port."""
    hass.data[CONNECTIONS_STORE] = {
        ("serial", "/dev/ttyUSB0"): object(),
        ("tcp", "192.168.1.50:502"): object(),
    }

    assert held_serial_links(hass) == ["/dev/ttyUSB0"]


def test_nothing_is_held_without_a_store(hass: HomeAssistant) -> None:
    """A fresh Home Assistant has no connections at all."""
    assert held_serial_links(hass) == []
    assert same_device_under_another_path(hass, serial("/dev/ttyUSB0")) is None


def test_the_same_path_is_not_another_path(hass: HomeAssistant) -> None:
    """The port the user typed is not reported back as a different name."""
    hass.data[CONNECTIONS_STORE] = {("serial", "/dev/ttyUSB0"): object()}

    assert same_device_under_another_path(hass, serial("/dev/ttyUSB0")) is None


def test_a_symbolic_link_to_the_same_device_is_found(hass: HomeAssistant, tmp_path: Path) -> None:
    """`/dev/serial/by-id/...` and `/dev/ttyUSB0` are one device under two names."""
    device = tmp_path / "ttyUSB0"
    device.write_text("", encoding="utf-8")
    alias = tmp_path / "usb-adapter-port0"
    try:
        alias.symlink_to(device)
    except OSError, NotImplementedError:
        pytest.skip("this platform does not allow creating symbolic links")

    hass.data[CONNECTIONS_STORE] = {("serial", str(alias)): object()}

    assert same_device_under_another_path(hass, serial(str(device))) == str(alias)


def test_a_network_link_has_no_held_port(hass: HomeAssistant) -> None:
    """A TCP link cannot collide with a serial one."""
    hass.data[CONNECTIONS_STORE] = {("serial", "/dev/ttyUSB0"): object()}

    assert same_device_under_another_path(hass, network()) is None


def test_connection_keys_of_another_shape_are_ignored(hass: HomeAssistant) -> None:
    """The store is shared with other consumers, so its keys are not all ours."""
    hass.data[CONNECTIONS_STORE] = {"/dev/ttyUSB0": object(), ("serial",): object()}

    assert held_serial_links(hass) == []


def test_a_path_that_cannot_be_resolved_is_not_another_path(hass: HomeAssistant) -> None:
    """A link that cannot be resolved says nothing about the device behind it."""
    hass.data[CONNECTIONS_STORE] = {("serial", "/dev/ttyUSB0"): object()}
    with patch.object(Path, "resolve", side_effect=OSError("broken link")):
        assert same_device_under_another_path(hass, serial("/dev/ttyUSB0")) is None


def test_a_connection_reached_by_another_name_is_found(hass: HomeAssistant) -> None:
    """Two names that resolve to one device are the same port."""
    hass.data[CONNECTIONS_STORE] = {("serial", "/dev/serial/by-id/x"): object()}
    with patch.object(Path, "resolve", return_value=Path("/dev/ttyUSB0")):
        assert same_device_under_another_path(hass, serial("/dev/ttyUSB0")) == "/dev/serial/by-id/x"


def test_a_held_path_for_another_device_is_not_reported(hass: HomeAssistant) -> None:
    """A port held for a different device is somebody else's port, not this one."""
    hass.data[CONNECTIONS_STORE] = {("serial", "/dev/ttyUSB9"): object()}
    with patch.object(Path, "resolve", side_effect=[Path("/dev/ttyUSB0"), Path("/dev/ttyUSB9")]):
        assert same_device_under_another_path(hass, serial("/dev/ttyUSB0")) is None


def test_a_held_path_that_cannot_be_resolved_is_skipped(hass: HomeAssistant) -> None:
    """A broken name in the store is not the device the user submitted."""
    hass.data[CONNECTIONS_STORE] = {("serial", "/dev/ttyUSB9"): object()}
    with patch.object(Path, "resolve", side_effect=[Path("/dev/ttyUSB0"), OSError("broken link")]):
        assert same_device_under_another_path(hass, serial("/dev/ttyUSB0")) is None


class FakeHub:
    """Enough of a legacy ModbusHub for the checks."""

    def __init__(self, endpoint: tuple[str, str]) -> None:
        """Remember the endpoint the hub was given."""
        self.endpoint = endpoint


def test_yaml_hubs_are_listed_with_their_names(hass: HomeAssistant) -> None:
    """A YAML setup holds its port outside the shared registry."""
    hass.data[YAML_HUBS_STORE] = {"default": FakeHub(("serial", "/dev/ttyAMA0"))}

    assert yaml_hubs_using(hass) == [("default", "/dev/ttyAMA0")]


def test_non_serial_yaml_hubs_are_ignored(hass: HomeAssistant) -> None:
    """A TCP hub does not occupy a serial port, and the hub list stays empty."""
    hass.data[YAML_HUBS_STORE] = {"default": FakeHub(("tcp", "192.168.1.50"))}

    assert yaml_hubs_using(hass) == []


def test_the_hub_holding_the_same_port_is_named(hass: HomeAssistant) -> None:
    """Exactly the device submitted, held by a hub, is the clearest case."""
    hass.data[YAML_HUBS_STORE] = {"default": FakeHub(("serial", "/dev/ttyAMA0"))}

    assert yaml_hub_for(hass, serial("/dev/ttyAMA0")) == "default"
    assert yaml_hub_for(hass, serial("/dev/ttyAMA4")) is None
    assert yaml_hub_for(hass, network()) is None


def test_a_hub_reached_by_another_name_is_found(hass: HomeAssistant) -> None:
    """The hub keeps the name it was configured with, which may differ from ours."""
    hass.data[YAML_HUBS_STORE] = {"default": FakeHub(("serial", "/dev/serial0"))}
    with patch.object(Path, "resolve", return_value=Path("/dev/ttyAMA0")):
        assert yaml_hub_for(hass, serial("/dev/ttyAMA0")) == "default"


def test_a_hub_whose_path_cannot_be_resolved_is_skipped(hass: HomeAssistant) -> None:
    """A broken link in the hub is not a reason to crash the form."""
    hass.data[YAML_HUBS_STORE] = {"default": FakeHub(("serial", "/dev/ttyAMA9"))}
    with patch.object(Path, "resolve", side_effect=OSError("broken link")):
        assert yaml_hub_for(hass, serial("/dev/ttyAMA0")) is None


def test_a_hub_using_a_link_to_the_same_port_is_found(hass: HomeAssistant, tmp_path: Path) -> None:
    """`/dev/serial0` is usually a link to `/dev/ttyAMA0`, and the hub keeps its own name."""
    device = tmp_path / "ttyAMA0"
    device.write_text("", encoding="utf-8")
    alias = tmp_path / "serial0"
    try:
        alias.symlink_to(device)
    except OSError, NotImplementedError:
        pytest.skip("this platform does not allow creating symbolic links")

    hass.data[YAML_HUBS_STORE] = {"modbus_hub_0": FakeHub(("serial", str(alias)))}

    assert yaml_hub_for(hass, serial(str(device))) == "modbus_hub_0"


async def test_the_check_reads_the_settings_window_of_a_family_with_product_id(
    hass: HomeAssistant,
) -> None:
    """One settings read proves the link and gives the Product ID it contains."""
    unit = MockModbusConnection().for_unit(3)
    unit.holding.update({0x00F7: 1008, 0x00FD: 3, 0x00FE: 3, 0x00FF: 0})
    seen: dict[str, Any] = {}

    @asynccontextmanager
    async def temporary_unit(
        hass: HomeAssistant, params: Mapping[str, Any], unit_id: int
    ) -> AsyncIterator[MockModbusUnit]:
        seen["unit_id"] = unit_id
        yield unit

    with patch("custom_components.eletechsup.helpers.async_get_temporary_unit", temporary_unit):
        product_id = await async_check_family(
            hass, {**network(), CONF_FAMILY: FAMILY_10IOAXX.key}, FAMILY_10IOAXX
        )

    assert product_id == 1008
    assert seen["unit_id"] == 3
    assert [(event.address, event.count) for event in unit.read_events] == [
        (0x00F7, 1),
        (0x00F7, 1),
        (0x00F7, 1),
        (0x00F7, 9),
    ]


async def test_the_check_reads_two_windows_of_a_split_settings_block(
    hass: HomeAssistant,
) -> None:
    """A family whose window is split pays two requests and reports its own ID."""
    unit = MockModbusConnection().for_unit(1)
    unit.holding[0x00F7] = 2508

    @asynccontextmanager
    async def temporary_unit(
        hass: HomeAssistant, params: Mapping[str, Any], unit_id: int
    ) -> AsyncIterator[MockModbusUnit]:
        yield unit

    with patch("custom_components.eletechsup.helpers.async_get_temporary_unit", temporary_unit):
        product_id = await async_check_family(
            hass, {**network(), CONF_FAMILY: FAMILY_N4AIA.key}, family_for(FAMILY_N4AIA.key)
        )

    assert product_id == 2508
    assert [(event.address, event.count) for event in unit.read_events] == [
        (0x00F6, 2),
        (0x00FB, 5),
    ]


async def test_a_family_without_product_id_is_checked_by_its_settings_window(
    hass: HomeAssistant,
) -> None:
    """The same window proves the module answers where no Product ID register exists."""
    unit = MockModbusConnection().for_unit(1)

    @asynccontextmanager
    async def temporary_unit(
        hass: HomeAssistant, params: Mapping[str, Any], unit_id: int
    ) -> AsyncIterator[MockModbusUnit]:
        yield unit

    with patch("custom_components.eletechsup.helpers.async_get_temporary_unit", temporary_unit):
        product_id = await async_check_family(
            hass, {**network(), CONF_FAMILY: FAMILY_R4D7G04.key}, FAMILY_R4D7G04
        )

    assert product_id is None
    assert [(event.address, event.count) for event in unit.read_events] == [(0x00F6, 10)]


async def test_the_family_check_reports_a_silent_module(hass: HomeAssistant) -> None:
    """A module that does not answer the settings read is a link error, not an entry."""
    unit = MockModbusConnection().for_unit(1)
    unit.fail_read(0x00F6, ModbusTimeoutError())

    @asynccontextmanager
    async def temporary_unit(
        hass: HomeAssistant, params: Mapping[str, Any], unit_id: int
    ) -> AsyncIterator[MockModbusUnit]:
        yield unit

    with (
        patch("custom_components.eletechsup.helpers.async_get_temporary_unit", temporary_unit),
        pytest.raises(ModbusTimeoutError),
    ):
        await async_check_family(
            hass, {**network(), CONF_FAMILY: FAMILY_R4D7G04.key}, FAMILY_R4D7G04
        )


async def test_the_family_check_needs_a_registered_profile(hass: HomeAssistant) -> None:
    """A family without a profile cannot be read, and the flow says so."""
    with (
        patch("custom_components.eletechsup.helpers.profiles_for_family", return_value=()),
        pytest.raises(ValueError, match="has no profiles"),
    ):
        await async_check_family(
            hass, {**network(), CONF_FAMILY: FAMILY_R4D7G04.key}, FAMILY_R4D7G04
        )


async def test_the_family_check_needs_a_settings_block(hass: HomeAssistant) -> None:
    """A family that builds no settings window has nothing to read, and says so."""
    family = make_family(
        key="empty", name="Empty", has_product_id=False, build=lambda unit, profile: Blocks()
    )
    profile = make_profile(
        family, model="empty", digital_inputs=0, digital_outputs=0, product_ids=()
    )

    @asynccontextmanager
    async def temporary_unit(
        hass: HomeAssistant, params: Mapping[str, Any], unit_id: int
    ) -> AsyncIterator[MockModbusUnit]:
        yield MockModbusConnection().for_unit(1)

    with (
        patch("custom_components.eletechsup.helpers.async_get_temporary_unit", temporary_unit),
        patch("custom_components.eletechsup.helpers.profiles_for_family", return_value=(profile,)),
        pytest.raises(ValueError, match="builds no settings block"),
    ):
        await async_check_family(hass, {**network(), CONF_FAMILY: family.key}, family)


@pytest.mark.parametrize(
    ("family_key", "expected"),
    [
        pytest.param("pta9b01", [(0x0000, 7)], id="pta9b01-compact-map"),
        pytest.param("pwm8a04", [(0x00FB, 5)], id="pwm8a04-settings-window"),
        pytest.param("ryr", [(0x00FB, 5)], id="ryr-settings-window"),
    ],
)
async def test_each_family_is_checked_by_its_own_settings_window(
    hass: HomeAssistant, family_key: str, expected: list[tuple[int, int]]
) -> None:
    """The window is the family's own, so one request fits every family."""
    unit = MockModbusConnection().for_unit(1)

    @asynccontextmanager
    async def temporary_unit(
        hass: HomeAssistant, params: Mapping[str, Any], unit_id: int
    ) -> AsyncIterator[MockModbusUnit]:
        yield unit

    with patch("custom_components.eletechsup.helpers.async_get_temporary_unit", temporary_unit):
        product_id = await async_check_family(
            hass, {**network(), CONF_FAMILY: family_key}, family_for(family_key)
        )

    assert product_id is None
    assert [(event.address, event.count) for event in unit.read_events] == expected
