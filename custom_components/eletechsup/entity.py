"""Common base for every entity of a module."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER
from .coordinator import EletechsupCoordinator


class EletechsupEntity(CoordinatorEntity[EletechsupCoordinator]):
    """An entity of one module, named after the device.

    The unique id is built from the config entry and the entity key, so renaming
    the device, changing its address or fixing a wrong model keeps history intact.
    """

    _attr_has_entity_name = True

    def __init__(self, coordinator: EletechsupCoordinator, key: str) -> None:
        """Attach the entity to the entry's device."""
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            manufacturer=MANUFACTURER,
            model=coordinator.device.profile.name,
            name=entry.title,
        )
