"""Settings the user changes from the device card: relation, unit and resolution."""

from __future__ import annotations

from typing import TYPE_CHECKING

from eletechsup_modbus_library import (
    EletechsupError,
    RelationMode,
    RelationSettingsBlock,
    TemperatureResolution,
    TemperatureUnit,
)
from eletechsup_modbus_library.families.family_pt21a01 import PT21A01SettingsBlock
from eletechsup_modbus_library.families.family_ptdnc04 import PTDNC04SettingsBlock
from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from modbus_connection import ModbusError

from .coordinator import write_error
from .entity import EletechsupEntity

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from . import EletechsupConfigEntry
    from .coordinator import EletechsupCoordinator

PARALLEL_UPDATES = 0

#: Option key -> relation mode. The labels live in ``strings.json`` under
#: ``entity.select.relation.state``, so the names are translated, not embedded here.
OPTIONS: dict[str, RelationMode] = {mode.name.lower(): mode for mode in RelationMode}

#: Option key -> temperature unit the device reports in.
TEMPERATURE_UNITS: dict[str, TemperatureUnit] = {
    "celsius": TemperatureUnit.CELSIUS,
    "fahrenheit": TemperatureUnit.FAHRENHEIT,
}

#: Option key -> ``resolution`` register value of PTDNC04, and the reverse lookup.
RESOLUTIONS: dict[str, TemperatureResolution] = {
    "0_1": TemperatureResolution.TENTH,
    "0_01": TemperatureResolution.HUNDREDTH,
}
OPTION_BY_RESOLUTION: dict[TemperatureResolution, str] = {
    resolution: option for option, resolution in RESOLUTIONS.items()
}

#: Option key -> the unit it names, and the reverse lookup for the state.
UNIT_OPTION_BY_VALUE: dict[TemperatureUnit, str] = {
    unit: option for option, unit in TEMPERATURE_UNITS.items()
}


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001
    entry: EletechsupConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add a select for each setting the block type declares."""
    coordinator = entry.runtime_data
    settings = coordinator.device.settings
    if settings is None:
        return
    entities: list[SelectEntity] = []
    if isinstance(settings, RelationSettingsBlock):
        entities.append(EletechsupRelation(coordinator, settings))
    if isinstance(settings, PT21A01SettingsBlock):
        entities.append(EletechsupTemperatureUnit(coordinator, settings))
    if isinstance(settings, PTDNC04SettingsBlock):
        entities.append(EletechsupResolution(coordinator, settings))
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

    def __init__(self, coordinator: EletechsupCoordinator, settings: RelationSettingsBlock) -> None:
        """Bind the entity to the settings block of the module."""
        super().__init__(coordinator, "relation")
        self._settings = settings
        self._attr_options = list(OPTIONS)

    @property
    def current_option(self) -> str | None:
        """The mode the device reported, or nothing for an unknown code."""
        mode = self._settings.relation
        return None if mode is None else mode.name.lower()

    async def async_select_option(self, option: str) -> None:
        """Write the mode and show the value the device confirmed."""
        try:
            await self._settings.set_relation(OPTIONS[option])
        except (ModbusError, EletechsupError) as err:
            raise write_error(err) from err
        self.coordinator.async_set_updated_data(None)


class EletechsupTemperatureUnit(EletechsupEntity, SelectEntity):
    """The unit the device reports temperatures in.

    The library decodes the word in the unit the device is set to, so changing
    the setting changes the numbers the sensor already holds, not a conversion
    this entity performs.
    """

    _attr_translation_key = "temperature_unit"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: EletechsupCoordinator, settings: PT21A01SettingsBlock) -> None:
        """Bind the entity to the settings block of the module."""
        super().__init__(coordinator, "temperature_unit")
        self._settings = settings
        self._attr_options = list(TEMPERATURE_UNITS)

    @property
    def current_option(self) -> str | None:
        """The unit the device reported, or nothing for an unknown code."""
        unit = self._settings.temperature_unit
        return None if unit is None else UNIT_OPTION_BY_VALUE[unit]

    async def async_select_option(self, option: str) -> None:
        """Write the unit and show the value the device confirmed."""
        try:
            await self._settings.set_temperature_unit(TEMPERATURE_UNITS[option])
        except (ModbusError, EletechsupError) as err:
            raise write_error(err) from err
        self.coordinator.async_set_updated_data(None)


class EletechsupResolution(EletechsupEntity, SelectEntity):
    """The temperature resolution of PTDNC04, 0.1 or 0.01 °C."""

    _attr_translation_key = "temperature_resolution"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: EletechsupCoordinator, settings: PTDNC04SettingsBlock) -> None:
        """Bind the entity to the settings block of the module."""
        super().__init__(coordinator, "temperature_resolution")
        self._settings = settings
        self._attr_options = list(RESOLUTIONS)

    @property
    def current_option(self) -> str | None:
        """The resolution the device reported, or nothing for an unknown code."""
        resolution = self._settings.resolution
        return None if resolution is None else OPTION_BY_RESOLUTION[resolution]

    async def async_select_option(self, option: str) -> None:
        """Write the resolution and show the value the device confirmed."""
        try:
            await self._settings.set_resolution(RESOLUTIONS[option])
        except (ModbusError, EletechsupError) as err:
            raise write_error(err) from err
        self.coordinator.async_set_updated_data(None)
