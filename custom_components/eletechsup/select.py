"""Settings the user changes from the device card: relation, unit and resolution."""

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

#: Option key -> ``temperature_unit`` register value.
TEMPERATURE_UNITS: dict[str, int] = {"celsius": 0, "fahrenheit": 1}

#: Option key -> ``resolution`` register value of PTDNC04.
RESOLUTIONS: dict[str, int] = {"0_1": 0, "0_01": 1}


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001
    entry: EletechsupConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add a select for each setting the profile declares."""
    coordinator = entry.runtime_data
    settings = coordinator.device.settings
    if settings is None:
        return
    entities: list[SelectEntity] = []
    if hasattr(settings, "relation"):
        entities.append(EletechsupRelation(coordinator))
    if hasattr(settings, "temperature_unit"):
        entities.append(EletechsupTemperatureUnit(coordinator))
    if hasattr(settings, "resolution"):
        entities.append(EletechsupResolution(coordinator))
    async_add_entities(entities)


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


class EletechsupTemperatureUnit(EletechsupEntity, SelectEntity):
    """The unit the device reports temperatures in.

    The library decodes the word in the unit the device is set to, so changing
    the setting changes the numbers the sensor already holds, not a conversion
    this entity performs.
    """

    _attr_translation_key = "temperature_unit"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: EletechsupCoordinator) -> None:
        """Bind the entity to the settings block of the module."""
        super().__init__(coordinator, "temperature_unit")
        self._attr_options = list(TEMPERATURE_UNITS)

    @property
    def current_option(self) -> str | None:
        """The unit the device reported, or nothing for an unknown code."""
        code = getattr(self.coordinator.device.settings, "temperature_unit", None)
        for option, value in TEMPERATURE_UNITS.items():
            if value == code:
                return option
        return None

    async def async_select_option(self, option: str) -> None:
        """Write the unit and show the value the device confirmed."""
        await self.coordinator.async_set_temperature_unit(TEMPERATURE_UNITS[option])


class EletechsupResolution(EletechsupEntity, SelectEntity):
    """The temperature resolution of PTDNC04, 0.1 or 0.01 °C."""

    _attr_translation_key = "temperature_resolution"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: EletechsupCoordinator) -> None:
        """Bind the entity to the settings block of the module."""
        super().__init__(coordinator, "temperature_resolution")
        self._attr_options = list(RESOLUTIONS)

    @property
    def current_option(self) -> str | None:
        """The resolution the device reported, or nothing for an unknown code."""
        code = getattr(self.coordinator.device.settings, "resolution", None)
        for option, value in RESOLUTIONS.items():
            if value == code:
                return option
        return None

    async def async_select_option(self, option: str) -> None:
        """Write the resolution and show the value the device confirmed."""
        await self.coordinator.async_set_resolution(RESOLUTIONS[option])
