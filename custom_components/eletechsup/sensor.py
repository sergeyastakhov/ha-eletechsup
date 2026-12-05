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

#: Quantity -> (HA unit, device class). A quantity outside this table gets no
#: analog entity: the library still decodes it, but its display unit is unknown.
ANALOG_UNITS: dict[str, tuple[str, SensorDeviceClass | None]] = {
    "current": (UnitOfElectricCurrent.MILLIAMPERE, SensorDeviceClass.CURRENT),
    "voltage": (UnitOfElectricPotential.VOLT, SensorDeviceClass.VOLTAGE),
}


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
        entities.extend(EletechsupDiagnostic(coordinator, description) for description in SENSORS)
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
    """One analog channel of the profile, in the unit the profile declares."""

    def __init__(self, coordinator: EletechsupCoordinator, channel: int) -> None:
        """Bind the entity to one analog channel, counted from zero in code."""
        spec = coordinator.device.profile.analog_inputs[channel]
        super().__init__(coordinator, f"analog_{spec.key}")
        self.channel = channel
        unit, device_class = ANALOG_UNITS[spec.quantity]
        self._attr_translation_key = f"analog_{spec.quantity}"
        self._attr_translation_placeholders = {"channel": spec.terminal or spec.key}
        self._attr_native_unit_of_measurement = unit
        self._attr_device_class = device_class
        self._attr_state_class = SensorStateClass.MEASUREMENT
        scale = spec.scale
        self._attr_suggested_display_precision = (
            0 if scale >= 1 else max(0, -round(math.log10(scale)))
        )

    @property
    def native_value(self) -> float | None:
        """The decoded value from the last analog poll."""
        return self.coordinator.device.analog_input(self.channel)

    @property
    def available(self) -> bool:
        """An analog entity follows the analog poll, not the digital one."""
        return super().available and self.coordinator.analog_ok
