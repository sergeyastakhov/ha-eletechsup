"""The input-output relation: the one setting people change without a laptop."""

from __future__ import annotations

from typing import TYPE_CHECKING

from eletechsup_modbus_library import RelationMode
from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory

from .entity import EletechsupEntity

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from . import EletechsupConfigEntry
    from .coordinator import EletechsupCoordinator

PARALLEL_UPDATES = 0

#: Option key -> register value. The labels live in ``strings.json`` under
#: ``entity.select.relation.state``, so the names are translated, not embedded here.
OPTIONS: dict[str, RelationMode] = {mode.name.lower(): mode for mode in RelationMode}


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001
    entry: EletechsupConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the relation select for a family that declares the field."""
    coordinator = entry.runtime_data
    settings = coordinator.device.settings
    if settings is None or not hasattr(settings, "relation"):
        return
    async_add_entities([EletechsupRelation(coordinator)])


class EletechsupRelation(EletechsupEntity, SelectEntity):
    """The documented relation between inputs and outputs.

    The factory value differs between batches, so the entity shows what the
    device reports and never assumes a default. A code outside the documented
    set has no option: the entity shows an unknown state instead of failing the
    poll, because such a value can only come from another firmware.
    """

    _attr_translation_key = "relation"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: EletechsupCoordinator) -> None:
        """Bind the entity to the settings block of the module."""
        super().__init__(coordinator, "relation")
        self._attr_options = list(OPTIONS)

    @property
    def current_option(self) -> str | None:
        """The mode the device reported, or nothing for an unknown code."""
        mode = self.coordinator.device.relation
        return None if mode is None else mode.name.lower()

    async def async_select_option(self, option: str) -> None:
        """Write the mode and show the value the device confirmed."""
        await self.coordinator.async_set_relation(OPTIONS[option])
