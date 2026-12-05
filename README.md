# Eletechsup RS485 Modules

Home Assistant integration for Eletechsup industrial I/O modules: relays and dry-contact inputs on
one RS485 line, reached over Modbus RTU directly or through a Modbus TCP gateway. The R4D7G04 model
adds three analog channels alongside its four relays and two inputs.

The integration turns the module into switches, binary sensors and analog sensors, exposes the settings
that make relays click on their own (the input-output relation, the answer delay and the analog
corrections), and downloads a diagnostics file when something goes wrong. It never opens the port
itself: the connection belongs to Home Assistant's own
[Modbus](https://www.home-assistant.io/integrations/modbus/) integration, so several modules on one
line share a single connection.

**Status: 0.2.0.** The release covers the **10IOAXX** family and **R4D7G04**. Other families the
protocol library already documents are added by the changes that bring their profiles.

## Supported devices

| Model | Inputs | Relays | Product ID |
|---|---|---|---|
| 10IOA01 | 1 | 1 | 1001 |
| 10IOA02 | 2 | 2 | 1002 |
| 10IOA04 | 4 | 4 | 1004 |
| 10IOA08 | 8 | 8 | 1008 |
| 10IOA12 | 12 | 12 | 1012 |
| R4D7G04 | 2 | 4 | — |

R4D7G04 has three analog inputs in addition to the table: I1 current 0–20 mA, V1 voltage 0–10 V and
V2 voltage 0–24 V. It has no Product ID register, so the model is confirmed in the wizard instead of
being read from the device.

Catalogue articles such as `10IOA0112VR` differ in power supply and enclosure; the protocol is the
same, so the integration works with the base model name. The model is what decides how many entities you
get, and the number comes from the profile, not from the name.

![The five modules of the family: 10IOA01, 10IOA02, 10IOA04, 10IOA08 and 10IOA12](docs/images/family-10ioaxx.webp)

The boards differ in channel count and size only; 12 V and 24 V are supply options, not models.

## Requirements

- Home Assistant 2026.10.4 or newer.
- The `modbus` integration, which owns the connection: this integration never opens a port itself.
- `eletechsup-modbus-library==0.6.0`, installed automatically from PyPI.

The factory link of every model is 9600 baud, 8 data bits, no parity, one stop bit, address 1.

## Installation

The integration is distributed through the [Marketplace](https://www.home-assistant.io/integrations/marketplace):
add the repository `https://github.com/sergeyastakhov/ha-eletechsup`, install **Eletechsup**, restart
Home Assistant. Updating is the same screen: the Marketplace offers the new version.

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=eletechsup)

## Setup

One module is one config entry. Several modules on one line share the connection automatically: add each
one with its own bus address.

1. **Settings → Devices & services → Add integration → Eletechsup**.
2. Pick the **family** and how the module is connected: a **serial port** for a module wired to this Home
   Assistant (directly, through an RS485 adapter or a serial proxy), or the **network** for a module
   behind a Modbus TCP gateway. Neither field has a default: the family field starts empty and stays empty
   until you pick a family, because the family decides the baud rates the next step offers and the address
   range it accepts, so a guessed family would offer the wrong ones.
3. Fill the link: the port (or host and port of the gateway, 502 by default), the baud rate chosen from
   the family's set, parity, stop bits, and the module's address on the bus.
4. The integration reads the identification register and shows the **model** that value maps to. Confirm
   it, or pick another model of the family when the module reports an unknown product ID — a compatible
   module with a new ID is not a reason to throw the device away. When the family has no Product ID
   register, the wizard confirms the link another way and picks the model by hand if the family offers
   more than one. When the family has exactly one model, the step is skipped because there is nothing to
   choose. When the family declares hardware variants, the step also asks for the variant.
5. **Submit**: the entry is created and the entities appear.

**Reconfigure** changes the link only (port or gateway, address). Use it after the module was moved to
another address, or after a bus-settings write whose power cycle already happened.

### Why the model is read from the device and can still be changed

The product ID register is the only thing a module says about itself; the model is the profile that value
maps to, and the profile decides how many channels the entities have. Reading it removes the question
"which model is this", but the register can be unknown to this version of the integration or absent from
a module that is otherwise compatible. The manual choice exists for exactly that case, and the diagnostics
file shows the chosen model next to the value the device reports, so a wrong pick is visible. R4D7G04
has no Product ID register at all; the wizard verifies the link with an analog read and creates the entry
with the only model the family declares.

## Entities

| Entity | What it is | Notes |
|---|---|---|
| **Relay 1 … N** | `switch`, one per relay | `device_class: switch`; a write goes as a single coil, so it cannot touch another relay |
| **Input 1 … N** | `binary_sensor`, one per input | no device class: a dry contact does not say what it switches |
| **Input-output relation** | `select`, six modes | configuration; the only setting changed without a laptop |
| **Answer delay** | `number`, milliseconds | configuration, **disabled by default**; the step and the upper bound come from the family: 1 ms on 10IOAXX, 40 ms up to 1000 ms on R4D7G04 |
| **Correction I1**, **Correction V1**, **Correction V2** | `number`, one per analog channel | configuration, **disabled by default**; the coefficient the module applies to its own measurement, 1000 meaning 1:1, readable back |
| **Current I1**, **Voltage V1**, **Voltage V2** | `sensor`, mA and V | the analogue channels the model declares: R4D7G04 has one current and two voltage inputs |
| **Product ID**, **Bus address**, **Baud rate**, **Parity**, **Auto-report period** | `sensor` | diagnostics; the values the module reports about itself. R4D7G04 reports two periods — **Analog** and **Discrete** auto-report — because it can switch the two streams separately |

Entities of one entry are grouped under one device named after the entry, and every entity id is built
from the entry and its channel, so renaming the device or changing the address keeps history intact.
A module that stops answering makes its entities unavailable after three failed polls and brings them
back by itself when it answers again.

`docs/entities.md` has the full map from the profile to the entities and the identifiers.

## The input-output relation

The module can drive relays from its inputs on its own. The `select` offers the six documented modes:

| Mode | What the module does |
|---|---|
| Not related | inputs and relays are independent |
| Toggle | each edge on an input toggles its relay |
| Mutual interlocking | an input switches its relay on and every other one off |
| Momentary | an input switches its relay on for about half a second |
| Interlocking pairs | an input switches its relay on and its neighbour off (pairs 1–2, 3–4, 5–6, 7–8) |
| Output follows input | the relay repeats the input level |

In the interlocking modes relays are switched off without any command from Home Assistant. That is the
module working as documented, not a bug: the integration shows the state it reads, so you see the relays
off after the next poll.

The factory mode differs between batches — one reported "toggle", another "not related" — so the entity
shows what the device reports and never assumes a default.

## Bus settings and the power cycle

**Configure** on the device card opens the bus settings: baud rate, parity and, on a family whose address
is written rather than switched, the address. The fields show what the module reports, not what the entry
says.

The write is behind a confirmation, because the module stores the new values immediately but keeps
answering on the old ones until it is switched off and on again. After that power cycle this entry cannot
reach it: run **Reconfigure** with the new values.

A repair named *stores different bus settings* appears when the module's stored values differ from the
entry's link, and disappears by itself when they match again — either because the values were written
back before the cycle, or because the entry was reconfigured afterwards.

## What Home Assistant does not see

- **Short pulses.** Inputs are read once per poll, so a pulse shorter than the poll interval is missed;
  the module does not latch input edges. On the momentary mode the module itself holds the relay for
  about half a second, which the next poll usually sees.
- **Unsolicited reports.** The module can send input states and analog values on its own. That takes the
  bus and makes polls miss, so the integration raises one repair while any auto-report period is on, and
  its fix writes a zero to every period the module has instead of using them.
- **Firmware version and serial number.** The family has no registers for them, so the device card shows
  neither.

## Data updates

`local_polling`, owned by the coordinator: the two state masks every 5 seconds, and on a model that
declares analogue channels their block on the same poll; the settings block on the first poll and then
every 12th poll (about a minute); the readable corrections with every poll, so their numbers show what
the device stored rather than what was written. A settings write is followed by a read-back, so a
module that acknowledges a write but keeps another value is reported instead of pretending success.

Three failed polls in a row make the entities unavailable with one warning in the log; the first
successful poll after that logs one line and brings them back. A single lost frame is retried quietly. A
failed settings read is not an outage: the state came through, so the module is alive.

A failed analogue read is not an outage either: the relays and inputs still show their state, and only
the analogue and correction entities go unavailable until the channels answer again.

## Known limitations

- **The slow firmware hangs under load.** In the same batch two firmware generations exist. The slow one
  answers in 90–130 ms instead of 12–17 ms and can stop answering after a burst of frames; it revives
  only by removing and restoring power. This was seen on addresses 1, 2 and 3 — the address is not the
  cause, and normal polling at 5 seconds did not reproduce it in five minutes of tests. A silent module
  is most likely the result of external stress: another master on the bus, manual experiments, frequent
  restarts.
- **The answer-delay register is read-only on some modules.** The entity reports the refusal as an error
  instead of silently doing nothing.
- **The factory reset is not exposed.** The library can do it, but a destructive command next to relays
  needs its own conversation with the user.
- **R4D7G04 does not report a product ID.** The wizard cannot use it to confirm the model, so it reads
  the state of the only model the family declares and goes straight to the entry; the model is stored in
  the entry, not read from the device.
- **The address is set by switches on this family.** The field does not appear in the bus-settings dialog;
  a family that writes the address will show it.
- **The address range is 1–63.** That is what the six switches and the documentation give; the integration
  rejects anything outside it before a frame is sent.

## Troubleshooting

| Symptom | What to check |
|---|---|
| The port is refused as busy | Another entry or a `modbus` hub from `configuration.yaml` holds it. The message names what holds it: a YAML hub, or the same device under another path (`/dev/ttyUSB0` versus `/dev/serial/by-id/…`). Use one name for the device. |
| The module does not answer | Check the address, the wiring and the bus settings. A module that answers but refuses the identification read is reported as unsupported rather than unknown. |
| The module answers, the model is empty | Its product ID is unknown to this version: update the integration, or pick the model by hand. |
| Relays switch on their own | The input-output relation. Set it to *Not related* in the device card. |
| The bus settings dialog says the module stores other values | The write was stored; switch the module off and on, then run **Reconfigure** with the new values. |
| Entities are unavailable | Three polls failed. Check the log line with the module name; the entities return by themselves. |
| Error texts show translation keys instead of sentences | The frontend caches translations: reload the page hard (Ctrl+F5), and after an update restart Home Assistant. |
| Need more detail in the log | The integration logs under `custom_components.eletechsup`, the protocol library under `eletechsup_modbus_library`, the Modbus backend under `modbus_connection` and `tmodbus`. |

Diagnostics: **Download diagnostics** on the device card, or **Settings → Devices & services → Eletechsup
→ ⋮ → Download diagnostics**. The file carries the entry data with the serial port path replaced by
`**REDACTED**`, the family, model, variant, the settings the module reports, the raw registers and the
last exchange error; it is produced even when the module is silent.

## Development

The suite runs on the Home Assistant test harness, pinned in `requirements_test.txt` to the same Home
Assistant version `hacs.json` declares; a test fails when the two drift apart.

```bash
python -m pytest -q
python -m ruff format --check .
python -m ruff check .
python -m mypy custom_components scripts
python scripts/check_translations.py
```

What a local run does not cover: `hassfest` and the HACS action are separate GitHub Actions, so a green
local run says nothing about them. On Windows the harness needs the Unix-only modules it imports
(`fcntl`, `resource`) and one socket plugin turned off; the suite is otherwise the same as in CI, which
runs on Linux.

## Removal

**Settings → Devices & services → Eletechsup → ⋮ → Delete**. The entry, its entities and its repairs go
away; the module keeps its settings, and another master can use the bus afterwards. Nothing is written to
the device on removal.

## License

MIT — see [LICENSE](LICENSE).
