[English](README.md) | [Русский](README.ru.md)

# Eletechsup RS485 Modules

Home Assistant integration for Eletechsup modules on one RS485 line, reached over Modbus RTU directly
or through a Modbus TCP gateway. It turns modules into switches, binary sensors, temperature and analog
sensors and writable voltage setpoints, exposes the settings that change what a module does, sends
output commands through an action, downloads diagnostics and raises repairs. It never opens the port
itself: the connection belongs to
Home Assistant's own [Modbus](https://www.home-assistant.io/integrations/modbus/) integration, so
several modules on one line share a single connection.

## What it gives you

- **Thirteen device families** behind one config flow: discrete inputs and relays, field outputs,
  analog and voltage measurements, PT100 temperature readers, a PWM generator and analog voltage
  outputs.
- **Entities from the profile.** A model creates exactly the switches, binary sensors, analog and
  temperature sensors, numbers and selects its profile declares; a subsystem the family does not have
  creates no entities.
- **Settings without a laptop.** The input-output relation, answer delay, auto-report periods,
  temperature unit, temperature resolution, restart timeout, PWM setpoints, analog voltage setpoints
  and output coefficients are reachable from the device card where the family supports them.
- **Actions for output commands.** `eletechsup.send_digital_output_command` sends on, off, toggle,
  interlock, momentary, delayed and all-on/all-off commands where the family has command registers.
- **Diagnostics and repairs.** The diagnostics file redacts the serial port and carries the detected
  firmware variant or command set; both are also diagnostic sensors, disabled by default. Repairs
  cover enabled auto-report, a link mismatch, an unknown model and a moved bus address.
- **Local polling through `modbus`.** One connection is shared by all modules on the line, so an entry
  does not own a port or a socket.

## Supported families

Each family is shown with a small photograph; the full model table and all verified and
documented-only details are in the [user guide](docs/guide.md).

### Discrete I/O and relays

| Photo | Family | What it gives you |
|---|---|---|
| [![10IOAXX modules](docs/images/10ioaxx.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/10ioaxx/images/family-10ioaxx.webp) | **10IOAXX** | 1, 2, 4, 8 or 12 opto-isolated inputs with the same number of relays. Switches and binary sensors, the input-output relation select, the answer delay and diagnostics. The fast and slow firmware variants are both supported; the library detects which one is on the bus. |
| [![25IO modules](docs/images/25io.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/25io/images/family-25io.webp) | **25IO** | 8, 16 or 32 inputs with the same number of field-effect outputs. The outputs are switches named Output, the inputs are binary sensors; relation, auto-report and delay are available. The command set selected by the M0 jumper — **Default** or **M0 Shorted** — is detected on the first poll. |
| [![RYR relay modules](docs/images/ryr.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/ryr/images/ryr-family.png) | **RYR** | 4, 8, 16 or 32 relays without inputs. Switches, the answer delay and the command action; the address and speed are DIP switches and are not written from Home Assistant. |
| [![R4D7G04 module](docs/images/r4d7g04.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/r4d7g04/images/R4D7G04.webp) | **R4D7G04** | 4 relays, 2 discrete inputs and 3 analog inputs (current 0–20 mA, voltage 0–10 V and 0–24 V). Relays, binary sensors, analog sensors and corrections, two separate auto-report periods and the input-output relation. |

### Measurements

| Photo | Family | What it gives you |
|---|---|---|
| [![N4AIA modules](docs/images/n4aia.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/n4aia/images/n4aia-family.webp) | **N4AIA** | 8, 16 or 24 analog current and voltage inputs. Analog sensors and readable correction numbers; no digital entities. The model is identified by Product ID. |
| [![N4VIA02 module](docs/images/n4via02.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/n4via02/images/n4via02-board-front.png) | **N4VIA02** | Two voltage and current measurement channels in 1 A, 2 A and 5 A ranges. Four analog sensors and the answer delay; there is no Product ID or relation register. |
| [![N43VD04 module](docs/images/n43vd04.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/n43vd04/images/n43vd04-board.png) | **N43VD04** | Four voltage inputs in 5 V, 10 V and 20 V ranges. Analog sensors and readable correction numbers; no Product ID, parity or auto-report. |

### Temperature

| Photo | Family | What it gives you |
|---|---|---|
| [![PT21A01 and PT22B01 modules](docs/images/pt21a01.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/pt21a01/images/PT21A01-PT22B01.webp) | **PT21A01 / PT22B01** | Single-channel PT100 readers with temperature and resistance sensors, the temperature unit select and the answer delay. |
| [![PTDNC04 module](docs/images/ptdnc04.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/ptdnc04/images/PTDNC04.webp) | **PTDNC04** | Four-channel PT100/PT1000 reader with temperature and resistance sensors, the resolution select, the restart timeout and the answer delay. |
| [![PTA9B01 module](docs/images/pta9b01.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/pta9b01/images/PTA9B01.webp) | **PTA9B01** | Single-channel PT100 reader on the compact early register map. Temperature and resistance sensors; the family has no parity, relation or answer-delay setting. |
| [![PTA9B01 clone modules](docs/images/pta9b01-clone.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/pta9b01/images/PTA9B01-clone.webp) | **PTA9B01 clone** | The unmarked clone of PTA9B01 with the same entities and map, but its own speed code and no software reset. |

### PWM outputs

| Photo | Family | What it gives you |
|---|---|---|
| [![PWM8A04 modules](docs/images/pwm8a04.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/pwm8a04/images/pwm8a04-variants.png) | **PWM8A04** | Three PWM outputs, each with its own frequency and duty cycle as two numbers, plus the answer delay. The setpoints do not survive a power cycle. |

### Analog voltage outputs

| Photo | Family | What it gives you |
|---|---|---|
| [![N4DAC02 module](docs/images/n4dac02.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/n4dac02/images/n4dac02-board.webp) | **N4DAC02** | Two voltage outputs, O1 0.05–5.40 V and O2 0.10–10.25 V with a 0.01 V scale. Both are writable numbers, with disabled-by-default numbers for the `0..65535` output coefficients. Setpoints and coefficients survive a power cycle. The numbers show the stored setpoints, not a measured output voltage. |

Models verified only against the manufacturer's documentation are marked as such in the
[user guide](docs/guide.md): `RYR432D`, `25IOB16`, `25IOC32`, `N4AIB16`, `N4AIC24`,
`N43VD04 5 V` and `N43VD04 20 V`.

## Installation

The integration is distributed through the
[Marketplace](https://www.home-assistant.io/integrations/marketplace): add the repository
`https://github.com/sergeyastakhov/ha-eletechsup`, install **Eletechsup**, and restart Home Assistant.
It needs Home Assistant 2026.10.4 or newer and the `modbus` integration;
`eletechsup-modbus-library==0.20.0` is installed automatically.

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=eletechsup)

## Documentation

- [User guide](docs/guide.md) — setup, entities, relation, actions, bus settings, data updates,
  limitations and troubleshooting.
- [Release notes](docs/releases/) — what changed in each version.
- [Protocol library](https://github.com/sergeyastakhov/eletechsup-modbus-library) — register maps and
  device documentation.

## License

MIT — see [LICENSE](LICENSE).
