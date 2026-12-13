"""The poll loop: what proves a module is alive when it has no subsystem."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import patch

from eletechsup_modbus_library import Blocks
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_PORT
from modbus_connection.mock import MockModbusConnection, MockModbusUnit
from pytest_homeassistant_custom_component.common import MockConfigEntry

from conftest import make_family, make_profile
from custom_components.eletechsup.const import (
    CONF_FAMILY,
    CONF_MODEL,
    CONF_TYPE,
    CONF_UNIT_ID,
    DOMAIN,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

SETUP_UNIT = "custom_components.eletechsup.async_get_unit"
PROFILE = "custom_components.eletechsup.profile_for_model_in_family"


async def _setup(hass: HomeAssistant, unit: MockModbusUnit) -> MockConfigEntry:
    """Set up an entry for a family that builds no block at all."""
    family = make_family(
        key="empty",
        name="Empty",
        has_product_id=False,
        build=lambda unit, profile: Blocks(),
    )
    profile = make_profile(
        family,
        model="empty",
        digital_inputs=0,
        digital_outputs=0,
        product_ids=(),
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="empty (192.168.1.50:502 #1)",
        data={
            CONF_TYPE: "tcp",
            CONF_FAMILY: family.key,
            CONF_HOST: "192.168.1.50",
            CONF_PORT: 502,
            CONF_UNIT_ID: 1,
            CONF_MODEL: profile.model,
        },
        unique_id="tcp:192.168.1.50:502#1",
    )
    entry.add_to_hass(hass)
    with (
        patch(PROFILE, return_value=profile),
        patch(SETUP_UNIT, return_value=unit),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    return entry


async def test_a_family_without_a_block_polls_and_stays_healthy(hass: HomeAssistant) -> None:
    """A poll with nothing to read costs no frame and leaves the entry loaded."""
    unit = MockModbusConnection().for_unit(1)
    entry = await _setup(hass, unit)

    assert entry.state is ConfigEntryState.LOADED
    assert entry.runtime_data.last_error is None
    assert unit.read_events == []

    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
    assert unit.read_events == []
