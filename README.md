# Eletechsup for Home Assistant

Custom integration for Eletechsup RS485 modules: relays, discrete inputs, settings and diagnostic
values, all over Modbus RTU through the core `modbus` integration.

**Status: 0.1.0 in development.** The first release covers the 10IOAXX family; the setup flow,
entities and diagnostics are being added stage by stage, and the repository is not ready to install
yet.

## Supported devices

| Model | Inputs | Relays | Product ID |
|---|---|---|---|
| 10IOA01 | 1 | 1 | 1001 |
| 10IOA02 | 2 | 2 | 1002 |
| 10IOA04 | 4 | 4 | 1004 |
| 10IOA08 | 8 | 8 | 1008 |
| 10IOA12 | 12 | 12 | 1012 |

Catalogue articles such as `10IOA0112VR` differ in power supply and enclosure; the protocol is the
same, so the integration works with the base model name.

## Requirements

- Home Assistant 2026.10.4 or newer.
- The `modbus` integration, which owns the connection: this integration never opens a port itself.
- `eletechsup-modbus-library==0.3.0`, installed automatically from PyPI.

## How it works

One config entry is one device at one bus address. The protocol library describes the model, reads
the state masks and the settings block, and verifies every settings write by reading it back; the
integration turns that into entities and diagnostic values.

Device facts, the register map and the differences between firmware versions live in the
[library documentation](https://github.com/sergeyastakhov/eletechsup-modbus-library/tree/main/docs).

## Installation

Installation through HACS and the Marketplace becomes available with the first release. Until then
the integration is under development.

## License

MIT — see [LICENSE](LICENSE).
