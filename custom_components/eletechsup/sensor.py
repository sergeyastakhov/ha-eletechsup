"""Diagnostic values: what the module reports about itself."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.const import EntityCategory, UnitOfTime

from .const import OPTION_BY_PARITY, PARITY_OPTIONS
from .entity import EletechsupEntity

if TYPE_CHECKING:
    from collections.abc import Callable

    from eletechsup_modbus_library import EletechsupDevice
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from . import EletechsupConfigEntry
    from .coordinator import EletechsupCoordinator

PARALLEL_UPDATES = 0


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
        options=list(PARITY_OPTIONS),
        value_fn=lambda device: None if device.parity is None else OPTION_BY_PARITY[device.parity],
    ),
    EletechsupSensorDescription(
        key="auto_report",
        translation_key="auto_report",
        entity_category=EntityCategory.DIAGNOSTIC,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        value_fn=lambda device: device.settings_snapshot.auto_report_seconds,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001
    entry: EletechsupConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the diagnostic values for a family that has a settings block."""
    coordinator = entry.runtime_data
    if coordinator.device.settings is None:
        return
    async_add_entities(EletechsupDiagnostic(coordinator, description) for description in SENSORS)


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
