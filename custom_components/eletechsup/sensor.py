"""Diagnostic values: what the module reports about itself."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from eletechsup_modbus_library import (
    AutoReportSettingsBlock,
    DualAutoReportSettingsBlock,
    TemperatureUnit,
)
from eletechsup_modbus_library.families.family_10ioaxx import IOAXXSettingsBlock
from eletechsup_modbus_library.families.family_25io import (
    CommandSet,
    DualCommandSetDigitalBlock,
)
from eletechsup_modbus_library.families.family_pt21a01 import PT21A01SettingsBlock
from eletechsup_modbus_library.families.family_ptdnc04 import PTDNC04SettingsBlock
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    EntityCategory,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfTemperature,
    UnitOfTime,
)

from .const import PARITY_STATES
from .entity import EletechsupEntity

if TYPE_CHECKING:
    from collections.abc import Callable

    from eletechsup_modbus_library import (
        AnalogInput,
        AnalogInputBlock,
        AnalogInputSpec,
        DeviceFamily,
        SettingsBlock,
    )
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from . import EletechsupConfigEntry
    from .coordinator import EletechsupCoordinator

PARALLEL_UPDATES = 0

#: Home Assistant has no resistance unit constant and no device class for it, so
#: the unit is the symbol the profile uses; the entity carries no device class.
OHM = "Ω"

#: Quantity -> (HA unit, device class). A quantity outside this table gets no
#: analog entity: the library still decodes it, but its display unit is unknown.
ANALOG_UNITS: dict[str, tuple[str, SensorDeviceClass | None]] = {
    "current": (UnitOfElectricCurrent.MILLIAMPERE, SensorDeviceClass.CURRENT),
    "voltage": (UnitOfElectricPotential.VOLT, SensorDeviceClass.VOLTAGE),
    "temperature": (UnitOfTemperature.CELSIUS, SensorDeviceClass.TEMPERATURE),
    "resistance": (OHM, None),
}

#: Quantity -> translation key, chosen by how many channels of it the profile has:
#: one channel and several channels read differently.
ANALOG_KEYS: dict[str, tuple[str, str]] = {
    "current": ("analog_current", "analog_current"),
    "voltage": ("analog_voltage", "analog_voltage"),
    "temperature": ("temperature", "temperature_channel"),
    "resistance": ("resistance", "resistance_channel"),
}

#: Resistance is not the purpose of a reader: it ships disabled and is enabled for
#: diagnostics and calibration.
DISABLED_QUANTITIES = frozenset({"resistance"})


@dataclass(frozen=True, kw_only=True)
class EletechsupSensorDescription(SensorEntityDescription):
    """One diagnostic value of the settings block, without its reader."""


PRODUCT_ID = EletechsupSensorDescription(
    key="product_id",
    translation_key="product_id",
    entity_category=EntityCategory.DIAGNOSTIC,
)

BUS_ADDRESS = EletechsupSensorDescription(
    key="bus_address",
    translation_key="bus_address",
    entity_category=EntityCategory.DIAGNOSTIC,
)

BAUDRATE = EletechsupSensorDescription(
    key="baudrate",
    translation_key="baudrate",
    entity_category=EntityCategory.DIAGNOSTIC,
)

PARITY = EletechsupSensorDescription(
    key="parity",
    translation_key="parity",
    entity_category=EntityCategory.DIAGNOSTIC,
    device_class=SensorDeviceClass.ENUM,
    options=list(PARITY_STATES),
)

AUTO_REPORT = EletechsupSensorDescription(
    key="auto_report",
    translation_key="auto_report",
    entity_category=EntityCategory.DIAGNOSTIC,
    native_unit_of_measurement=UnitOfTime.SECONDS,
)

AUTO_REPORT_AI = EletechsupSensorDescription(
    key="auto_report_ai",
    translation_key="auto_report_ai",
    entity_category=EntityCategory.DIAGNOSTIC,
    native_unit_of_measurement=UnitOfTime.SECONDS,
)

AUTO_REPORT_DI = EletechsupSensorDescription(
    key="auto_report_di",
    translation_key="auto_report_di",
    entity_category=EntityCategory.DIAGNOSTIC,
    native_unit_of_measurement=UnitOfTime.SECONDS,
)

FIRMWARE_VARIANT = EletechsupSensorDescription(
    key="firmware_variant",
    translation_key="firmware_variant",
    entity_category=EntityCategory.DIAGNOSTIC,
    entity_registry_enabled_default=False,
    device_class=SensorDeviceClass.ENUM,
    options=["fast", "slow"],
)

COMMAND_SET = EletechsupSensorDescription(
    key="command_set",
    translation_key="command_set",
    entity_category=EntityCategory.DIAGNOSTIC,
    entity_registry_enabled_default=False,
    device_class=SensorDeviceClass.ENUM,
    options=[item.value for item in CommandSet],
)


def _diagnostics(
    settings: SettingsBlock, family: DeviceFamily
) -> list[tuple[EletechsupSensorDescription, Callable[[], Any]]]:
    """Pair every value this module reports about itself with its reader.

    The block type decides which periods exist, so a family with a single report
    period gets one sensor and a family with two gets two; the family description
    decides whether Product ID and parity exist at all.
    """
    pairs: list[tuple[EletechsupSensorDescription, Callable[[], Any]]] = []
    if family.has_product_id:
        pairs.append((PRODUCT_ID, lambda: settings.product_id))
    pairs.append((BUS_ADDRESS, lambda: settings.address))
    pairs.append((BAUDRATE, lambda: settings.baudrate))
    if family.parity_codes:
        pairs.append(
            (PARITY, lambda: None if settings.parity is None else settings.parity.name.lower())
        )
    if isinstance(settings, DualAutoReportSettingsBlock):
        pairs.append((AUTO_REPORT_AI, lambda: settings.auto_report_ai_seconds))
        pairs.append((AUTO_REPORT_DI, lambda: settings.auto_report_di_seconds))
    elif isinstance(settings, AutoReportSettingsBlock):
        pairs.append((AUTO_REPORT, lambda: settings.auto_report_seconds))
    return pairs


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001
    entry: EletechsupConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add analog values and the diagnostics of a family with a settings block."""
    coordinator = entry.runtime_data
    entities: list[SensorEntity] = []
    settings = coordinator.device.settings
    if settings is not None:
        entities.extend(
            EletechsupDiagnostic(coordinator, description, read)
            for description, read in _diagnostics(settings, coordinator.device.profile.family)
        )
        if isinstance(settings, IOAXXSettingsBlock):
            entities.append(
                EletechsupDiagnostic(coordinator, FIRMWARE_VARIANT, lambda: settings.firmware)
            )
    digital = coordinator.device.digital
    if isinstance(digital, DualCommandSetDigitalBlock):
        entities.append(EletechsupDiagnostic(coordinator, COMMAND_SET, lambda: digital.command_set))
    analog = coordinator.device.analog_inputs
    if analog is not None:
        entities.extend(
            EletechsupAnalogSensor(coordinator, analog, channel)
            for channel in analog.inputs
            if channel.spec.quantity in ANALOG_UNITS
        )
    async_add_entities(entities)


class EletechsupDiagnostic(EletechsupEntity, SensorEntity):
    """One value the module reports or the integration detects about it.

    The values come from the polled blocks, so a value the module does not report
    and a variant that has not been detected stay unknown instead of being guessed
    from the entry.
    """

    entity_description: EletechsupSensorDescription

    def __init__(
        self,
        coordinator: EletechsupCoordinator,
        description: EletechsupSensorDescription,
        read: Callable[[], Any],
    ) -> None:
        """Bind the entity to one description and to the settings of this module."""
        super().__init__(coordinator, description.key)
        self.entity_description = description
        self._read = read

    @property
    def native_value(self) -> Any:
        """The value from the last settings read."""
        return self._read()


class EletechsupAnalogSensor(EletechsupEntity, SensorEntity):
    """One analog channel of the profile, in the unit the profile declares.

    A temperature channel follows the unit the device is set to: the library
    decodes the word in that same unit, so the entity only has to show which one
    it is. A resistance channel carries no device class because Home Assistant has
    none for resistance; the unit says what the value is.
    """

    def __init__(
        self,
        coordinator: EletechsupCoordinator,
        analog: AnalogInputBlock,
        channel: AnalogInput,
    ) -> None:
        """Bind the entity to one analog channel of the block."""
        spec = channel.spec
        super().__init__(coordinator, f"analog_{spec.key}")
        self.channel = channel
        self._spec: AnalogInputSpec = spec
        unit, device_class = ANALOG_UNITS[spec.quantity]
        self._attr_device_class = device_class
        self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_entity_registry_enabled_default = spec.quantity not in DISABLED_QUANTITIES
        self._unit = unit
        self._attr_native_unit_of_measurement = unit
        peers = [other for other in analog.inputs if other.spec.quantity == spec.quantity]
        single_key, many_key = ANALOG_KEYS[spec.quantity]
        if spec.quantity in ("current", "voltage"):
            self._attr_translation_key = single_key
            self._attr_translation_placeholders = {"channel": spec.terminal or spec.key}
        elif len(peers) == 1:
            self._attr_translation_key = single_key
        else:
            self._attr_translation_key = many_key
            self._attr_translation_placeholders = {"channel": str(peers.index(channel) + 1)}

    @property
    def native_value(self) -> float | None:
        """The decoded value from the last analog poll."""
        return self.channel.value

    @property
    def native_unit_of_measurement(self) -> str:
        """The unit the device currently reports temperature in."""
        if self._spec.quantity != "temperature":
            return self._unit
        settings = self.coordinator.device.settings
        if (
            isinstance(settings, PT21A01SettingsBlock)
            and settings.temperature_unit is TemperatureUnit.FAHRENHEIT
        ):
            return UnitOfTemperature.FAHRENHEIT
        return UnitOfTemperature.CELSIUS

    @property
    def suggested_display_precision(self) -> int:
        """The digits the channel's current scale justifies."""
        scale = self._scale()
        return 0 if scale >= 1 else max(0, -round(math.log10(scale)))

    def _scale(self) -> float:
        """The scale in force, which a device setting may change."""
        spec = self._spec
        settings = self.coordinator.device.settings
        if not spec.scale_values or not isinstance(settings, PTDNC04SettingsBlock):
            return spec.scale
        resolution = settings.resolution
        return (
            spec.scale
            if resolution is None
            else dict(spec.scale_values).get(int(resolution), spec.scale)
        )

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """The nominal limits the profile declares and whether the value is outside.

        The same rule works for every analog channel: a temperature, a current or a
        voltage. The attribute is a hint, not a diagnosis: the firmware clamps an
        open or shorted input to one edge and cannot tell them apart, so the entity
        stays available and the value is shown as it is.
        """
        minimum = self._spec.minimum
        maximum = self._spec.maximum
        if minimum is None and maximum is None:
            return None
        value = self.native_value
        out_of_range: bool | None = None
        if value is not None:
            below = minimum is not None and value < minimum
            above = maximum is not None and value > maximum
            out_of_range = below or above
        return {
            "nominal_min": minimum,
            "nominal_max": maximum,
            "out_of_range": out_of_range,
        }

    @property
    def available(self) -> bool:
        """An analog entity follows the analog poll, not the digital one."""
        return super().available and self.coordinator.analog_ok
