"""Numbers of a module: the answer delay, the restart timeout and the corrections."""

from __future__ import annotations

from decimal import ROUND_HALF_DOWN, Decimal
from typing import TYPE_CHECKING, Protocol, cast

from eletechsup_modbus_library import EletechsupError, SettingSpec
from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfElectricPotential,
    UnitOfFrequency,
)
from modbus_connection import ModbusError

from .coordinator import write_error
from .entity import EletechsupEntity

if TYPE_CHECKING:
    from eletechsup_modbus_library import (
        AnalogInput,
        AnalogOutputChannel,
        PwmOutput,
        SettingsBlock,
    )
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from . import EletechsupConfigEntry
    from .coordinator import EletechsupCoordinator

PARALLEL_UPDATES = 0


class _WritableSettings(Protocol):
    """Settings surface needed to describe a numeric setting."""

    def writable_fields(self) -> tuple[SettingSpec, ...]:
        """Return the public numeric setting descriptions."""


class _TimeoutSettings(_WritableSettings, Protocol):
    """Settings surface of the module that owns the restart timeout."""

    @property
    def timeout(self) -> int | None:
        """The last known restart timeout in seconds."""

    async def set_timeout(self, seconds: int) -> None:
        """Write and confirm the restart timeout."""


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001
    entry: EletechsupConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the profile-driven numbers: settings, PWM, corrections and outputs."""
    coordinator = entry.runtime_data
    device = coordinator.device
    settings = device.settings
    entities: list[NumberEntity] = []
    if settings is not None:
        fields = {spec.name: spec for spec in settings.writable_fields()}
        if "return_time" in fields:
            entities.append(EletechsupReturnTime(coordinator, settings))
        if "timeout" in fields:
            entities.append(
                EletechsupRestartTimeout(coordinator, cast("_TimeoutSettings", settings))
            )
    pwm = device.pwm_outputs
    if pwm is not None:
        entities.extend(EletechsupPwmFrequency(coordinator, channel) for channel in pwm.outputs)
        entities.extend(EletechsupPwmDuty(coordinator, channel) for channel in pwm.outputs)
    analog = device.analog_inputs
    if (
        analog is not None
        and device.profile.family.correction is not None
        and device.profile.family.correction_readback
    ):
        entities.extend(EletechsupCorrection(coordinator, channel) for channel in analog.inputs)
    outputs = device.analog_outputs
    if outputs is not None:
        entities.extend(EletechsupAnalogOutput(coordinator, channel) for channel in outputs.outputs)
        entities.extend(
            EletechsupOutputCoefficient(coordinator, channel) for channel in outputs.outputs
        )
    async_add_entities(entities)


def _setting_spec(settings: _WritableSettings, name: str) -> SettingSpec:
    """Return the current public description of one numeric setting."""
    return next(spec for spec in settings.writable_fields() if spec.name == name)


def _to_channel_scale(value: float, scale: float) -> float:
    """Round a number value to the nearest whole channel-scale count."""
    counts = (Decimal(str(value)) / Decimal(str(scale))).quantize(
        Decimal(1),
        rounding=ROUND_HALF_DOWN,
    )
    return float(counts * Decimal(str(scale)))


class EletechsupReturnTime(EletechsupEntity, NumberEntity):
    """The answer delay of the module, in milliseconds.

    The register counts steps, not milliseconds: a step is one millisecond on
    10IOAXX with the fast firmware and 40 ms with the slow one, and 40 ms on the
    families that measure in tens. The increment and bounds come from the
    current `SettingSpec` of the settings block, so on 10IOAXX they follow the
    firmware variant; the entity still shows the delay in milliseconds.

    Disabled by default: it matters to the few who fight a long line, and on some
    modules the register is read-only, so writing it fails honestly instead of
    silently doing nothing.
    """

    _attr_translation_key = "return_time"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_entity_registry_enabled_default = False
    _attr_device_class = NumberDeviceClass.DURATION
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator: EletechsupCoordinator, settings: SettingsBlock) -> None:
        """Bind the entity to the settings block and to the family's step."""
        super().__init__(coordinator, "return_time")
        self._settings = settings

    def _spec(self) -> SettingSpec:
        """The current delay description, which may change after firmware detection."""
        return _setting_spec(self._settings, "return_time")

    @property
    def native_min_value(self) -> float:
        """The lower bound in milliseconds."""
        return float(self._spec().minimum)

    @property
    def native_unit_of_measurement(self) -> str | None:
        """The unit declared by the setting description."""
        return self._spec().unit

    @property
    def native_step(self) -> float | None:
        """The step of the detected firmware, or of the family."""
        return float(self._spec().step)

    @property
    def native_max_value(self) -> float:
        """The upper bound in milliseconds."""
        return float(self._spec().maximum)

    @property
    def native_value(self) -> float | None:
        """The delay from the last settings read, in milliseconds."""
        value = self._settings.return_time_ms
        return None if value is None else float(value)

    async def async_set_native_value(self, value: float) -> None:
        """Write the delay; the library converts the family's steps."""
        try:
            await self._settings.set_return_time(round(value))
        except (ModbusError, EletechsupError) as err:
            raise write_error(err) from err
        self.coordinator.async_set_updated_data(None)


class EletechsupRestartTimeout(EletechsupEntity, NumberEntity):
    """How long PTDNC04 waits for the bus before restarting, in seconds.

    ``0`` switches the restart off, so the device keeps waiting for a master
    instead of rebooting into a silent line. Disabled by default: it matters to
    the few who share a line with a master that pauses.
    """

    _attr_translation_key = "restart_timeout"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_entity_registry_enabled_default = False
    _attr_device_class = NumberDeviceClass.DURATION
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator: EletechsupCoordinator, settings: _TimeoutSettings) -> None:
        """Bind the entity to the settings block of the module."""
        super().__init__(coordinator, "restart_timeout")
        self._settings = settings

    def _spec(self) -> SettingSpec:
        """The description of the restart timeout."""
        return _setting_spec(self._settings, "timeout")

    @property
    def native_min_value(self) -> float:
        """The lower bound in seconds."""
        return float(self._spec().minimum)

    @property
    def native_max_value(self) -> float:
        """The upper bound in seconds."""
        return float(self._spec().maximum)

    @property
    def native_step(self) -> float | None:
        """The step in seconds."""
        return float(self._spec().step)

    @property
    def native_unit_of_measurement(self) -> str | None:
        """The unit declared by the setting description."""
        return self._spec().unit

    @property
    def native_value(self) -> float | None:
        """The timeout from the last settings read, in seconds."""
        value = self._settings.timeout
        return None if value is None else float(value)

    async def async_set_native_value(self, value: float) -> None:
        """Write the timeout; the library confirms it by reading it back."""
        try:
            await self._settings.set_timeout(round(value))
        except (ModbusError, EletechsupError) as err:
            raise write_error(err) from err
        self.coordinator.async_set_updated_data(None)


class EletechsupCorrection(EletechsupEntity, NumberEntity):
    """One readable correction coefficient of an analog channel.

    Write-only corrections get no entity: a number that cannot show what the
    device stored would lie. R4D7G04 reads the coefficient back, so this entity
    can show the confirmed value and report a mismatch honestly.
    """

    _attr_translation_key = "correction"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_entity_registry_enabled_default = False
    _attr_native_min_value = 0
    _attr_native_max_value = 0xFFFF
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator: EletechsupCoordinator, channel: AnalogInput) -> None:
        """Bind the entity to one analog channel of the profile."""
        spec = channel.spec
        super().__init__(coordinator, f"correction_{spec.key}")
        self.channel = channel
        self._attr_translation_placeholders = {
            "channel": spec.terminal or spec.key,
        }

    @property
    def native_value(self) -> float | None:
        """The coefficient from the last read, not a guess from the write."""
        value = self.channel.correction
        return None if value is None else float(value)

    async def async_set_native_value(self, value: float) -> None:
        """Write the coefficient; the library confirms it by reading it back."""
        await self.coordinator.async_set_correction(self.channel.index, round(value))


class EletechsupPwmFrequency(EletechsupEntity, NumberEntity):
    """The frequency of one PWM channel, in hertz.

    Zero hertz is a value, not a missing one: the device holds the channel low,
    which is how a channel is switched off. The limits come from the profile, and
    the device refuses anything above its documented maximum.
    """

    _attr_translation_key = "frequency"
    _attr_device_class = NumberDeviceClass.FREQUENCY
    _attr_native_unit_of_measurement = UnitOfFrequency.HERTZ
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator: EletechsupCoordinator, channel: PwmOutput) -> None:
        """Bind the entity to one PWM channel of the block."""
        super().__init__(coordinator, f"frequency_{channel.key}")
        self.channel = channel
        self._attr_native_min_value = channel.spec.frequency_min
        self._attr_native_max_value = channel.spec.frequency_max
        self._attr_translation_placeholders = {"channel": channel.terminal or channel.key}

    @property
    def native_value(self) -> float | None:
        """The frequency from the last poll, in hertz."""
        value = self.channel.frequency
        return None if value is None else float(value)

    async def async_set_native_value(self, value: float) -> None:
        """Write the frequency; the library confirms it by reading the block back."""
        await self.coordinator.async_set_pwm_frequency(self.channel.index, round(value))

    @property
    def available(self) -> bool:
        """A PWM channel follows the poll of its block, not the digital one."""
        return super().available and self.coordinator.pwm_ok


class EletechsupPwmDuty(EletechsupEntity, NumberEntity):
    """The duty cycle of one PWM channel, in whole percent.

    Home Assistant has no device class for a duty cycle, so the entity carries the
    unit alone; a slider suits the short 0-100 range, while the frequency of the
    same channel is a box.
    """

    _attr_translation_key = "duty"
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_native_step = 1
    _attr_mode = NumberMode.SLIDER

    def __init__(self, coordinator: EletechsupCoordinator, channel: PwmOutput) -> None:
        """Bind the entity to one PWM channel of the block."""
        super().__init__(coordinator, f"duty_{channel.key}")
        self.channel = channel
        self._attr_native_min_value = channel.spec.duty_min
        self._attr_native_max_value = channel.spec.duty_max
        self._attr_translation_placeholders = {"channel": channel.terminal or channel.key}

    @property
    def native_value(self) -> float | None:
        """The duty cycle from the last poll, in percent."""
        value = self.channel.duty
        return None if value is None else float(value)

    async def async_set_native_value(self, value: float) -> None:
        """Write the duty cycle; the library confirms it by reading the block back."""
        await self.coordinator.async_set_pwm_duty(self.channel.index, round(value))

    @property
    def available(self) -> bool:
        """A PWM channel follows the poll of its block, not the digital one."""
        return super().available and self.coordinator.pwm_ok


class EletechsupAnalogOutput(EletechsupEntity, NumberEntity):
    """The voltage setpoint of one analog output, in volts.

    The value is the setpoint stored in the device, not a measurement of the
    output terminal. Limits and scale come from the profile channel.
    """

    _attr_translation_key = "output_voltage"
    _attr_device_class = NumberDeviceClass.VOLTAGE
    _attr_native_unit_of_measurement = UnitOfElectricPotential.VOLT
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator: EletechsupCoordinator, channel: AnalogOutputChannel) -> None:
        """Bind the number to one analog output channel."""
        spec = channel.spec
        super().__init__(coordinator, f"output_voltage_{spec.key}")
        self.channel = channel
        self._attr_native_min_value = spec.minimum
        self._attr_native_max_value = spec.maximum
        self._attr_native_step = spec.scale
        self._attr_translation_placeholders = {"channel": spec.terminal or spec.key}

    @property
    def native_value(self) -> float | None:
        """The stored setpoint from the last output poll, in volts."""
        return self.channel.value

    async def async_set_native_value(self, value: float) -> None:
        """Write a voltage setpoint, rounded to the channel scale."""
        volts = _to_channel_scale(value, self.channel.spec.scale)
        await self.coordinator.async_set_output_voltage(self.channel.index, volts)

    @property
    def available(self) -> bool:
        """An output follows the poll of its analog-output block."""
        return super().available and self.coordinator.analog_outputs_ok


class EletechsupOutputCoefficient(EletechsupEntity, NumberEntity):
    """One output multiplier, as a raw word in the device."""

    _attr_translation_key = "output_coefficient"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_entity_registry_enabled_default = False
    _attr_native_min_value = 0
    _attr_native_max_value = 0xFFFF
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator: EletechsupCoordinator, channel: AnalogOutputChannel) -> None:
        """Bind the number to one analog output channel."""
        spec = channel.spec
        super().__init__(coordinator, f"output_coefficient_{spec.key}")
        self.channel = channel
        self._attr_translation_placeholders = {
            "channel": spec.terminal or spec.key,
        }

    @property
    def native_value(self) -> float | None:
        """The coefficient from the last read, not a guess from the write."""
        value = self.channel.coefficient
        return None if value is None else float(value)

    async def async_set_native_value(self, value: float) -> None:
        """Write one output coefficient word and show the confirmed value."""
        await self.coordinator.async_set_output_coefficient(self.channel.index, round(value))

    @property
    def available(self) -> bool:
        """A coefficient follows the poll of its analog-output block."""
        return super().available and self.coordinator.analog_outputs_ok
