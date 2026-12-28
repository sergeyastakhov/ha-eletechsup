[English](guide.md) | [Русский](guide.ru.md)

# Eletechsup — user guide

This is the detailed guide for the integration; the README gives the overview and the supported families.

## Supported devices

The wizard offers thirteen families. Each block below covers one family with its photograph, the
models the integration offers and what the family does. Families whose models come only from the
manufacturer's documentation are marked as such.

### 10IOAXX

[![10IOAXX modules](images/10ioaxx.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/10ioaxx/images/family-10ioaxx.webp)

| Model | Inputs | Outputs | Product ID |
|---|---|---|---|
| 10IOA01 | 1 | 1 | 1001 |
| 10IOA02 | 2 | 2 | 1002 |
| 10IOA04 | 4 | 4 | 1004 |
| 10IOA08 | 8 | 8 | 1008 |
| 10IOA12 | 12 | 12 | 1012 |

Opto-isolated inputs with the same number of relays. Switches control the relays individually, the
input-output relation is available, and the answer delay follows the detected firmware variant: the
fast firmware counts in 1 ms steps, the slow one in 40 ms steps, with a 1000 ms limit on both. The
slow 10IOAXX firmware can occasionally stop answering on RS485 under steady polling; setting **Pause
between frames** to 100 ms removes the frequent freezes.

The IO boards differ in channel count and size only; 12 V and 24 V are supply options, not models.
Catalogue articles such as `10IOA0112VR` differ in power supply and enclosure; the protocol is the
same, so the integration works with the base model name.

### 25IO

[![25IO modules](images/25io.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/25io/images/family-25io.webp)

| Model | Inputs | Outputs | Product ID |
|---|---|---|---|
| 25IOA08 (live) | 8 | 8 field outputs | 2508 |
| 25IOB16 (documented) | 16 | 16 field outputs | 2516 |
| 25IOC32 (documented) | 32 | 32 field outputs | 2532 |

25IO switches field-effect outputs rather than relays, so its switches are named **Output N**; the
outputs have two command sets selected by the M0 jumper on the board — **Default** (M0 open) and
**M0 Shorted** (M0 closed) — and the integration detects the active set on the first poll and shows
it in the disabled-by-default **Command set** diagnostic sensor. The output and input masks occupy
two registers each, with one bit per channel. 25IOA08 NPN was checked on a live module; 25IOB16 and
25IOC32 and the PNP builds come from the manufacturer's documentation.

### RYR

[![RYR relay modules](images/ryr.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/ryr/images/ryr-family.png)

| Model | Inputs | Outputs | Product ID |
|---|---|---|---|
| RYR404A | — | 4 relays | — |
| RYR408B | — | 8 relays | — |
| RYR416C | — | 16 relays | — |
| RYR432D (documented, not bench-verified) | — | 32 relays | — |

RYR is a relay-only family: RYR404A, RYR408B and RYR416C were checked on live modules, while RYR432D
is documented but has not been on the bench. There is no Product ID, so the wizard asks for the
marking; the model decides whether the entry gets 4, 8, 16 or 32 switches. The address and speed are
set by DIP switches and are not writable from Home Assistant; parity remains writable.

### R4D7G04

[![R4D7G04 module](images/r4d7g04.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/r4d7g04/images/R4D7G04.webp)

| Model | Inputs | Outputs | Analog channels | Product ID |
|---|---|---|---|---|
| R4D7G04 | 2 | 4 relays | 1 current, 2 voltage | — |

R4D7G04 has three analog inputs: I1 current 0–20 mA, V1 voltage 0–10 V and V2 voltage 0–24 V. It
also has two separate auto-report periods, one for the analog stream and one for the discrete one.
Its relays, binary sensors, analog sensors and readable correction numbers are created from the
profile; the family has no Product ID register, so the wizard confirms the link with an analog read
and creates the entry with the only model the family declares.

### N4VIA02

[![N4VIA02 module](images/n4via02.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/n4via02/images/n4via02-board-front.png)

| Model | Inputs | Outputs | Analog channels | Product ID |
|---|---|---|---|---|
| N4VIA02 1 A | — | — | 2 current (0–1 A), 2 voltage (0–30 V) | — |
| N4VIA02 2 A | — | — | 2 current (0–2 A), 2 voltage (0–30 V) | — |
| N4VIA02 5 A | — | — | 2 current (0–5 A), 2 voltage (0–30 V) | — |

N4VIA02 is a measurement-only module: each of its two channels measures current and voltage, so the
entry has four analog sensors and no relays or inputs. Its current range is a model (`N4VIA02 1 A`,
`2 A`, `5 A`) chosen by the marking on the module; the shunt value and the jumper are only an
undocumented fallback for a worn-off marking. The family has no Product ID or relation register and
no readable corrections.

### N4AIA

[![N4AIA modules](images/n4aia.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/n4aia/images/n4aia-family.webp)

| Model | Inputs | Outputs | Analog channels | Product ID |
|---|---|---|---|---|
| N4AIA08 (live) | — | — | 8 current (0–20 mA) | 2508 |
| N4AIB16 (documented) | — | — | 15 current (0–20 mA), 1 voltage (0–30 V) | 2516 |
| N4AIC24 (documented) | — | — | 22 current (0–20 mA), 2 voltage (0–30 V) | 2524 |

N4AIA is measurement-only but with a Product ID: `N4AIA08` has eight current inputs, `N4AIB16` adds
one voltage input and `N4AIC24` has 22 current and two voltage inputs. The current and voltage limits
come from the profile, values above nominal are shown rather than clamped, and each readable
coefficient has a disabled correction number.

### N43VD04

[![N43VD04 module](images/n43vd04.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/n43vd04/images/n43vd04-board.png)

| Model | Inputs | Outputs | Analog channels | Product ID |
|---|---|---|---|---|
| N43VD04 5 V (documented) | — | — | 4 voltage (0–5 V) | — |
| N43VD04 10 V (live) | — | — | 4 voltage (0–10 V) | — |
| N43VD04 20 V (documented) | — | — | 4 voltage (0–20 V) | — |

N43VD04 is voltage-only: four channels, three versions (5, 10 or 20 V), no Product ID, no parity and
no auto-report. The version is chosen by marking; the four voltage sensors and corrections come from
the profile, and a reset is the module's speed code 5.

### PT21A01 / PT22B01

[![PT21A01 and PT22B01 modules](images/pt21a01.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/pt21a01/images/PT21A01-PT22B01.webp)

| Model | Analog channels | Product ID |
|---|---|---|
| PT21A01 A | 1 temperature, 1 resistance | — |
| PT21A01 B | 1 temperature, 1 resistance | — |
| PT22B01 A | 1 temperature, 1 resistance | — |
| PT22B01 B | 1 temperature, 1 resistance | — |

PT21A01/PT22B01 measure temperature (°C or °F) and the resistance of the sensor; the resistance is
disabled by default because it is a calibration and diagnostics value rather than the point of the
device. The family has no Product ID register, so the model is confirmed in the wizard by marking.

### PTDNC04

[![PTDNC04 module](images/ptdnc04.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/ptdnc04/images/PTDNC04.webp)

| Model | Analog channels | Product ID |
|---|---|---|
| PTDNC04 A | 4 temperature, 4 resistance | — |
| PTDNC04 B | 4 temperature, 4 resistance | — |

PTDNC04 measures four channels and switches its resolution between 0.1 °C and 0.01 °C. It works with
a PT100 and with a PT1000 sensor on the same profile: the sensor type changes neither the register
map nor the decode, so it is not a choice in the wizard. The family has no Product ID register.

### PTA9B01

[![PTA9B01 module](images/pta9b01.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/pta9b01/images/PTA9B01.webp)

| Model | Analog channels | Product ID |
|---|---|---|
| PTA9B01 A | 1 temperature, 1 resistance | — |
| PTA9B01 B | 1 temperature, 1 resistance | — |

PTA9B01 and its unmarked clone are separate families on purpose: the same register means "reset" on
the original and "115200 baud" on the clone, and the integration does not guess from stray registers.
Neither family has a parity register, an input-output relation or an answer-delay field, so those
entities do not appear. The temperature readers come in documented temperature ranges; each range is
a separate model (`PT21A01 A`, `PTA9B01 B`). The wizard asks for the model because the protocol does
not report it; read the marking on the board.

### PTA9B01 clone

[![PTA9B01 clone modules](images/pta9b01-clone.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/pta9b01/images/PTA9B01-clone.webp)

| Model | Analog channels | Product ID |
|---|---|---|
| PTA9B01 clone | 1 temperature, 1 resistance | — |

The clone has its own speed code and corrections, and the integration keeps it as a separate family
instead of guessing from stray register values. It has the same entities as PTA9B01: temperature and
resistance sensors, with no parity, relation or answer-delay setting.

### PWM8A04

[![PWM8A04 modules](images/pwm8a04.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/pwm8a04/images/pwm8a04-variants.png)

| Model | Inputs | Outputs | PWM channels | Product ID |
|---|---|---|---|---|
| PWM8A04 | — | — | 3 | — |

PWM8A04 creates two numbers per channel, frequency and duty cycle, plus the answer delay. Setpoints
do not survive a power cycle; the module starts at 1000 Hz and 50 % on every channel, and the
integration shows what it reads instead of writing the old values back.

### N4DAC02

[![N4DAC02 module](images/n4dac02.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/n4dac02/images/n4dac02-board.webp)

| Model | Voltage outputs | Accepted setpoints | Product ID |
|---|---|---|---|
| N4DAC02 | 2 | O1 0.05–5.40 V, O2 0.10–10.25 V | — |

N4DAC02 creates two voltage setpoint numbers in volts with `device_class: voltage` and a 0.01 V
scale, plus two disabled-by-default configuration numbers for the output coefficients. Setpoints and
coefficients are stored in the device and survive a power cycle. The voltage numbers show the stored
setpoint, not a measured output: the module has no register for the actual output voltage, which
depends on the coefficient, the load and the supply.

### Model notes

R4D7G04, N4VIA02, N4DAC02 and the PT100 readers have no Product ID register, so their model is confirmed in
the wizard instead of being read from the device; where the family declares only one model the step
is skipped.

Every documented temperature range is its own model: PT21A01/PT22B01 and PTDNC04 have A
(−40…+220 °C) and B (−40…+500 °C), PTA9B01 has A (−20…+400 °C) and B (−20…+220 °C). The range is part
of the model name the wizard shows, so the user picks the profile that matches the marking on the
board. PTDNC04 accepts a PT100 and a PT1000 sensor on the same profile: the sensor type changes
neither the register map nor the decoding, so it is not part of the model name. The B ranges are
documented by the manufacturer but were not measured on a live module, unlike A.

Catalogue articles such as `10IOA0112VR` differ in power supply and enclosure; the protocol is the
same, so the integration works with the base model name. The model is what decides how many entities
you get, and the number comes from the profile, not from the name.

## Requirements

- Home Assistant 2026.10.4 or newer.
- The `modbus` integration, which owns the connection: this integration never opens a port itself.
- `eletechsup-modbus-library==0.20.0`, installed automatically from PyPI.

The factory link of every model is 9600 baud, 8 data bits, no parity, one stop bit, address 1. The
PTA9B01 families have no parity register at all, so their link is fixed at 8N1.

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
   the family's set, parity, stop bits, and the module's address on the bus. A family without a parity
   register (PTA9B01 and its clone) has no parity field: its link is fixed at 8N1.
   The optional **Pause between frames (ms)** field sets a quiet time around each request of this
   module; see below.
4. The integration reads the identification register and shows the **model** that value maps to. Confirm
   it, or pick another model of the family when the module reports an unknown product ID — a compatible
   module with a new ID is not a reason to throw the device away. When the family has no Product ID
   register, the wizard confirms the link another way and picks the model by hand if the family offers
   more than one. The step is skipped when there is nothing to choose: one model is applied
   automatically, and a family with a single profile creates the entry straight after the link check.
   Only a family with several models keeps the step, and then it asks for the model to match the marking
   on the board. RYR is the relay-only exception: it offers four models by marking, and the family table notes
   that RYR432D has not been bench-verified. The list shows the documented ranges as separate models
   (`PT21A01 A`, `PT21A01 B`). The protocol reports neither the range nor the sensor type, so the wizard
   never guesses them: read the marking on the board.
5. **Submit**: the entry is created and the entities appear.

**Reconfigure** changes the link (port or gateway, address, and the pause between frames). Use it
after the module was moved to another address, or after a bus-settings write whose power cycle already
happened.

**Pause between frames** (`message_spacing_ms`, 0–60000 ms, default 0) is a local setting of the
entry, not a register of the module: the integration passes it to the library, which asks the
transport to keep the bus quiet before and after requests to this module. The slow firmware of
10IOAXX occasionally stops answering under steady polling; setting 100 ms removes the frequent
freezes, as with `message_wait_milliseconds: 100` in the generic `modbus` integration. The pause
slows every request of the entry, so leave it at 0 unless the module needs it.

### Why the model is read from the device and can still be changed

The product ID register is the only thing a module says about itself; the model is the profile that value
maps to, and the profile decides how many channels the entities have. Reading it removes the question
"which model is this", but the register can be unknown to this version of the integration or absent from
a module that is otherwise compatible. The manual choice exists for exactly that case, and the diagnostics
file shows the chosen model next to the value the device reports, so a wrong pick is visible. R4D7G04
has no Product ID register at all; the wizard verifies the link with an analog read and creates the entry
with the only model the family declares. RYR also has no Product ID: it verifies the five-register
settings block and asks which of the four relay boards is on the desk.

## Entities

| Entity | What it is | Notes |
|---|---|---|
| **Frequency P1 …**, **Duty cycle P1 …** | `number`, hertz and percent | PWM8A04 only; both are operational controls, so neither carries a category and both are enabled. Zero hertz holds the channel low, which is how a channel is switched off; the limits come from the profile |
| **Voltage setpoint O1**, **Voltage setpoint O2** | `number`, volts | N4DAC02 only; operational controls, enabled and without a category; the profile gives 0.05–5.40 V and 0.10–10.25 V with a 0.01 V step, and a write is confirmed by reading the stored word back |
| **Output coefficient O1**, **Output coefficient O2** | `number`, raw word | N4DAC02 only; configuration, **disabled by default**, `0..65535` with step 1; the value is read separately from the setpoints and a write is confirmed by reading it back |
| **Relay 1 … N** | `switch`, one per relay | `device_class: switch`; a write goes as a single coil, so it cannot touch another relay. RYR has relays only and no inputs |
| **Output 1 … N** | `switch`, one per field output | 25IO only; `device_class: switch`; a write follows the detected command set (**Default** command registers or **M0 Shorted** coils), and the state comes from the corresponding output mask |
| **Input 1 … N** | `binary_sensor`, one per input | no device class: a dry contact does not say what it switches |
| **Input-output relation** | `select`, six modes | configuration; the only setting changed without a laptop |
| **Answer delay** | `number`, milliseconds | configuration, **disabled by default**; the step comes from the family, and on 10IOAXX from the detected firmware: 1 ms on the fast firmware, 40 ms on the slow one, up to 1000 ms on both; 40 ms up to 1000 ms on RYR, R4D7G04, N4AIA and N43VD04 |
| **Restart timeout** | `number`, seconds | configuration, **disabled by default**, PTDNC04 only: how long the module waits for the bus before rebooting; 0 switches the restart off |
| **Temperature unit** | `select`, °C or °F | configuration, PT21A01/PT22B01 only; the temperature sensor follows the setting and its value is not converted twice |
| **Temperature resolution** | `select`, 0.1 or 0.01 °C | configuration, PTDNC04 only; the temperature sensors show the digits the setting justifies, resistance stays at 0.1 Ω |
| **Correction I1**, **Correction V1**, **Correction V2** | `number`, one per analog channel | configuration, **disabled by default**; only for a family whose correction is readable back (R4D7G04, N4AIA, N43VD04), 1000 meaning 1:1 |
| **Current I1**, **Voltage V1**, **Voltage V2** | `sensor`, mA and V | the analogue channels the model declares: R4D7G04 has one current and two voltage inputs |
| **Current I1 … I8**, **I1 … I15**, **I1 … I22**; **Voltage V1+ / V2+** | `sensor`, mA and V | N4AIA08/16/24 channels; values above nominal are shown with `out_of_range`, not clamped |
| **Voltage V1 … V4** | `sensor`, V | N43VD04's four channels; the nominal 5/10/20 V comes from the model, values above it stay with `out_of_range` |
| **Current I1-/O1-**, **Current I2-/O2-**, **Voltage I1±**, **Voltage I2±** | `sensor`, mA and V | N4VIA02's two channels, all enabled by default; the current limit follows the model (1, 2 or 5 A) |
| **Temperature**, **Temperature 1 … 4** | `sensor`, °C or °F | one per temperature channel, enabled by default, `device_class: temperature`; carries `nominal_min`, `nominal_max` and `out_of_range` when the profile declares limits |
| **Resistance**, **Resistance 1 … 4** | `sensor`, Ω | one per temperature channel, **disabled by default**: a calibration and diagnostics value |
| **Product ID**, **Bus address**, **Baud rate**, **Parity**, **Auto-report period** | `sensor` | diagnostics; the values the module reports about itself. R4D7G04 reports two periods — **Analog** and **Discrete** auto-report — because it can switch the two streams separately; the temperature readers, N4VIA02 and N4AIA report one, and N4VIA02 has no Product ID sensor. N43VD04 and N4DAC02 report address and speed only: they have no Product ID, parity or auto-report. RYR reports address, speed and parity only: it has no Product ID or auto-report |
| **Firmware variant**, **Command set** | `sensor`, enum | diagnostics, **disabled by default**: the detected firmware variant (`fast`/`slow`) of 10IOAXX and the detected command set (`default`/`m0_shorted`, shown as **Default**/**M0 Shorted**) of 25IO; unknown until the first detection |

Entities of one entry are grouped under one device named after the entry, and every entity id is built
from the entry and its channel, so renaming the device or changing the address keeps history intact.
A module that stops answering makes its entities unavailable after three failed polls and brings them
back by itself when it answers again.

### Nominal limits and unusual readings

The limits live on the analog channel, so any channel that declares them — temperature, current or
voltage — carries `nominal_min`, `nominal_max` and `out_of_range` as state attributes. The flag is a
hint, not a diagnosis: an open or shorted input is clamped by the firmware to one edge (about −45 °C on
PT1000, −41…−49 °C on PT100), so those states look like a real temperature outside the range and the
integration does not claim to tell them apart. The entity stays available, the value is shown as it is,
and no repair is raised.

`docs/entities.md` has the full map from the profile to the entities and the identifiers.

## The input-output relation

On 10IOAXX, 25IO and R4D7G04 the module can drive its outputs from its inputs on its own; the other
families have no relation register and no such select. The `select` offers the six documented modes:

| Mode | What the module does |
|---|---|
| Not related | inputs and outputs are independent |
| Toggle | each edge on an input toggles its output |
| Mutual interlocking | an input switches its output on and every other one off |
| Momentary | an input switches its output on for about half a second |
| Interlocking pairs | an input switches its output on and its neighbour off (pairs 1–2, 3–4, 5–6, 7–8) |
| Output follows input | the output repeats the input level |

In the interlocking modes outputs are switched off without any command from Home Assistant. That is the
module working as documented, not a bug: the integration shows the state it reads, so you see the
outputs off after the next poll.

The factory mode differs between batches — one reported "toggle", another "not related" — so the entity
shows what the device reports and never assumes a default.

## Actions

### `eletechsup.send_digital_output_command`

Sends one command to a relay. The device is chosen through a device selector, and the fields are:

| Field | Meaning |
|---|---|
| `device_id` | the Eletechsup module, chosen with a device selector |
| `channel` | relay number, counted from 1 on the board and in the UI |
| `command` | `on`, `off`, `toggle`, `interlock`, `momentary`, `delay`, `all_on` or `all_off` |
| `delay_seconds` | seconds the relay stays on; required only for `delay`, from 0 to 255 |

```yaml
action: eletechsup.send_digital_output_command
data:
  device_id: 0123456789abcdef0123456789abcdef
  channel: 3
  command: momentary
```

```yaml
action: eletechsup.send_digital_output_command
data:
  device_id: 0123456789abcdef0123456789abcdef
  channel: 1
  command: delay
  delay_seconds: 2
```

```yaml
action: eletechsup.send_digital_output_command
data:
  device_id: 0123456789abcdef0123456789abcdef
  channel: 1
  command: all_off
```

`all_on` and `all_off` change every relay. The documentation addresses them to channel 1, but the
firmware accepts them from any channel; `channel` is the register that carries the command, not the
only relay that changes. `on`/`off` are included for completeness, while the switch remains the normal
way to toggle a relay. The action does not create entities: after `toggle`, `interlock` or `delay`, the
switch shows the result after the next poll.

## Bus settings and the power cycle

**Configure** on the device card opens the bus settings: baud rate where the family writes it, parity
where it has the register, and the address on a family whose address is written rather than switched.
The fields show what the module reports, not what the entry says. RYR is the DIP-switch case: its
speed and address are fixed on the board, so its dialog offers only parity. The connection step still
asks for the speed because Home Assistant has to speak to the module at the speed the DIP switches set;
that value is not written to the module.

The write is behind a confirmation, because the module stores the new values immediately but keeps
answering on the old ones until it is switched off and on again. After that power cycle this entry cannot
reach it: run **Reconfigure** with the new values.

A repair named *stores different bus settings* appears when the module's stored values differ from the
entry's link, and disappears by itself when they match again — either because the values were written
back before the cycle, or because the entry was reconfigured afterwards.

For every family except 10IOAXX, 25IO and RYR, whose addresses are set by switches, the address is the
exception to the power cycle: it applies at once, so after writing it the module answers on the new
address only. The entry remembers the move, raises *was moved to another address* with both
addresses, and refuses to open the bus settings until **Reconfigure** stores the new address; the
repair clears itself after the first successful poll. A dialog that keeps the address unchanged sends
no address frame at all.

## What Home Assistant does not see

- **Short pulses.** Inputs are read once per poll, so a pulse shorter than the poll interval is missed;
  the module does not latch input edges. On the momentary mode the module itself holds the relay for
  about half a second, which the next poll usually sees.
- **Unsolicited reports.** On families with an auto-report register the module can send input states
  and analog values on its own. That takes the bus and makes polls miss, so the integration raises one
  repair while any auto-report period is on, and its fix writes a zero to every period the module has
  instead of using them.
- **Firmware version and serial number.** No Eletechsup family has registers for them, so the device
  card shows neither.
- **PWM8A04 setpoints do not survive a power cut.** The module starts generating 1000 Hz and 50 % on
  every channel, and the integration shows what it reads instead of writing the old values back: set the
  frequency and the duty again after the power comes back. A channel has no on/off entity either —
  frequency 0 is the off state.
- **N4DAC02 does not measure its output voltage.** Its two numbers are stored setpoints; the output
  coefficients are separate configuration numbers. The actual voltage on O1/O2 depends on the
  coefficient, the load and the supply, so it is not exposed as a sensor.

## Data updates

`local_polling`, owned by the coordinator. Each poll reads the block that proves the module is alive —
the digital state on a relay module, the analogue input block on a reader, the PWM block on a PWM
generator or the analogue output block on N4DAC02 — and the other blocks next to it when the family has
them. The settings block is read on the first poll and then every 12th poll (about a minute); the
readable corrections and the N4DAC02 output coefficients are read with every poll, so their numbers
show what the device stored rather than what was written. Blocks the family does not have are simply
absent: `device.digital`, `device.analog_inputs`, `device.pwm_outputs` and `device.analog_outputs` are
`None` there, and no entity of that subsystem is created. A settings write is followed by a read-back,
so a module that acknowledges a write but keeps another value is reported instead of pretending
success.

Three failed polls in a row make the entities unavailable with one warning in the log; the first
successful poll after that logs one line and brings them back. A single lost frame is retried quietly. A
failed settings read is not an outage: the state came through, so the module is alive.

A failed analogue read is not an outage either: the relays and inputs still show their state, and only
the analogue, temperature and correction entities go unavailable until the channels answer again. A
temperature reader stays loaded and returns its values with the next successful poll. A
measurement-only family has no digital state, so its analogue poll is the liveness check: one failed
read hides the sensors, three failed polls in a row mark the entry unavailable, and the first
successful poll brings both back.

N4DAC02 has no digital or analogue-input block either, so its analogue-output poll is the liveness
check. One failed setpoint poll hides the voltage and coefficient numbers while the entry stays
loaded, three in a row mark the entry unavailable, and a successful poll brings them back. A failed
separate coefficient read does not hide the voltage setpoints or mark the entry unavailable; the
coefficients show the last confirmed value until the next successful read.

## Known limitations

- **The slow 10IOAXX firmware can stop answering on RS485.** In the same batch two 10IOAXX firmware
  generations exist; the slow one answers in 90–130 ms instead of 12–17 ms. It can stop answering under
  load and, rarely, under steady polling; it revives only by removing and restoring power. The module
  keeps working internally while it is silent: inputs still switch its relays according to the
  configured relation.
  Setting the **Pause between frames** to 100 ms removes the frequent freezes, just as
  `message_wait_milliseconds: 100` does in the generic `modbus` integration.
- **25IOB16 and 25IOC32 are documented, not bench-verified.** 25IOA08 NPN was checked on a live
  module; the 16- and 32-channel models and the PNP builds come from the manufacturer's
  documentation.
- **The factory reset is not exposed for any family.** The library can do it, but a destructive command next to relays
  needs its own conversation with the user.
- **R4D7G04 does not report a product ID.** The wizard cannot use it to confirm the model, so it reads
  the state of the only model the family declares and goes straight to the entry; the model is stored in
  the entry, not read from the device.
- **The B temperature ranges of PT21A01/PT22B01, PTDNC04 and PTA9B01 are documented, not measured.**
  Only version A was on the bench; the range is shown as the nominal one, but no claim is made about
  how version B reports an open or shorted sensor.
- **An open or shorted sensor is not distinguishable by the value.** Both are clamped to the same edge
  of the measurable window, so `out_of_range` says "outside the nominal range", not "broken sensor".
- **The PT100 readers are not calibrated from Home Assistant.** PT21A01/PT22B01, PTDNC04, PTA9B01 and
  its clone have absolute or offset corrections and a multi-point calibration as write-only registers
  with no read-back, and setting them needs its own conversation about the reference points. The
  integration exposes the measurements and the unit and resolution settings, not the calibration.
- **N4VIA02 calibration is not exposed either.** Its current and voltage corrections are write-only,
  and a wrong value spoils the channel; the integration shows the four measurements and the settings.
  The current range is chosen by the model marking on the module; the shunt value and the jumper are
  only an undocumented fallback and may change with a new batch.
- **RYR432D is documented, not bench-verified.** Its 32-relay profile comes from the manufacturer's
  documentation; RYR404A, RYR408B and RYR416C were checked on live modules.
- **N4AIB16 and N4AIC24 are documented, not bench-verified.** Their channel counts and voltage
  inputs come from the library's documented profiles; N4AIA08 was checked on a live module.
- **N4AIA corrections are reset by a factory reset.** Unlike R4D7G04, the coefficient returns to
  1000; save the values if a calibration matters before resetting the module.
- **N43VD04 5 V and 20 V are documented, not bench-verified.** Only the 10 V version was checked;
  its saturation is around 13.2 V, so values above the nominal 10 V are shown rather than clamped.
- **N43VD04 reverse polarity is not detectable.** The word is unsigned and can look like a positive
  voltage; the integration shows it as read, with `out_of_range` only when it exceeds the nominal.
- **N43VD04 needs 8–25 V supply for the full input range.** Below 8 V the upper measurement limit
  shrinks, but the module does not report its supply, so the integration cannot warn about it.
- **N4DAC02 numbers are setpoints, not measured voltage.** The module has no output-voltage register.
  A coefficient changes the actual output without changing the setpoint number; load and supply also
  affect the output, and the integration does not present an estimated value as a measurement.
- **RYR speed and address are DIP switches.** The bus-settings dialog writes only parity; changing the
  speed or address means changing the switches and then reconfiguring the entry. The connection step
  still needs the speed the switches set.
- **The command action is not a device-card control.** It works for RYR and for 25IO in the command
  set, which have digital output command registers; the switch covers on and off, and the action
  covers momentary, interlock, delay and the global commands without creating dozens of button
  entities.
- **PTA9B01 and its clone have no parity, relation or answer-delay register.** The parity field does not
  appear in the bus-settings dialog, and those entities are not created; the link is fixed at 8N1.
- **The address is set by switches on the 10IOAXX and RYR families.** The field does not appear in the
  bus-settings dialog; a family that writes the address shows it. On RYR the speed is switched too, so
  its dialog writes only parity.
- **The address range is 1–63 on 10IOAXX and RYR.** That is what the switches and the documentation
  give; the integration rejects anything outside it before a frame is sent. N4AIA takes 1–248,
  R4D7G04 takes 1–247, PT21A01 1–254 and PTDNC04/PTA9B01 1–247, as their profile says.

## Troubleshooting

| Symptom | What to check |
|---|---|
| The port is refused as busy | Another entry or a `modbus` hub from `configuration.yaml` holds it. The message names what holds it: a YAML hub, or the same device under another path (`/dev/ttyUSB0` versus `/dev/serial/by-id/…`). Use one name for the device. |
| The module does not answer | Check the address, the wiring and the bus settings. A module that answers but refuses the identification read is reported as unsupported rather than unknown. |
| The module answers, the model is empty | Its product ID is unknown to this version: update the integration, or pick the model by hand. |
| Relays switch on their own | The input-output relation. Set it to *Not related* in the device card. |
| The bus settings dialog says the module stores other values | The write was stored; switch the module off and on, then run **Reconfigure** with the new values. |
| Entities are unavailable | Three polls failed. Check the log line with the module name; the entities return by themselves. |
| A temperature sensor is unavailable while the entry works | The analogue block did not answer on the last poll; the sensors return with the next one. |
| The resistance sensor is missing | It ships disabled: enable it in the entity settings when calibration or diagnostics need it. |
| Error texts show translation keys instead of sentences | The frontend caches translations: reload the page hard (Ctrl+F5), and after an update restart Home Assistant. |
| Need more detail in the log | The integration logs under `custom_components.eletechsup`, the protocol library under `eletechsup_modbus_library`, the Modbus backend under `modbus_connection` and `tmodbus`. |

Diagnostics: **Download diagnostics** on the device card, or **Settings → Devices & services → Eletechsup
→ ⋮ → Download diagnostics**. The file carries the entry data with the serial port path replaced by
`**REDACTED**`, the family, model and profile, the settings the module reports, the state masks, the raw
registers of every block the family has, and the last exchange error; it is produced even when the
module is silent. Detected features live in `state`: for 10IOAXX the firmware variant and its
answer-delay step, for 25IO the command set (`default`/`m0_shorted`). The configured pause between
frames stays in `settings`.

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
