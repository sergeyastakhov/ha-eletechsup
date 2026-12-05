"""Repairs: the auto-report switch, the one issue the user can fix from a dialog."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

import probatio
from homeassistant.components.repairs import RepairsFlow
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.selector import BooleanSelector

from .const import CONF_CONFIRM

if TYPE_CHECKING:
    from homeassistant.components.repairs import RepairsFlowResult
    from homeassistant.core import HomeAssistant

    from .coordinator import EletechsupCoordinator

CONFIRM_SCHEMA = probatio.Schema(
    {probatio.Required(CONF_CONFIRM, default=False): BooleanSelector()}
)


async def async_create_fix_flow(
    hass: HomeAssistant,  # noqa: ARG001
    issue_id: str,  # noqa: ARG001
    data: dict[str, str | int | float | None] | None,  # noqa: ARG001
) -> RepairsFlow:
    """Return the flow that switches the unsolicited reports off."""
    return EletechsupAutoReportFix()


class EletechsupAutoReportFix(RepairsFlow):
    """Ask for confirmation, then write a zero to every auto-report period.

    The write changes what the module puts on the bus, so the user confirms it
    before anything is sent.
    """

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> RepairsFlowResult:  # noqa: ARG002
        """Start the fix; the first call carries the issue data, not an answer."""
        return await self.async_step_confirm()

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> RepairsFlowResult:
        """Confirm and switch every unsolicited period off."""
        if user_input is None:
            return self.async_show_form(step_id="confirm", data_schema=CONFIRM_SCHEMA)
        if not user_input.get(CONF_CONFIRM):
            return self.async_abort(reason="not_confirmed")
        coordinator = self._coordinator()
        if coordinator is None:
            return self.async_abort(reason="entry_unavailable")
        try:
            await coordinator.async_disable_auto_report()
        except HomeAssistantError:
            return self.async_show_form(
                step_id="confirm",
                data_schema=CONFIRM_SCHEMA,
                errors={"base": "cannot_write"},
            )
        return self.async_create_entry(data={})

    def _coordinator(self) -> EletechsupCoordinator | None:
        """The runtime object of the entry this issue belongs to."""
        entry_id = (self.data or {}).get("entry_id")
        entry = self.hass.config_entries.async_get_entry(str(entry_id))
        if entry is None or entry.runtime_data is None:
            return None
        return cast("EletechsupCoordinator", entry.runtime_data)
