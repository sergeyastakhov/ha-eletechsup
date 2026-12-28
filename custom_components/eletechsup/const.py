"""Constants of the Eletechsup integration."""

from __future__ import annotations

from typing import Final

from eletechsup_modbus_library import Parity
from homeassistant.const import Platform

DOMAIN: Final = "eletechsup"
NAME: Final = "Eletechsup"
MANUFACTURER: Final = "Eletechsup"

CONF_TYPE: Final = "type"
CONF_FAMILY: Final = "family"
CONF_MODEL: Final = "model"
CONF_UNIT_ID: Final = "unit_id"
CONF_BAUDRATE: Final = "baudrate"
CONF_PARITY: Final = "parity"
CONF_STOPBITS: Final = "stopbits"
CONF_MESSAGE_SPACING_MS: Final = "message_spacing_ms"

TYPE_SERIAL: Final = "serial"
TYPE_TCP: Final = "tcp"

# The factory link of every family: 9600 baud, 8N1, address 1.
DEFAULT_TCP_PORT: Final = 502
DEFAULT_BAUDRATE: Final = 9600
DEFAULT_PARITY: Final = "N"
DEFAULT_STOPBITS: Final = 1
DEFAULT_UNIT_ID: Final = 1
DEFAULT_MESSAGE_SPACING_MS: Final = 0

#: The low byte of a delayed command carries the number of seconds.
MAX_DELAY_SECONDS: Final = 255

STOPBIT_OPTIONS: Final = (1, 2)

#: Option letter -> library parity. The letters are the ones Modbus documentation uses.
PARITY_BY_OPTION: Final[dict[str, Parity]] = {
    "N": Parity.NONE,
    "E": Parity.EVEN,
    "O": Parity.ODD,
}
OPTION_BY_PARITY: Final[dict[Parity, str]] = {
    parity: option for option, parity in PARITY_BY_OPTION.items()
}

#: Values of the parity diagnostic sensor: translation keys must be lowercase slugs.
PARITY_STATES: Final[tuple[str, ...]] = tuple(parity.name.lower() for parity in Parity)

#: Standard Modbus rates; the family itself accepts 1200 through 115200.
MIN_BAUDRATE: Final = 1200
MAX_BAUDRATE: Final = 115200

#: A relay can switch from an input, so the state is read often enough to see it.
SCAN_INTERVAL: Final = 5

#: Settings are changed from outside too, but reading them at the state rate would
#: double the traffic for values that change once in a device's life.
SETTINGS_EVERY: Final = 12

#: A single lost frame on an RS485 bus in a cabinet is ordinary; a run of them is an
#: outage, and the entities stay available with the last state until then.
MAX_CONSECUTIVE_FAILURES: Final = 3

#: Repair raised while any unsolicited period keeps the state misses coming. One
#: issue per entry, whatever the family declares and whichever periods are on.
ISSUE_AUTO_REPORT_ENABLED: Final = "auto_report_enabled"

#: Repair raised when the settings stored on the device differ from the entry link.
ISSUE_LINK_SETTINGS_MISMATCH: Final = "link_settings_mismatch"

#: Repair raised when the entry names a model its family registry does not know.
ISSUE_UNKNOWN_MODEL: Final = "unknown_model"

#: Repair raised when a write moved the module to another address and the entry
#: still connects to the old one, so nothing can reach it until a reconfigure.
ISSUE_ADDRESS_MOVED: Final = "address_moved"

#: The checkbox that turns the bus settings confirmation into a write.
CONF_CONFIRM: Final = "confirm"

#: Entry data key with the address a write moved the module to, kept until the
#: link comes back. It is not a link setting: the entry keeps connecting to its
#: own address until the user reconfigures it.
CONF_ADDRESS_MOVED: Final = "moved_address"

#: Platforms the integration sets up. Filled in as each platform lands.
PLATFORMS: Final[list[Platform]] = [
    Platform.BINARY_SENSOR,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]

#: Families this integration version offers in the wizard. The protocol library
#: may know more; those are added by their own change with the entities they need.
SUPPORTED_FAMILIES: Final[tuple[str, ...]] = (
    "10ioaxx",
    "25io",
    "ryr",
    "r4d7g04",
    "n4via02",
    "n4aia",
    "n43vd04",
    "pt21a01",
    "pta9b01",
    "pta9b01_clone",
    "ptdnc04",
    "pwm8a04",
    "n4dac02",
)
