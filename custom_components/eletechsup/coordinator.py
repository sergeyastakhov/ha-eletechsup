"""Poll the module and decide when it counts as unavailable."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import TYPE_CHECKING

from eletechsup_modbus_library import (
    ChannelOutOfRangeError,
    DOControlCommand,
    EletechsupError,
    Parity,
    RelationMode,
    UnsupportedOperationError,
    UnsupportedValueError,
    ValueNotStoredError,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from modbus_connection import ModbusError, ModbusExceptionError

from .const import (
    CONF_BAUDRATE,
    CONF_PARITY,
    DOMAIN,
    ISSUE_AUTO_REPORT_ENABLED,
    ISSUE_LINK_SETTINGS_MISMATCH,
    MAX_CONSECUTIVE_FAILURES,
    OPTION_BY_PARITY,
    PARITY_BY_OPTION,
    SCAN_INTERVAL,
    SETTINGS_EVERY,
)

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from eletechsup_modbus_library import EletechsupDevice
    from homeassistant.config_entries import ConfigEntry

_LOGGER = logging.getLogger(__name__)

#: Settings field -> SettingsSnapshot attribute. A family declares the periods it
#: has; one repair covers all of them, because any unsolicited frame costs a poll.
_AUTO_REPORT_FIELDS = (
    ("auto_report", "auto_report_seconds"),
    ("auto_report_ai", "auto_report_ai_seconds"),
    ("auto_report_di", "auto_report_di_seconds"),
)

#: Auto-report field -> the library setter that writes its period.
_AUTO_REPORT_SETTERS = {
    "auto_report": "async_set_auto_report",
    "auto_report_ai": "async_set_auto_report_ai",
    "auto_report_di": "async_set_auto_report_di",
}


def entry_issue_id(key: str, entry_id: str) -> str:
    """One repair per entry, so two modules never overwrite each other's issue."""
    return f"{key}_{entry_id}"


def _write_error(err: Exception) -> HomeAssistantError:
    """Translate a failed write into an error the user can act on.

    The library knows why the write failed; the user needs the cause in their own
    language, and a refusal must not look like a lost link.
    """
    placeholders: dict[str, str] | None = None
    if isinstance(err, ValueNotStoredError):
        key = "not_stored"
        placeholders = {
            "requested": str(err.requested),
            "stored": "unknown" if err.stored is None else str(err.stored),
        }
    elif isinstance(err, UnsupportedValueError):
        key = "unsupported_value"
        placeholders = {"supported": ", ".join(str(item) for item in err.supported)}
    elif isinstance(err, ChannelOutOfRangeError):
        key = "invalid_channel"
        placeholders = {"channel": str(err.channel + 1)}
    elif isinstance(err, ModbusExceptionError):
        key = "device_rejected"
    elif isinstance(err, ModbusError):
        key = "no_answer"
    else:
        key = "library_error"
    return HomeAssistantError(
        translation_domain=DOMAIN,
        translation_key=key,
        translation_placeholders=placeholders,
    )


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
        self.analog_ok = True
        self.last_error: str | None = None

    async def _async_update_data(self) -> None:
        """Read the block that proves the module is alive, then the slow blocks.

        A measurement-only family has no state block: its analog poll is the
        proof that the module is alive, so a dead module is not hidden behind an
        empty successful state read.
        """
        if self.device.state is None:
            if self.device.profile.analog_inputs:
                if not await self._async_poll_analog_liveness():
                    return
            else:
                self._saw_state = True
                self.analog_ok = True
        else:
            if not await self._async_poll_liveness(self.device.async_update_state):
                return
            await self._async_update_analog()
        await self._async_update_corrections()
        await self._async_update_settings()

    async def _async_poll_analog_liveness(self) -> bool:
        """Poll the analog block as the liveness check and keep ``analog_ok`` in step."""
        try:
            alive = await self._async_poll_liveness(self.device.async_update_analog)
        except UpdateFailed:
            self.analog_ok = False
            raise
        self.analog_ok = alive
        return alive

    async def _async_poll_liveness(
        self,
        read: Callable[[], Awaitable[None]],
    ) -> bool:
        """Poll the block that proves the module is alive, counting failures.

        Returns ``False`` while a failure is still inside the tolerated window;
        the caller stops the cycle there. Raises ``UpdateFailed`` once the
        threshold is reached, which marks the entry unavailable.
        """
        try:
            await read()
        except ModbusError as err:
            self.last_error = f"{type(err).__name__}: {err}"
            self._failures += 1
            if self._failures < MAX_CONSECUTIVE_FAILURES and self._saw_state:
                _LOGGER.debug("%s: poll %s failed, retrying: %s", self.name, self._failures, err)
                return False
            self._log_unavailable()
            message = f"cannot read {self.name}"
            raise UpdateFailed(message) from err
        if self._failures:
            self._failures = 0
            if self._unavailable_logged:
                _LOGGER.info("%s: module is answering again", self.name)
                self._unavailable_logged = False
        self._saw_state = True
        return True

    async def _async_update_analog(self) -> None:
        """Read analog channels without turning their failure into an outage.

        The digital state came through, so the module is alive; only the analog
        entities have to show that their last value is stale.
        """
        if not self.device.profile.analog_inputs:
            self.analog_ok = True
            return
        try:
            await self.device.async_update_analog()
        except ModbusError as err:
            self.analog_ok = False
            self.last_error = f"{type(err).__name__}: {err}"
            _LOGGER.debug("%s: could not read analog channels: %s", self.name, err)
            return
        self.analog_ok = True

    async def _async_update_corrections(self) -> None:
        """Read readable corrections so their numbers show the device value."""
        if not self.device.profile.family.correction_readback or self.device.corrections is None:
            return
        try:
            await self.device.async_update_corrections()
        except ModbusError as err:
            self.last_error = f"{type(err).__name__}: {err}"
            _LOGGER.debug("%s: could not read corrections: %s", self.name, err)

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
            self.last_error = f"{type(err).__name__}: {err}"
            _LOGGER.debug("%s: could not read settings: %s", self.name, err)
            return
        self._async_check_link_mismatch()
        self._async_check_auto_report()

    def _log_unavailable(self) -> None:
        """Say the module is gone once, not on every failed poll."""
        if not self._unavailable_logged:
            _LOGGER.warning(
                "%s: no answer after %s polls, marking unavailable",
                self.name,
                self._failures,
            )
            self._unavailable_logged = True

    @property
    def _mismatch_issue_id(self) -> str:
        """One repair per entry: two modules must not overwrite each other's."""
        return entry_issue_id(ISSUE_LINK_SETTINGS_MISMATCH, self.config_entry.entry_id)

    @property
    def _auto_report_issue_id(self) -> str:
        """One repair per entry: any unsolicited stream costs the same polls."""
        return entry_issue_id(ISSUE_AUTO_REPORT_ENABLED, self.config_entry.entry_id)

    @callback
    def _async_check_link_mismatch(self) -> None:
        """Keep the repair in step with what the device stores, not with the write.

        Comparing instead of raising the repair at write time makes it disappear
        by itself when the values are written back before the power cycle, and
        keeps it when the module stops answering after the cycle.
        """
        baudrate = self.device.baudrate
        parity = self.device.parity
        entry = self.config_entry
        entry_baudrate = entry.data.get(CONF_BAUDRATE)
        entry_parity = PARITY_BY_OPTION.get(str(entry.data.get(CONF_PARITY)))
        if baudrate is None or parity is None or entry_baudrate is None or entry_parity is None:
            # A gateway entry has no serial link of its own, so there is nothing to
            # compare the module's own settings with.
            return
        if baudrate == entry_baudrate and parity is entry_parity:
            ir.async_delete_issue(self.hass, DOMAIN, self._mismatch_issue_id)
            return
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            self._mismatch_issue_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_LINK_SETTINGS_MISMATCH,
            translation_placeholders={
                "name": entry.title,
                "device_baudrate": str(baudrate),
                "device_parity": OPTION_BY_PARITY[parity],
                "entry_baudrate": str(entry_baudrate),
                "entry_parity": str(entry.data[CONF_PARITY]),
            },
        )

    @callback
    def async_clear_repairs(self) -> None:
        """Drop the repair issues this entry raised, on unload."""
        ir.async_delete_issue(self.hass, DOMAIN, self._auto_report_issue_id)
        ir.async_delete_issue(self.hass, DOMAIN, self._mismatch_issue_id)

    def _auto_report_periods(self) -> list[tuple[str, int]]:
        """Each non-zero period the profile declares, as its field and seconds."""
        settings = self.device.settings
        if settings is None:
            return []
        snapshot = self.device.settings_snapshot
        active: list[tuple[str, int]] = []
        for field, attribute in _AUTO_REPORT_FIELDS:
            if not hasattr(settings, field):
                continue
            period = getattr(snapshot, attribute)
            if period:
                active.append((field, period))
        return active

    @callback
    def _async_check_auto_report(self) -> None:
        """Keep one repair in step with every period the profile declares.

        The user does not care which stream is on: any unsolicited frame takes the
        bus, so a single repair appears while at least one period is non-zero and
        disappears only when all of them are confirmed zero.
        """
        if not self._auto_report_periods():
            ir.async_delete_issue(self.hass, DOMAIN, self._auto_report_issue_id)
            return
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            self._auto_report_issue_id,
            is_fixable=True,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_AUTO_REPORT_ENABLED,
            data={"entry_id": self.config_entry.entry_id},
            translation_placeholders={"name": self.config_entry.title},
        )

    async def async_disable_auto_report(self) -> None:
        """Switch every unsolicited period off, as the one repair promises.

        All periods the profile declares are written, not only those that were
        non-zero at the last poll: one click must leave no stream on. A failed
        write does not stop the others, and the repair stays until the read-back
        shows zeros, so a partial success is visible instead of hidden.
        """
        settings = self.device.settings
        fields = (
            [field for field, _attribute in _AUTO_REPORT_FIELDS if hasattr(settings, field)]
            if settings is not None
            else []
        )
        error: Exception | None = None
        for field in fields:
            setter = getattr(self.device, _AUTO_REPORT_SETTERS[field])
            try:
                await setter(0)
            except (ModbusError, EletechsupError) as err:
                error = err
        self._async_check_auto_report()
        self.async_set_updated_data(None)
        if error is not None:
            raise _write_error(error) from error

    async def async_set_output(self, channel: int, *, on: bool) -> None:
        """Switch one relay through the library, explaining a failure.

        A single-coil write needs neither a lock nor a read before it: it cannot
        touch another channel, and the bus serialises the frames itself.
        """
        try:
            await self.device.async_set_digital_output(channel, on=on)
        except (ModbusError, EletechsupError) as err:
            raise _write_error(err) from err

    async def async_send_digital_output_command(
        self,
        channel: int,
        command: DOControlCommand,
        *,
        delay_seconds: int | None = None,
    ) -> None:
        """Send a command through the library, explaining a device failure.

        A family without command registers raises ``UnsupportedOperationError``
        unchanged: the action turns it into a validation message, because the
        caller chose a family that cannot do this.
        """
        try:
            await self.device.async_send_digital_output_command(
                channel,
                command,
                delay_seconds=delay_seconds,
            )
        except UnsupportedOperationError:
            raise
        except (ModbusError, EletechsupError) as err:
            raise _write_error(err) from err

    async def async_set_relation(self, mode: RelationMode) -> None:
        """Write the input-output relation and let the listeners see it.

        The library reads the settings block back after the write, so a module
        that keeps its previous mode is reported instead of showing a mode that is
        not there.
        """
        try:
            await self.device.async_set_relation(mode)
        except (ModbusError, EletechsupError) as err:
            raise _write_error(err) from err
        self.async_set_updated_data(None)

    async def async_set_return_time(self, milliseconds: int) -> None:
        """Write the answer delay, which the device confirms by a read-back."""
        try:
            await self.device.async_set_return_time(milliseconds)
        except ValueError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="invalid_step",
                translation_placeholders={
                    "step": str(self.device.profile.family.bus_delay_step_ms),
                },
            ) from err
        except (ModbusError, EletechsupError) as err:
            raise _write_error(err) from err
        self.async_set_updated_data(None)

    async def async_set_correction(self, channel: int, value: int) -> None:
        """Write one analog correction and show the value the device confirmed."""
        try:
            await self.device.async_set_correction(channel, value)
        except (ModbusError, EletechsupError) as err:
            raise _write_error(err) from err
        self.async_set_updated_data(None)

    async def async_set_temperature_unit(self, code: int) -> None:
        """Write the temperature unit and show the value the device confirmed."""
        await self._async_write_setting("temperature_unit", code, "temperature unit")

    async def async_set_resolution(self, code: int) -> None:
        """Write the temperature resolution and confirm it by reading back."""
        await self._async_write_setting("resolution", code, "resolution")

    async def async_set_restart_timeout(self, seconds: int) -> None:
        """Write the silent-bus restart timeout and confirm it by reading back."""
        await self._async_write_setting("timeout", seconds, "restart timeout")

    async def _async_write_setting(self, key: str, value: int, label: str) -> None:
        """Write one settings field and compare it with the read-back.

        The library has no setter for the temperature settings, so the write
        goes through the component and the verification is the same one every
        other settings write does: read the block, compare the stored value.
        """
        settings = self.device.settings
        if settings is None:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="library_error",
            )
        try:
            await settings.write(key, value)
            await self.device.async_update_settings()
        except (ModbusError, EletechsupError) as err:
            raise _write_error(err) from err
        stored = getattr(settings, key, None)
        if stored != value:
            raise _write_error(ValueNotStoredError(label, value, stored))
        self.async_set_updated_data(None)

    async def async_write_link_settings(
        self, *, baudrate: int | None, parity: Parity | None, address: int | None = None
    ) -> None:
        """Write the bus settings, and the address where the family allows it.

        The entry keeps its own values: until the module is power cycled it answers
        on the old ones, and reloading the entry would break a working link.
        ``baudrate`` is ``None`` for a family whose speed is set by switches;
        ``parity`` is ``None`` for a family that has no parity register.
        """
        try:
            await self.device.async_write_link_settings(baudrate=baudrate, parity=parity)
            if address is not None:
                await self.device.async_write_bus_address(address)
        except (ModbusError, EletechsupError) as err:
            raise _write_error(err) from err
        self._async_check_link_mismatch()
        self.async_set_updated_data(None)
