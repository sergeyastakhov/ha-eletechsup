"""Poll the module and decide when it counts as unavailable."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import TYPE_CHECKING

from eletechsup_modbus_library import (
    ChannelOutOfRangeError,
    EletechsupError,
    RelationMode,
    ValueNotStoredError,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from modbus_connection import ModbusError, ModbusExceptionError

from .const import (
    DOMAIN,
    ISSUE_AUTO_REPORT_ENABLED,
    MAX_CONSECUTIVE_FAILURES,
    SCAN_INTERVAL,
    SETTINGS_EVERY,
)

if TYPE_CHECKING:
    from eletechsup_modbus_library import EletechsupDevice
    from homeassistant.config_entries import ConfigEntry

_LOGGER = logging.getLogger(__name__)


class EletechsupCoordinator(DataUpdateCoordinator[None]):
    """Read the state every few seconds and the settings once a minute.

    The entities read the values from the device object: the coordinator owns the
    schedule and the availability decision, not the data itself.
    """

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, device: EletechsupDevice) -> None:
        """Set up the coordinator for one module."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=entry.title,
            update_interval=timedelta(seconds=SCAN_INTERVAL),
        )
        self.device = device
        self._failures = 0
        self._unavailable_logged = False
        self._saw_state = False
        self._polls = 0

    async def _async_update_data(self) -> None:
        """Read the state, tolerating a single lost frame."""
        try:
            await self.device.async_update_state()
        except ModbusError as err:
            self._failures += 1
            if self._failures < MAX_CONSECUTIVE_FAILURES and self._saw_state:
                _LOGGER.debug("%s: poll %s failed, retrying: %s", self.name, self._failures, err)
                return
            self._log_unavailable()
            message = f"cannot read {self.name}"
            raise UpdateFailed(message) from err
        if self._failures:
            self._failures = 0
            if self._unavailable_logged:
                _LOGGER.info("%s: module is answering again", self.name)
                self._unavailable_logged = False
        self._saw_state = True
        await self._async_update_settings()

    async def _async_update_settings(self) -> None:
        """Read the settings at the first poll, then once a minute.

        They are changed on the device as well — switches, another tool, the bus
        dialog of the entry — so they have to be re-read; doing it at the state
        rate would double the traffic for values that change once in a device's
        life. A failed settings read is not an outage: the state came through, so
        the module is alive.
        """
        self._polls += 1
        if self._polls % SETTINGS_EVERY != 1:
            return
        try:
            await self.device.async_update_settings()
        except ModbusError as err:
            _LOGGER.debug("%s: could not read settings: %s", self.name, err)

    def _log_unavailable(self) -> None:
        """Say the module is gone once, not on every failed poll."""
        if not self._unavailable_logged:
            _LOGGER.warning(
                "%s: no answer after %s polls, marking unavailable",
                self.name,
                self._failures,
            )
            self._unavailable_logged = True

    @callback
    def async_clear_repairs(self) -> None:
        """Drop the repair issues this entry raised, on unload."""
        ir.async_delete_issue(self.hass, DOMAIN, ISSUE_AUTO_REPORT_ENABLED)

    async def async_set_output(self, channel: int, *, on: bool) -> None:
        """Switch one relay and explain a failure in the user's terms.

        A single-coil write needs neither a lock nor a read before it: it cannot
        touch another channel, and the bus serialises the frames itself. The
        library's own exceptions are translated so the user sees the cause
        instead of a generic error.
        """
        try:
            await self.device.async_set_digital_output(channel, on=on)
        except ChannelOutOfRangeError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="invalid_channel",
                translation_placeholders={"channel": str(channel + 1)},
            ) from err
        except ModbusExceptionError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="device_rejected"
            ) from err
        except ModbusError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="no_answer"
            ) from err
        except EletechsupError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="library_error"
            ) from err

    async def async_set_relation(self, mode: RelationMode) -> None:
        """Write the input-output relation and let the listeners see the new settings.

        The library reads the settings block back after the write, so a module
        that keeps its previous mode is reported with both values instead of
        showing a mode that is not there. The refusal and the silent module stay
        different messages, as they need different fixes from the user.
        """
        try:
            await self.device.async_set_relation(mode)
        except ValueNotStoredError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="not_stored",
                translation_placeholders={
                    "requested": str(err.requested),
                    "stored": "unknown" if err.stored is None else str(err.stored),
                },
            ) from err
        except ModbusExceptionError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="device_rejected"
            ) from err
        except ModbusError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="no_answer"
            ) from err
        except EletechsupError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="library_error"
            ) from err
        self.async_set_updated_data(None)
