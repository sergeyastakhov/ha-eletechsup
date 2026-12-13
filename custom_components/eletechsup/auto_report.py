"""The unsolicited report periods of a settings block: what is on, how to zero it.

A family that reports on its own declares its periods on a settings-block subclass,
so the knowledge of which subclass has which period lives here rather than in the
coordinator, which only has to keep the repair in step with the device.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from eletechsup_modbus_library import AutoReportSettingsBlock, DualAutoReportSettingsBlock

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from eletechsup_modbus_library import SettingsBlock

__all__ = ["periods", "setters"]


def periods(settings: SettingsBlock) -> list[tuple[str, int]]:
    """Each non-zero period the block declares, as its field and seconds."""
    values: tuple[tuple[str, int | None], ...]
    if isinstance(settings, DualAutoReportSettingsBlock):
        values = (
            ("auto_report_ai", settings.auto_report_ai_seconds),
            ("auto_report_di", settings.auto_report_di_seconds),
        )
    elif isinstance(settings, AutoReportSettingsBlock):
        values = (("auto_report", settings.auto_report_seconds),)
    else:
        values = ()
    return [(field, period) for field, period in values if period]


def setters(settings: SettingsBlock) -> tuple[Callable[[int], Awaitable[None]], ...]:
    """The setters that zero every period the block declares, by its type."""
    if isinstance(settings, DualAutoReportSettingsBlock):
        return (settings.set_auto_report_ai, settings.set_auto_report_di)
    if isinstance(settings, AutoReportSettingsBlock):
        return (settings.set_auto_report,)
    return ()
