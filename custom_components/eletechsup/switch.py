"""Relays: one switch per digital output of the profile."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from eletechsup_modbus_library.families.family_25io import FAMILY_25IO
from homeassistant.components.switch import SwitchEntity
from homeassistant.components.switch.const import SwitchDeviceClass

from .entity import EletechsupEntity

if TYPE_CHECKING:
    from eletechsup_modbus_library import DigitalOutput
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
    """Add one switch per digital output, the same way for every model."""
    coordinator = entry.runtime_data
    digital = coordinator.device.digital
    if digital is None:
        return
    async_add_entities(EletechsupRelay(coordinator, output) for output in digital.outputs)


class EletechsupRelay(EletechsupEntity, SwitchEntity):
    """One relay of the module.

    The state comes from the last poll. A value written by the user is shown
    immediately and dropped on the next poll: the device decides what the relay
    did, for example when the input-output link returns it to its previous state.
    """

    _attr_device_class = SwitchDeviceClass.SWITCH
    _attr_translation_key = "relay"

    def __init__(self, coordinator: EletechsupCoordinator, output: DigitalOutput) -> None:
        """Bind the entity to one output, counted from zero in code and one in names."""
        super().__init__(coordinator, f"relay_{output.index + 1}")
        if coordinator.device.profile.family.key == FAMILY_25IO.key:
            self._attr_translation_key = "output"
        self.channel = output.index
        self._output = output
        self._attr_translation_placeholders = {"channel": str(output.index + 1)}
        self._written: bool | None = None

    @property
    def is_on(self) -> bool | None:
        """The value from the last poll, or the one just written."""
        if self._written is not None:
            return self._written
        return self._output.value

    async def async_turn_on(self, **kwargs: Any) -> None:  # noqa: ARG002
        """Switch the relay on."""
        await self._async_switch(on=True)

    async def async_turn_off(self, **kwargs: Any) -> None:  # noqa: ARG002
        """Switch the relay off."""
        await self._async_switch(on=False)

    async def _async_switch(self, *, on: bool) -> None:
        """Write one coil and show the result without waiting for the poll."""
        await self.coordinator.async_set_output(self.channel, on=on)
        self._written = on
        self.async_write_ha_state()

    def _handle_coordinator_update(self) -> None:
        """The fresh poll is the truth, so the written value is forgotten."""
        self._written = None
        super()._handle_coordinator_update()
