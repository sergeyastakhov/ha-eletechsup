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
    UnsupportedOperationError,
    UnsupportedValueError,
    ValueNotStoredError,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from modbus_connection import ModbusError, ModbusExceptionError

from . import auto_report
from .const import (
    CONF_ADDRESS_MOVED,
    CONF_BAUDRATE,
    CONF_PARITY,
    CONF_UNIT_ID,
    DOMAIN,
    ISSUE_ADDRESS_MOVED,
    ISSUE_AUTO_REPORT_ENABLED,
    ISSUE_LINK_SETTINGS_MISMATCH,
    MAX_CONSECUTIVE_FAILURES,
    OPTION_BY_PARITY,
    PARITY_BY_OPTION,
    SCAN_INTERVAL,
    SETTINGS_EVERY,
)

if TYPE_CHECKING:
    from eletechsup_modbus_library import (
        AnalogInputBlock,
        AnalogOutputBlock,
        DigitalBlock,
        EletechsupDevice,
        PwmOutputBlock,
        SettingsBlock,
    )
    from homeassistant.config_entries import ConfigEntry

_LOGGER = logging.getLogger(__name__)


def entry_issue_id(key: str, entry_id: str) -> str:
    """One repair per entry, so two modules never overwrite each other's issue."""
    return f"{key}_{entry_id}"


def write_error(err: Exception) -> HomeAssistantError:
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
        self.pwm_ok = True
        self.analog_outputs_ok = True
        self.last_error: str | None = None

    async def _async_update_data(self) -> None:
        """Read the blocks the family has; the first of them proves it is alive.

        The order is digital, analog inputs, PWM outputs and analog outputs, so a
        relay module is proven by its state read, a measurement-only family by its
        analog read, a PWM-only family by its setpoints and the N4DAC02 by its
        voltage setpoints. The rest are read afterwards without the liveness count:
        the module has already answered, so their failure hides only their own
        entities.
        """
        blocks = [
            block
            for block in (
                self.device.digital,
                self.device.analog_inputs,
                self.device.pwm_outputs,
                self.device.analog_outputs,
            )
            if block is not None
        ]
        if not blocks:
            return
        liveness, *rest = blocks
        if not await self._async_poll_liveness(liveness):
            return
        for block in rest:
            await self._async_read_block(block)
        await self._async_update_corrections()
        await self._async_update_output_coefficients()
        await self._async_update_settings()

    async def _async_poll_liveness(
        self,
        block: DigitalBlock | AnalogInputBlock | PwmOutputBlock | AnalogOutputBlock,
    ) -> bool:
        """Poll the block that proves the module is alive, counting failures.

        Returns ``False`` while a failure is still inside the tolerated window; the
        caller stops the cycle there. Raises ``UpdateFailed`` once the threshold is
        reached, which marks the entry unavailable.
        """
        try:
            await self.device.async_update(block)
        except ModbusError as err:
            self.last_error = f"{type(err).__name__}: {err}"
            self._mark_block(block, ok=False)
            self._failures += 1
            if self._failures < MAX_CONSECUTIVE_FAILURES and self._saw_state:
                _LOGGER.debug("%s: poll %s failed, retrying: %s", self.name, self._failures, err)
                return False
            self._log_unavailable()
            message = f"cannot read {self.name}"
            raise UpdateFailed(message) from err
        self._mark_block(block, ok=True)
        if self._failures:
            self._failures = 0
            if self._unavailable_logged:
                _LOGGER.info("%s: module is answering again", self.name)
                self._unavailable_logged = False
        self._saw_state = True
        if self._address_moved() is not None:
            self._async_clear_address_moved()
        return True

    async def _async_read_block(
        self,
        block: DigitalBlock | AnalogInputBlock | PwmOutputBlock | AnalogOutputBlock,
    ) -> None:
        """Read a block whose failure must not make the entry unavailable.

        The liveness block has already answered, so only the entities of this
        subsystem have to show that their last value is stale.
        """
        try:
            await self.device.async_update(block)
        except ModbusError as err:
            self.last_error = f"{type(err).__name__}: {err}"
            self._mark_block(block, ok=False)
            _LOGGER.debug("%s: could not read the %s block: %s", self.name, block.name, err)
            return
        self._mark_block(block, ok=True)

    def _mark_block(
        self,
        block: DigitalBlock | AnalogInputBlock | PwmOutputBlock | AnalogOutputBlock,
        *,
        ok: bool,
    ) -> None:
        """Keep the availability flag of a block whose entities can hide values."""
        if block is self.device.analog_inputs:
            self.analog_ok = ok
        elif block is self.device.pwm_outputs:
            self.pwm_ok = ok
        elif block is self.device.analog_outputs:
            self.analog_outputs_ok = ok

    async def _async_update_corrections(self) -> None:
        """Read readable corrections so their numbers show the device value."""
        family = self.device.profile.family
        analog = self.device.analog_inputs
        if analog is None or family.correction is None or not family.correction_readback:
            return
        try:
            await analog.async_update_corrections()
        except ModbusError as err:
            self.last_error = f"{type(err).__name__}: {err}"
            _LOGGER.debug("%s: could not read corrections: %s", self.name, err)

    async def _async_update_output_coefficients(self) -> None:
        """Read output coefficients so their configuration numbers stay current."""
        outputs = self.device.analog_outputs
        if outputs is None:
            return
        try:
            await outputs.async_update_coefficients()
        except ModbusError as err:
            self.last_error = f"{type(err).__name__}: {err}"
            _LOGGER.debug("%s: could not read output coefficients: %s", self.name, err)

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
        settings = self.device.settings
        if settings is None:
            return
        try:
            await settings.async_update()
        except ModbusError as err:
            self.last_error = f"{type(err).__name__}: {err}"
            _LOGGER.debug("%s: could not read settings: %s", self.name, err)
            return
        self._async_check_link_mismatch(settings)
        self._async_check_auto_report(settings)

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

    @property
    def _address_moved_issue_id(self) -> str:
        """One repair per entry: a moved module belongs to one entry only."""
        return entry_issue_id(ISSUE_ADDRESS_MOVED, self.config_entry.entry_id)

    def _address_moved(self) -> int | None:
        """The address a write moved the module to, until the link comes back."""
        moved = self.config_entry.data.get(CONF_ADDRESS_MOVED)
        return moved if isinstance(moved, int) else None

    @callback
    def _async_create_address_moved_issue(self, address: int) -> None:
        """Name the move in the repairs list, with both addresses."""
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            self._address_moved_issue_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_ADDRESS_MOVED,
            translation_placeholders={
                "name": self.config_entry.title,
                "moved_address": str(address),
                "entry_address": str(self.config_entry.data.get(CONF_UNIT_ID)),
            },
        )

    @callback
    def _async_mark_address_moved(self, address: int) -> None:
        """Remember the move and show it, before the next poll fails."""
        data = {**self.config_entry.data, CONF_ADDRESS_MOVED: address}
        self.hass.config_entries.async_update_entry(self.config_entry, data=data)
        self._async_create_address_moved_issue(address)

    @callback
    def _async_clear_address_moved(self) -> None:
        """Forget the move: the entry reaches the module again."""
        moved = self._address_moved()
        if moved is not None:
            data = {
                key: value
                for key, value in self.config_entry.data.items()
                if key != CONF_ADDRESS_MOVED
            }
            self.hass.config_entries.async_update_entry(self.config_entry, data=data)
        ir.async_delete_issue(self.hass, DOMAIN, self._address_moved_issue_id)

    @callback
    def async_restore_repairs(self) -> None:
        """Recreate the move repair after a restart, from the entry data."""
        moved = self._address_moved()
        if moved is not None:
            self._async_create_address_moved_issue(moved)

    @callback
    def _async_check_link_mismatch(self, settings: SettingsBlock) -> None:
        """Keep the repair in step with what the device stores, not with the write.

        Comparing instead of raising the repair at write time makes it disappear
        by itself when the values are written back before the power cycle, and
        keeps it when the module stops answering after the cycle.
        """
        baudrate = settings.baudrate
        parity = settings.parity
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
        ir.async_delete_issue(self.hass, DOMAIN, self._address_moved_issue_id)

    @callback
    def _async_check_auto_report(self, settings: SettingsBlock) -> None:
        """Keep one repair in step with every period the profile declares.

        The user does not care which stream is on: any unsolicited frame takes the
        bus, so a single repair appears while at least one period is non-zero and
        disappears only when all of them are confirmed zero.
        """
        if not auto_report.periods(settings):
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
        settings = self._settings()
        error: Exception | None = None
        for setter in auto_report.setters(settings):
            try:
                await setter(0)
            except (ModbusError, EletechsupError) as err:
                error = err
        self._async_check_auto_report(settings)
        self.async_set_updated_data(None)
        if error is not None:
            raise write_error(error) from error

    async def async_set_output(self, channel: int, *, on: bool) -> None:
        """Switch one relay through the library, explaining a failure.

        A single-coil write needs neither a lock nor a read before it: it cannot
        touch another channel, and the bus serialises the frames itself.
        """
        try:
            await self._digital().write_output(channel, on=on)
        except (ModbusError, EletechsupError) as err:
            raise write_error(err) from err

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
            await self._digital().send_command(
                channel,
                command,
                delay_seconds=delay_seconds,
            )
        except UnsupportedOperationError:
            raise
        except (ModbusError, EletechsupError) as err:
            raise write_error(err) from err

    async def async_set_pwm_frequency(self, channel: int, hertz: int) -> None:
        """Write one PWM frequency, which the library confirms by reading back."""
        try:
            await self._pwm().write_frequency(channel, hertz)
        except (ModbusError, EletechsupError) as err:
            raise write_error(err) from err
        self.async_set_updated_data(None)

    async def async_set_pwm_duty(self, channel: int, percent: int) -> None:
        """Write one PWM duty cycle, which the library confirms by reading back."""
        try:
            await self._pwm().write_duty(channel, percent)
        except (ModbusError, EletechsupError) as err:
            raise write_error(err) from err
        self.async_set_updated_data(None)

    async def async_set_output_voltage(self, channel: int, volts: float) -> None:
        """Write one output voltage setpoint, confirmed by the library reading it back."""
        try:
            await self._analog_outputs().write_voltage(channel, volts)
        except (ModbusError, EletechsupError) as err:
            # A read-back mismatch has already refreshed the block cache.
            self.async_set_updated_data(None)
            raise write_error(err) from err
        self.async_set_updated_data(None)

    async def async_set_output_coefficient(self, channel: int, value: int) -> None:
        """Write one output coefficient, confirmed by the library reading it back."""
        try:
            await self._analog_outputs().write_coefficient(channel, value)
        except (ModbusError, EletechsupError) as err:
            self.async_set_updated_data(None)
            raise write_error(err) from err
        self.async_set_updated_data(None)

    async def async_set_correction(self, channel: int, value: int) -> None:
        """Write one analog correction and show the value the device confirmed."""
        try:
            await self._analog().write_correction(channel, value)
        except (ModbusError, EletechsupError) as err:
            raise write_error(err) from err
        self.async_set_updated_data(None)

    async def async_write_link_settings(
        self, *, baudrate: int | None, parity: Parity | None, address: int | None = None
    ) -> None:
        """Write the bus settings, and the address where the family allows it.

        The entry keeps its own values: until the module is power cycled it answers
        on the old ones, and reloading the entry would break a working link.
        ``baudrate`` is ``None`` for a family whose speed is set by switches;
        ``parity`` is ``None`` for a family that has no parity register. A form
        that changed only the address writes no link frame at all.
        """
        settings = self._settings()
        entry = self.config_entry
        moved_to = (
            address if address is not None and address != entry.data.get(CONF_UNIT_ID) else None
        )
        try:
            if baudrate is not None or parity is not None:
                await settings.set_link(baudrate=baudrate, parity=parity)
            if moved_to is not None:
                await settings.set_address(moved_to)
        except (ModbusError, EletechsupError) as err:
            raise write_error(err) from err
        if moved_to is not None:
            self._async_mark_address_moved(moved_to)
        self._async_check_link_mismatch(settings)
        self.async_set_updated_data(None)

    def _settings(self) -> SettingsBlock:
        """The settings block of this module, or the refusal of a family without one."""
        settings = self.device.settings
        if settings is None:
            raise UnsupportedOperationError(self.device.profile.model, "settings write")
        return settings

    def _digital(self) -> DigitalBlock:
        """The digital block, or the refusal of a family without relays or inputs."""
        digital = self.device.digital
        if digital is None:
            raise UnsupportedOperationError(self.device.profile.model, "digital output")
        return digital

    def _analog(self) -> AnalogInputBlock:
        """The analog block, or the refusal of a family without measured channels."""
        analog = self.device.analog_inputs
        if analog is None:
            raise UnsupportedOperationError(self.device.profile.model, "analog channel")
        return analog

    def _pwm(self) -> PwmOutputBlock:
        """The PWM block, or the refusal of a family without PWM channels."""
        pwm = self.device.pwm_outputs
        if pwm is None:
            raise UnsupportedOperationError(self.device.profile.model, "pwm channel")
        return pwm

    def _analog_outputs(self) -> AnalogOutputBlock:
        """The analog-output block, or the refusal of a family without voltage outputs."""
        outputs = self.device.analog_outputs
        if outputs is None:
            raise UnsupportedOperationError(self.device.profile.model, "analog output")
        return outputs
