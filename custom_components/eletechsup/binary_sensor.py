"""Digital inputs: one binary sensor per input of the profile."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.binary_sensor import BinarySensorEntity

from .entity import EletechsupEntity

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from . import EletechsupConfigEntry
    from .coordinator import EletechsupCoordinator

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001
    entry: EletechsupConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add one binary sensor per digital input, the same way for every model."""
    coordinator = entry.runtime_data
    async_add_entities(
        EletechsupInput(coordinator, channel)
        for channel in range(coordinator.device.profile.digital_inputs)
    )


class EletechsupInput(EletechsupEntity, BinarySensorEntity):
    """One dry-contact input of the module.

    There is no device class on purpose: a dry contact does not say what it
    switches, and ``opening`` or ``power`` would be a guess. A short pulse between
    two polls is missed, and the entity shows the level of the last poll.
    """

    _attr_translation_key = "input"

    def __init__(self, coordinator: EletechsupCoordinator, channel: int) -> None:
        """Bind the entity to one input, counted from zero in code and one in names."""
        super().__init__(coordinator, f"input_{channel + 1}")
        self.channel = channel
        self._attr_translation_placeholders = {"channel": str(channel + 1)}

    @property
    def is_on(self) -> bool | None:
        """The level reported by the last poll."""
        return self.coordinator.device.digital_input(self.channel)
