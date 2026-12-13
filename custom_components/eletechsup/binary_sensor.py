"""Digital inputs: one binary sensor per input of the profile."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.binary_sensor import BinarySensorEntity

from .entity import EletechsupEntity

if TYPE_CHECKING:
    from eletechsup_modbus_library import DigitalInput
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
    digital = coordinator.device.digital
    if digital is None:
        return
    async_add_entities(EletechsupInput(coordinator, channel) for channel in digital.inputs)


class EletechsupInput(EletechsupEntity, BinarySensorEntity):
    """One dry-contact input of the module.

    There is no device class on purpose: a dry contact does not say what it
    switches, and ``opening`` or ``power`` would be a guess. A short pulse between
    two polls is missed, and the entity shows the level of the last poll.
    """

    _attr_translation_key = "input"

    def __init__(self, coordinator: EletechsupCoordinator, channel: DigitalInput) -> None:
        """Bind the entity to one input, counted from zero in code and one in names."""
        super().__init__(coordinator, f"input_{channel.index + 1}")
        self.channel = channel.index
        self._input = channel
        self._attr_translation_placeholders = {"channel": str(channel.index + 1)}

    @property
    def is_on(self) -> bool | None:
        """The level reported by the last poll."""
        return self._input.value
