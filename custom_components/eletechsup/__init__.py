"""The Eletechsup integration."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from eletechsup_modbus_library import EletechsupDevice, profile_for_model_in_family
from homeassistant.components.modbus import async_get_unit
from homeassistant.config_entries import ConfigEntry
from homeassistant.exceptions import ConfigEntryError, HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import issue_registry as ir

from .const import (
    CONF_FAMILY,
    CONF_MESSAGE_SPACING_MS,
    CONF_MODEL,
    CONF_UNIT_ID,
    DEFAULT_MESSAGE_SPACING_MS,
    DOMAIN,
    ISSUE_ADDRESS_MOVED,
    ISSUE_AUTO_REPORT_ENABLED,
    ISSUE_LINK_SETTINGS_MISMATCH,
    ISSUE_UNKNOWN_MODEL,
    PLATFORMS,
)
from .coordinator import EletechsupCoordinator, entry_issue_id
from .helpers import create_link_label, create_modbus_params
from .services import (
    SERVICE_SCHEMA,
    SERVICE_SEND_DIGITAL_OUTPUT_COMMAND,
    async_send_digital_output_command,
)

if TYPE_CHECKING:
    from eletechsup_modbus_library import DeviceProfile
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.typing import ConfigType
    from modbus_connection import ModbusUnit

_LOGGER = logging.getLogger(__name__)

type EletechsupConfigEntry = ConfigEntry[EletechsupCoordinator]

#: The integration is set up from config entries only; YAML sets nothing up.
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:  # noqa: ARG001
    """Set up the integration and register its actions.

    Devices are configured through the UI, so there is nothing to do here
    beyond the actions, which live for the whole integration rather than for
    one entry.
    """
    hass.services.async_register(
        DOMAIN,
        SERVICE_SEND_DIGITAL_OUTPUT_COMMAND,
        async_send_digital_output_command,
        schema=SERVICE_SCHEMA,
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: EletechsupConfigEntry) -> bool:
    """Set up one module from a config entry.

    The connection belongs to the ``modbus`` integration: this integration asks for
    this unit and never opens a link of its own.
    """
    profile = profile_for_model_in_family(str(entry.data[CONF_FAMILY]), str(entry.data[CONF_MODEL]))
    if profile is None:
        await _async_unknown_model(hass, entry)
        raise ConfigEntryError(
            translation_domain=DOMAIN,
            translation_key="unknown_model",
            translation_placeholders={"model": str(entry.data[CONF_MODEL])},
        )
    ir.async_delete_issue(hass, DOMAIN, entry_issue_id(ISSUE_UNKNOWN_MODEL, entry.entry_id))
    try:
        unit = async_get_unit(
            hass,
            entry,
            create_modbus_params(entry.data),
            entry.data[CONF_UNIT_ID],
        )
    except HomeAssistantError as err:
        raise ConfigEntryError(
            translation_domain=DOMAIN,
            translation_key="connection_conflict",
            translation_placeholders={"link": create_link_label(entry.data)},
        ) from err
    device = _create_device(
        unit,
        profile,
        entry.data.get(CONF_MESSAGE_SPACING_MS, DEFAULT_MESSAGE_SPACING_MS),
    )
    coordinator = EletechsupCoordinator(hass, entry, device)
    coordinator.async_restore_repairs()

    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


def _create_device(
    unit: ModbusUnit,
    profile: DeviceProfile,
    message_spacing_ms: int | None = None,
) -> EletechsupDevice:
    """Build the device object of one profile.

    The object carries no hardware variant any more: a documented difference
    that changes neither the register map nor the decode is a family fact, and a
    different range is a profile of its own.
    """
    return EletechsupDevice(unit, profile, message_spacing_ms=message_spacing_ms)


async def async_unload_entry(hass: HomeAssistant, entry: EletechsupConfigEntry) -> bool:
    """Unload the platforms. The shared connection is not ours to close."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    entry.runtime_data.async_clear_repairs()
    return True


async def async_remove_entry(hass: HomeAssistant, entry: EletechsupConfigEntry) -> None:
    """Drop the repairs of an entry the user deleted, including a failed setup."""
    for key in (
        ISSUE_UNKNOWN_MODEL,
        ISSUE_LINK_SETTINGS_MISMATCH,
        ISSUE_AUTO_REPORT_ENABLED,
        ISSUE_ADDRESS_MOVED,
    ):
        ir.async_delete_issue(hass, DOMAIN, entry_issue_id(key, entry.entry_id))


async def _async_unknown_model(hass: HomeAssistant, entry: EletechsupConfigEntry) -> None:
    """Say in the repairs list why the entry does not start.

    The issue is created before the entry is refused: a setup error alone is easy
    to miss, and the user has to update the integration or delete the entry.
    """
    ir.async_create_issue(
        hass,
        DOMAIN,
        entry_issue_id(ISSUE_UNKNOWN_MODEL, entry.entry_id),
        is_fixable=False,
        severity=ir.IssueSeverity.ERROR,
        translation_key=ISSUE_UNKNOWN_MODEL,
        translation_placeholders={
            "model": str(entry.data.get(CONF_MODEL)),
            "family": str(entry.data.get(CONF_FAMILY)),
        },
    )


async def async_migrate_entry(hass: HomeAssistant, entry: EletechsupConfigEntry) -> bool:  # noqa: ARG001
    """Migrate an entry to the current schema version.

    The first release has one schema version, so there is nothing to convert yet;
    the handler exists so the next schema change adds a step instead of inventing
    the mechanism.
    """
    _LOGGER.debug(
        "migrating %s from version %s.%s",
        entry.entry_id,
        entry.version,
        entry.minor_version,
    )
    return True
