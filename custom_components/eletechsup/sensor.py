"""Diagnostic values: what the module reports about itself."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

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

    from eletechsup_modbus_library import EletechsupDevice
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
    """One diagnostic value, read from the module object."""

    value_fn: Callable[[EletechsupDevice], Any]


SENSORS: tuple[EletechsupSensorDescription, ...] = (
    EletechsupSensorDescription(
        key="product_id",
        translation_key="product_id",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda device: device.settings_snapshot.product_id,
    ),
    EletechsupSensorDescription(
        key="bus_address",
        translation_key="bus_address",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda device: device.settings_snapshot.address,
    ),
    EletechsupSensorDescription(
        key="baudrate",
        translation_key="baudrate",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda device: device.baudrate,
    ),
    EletechsupSensorDescription(
        key="parity",
        translation_key="parity",
        entity_category=EntityCategory.DIAGNOSTIC,
        device_class=SensorDeviceClass.ENUM,
        options=list(PARITY_STATES),
        value_fn=lambda device: None if device.parity is None else device.parity.name.lower(),
    ),
)

#: One diagnostic sensor per auto-report field the profile declares.
AUTO_REPORT_SENSORS: dict[str, EletechsupSensorDescription] = {
    "auto_report": EletechsupSensorDescription(
        key="auto_report",
        translation_key="auto_report",
        entity_category=EntityCategory.DIAGNOSTIC,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        value_fn=lambda device: device.settings_snapshot.auto_report_seconds,
    ),
    "auto_report_ai": EletechsupSensorDescription(
        key="auto_report_ai",
        translation_key="auto_report_ai",
        entity_category=EntityCategory.DIAGNOSTIC,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        value_fn=lambda device: device.settings_snapshot.auto_report_ai_seconds,
    ),
    "auto_report_di": EletechsupSensorDescription(
        key="auto_report_di",
        translation_key="auto_report_di",
        entity_category=EntityCategory.DIAGNOSTIC,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        value_fn=lambda device: device.settings_snapshot.auto_report_di_seconds,
    ),
}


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
        family = coordinator.device.profile.family
        for description in SENSORS:
            if description.key == "product_id" and not family.has_product_id:
                continue
            if description.key == "parity" and not hasattr(settings, "parity_code"):
                continue
            entities.append(EletechsupDiagnostic(coordinator, description))
        entities.extend(
            EletechsupDiagnostic(coordinator, description)
            for field, description in AUTO_REPORT_SENSORS.items()
            if hasattr(settings, field)
        )
    entities.extend(
        EletechsupAnalogSensor(coordinator, channel)
        for channel, spec in enumerate(coordinator.device.profile.analog_inputs)
        if spec.quantity in ANALOG_UNITS
    )
    async_add_entities(entities)


class EletechsupDiagnostic(EletechsupEntity, SensorEntity):
    """One value the module reports about itself.

    The values come from the settings block the poll reads, so a value the module
    does not report stays unknown instead of being guessed from the entry.
    """

    entity_description: EletechsupSensorDescription

    def __init__(
        self,
        coordinator: EletechsupCoordinator,
        description: EletechsupSensorDescription,
    ) -> None:
        """Bind the entity to one description."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        """The value from the last settings read."""
        return self.entity_description.value_fn(self.coordinator.device)


class EletechsupAnalogSensor(EletechsupEntity, SensorEntity):
    """One analog channel of the profile, in the unit the profile declares.

    A temperature channel follows the unit the device is set to: the library
    decodes the word in that same unit, so the entity only has to show which one
    it is. A resistance channel carries no device class because Home Assistant has
    none for resistance; the unit says what the value is.
    """

    def __init__(self, coordinator: EletechsupCoordinator, channel: int) -> None:
        """Bind the entity to one analog channel, counted from zero in code."""
        spec = coordinator.device.profile.analog_inputs[channel]
        super().__init__(coordinator, f"analog_{spec.key}")
        self.channel = channel
        self._spec = spec
        unit, device_class = ANALOG_UNITS[spec.quantity]
        self._attr_device_class = device_class
        self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_entity_registry_enabled_default = spec.quantity not in DISABLED_QUANTITIES
        self._unit = unit
        self._attr_native_unit_of_measurement = unit
        peers = [
            other
            for other in coordinator.device.profile.analog_inputs
            if other.quantity == spec.quantity
        ]
        single_key, many_key = ANALOG_KEYS[spec.quantity]
        if spec.quantity in ("current", "voltage"):
            self._attr_translation_key = single_key
            self._attr_translation_placeholders = {"channel": spec.terminal or spec.key}
        elif len(peers) == 1:
            self._attr_translation_key = single_key
        else:
            self._attr_translation_key = many_key
            self._attr_translation_placeholders = {"channel": str(peers.index(spec) + 1)}

    @property
    def native_value(self) -> float | None:
        """The decoded value from the last analog poll."""
        return self.coordinator.device.analog_input(self.channel)

    @property
    def native_unit_of_measurement(self) -> str:
        """The unit the device currently reports temperature in."""
        if self._spec.quantity != "temperature":
            return self._unit
        setting = getattr(self.coordinator.device.settings, "temperature_unit", None)
        if setting == 1:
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
        if spec.scale_setting is None:
            return spec.scale
        setting = getattr(self.coordinator.device.settings, spec.scale_setting, None)
        if not isinstance(setting, int):
            return spec.scale
        return dict(spec.scale_values).get(setting, spec.scale)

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
