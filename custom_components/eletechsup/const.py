"""Constants of the Eletechsup integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "eletechsup"
NAME: Final = "Eletechsup"
MANUFACTURER: Final = "Eletechsup"

CONF_TYPE: Final = "type"
CONF_FAMILY: Final = "family"
CONF_MODEL: Final = "model"
CONF_VARIANT: Final = "variant"
CONF_UNIT_ID: Final = "unit_id"
CONF_BAUDRATE: Final = "baudrate"
CONF_PARITY: Final = "parity"
CONF_STOPBITS: Final = "stopbits"

TYPE_SERIAL: Final = "serial"
TYPE_TCP: Final = "tcp"

# The factory link of every family: 9600 baud, 8N1, address 1.
DEFAULT_TCP_PORT: Final = 502
DEFAULT_BAUDRATE: Final = 9600
DEFAULT_PARITY: Final = "N"
DEFAULT_STOPBITS: Final = 1
DEFAULT_UNIT_ID: Final = 1

PARITY_OPTIONS: Final = ("N", "E", "O")
STOPBIT_OPTIONS: Final = (1, 2)

#: Standard Modbus rates; the family itself accepts 1200 through 115200.
MIN_BAUDRATE: Final = 1200
MAX_BAUDRATE: Final = 115200

#: Platforms the integration sets up. Filled in as each platform lands.
PLATFORMS: Final[tuple[str, ...]] = ()
