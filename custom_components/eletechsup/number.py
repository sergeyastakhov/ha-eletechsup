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


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001
    entry: EletechsupConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the settings the profile declares, and readable corrections."""
    coordinator = entry.runtime_data
    device = coordinator.device
    settings = device.settings
    if settings is None:
        return
    entities: list[NumberEntity] = []
    if hasattr(settings, "return_time"):
        entities.append(EletechsupReturnTime(coordinator))
    if hasattr(settings, "timeout"):
        entities.append(EletechsupRestartTimeout(coordinator))
    if device.profile.family.correction_readback and device.corrections is not None:
        entities.extend(
            EletechsupCorrection(coordinator, channel)
            for channel in range(len(device.profile.analog_inputs))
        )
    async_add_entities(entities)


class EletechsupReturnTime(EletechsupEntity, NumberEntity):
    """The answer delay of the module, in milliseconds.

    The register counts family steps, not milliseconds: a step is one millisecond
    on 10IOAXX and 40 ms on the families that measure in tens, so both the
    increment and the upper bound come from ``bus_delay_step_ms`` and the entity
    still shows the delay in milliseconds.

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
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator: EletechsupCoordinator) -> None:
        """Bind the entity to the settings block and to the family's step."""
        super().__init__(coordinator, "return_time")
        family = coordinator.device.profile.family
        self._attr_native_step = family.bus_delay_step_ms
        self._attr_native_max_value = family.max_return_time_steps * family.bus_delay_step_ms

    @property
    def native_value(self) -> float | None:
        """The delay from the last settings read, in milliseconds."""
        value = self.coordinator.device.settings_snapshot.return_time_ms
        return None if value is None else float(value)

    async def async_set_native_value(self, value: float) -> None:
        """Write the delay; the library converts the family's steps."""
        await self.coordinator.async_set_return_time(round(value))


class EletechsupRestartTimeout(EletechsupEntity, NumberEntity):
    """How long PTDNC04 waits for the bus before restarting, in seconds.

    ``0`` switches the restart off, so the device keeps waiting for a master
    instead of rebooting into a silent line. Disabled by default: it matters to
    the few who share a line with a master that pauses.
    """

    _attr_translation_key = "restart_timeout"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_entity_registry_enabled_default = False
    _attr_device_class = NumberDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS
    _attr_native_min_value = 0
    _attr_native_max_value = 0xFFFF
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator: EletechsupCoordinator) -> None:
        """Bind the entity to the settings block of the module."""
        super().__init__(coordinator, "restart_timeout")

    @property
    def native_value(self) -> float | None:
        """The timeout from the last settings read, in seconds."""
        value = getattr(self.coordinator.device.settings, "timeout", None)
        return None if value is None else float(value)

    async def async_set_native_value(self, value: float) -> None:
        """Write the timeout; the coordinator confirms it by reading it back."""
        await self.coordinator.async_set_restart_timeout(round(value))


class EletechsupCorrection(EletechsupEntity, NumberEntity):
    """One readable correction coefficient of an analog channel.

    Write-only corrections get no entity: a number that cannot show what the
    device stored would lie. R4D7G04 reads the coefficient back, so this entity
    can show the confirmed value and report a mismatch honestly.
    """

    _attr_translation_key = "correction"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_entity_registry_enabled_default = False
    _attr_native_min_value = 0
    _attr_native_max_value = 0xFFFF
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator: EletechsupCoordinator, channel: int) -> None:
        """Bind the entity to one analog channel of the profile."""
        spec = coordinator.device.profile.analog_inputs[channel]
        super().__init__(coordinator, f"correction_{spec.key}")
        self.channel = channel
        self._attr_translation_placeholders = {
            "channel": spec.terminal or spec.key,
        }

    @property
    def native_value(self) -> float | None:
        """The coefficient from the last read, not a guess from the write."""
        value = self.coordinator.device.correction(self.channel)
        return None if value is None else float(value)

    async def async_set_native_value(self, value: float) -> None:
        """Write the coefficient; the library confirms it by reading it back."""
        await self.coordinator.async_set_correction(self.channel, round(value))
