"""The ways to reach a module: menu order, form defaults and link parameters."""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Final

from homeassistant.const import CONF_DEVICE, CONF_HOST, CONF_PORT
from modbus_connection import ModbusSerialParams, ModbusTcpParams

from .const import (
    CONF_BAUDRATE,
    CONF_PARITY,
    CONF_STOPBITS,
    DEFAULT_BAUDRATE,
    DEFAULT_PARITY,
    DEFAULT_STOPBITS,
    DEFAULT_TCP_PORT,
    TYPE_SERIAL,
    TYPE_TCP,
)

if TYPE_CHECKING:
    from collections.abc import Mapping


@dataclass(frozen=True, slots=True)
class Transport:
    """One way to reach a module, with the values its form starts from.

    The registry below is what makes a protocol an entry rather than a branch in
    the master: the menu is its key order, the form defaults come from it, and it
    builds the link parameters the ``modbus`` component shares connections by.
    """

    key: str
    defaults: Mapping[str, Any]

    def create_params(self, data: Mapping[str, Any]) -> ModbusTcpParams | ModbusSerialParams:
        """Build the link parameters from the submitted form values."""
        if self.key == TYPE_SERIAL:
            return ModbusSerialParams(
                device=data[CONF_DEVICE],
                baudrate=data[CONF_BAUDRATE],
                parity=data[CONF_PARITY],
                stopbits=data[CONF_STOPBITS],
            )
        return ModbusTcpParams(host=data[CONF_HOST], port=data[CONF_PORT])


TRANSPORTS: Final[Mapping[str, Transport]] = MappingProxyType(
    {
        TYPE_SERIAL: Transport(
            key=TYPE_SERIAL,
            defaults=MappingProxyType(
                {
                    CONF_BAUDRATE: DEFAULT_BAUDRATE,
                    CONF_PARITY: DEFAULT_PARITY,
                    CONF_STOPBITS: DEFAULT_STOPBITS,
                }
            ),
        ),
        TYPE_TCP: Transport(
            key=TYPE_TCP,
            defaults=MappingProxyType({CONF_PORT: DEFAULT_TCP_PORT}),
        ),
    }
)

__all__ = ["TRANSPORTS", "Transport"]
