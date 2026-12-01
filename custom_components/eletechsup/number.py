"""The answer delay: a number the long lines need."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.const import EntityCategory, UnitOfTime

from .entity import EletechsupEntity

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from . import EletechsupConfigEntry
    from .coordinator import EletechsupCoordinator

PARALLEL_UPDATES = 0

#: The register holds one byte of family steps, so 255 steps is the highest value.
MAX_RETURN_TIME = 255


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001
    entry: EletechsupConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the delay for a family that has a settings block."""
    coordinator = entry.runtime_data
    if coordinator.device.settings is None:
        return
    async_add_entities([EletechsupReturnTime(coordinator)])


class EletechsupReturnTime(EletechsupEntity, NumberEntity):
    """The answer delay of the module, in milliseconds.

    Disabled by default: it matters to the few who fight a long line, and on some
    modules the register is read-only, so writing it fails honestly instead of
    silently doing nothing.
    """

    _attr_translation_key = "return_time"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_entity_registry_enabled_default = False
    _attr_device_class = NumberDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.MILLISECONDS
    _attr_native_min_value = 0
    _attr_native_max_value = MAX_RETURN_TIME
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator: EletechsupCoordinator) -> None:
        """Bind the entity to the settings block and to the family's step."""
        super().__init__(coordinator, "return_time")
        self._attr_native_step = coordinator.device.profile.family.bus_delay_step_ms

    @property
    def native_value(self) -> float | None:
        """The delay from the last settings read, in milliseconds."""
        value = self.coordinator.device.settings_snapshot.return_time_ms
        return None if value is None else float(value)

    async def async_set_native_value(self, value: float) -> None:
        """Write the delay; the library converts the family's steps."""
        await self.coordinator.async_set_return_time(round(value))
