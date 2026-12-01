"""Shared fixtures for the Eletechsup tests."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from unittest.mock import AsyncMock, patch

import pytest
from eletechsup_modbus_library import FAMILY_10IOAXX
from homeassistant.const import CONF_HOST, CONF_PORT
from modbus_connection.mock import MockModbusConnection, MockModbusUnit
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.eletechsup.const import (
    CONF_FAMILY,
    CONF_MODEL,
    CONF_TYPE,
    CONF_UNIT_ID,
    DOMAIN,
    TYPE_TCP,
)

if TYPE_CHECKING:
    from collections.abc import Generator

READ_PRODUCT_ID = "custom_components.eletechsup.config_flow.async_read_product_id"
SETUP_UNIT = "custom_components.eletechsup.async_get_unit"

#: What a 10IOA08 answers in the identification register.
PRODUCT_ID_10IOA08 = 1008
MODEL_10IOA08 = "10IOA08"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Let the harness load this custom component in every test."""


@pytest.fixture(autouse=True)
def read_product_id() -> Generator[AsyncMock]:
    """Answer the identification read as a 10IOA08 would, without touching a bus."""
    with patch(READ_PRODUCT_ID, new_callable=AsyncMock, return_value=PRODUCT_ID_10IOA08) as read:
        yield read


@pytest.fixture
def mock_unit() -> MockModbusUnit:
    """A unit whose registers hold a running 10IOA08 with its factory settings."""
    unit = MockModbusConnection().for_unit(1)
    unit.holding.update(
        {
            0x0080: 0b0000,
            0x0090: 0b0000,
            0x00F7: PRODUCT_ID_10IOA08,
            0x00F8: 0,
            0x00FA: 0,
            0x00FB: 0,
            0x00FC: 0,
            0x00FD: 1,
            0x00FE: 3,
            0x00FF: 0,
        }
    )
    return unit


@pytest.fixture(autouse=True)
def patched_unit(mock_unit: MockModbusUnit) -> Generator[MockModbusUnit]:
    """Hand the integration a unit whose registers are already seeded.

    Autouse: any test that sets an entry up lets the integration ask the modbus
    component for a real unit, and that opens a socket the harness blocks.
    """
    with patch(SETUP_UNIT, return_value=mock_unit):
        yield mock_unit


@pytest.fixture
def tcp_form() -> dict[str, Any]:
    """What the user submits on the network step: the gateway and the address."""
    return {CONF_HOST: "192.168.1.50", CONF_PORT: 502, CONF_UNIT_ID: 1}


@pytest.fixture
def entry_data(tcp_form: dict[str, Any]) -> dict[str, Any]:
    """Data of an entry for a 10IOA08 of the only family behind that gateway."""
    return {
        CONF_TYPE: TYPE_TCP,
        CONF_FAMILY: FAMILY_10IOAXX.key,
        **tcp_form,
        CONF_MODEL: MODEL_10IOA08,
    }


@pytest.fixture
def mock_entry(entry_data: dict[str, Any]) -> MockConfigEntry:
    """A config entry describing that module."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="10IOA08 (192.168.1.50:502 #1)",
        data=entry_data,
        unique_id="tcp:192.168.1.50:502#1",
    )


@pytest.fixture
async def loaded_entry(hass: Any, mock_entry: MockConfigEntry) -> MockConfigEntry:
    """Add the entry and set it up, as Home Assistant does on start."""
    mock_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_entry.entry_id)
    await hass.async_block_till_done()
    return mock_entry
