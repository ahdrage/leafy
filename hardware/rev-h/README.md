# Leafy 4G — Rev H.6

**Status, 31 December 2026: five fully assembled Rev H.6 boards were ordered on 13 December, and the first one works on the bench, on 12 V and on USB, with data over LTE.** See the [bench test and its results](bench/README.md) and the [first firmware run](../../firmware/leaf-heat/README.md#first-bench-run-28-december-2026). CAN and the car are untested. Settings, price, stock and the placement checks are in [ORDER-H6.md](ORDER-H6.md); the order files are the three in [releases/leafy-4g-rev-h6/](releases/leafy-4g-rev-h6/). H.4 applied a second outside design review, of H.3: see [What H.4 changed](#what-h4-changed) and the [audit log](../reviews/2026-12-12/AUDIT-LOG.md). H.5 exchanged three parts JLCPCB did not have enough of, and H.6 corrected four lines of the placement file: see [What H.5 and H.6 changed](#what-h5-and-h6-changed). The schematic passes ERC and the routed board passes DRC under the rules in the project (see [Checks](#checks)); that is not the same as a working board. The working, in-car-tested hardware is still [Rev G.5](../rev-g/README.md).

Rev H keeps everything Leafy does today and changes four things the owner asked for:

1. **4G instead of Wi-Fi.** An LTE Cat 1 bis modem (SIMCom SIM7670G) with a nano-SIM holder and a U.FL antenna socket.
2. **Smaller.** 89 × 42 mm instead of 100 × 100 mm: 37 % of the area.
3. **Nothing to solder.** All 117 fitted parts are in JLCPCB's catalogue and go on the top side.
4. **USB-C for programming and bench power.** A USB-to-UART bridge on the same UART0 pins replaces the 3-pin header and the FTDI cable, and resets the controller into download mode by itself (H.1). The same socket powers the whole board, modem included, so it can be set up and flashed on a desk without 12 V (H.2).

![3D render](exports/leafy-4g-3d.png)

| | Rev G.5 | Rev H.6 |
| --- | --- | --- |
| Board | 100 × 100 mm, 4 layers | **89 × 42 mm**, 4 layers |
| Link | Home Wi-Fi (ESP32-C3-WROOM-02U) | **LTE Cat 1 bis** (SIM7670G-LNGV) |
| Controller | ESP32-C3 | ESP32-C3 (MINI-1U module, 105 °C grade) |
| Assembly | 6 parts by factory, 49 by hand | **117 parts by factory, 0 by hand** |
| Programming | 3-pin UART header, FTDI cable, BOOT + RESET by hand | **USB-C**, automatic reset and download mode |
| Bench power | 12 V supply on the vehicle connector | **USB-C alone is enough**; 12 V still works |
| Passives | 1206, hand-solder pads | 0402 / 0603 |
| Via process | Epoxy-filled, copper-capped vias under U1/U2 | **Standard tented vias, none in pads** |
| Supplies | 3.3 V buck (1 A) | 3.8 V buck (2 A) + 3.3 V LDO + switched modem rail; a power multiplexer picks car or USB |
| Vehicle connector | DE-9 male, Nissan OVMS cable | Same connector, same cable, same pins |

## What stays exactly the same

These blocks are copied from Rev G with the same values, so behaviour, thresholds and firmware pins carry over:

| Function | Rev H parts | Notes |
| --- | --- | --- |
| Vehicle cable | J1 | 9 = +12 V, 3 = GND, 7 = EV-CAN H, 2 = EV-CAN L |
| Fuse, reverse blocking, TVS | F1, D1, D3 | Same 1 A fuse and SMBJ24CA ratings (Vishay's part since H.5). D1 is an SS210 (100 V, 2 A) |
| Damped input bulk | C15, R21 | 47 µF / 63 V with the same 1 Ω pulse resistor; C15 is now surface-mount |
| Independent low-battery cutoff | U5, R22–R25, C16–C19 | Same TPS3760A012 (the automotive-qualified -Q1 version since H.5) and divider: nominal 11.67 V off / 12.68 V on at VPWR, 1.27 s / 12.7 s delays |
| 12 V measurement with ADC isolation | R7, R8, C11, U6, R26 | Same values; `LEAF_ADC_SCALE` stays 32.2766 |
| CAN | U3, R10, D4 | TCAN3414 is the catalogue twin of the TCAN3404-Q1 (same pinout); standby pull-up and ESD diode unchanged; no termination |
| Reset / boot / status LED | SW1, SW2, D6 | Same GPIOs; smaller buttons (3 × 2.5 mm) |
| Serial port | UART0 on GPIO20/21, 115200 baud | Same pins and firmware; now reached through USB-C instead of a header |

GPIO numbers for CAN (4, 5, 1), battery ADC (0), LED (7), BOOT (9) and UART0 (20, 21) are unchanged.

## What is new

```mermaid
flowchart LR
    Car[12 V and EV-CAN on J1] --> Prot[F1, D1, D3, C15/R21]
    Prot --> Buck[U1 3.8 V buck]
    Sup[U5 battery supervisor] -->|enable| Buck
    Buck --> Mux[U15 power multiplexer]
    Mux --> LDO[U7 3.3 V LDO] --> MCU[U2 ESP32-C3]
    Mux --> Sw[U10 load switch] --> Modem[U8 SIM7670G]
    MCU <-->|UART, DTR, RI via U9| Modem
    MCU -->|PWRKEY, power enable| Modem
    Modem --- SIM[J4 nano-SIM]
    Modem --- Ant[J2 U.FL antenna]
    MCU <--> CAN[U3 CAN transceiver] <--> Car
```

- **U1 LMR36520** (65 V, 2 A, 400 kHz) makes **3.8 V** for the modem. It is the 2 A sibling of the Rev G regulator in the same package.
- **U7 TLV75733** makes 3.3 V for the ESP32, CAN transceiver and logic. The MCU rail stays clean while the modem transmits.
- **U10 TPS22918** switches the modem supply. It soft-starts the rail (about 10 ms) and discharges it when off, so firmware can hard power-cycle a stuck modem. It is on by default, so an MCU reset does not cut modem power.
- **U8 SIM7670G-LNGV**: LTE only (no 2G/3G), global bands including B1/B3/B7/B8/B20/B28. Typical sleep current 0.48 mA at 1.28 s DRX, peak 0.75 A. The pins used here have the same numbers on SIMCom's A7670 family (checked against its hardware guide), but an A7670 would need more bulk capacitance for 2G bursts.
- **U9 TXS0104E** shifts UART TX/RX, DTR and RI between 3.3 V and the modem's 1.8 V. It is powered from the modem's own 1.8 V output, so all four lines float when the modem is off.
- **Q1** pulls PWRKEY low. **Q2/D8** show the modem's network LED. **GPIO3** reads the modem's 1.8 V rail through R34 to know whether it is running, and since H.4 also which supply feeds the board (see [USB power](#usb-c-port-programming-h1-and-power-h2-h4)).
- **J4** hinged nano-SIM holder with 22 Ω / 22 pF and a low-capacitance ESD array (**U11 TPD4E001**, 1.5 pF per line, since H.3; directly at the socket contacts since H.4). **J2** U.FL socket for an adhesive LTE antenna.
- Modem USB, USB_BOOT, RESET, debug UART and STATUS go to labelled test pads on the **bottom** side (firmware recovery only).

### USB-C port: programming (H.1) and power (H.2, H.4)

- **J5** USB-C socket on the top edge, next to the antenna socket. It overhangs the board edge by 0.8 mm so a plug seats through an enclosure wall.
- **U12 CH343P** USB-to-UART bridge (−40 to 85 °C) on UART0, with **U4** ESD protection on the data pair and 5.1 kΩ on both CC pins, so it works with C-to-C and A-to-C cables in either orientation.
- **Q3** is the usual two-transistor circuit: `esptool`/PlatformIO reset the ESP32 and select download mode through DTR/RTS. The buttons stay as a fallback.
- With the cable unplugged the bridge draws about 2 µA from the 3.3 V rail (datasheet figure, not measured).
- **TP17/TP18** on the bottom are RX/TX (3.3 V logic) for an external adapter. R19 (1 kΩ) lets such an adapter override the bridge.
- The ESP32-C3's own USB pins (GPIO18/19) are used for modem control, which is why a bridge chip is used instead of native USB.

**Power from USB (H.2, changed in H.4).** VBUS feeds a 3.88 V regulator (**U14 TLV75901**). A power multiplexer (**U15 TPS2116**) then connects the 3.8 V rail, which supplies the 3.3 V regulator and the modem switch, to one of two sources: the buck whenever the buck's output is above about 3.1 V, the USB regulator otherwise. The source that is not used is blocked in both directions. H.2 and H.3 did this with Schottky diodes (D9, D10); they are gone.

```mermaid
flowchart LR
    Car[12 V on J1] --> Prot[fuse, diode, TVS] --> Buck[U1 buck 3.80 V]
    Sup[U5 battery supervisor] -->|enable| Buck
    USB[USB-C VBUS 5 V] --> Reg[U14 regulator 3.88 V]
    Buck -->|first choice| Mux[U15 multiplexer]
    Reg -->|only without the buck| Mux
    Mux --> Rail((3.8 V rail))
    Rail --> LDO[U7 3.3 V] --> MCU[ESP32-C3, CAN, logic]
    Rail --> Sw[U10 switch] --> Modem[SIM7670G]
    Mux -.->|status| MCU
```

- **USB alone:** the MCU and the USB bridge run, and flashing and logs work from any USB port. The rail is at 3.78–3.99 V. The modem can run too (about 3.6 V is left at its supply pins during a 1 A peak, calculated), but the firmware keeps it off on USB unless the build is told the port can feed it: a transmit burst can take more than the 0.5 A a plain USB 2.0 port must supply.
- **12 V and USB together:** the car supplies the board. Nothing is drawn from USB and nothing flows into it.
- **12 V alone:** the regulator U14 is unpowered and the multiplexer's USB side is off (leakage under a microamp by its data sheet). R47 holds VBUS at 0 V.
- **The buck is isolated on USB.** Its output and the 12 V input stay at 0 V, so the regulator is never back-fed. TI does not allow the LMR36520's output above its input; H.3 only limited that difference with D10.
- **The battery cutoff still decides alone.** The supervisor sees nothing on USB and holds the buck off. A cable left plugged in cannot make the board drain a low battery.
- **Firmware knows the source (H.4).** The multiplexer's status output is mixed into the GPIO3 sense node, which now reads four levels: about 0 V (USB, modem off), 0.62 V (car, modem off), 1.48 V (USB, modem on) and 2.06 V (car, modem on). On USB, or when the level cannot be read, the firmware refuses to start heating. H.3 would have guessed "USB" from a low 12 V reading, which a failing battery also gives.
- **Change-over.** When one source takes over from the other the rail dips for about a millisecond, down to roughly 3.1 V (calculated, see the design notes). The modem may reset if it is on at that moment. This only happens on the bench with both supplies connected.
- USB power is meant for the bench. The regulator turns the difference between 5 V and the rail into heat: about 0.35 W at 0.3 A and 1 W at a sustained 0.85 A.

### GPIO map

| GPIO | Signal | Same as Rev G? |
| ---: | --- | --- |
| 0 | BAT_SENSE (ADC1_CH0) | yes |
| 1 | CAN_STB (high = standby) | yes |
| 2 | MODEM_DTR (strap, pulled up) | new use |
| 3 | MODEM_ON_SENSE (ADC1_CH3): modem running and supply source as four voltage levels | new |
| 4 / 5 | CAN_TX / CAN_RX | yes |
| 6 | MODEM_TX (to modem RXD) | new |
| 7 | STATUS_LED | yes |
| 8 | MODEM_RI (strap, pulled up) | new use |
| 9 | BOOT button | yes |
| 10 | MODEM_RX (from modem TXD) | new |
| 18 | MODEM_PWRKEY (high = key pressed) | new |
| 19 | MODEM_PWR_EN (high = modem rail on; pulled up) | new |
| 20 / 21 | UART0 RX / TX, to the USB bridge U12 and pads TP17/TP18 | yes |

All 15 usable pins of the module are assigned. Native USB (GPIO18/19) is therefore not available.

## What H.5 and H.6 changed

Neither changes the circuit, the copper or where a part sits on the board. Both came out of preparing the order for five assembled boards on 12 December 2026.

**H.5: three parts exchanged for stock.** JLCPCB had 1, 2 and 7 pieces of three parts; five boards need 5, 5 and 10.

| Part | Was | Now | Why the board behaves the same |
| --- | --- | --- | --- |
| U5 battery supervisor | TPS3760A012DYYR (C5218894) | TPS3760A012DYYRQ1 (C5218886) | The automotive-qualified version of the same chip. TI's two data sheets ([TPS3760](https://www.ti.com/lit/gpn/tps3760), [TPS3760-Q1](https://www.ti.com/lit/pdf/SBVS419)) give the same pinout and the same electrical and timing tables. It is the part Rev G was designed with before [G.1](../rev-g/U5-G1-CHANGE.md) moved to the catalogue version, also for stock |
| D3 input TVS | Littelfuse SMBJ24CA (C83268) | Vishay SMBJ24CA-E3/52 (C425875) | 24 V stand-off, 26.7–29.5 V breakdown, 38.9 V clamp at 15.4 A, 600 W, SMB case ([Vishay data sheet](https://www.vishay.com/docs/88392/smbj.pdf)): as the Littelfuse part |
| C18, C19 delay capacitors | KEMET C1206C106K4RACTU, 16 V (C2174822) | KEMET C1206C106K3RACTU, 25 V (C2168111) | The 25 V part of the same X7R series, same 10 µF and case. KEMET's table gives both the same insulation-resistance limit (10 MΩ at 10 µF); leakage is what could shift the supervisor's delays, since it charges these capacitors with a very small current |

At single-piece catalogue prices the parts for one board now come to USD 37.65 instead of 34.58. The difference is the supervisor (USD 5.34 against 2.28).

**H.6: four placement lines corrected.** JLCPCB places a part by the origin and zero angle of its own library footprint, not KiCad's. In JLCPCB's preview of the H.5 files U11 and J2 lay a quarter turn off their pads and J5 sat beside its pads. A new check, [verify_jlc_placement.py](verify_jlc_placement.py), compares every line of the placement file with the footprint JLCPCB holds for the part; it found a fourth line (J4, 0.35 mm off). H.6 corrects the four lines; the board file differs from H.5 only in the revision text. The lines for J5, J4 and J2 had been wrong since H.2. Details: [ORDER-H6.md](ORDER-H6.md#placement).

## What H.4 changed

A second outside review, of the H.3 files, listed 15 points: six on the board, three on firmware, four on the server and app, two on the release process. Every point was checked before anything was changed, and all 15 held. The claims, the evidence and the commits are in the [audit log](../reviews/2026-12-12/AUDIT-LOG.md). On the board:

| Review point | Verdict | Change in H.4 |
| --- | --- | --- |
| 01 Buck input capacitors are below TI's minimum | Confirmed: 2 × 2.2 µF against 2 × 4.7 µF in TI's examples | C1, C21 are 4.7 µF / 50 V, same pads |
| 02 On USB alone the buck's output is above its input | Confirmed: D10 limited it to 0.2–0.35 V, TI allows none | D9 and D10 removed. U15 (TPS2116) connects the rail to the buck or to USB and blocks the other |
| 03 The USB voltage budget left out the modem switch | Confirmed: 3.395 V in the worst case, the modem needs 3.4 V | No diode drop any more; U14 set to 3.88 V; about 3.6 V at the modem at 1 A |
| 04 Stencil: 0.04 mm web at C31, vias under paste, paste on unfitted parts | Confirmed: 0.043 mm measured in the board file, 13 vias in openings | Parts moved (narrowest web 0.213 mm), no via hole within 0.1 mm of an opening, no paste on C40/C41 |
| 05 The fabrication files state the wrong stack-up for the antenna line | Confirmed: 0.48 mm in the job file, 0.21 mm assumed | JLC04161H-7628 is in the board file and checked on every build and export |
| 06 SIM lines reach the protector after 7–18 mm and two vias | Confirmed: the same lengths measured | U11 sits at the socket contacts; 1.8–7.8 mm, no vias, 100 nF 1.3 mm from its supply pin |
| 07 A low 12 V reading was to mean "on USB" | Confirmed | The multiplexer's status reaches GPIO3 through R52; R48 is 10 kΩ |

Parts: U15, R49–R52, C48 and C49 are new; D9 and D10 are gone; C1, C21, R44 and R48 changed value. 62 BOM lines, 117 placed parts.

## What H.3 changed

An outside reviewer went through the H.2 files. Each point was checked against the board files and the manufacturers' datasheets; the full verdicts and numbers are in [DESIGN-NOTES.md](DESIGN-NOTES.md#rev-h3-first-design-review-and-what-changed).

| Review point | Verdict | Change in H.3 |
| --- | --- | --- |
| SIM ESD array (SMF05C) loads the SIM lines with 80–130 pF | Confirmed: SIMCom allows 15 pF | U11 is now a TPD4E001 (1.5 pF), same pads and nets |
| D9 (SOD-323) too small for the USB current | Confirmed: about 0.4 W in a 250 mW package | D9 is now a DSK14 in SOD-123FL with three vias into the 3.8 V plane (removed in H.4) |
| C25 (6.3 V tantalum on the modem rail) under-rated | Confirmed against the maker's derating table | 10 V part in the same case |
| U14 heat path and output capacitor | Partly: the path was thin; the 1 µF 0402 was marginal after derating | Wider ground bar with three vias; C46 is 10 µF 0603 |
| Buck output above its input on USB alone | Confirmed: TI forbids it | D10 from the 3.8 V rail to the buck input (replaced by the multiplexer in H.4) |
| Level shifter: OE pull-down, pull-ups, boot hazard | One of three holds | R48 (100 kΩ) from the modem's 1.8 V to ground. The pull-ups are allowed on this part; the boot hazard only affects flashing while the modem signals RI |
| Thin power tracks (USB VBUS 0.2 mm, 12 V input 0.3 mm) | Confirmed | VBUS 0.5 mm on the top layer with no via in the path; 12 V input 0.7–1.5 mm; both drawn by hand |
| CANL label missing on the silkscreen | Confirmed | Both CAN test pads are labelled |

Not changed in H.3: the SIM traces and the position of U11 (moved in H.4), the level shifter type, the mounting holes, and the buttons. The reasons are in the design notes.

## Layout changes

- **No vias in pads.** Rev G needed epoxy-filled, capped vias under the regulator and the Wi-Fi module, which cost extra and caused the G.4/G.5 rework. Here every thermal land is solid and ground vias sit beside it under solder mask.
- **Tight regulator loop.** The 220 nF input capacitor sits directly across VIN/PGND of U1; the switch node is a 3.8 × 1 mm island; feedback parts are within 2 mm of the pin.
- **Real planes.** Layer 2 is an unbroken ground plane. Layer 3 carries VPWR, 3.8 V and 3.3 V as islands, with ground under the modem. Since H.4 the board file names the stack-up (JLC04161H-7628: 0.21 mm from the top layer to the ground plane). The autorouter is not allowed to put tracks on either.
- **Antenna feed.** 6 mm straight 50 Ω coplanar line (0.36 mm wide, 0.3 mm gap, over layer-2 ground) from the modem pad through a pi-network position to the U.FL socket, with a ground via fence. VBAT decoupling sits on the next pads over, separated from the RF pad by two grounded pads.
- **Edges.** The cable socket and SIM holder are on one long edge; the antenna socket and USB-C socket are on the other. The buttons sit behind the cable socket.
- **Pad-to-pour connections (H.1).** Copper pours now connect solidly to surface-mount pads: ICs, modules, connectors, power parts and everything 0603 or larger. Two exceptions keep four thermal spokes: the ground pads of 0402 chip parts, where a solid pour on one pad and a thin track on the other can stand the part on end in reflow, and the through-hole pins of the cable socket, which would otherwise have to be soldered against four copper layers. Vias always connect solidly.
- **Stencil (H.4).** The modem keeps SIMCom's recommended paste openings, which reach 0.5 mm beyond its lands. Nothing else is closer than 0.21 mm to them, no via hole is closer than 0.1 mm to any paste opening, and unfitted positions have no paste. The exporter checks all three.
- **One-sided assembly.** Only test pads are on the bottom.

## Files

| File | Purpose |
| --- | --- |
| [leafy-4g.kicad_pro](leafy-4g.kicad_pro), [.kicad_sch](leafy-4g.kicad_sch), [.kicad_pcb](leafy-4g.kicad_pcb) | Native KiCad 10 project |
| [exports/schematic.pdf](exports/schematic.pdf) | Schematic |
| [exports/top.png](exports/top.png), [bottom.png](exports/bottom.png), [ground-plane.png](exports/ground-plane.png), [power-plane.png](exports/power-plane.png), [assembly.png](exports/assembly.png) | Layer images and assembly drawing (all references; only 35 are printed on the board) |
| [releases/leafy-4g-rev-h6/](releases/leafy-4g-rev-h6/) | **The files uploaded to JLCPCB**: `leafy-4g-rev-h6-gerbers.zip`, `leafy-4g-rev-h6-BOM-JLCPCB.csv`, `leafy-4g-rev-h6-CPL-JLCPCB.csv`, with `manifest.json` and `SHA256SUMS`. Written once by `export_rev_h.py --release` and not changed afterwards |
| `releases/leafy-4g-rev-h4/`, `releases/leafy-4g-rev-h5/` | Earlier releases, kept as they were written. **Not for ordering**: four lines of their placement files are wrong |
| [exports/PIN1-REFERENCE.csv](exports/PIN1-REFERENCE.csv) | Pin-1 coordinates for checking JLCPCB's placement preview |
| `exports/` | The same three files from the latest export run, the loose Gerbers in `fabrication/`, and older Gerber archives (`rev-h0` to `rev-h5`) for reference |
| [exports/jlc-stock-check.json](exports/jlc-stock-check.json) | Stock and part-number check against JLCPCB's catalogue, written by [verify_jlc_bom.py](verify_jlc_bom.py) |
| [verify_jlc_placement.py](verify_jlc_placement.py) | Every placement line against the footprint JLCPCB holds for the part (since H.6) |
| [exports/erc.json](exports/erc.json), [drc-final.json](exports/drc-final.json), [manifest.json](exports/manifest.json) | Check reports and file hashes |
| [design.py](design.py) | Parts, nets, part numbers and placement in one readable file |
| [DESIGN-NOTES.md](DESIGN-NOTES.md) | Calculations, decisions, what is unverified, order settings |
| [ORDER-H6.md](ORDER-H6.md) | **The order in the JLCPCB cart**: H.6, five assembled boards, 12 December 2026. Settings, price, stock, placement checks, what to do after payment |
| [ORDER-H2.md](ORDER-H2.md) | The order as set up for H.2 on 19 November 2026. Never paid, superseded; kept for the antenna choice and the history of the placement fixes |
| [../reviews/2026-12-12/AUDIT-LOG.md](../reviews/2026-12-12/AUDIT-LOG.md) | The H.3 review point by point: claim, check, verdict, change, commit |

Regenerating: see [DESIGN-NOTES.md](DESIGN-NOTES.md#regenerating). The native KiCad files are the deliverable; the scripts record how they were made.

## Checks

Run on 12 December 2026 with KiCad 10.0.6; current numbers are in [exports/manifest.json](exports/manifest.json). `export_rev_h.py` runs all of them on fresh reports and publishes nothing unless every one passes.

- Schematic ERC: 0 violations. The exported netlist is compared pin by pin with `design.py`: 0 differences.
- Board DRC, all severities, zones refilled, with schematic parity: 0 errors, 0 warnings, 0 unconnected items, 0 parity differences.
- Stencil rules: no via hole within 0.1 mm of a paste opening, no paste on unfitted parts, at least 0.2 mm of stencil between two parts (narrowest: 0.213 mm).
- Stack-up JLC04161H-7628 present in the board file; every part where `design.py` puts it; "H.6" printed on the board.
- The whole board was rebuilt from `design.py` in a copy outside the repository and came out identical to the files here, track for track and via for via; six runs of the patch router from the same starting board gave the same result each time.
- The exporter was tried on seven deliberately broken copies of the board (a track removed, a via under paste, a part moved 0.05 mm, paste on C40, no stack-up, a pad on the wrong net, the old revision text). It stopped on all seven and published nothing.
- Drill files: 330 hits. 309 are vias (0.3 mm drill, to be plugged) and 4 are 0.6 mm plated slots for the USB-C shell.
- All 62 BOM lines were found at JLCPCB with matching part numbers on 12 December, and since H.5 none is short for five assembled boards (`verify_jlc_bom.py 5`; it calls a line short below twice what the order places). The thinnest: the supervisor with 33 pieces, the SIM holder with 162. Parts are reserved only when an order is paid, so check again on that day.
- Placement file against JLCPCB's own footprints (`verify_jlc_placement.py`, H.6): 117 lines compared, 0 flagged. Where the two libraries draw the same part differently the pads still land on each other within 0.44 mm (D3); the modem, the USB-C socket, the SIM holder and the antenna socket fit within 0.01 mm.
- JLCPCB's placement preview of the H.6 files (12 December): the four corrected parts (U11, J2, J5, J4) sit on their pads, and D8, C25 and Q2 show the right polarity or pin 1. In the H.5 preview the left half of the board was gone through part by part; the right half rests on the checker apart from the parts named. See [ORDER-H6.md](ORDER-H6.md#placement).

Not checked by anything here: RF performance, supply ripple under modem load, current draw, thermal behaviour, the USB link, automatic reset, the change-over between USB and car power, JLCPCB's own DFM and placement review (both follow payment), and whether the footprints drawn from datasheets (modem, module outline, DE-9 body, DFN TVS) match the parts in hand. The placement check shows that their pads match JLCPCB's library footprints, not that the library matches the part. See the bench plan in the design notes.

## What this does not include

- **Tested firmware.** `firmware/leaf-heat` has a Rev H build (`pio run -e leaf_rev_h`) with the pin map, the modem power and attach sequence, PPP, and the supply-source logic, and the server has a relay mode for a board behind a mobile network. The build compiles and its logic passes host tests. It first ran on a board on 28 December 2026 and on 12 V on 31 December: flashing, the modem and LTE data work; CAN and the car are untested. See [firmware/leaf-heat/README.md](../../firmware/leaf-heat/README.md).
- **Enclosure.** The Rev G cases do not fit. A case for H.6 is designed but not yet printed: [enclosure/rev-h-v1](../../enclosure/rev-h-v1/README.md).
- **Antenna and SIM.** Antenna: Taoglas **FXUB63.07.0150C**, an adhesive flex LTE antenna (698–3000 MHz) with 150 mm cable and U.FL-compatible plug, about EUR 7 at Mouser (not the .54 variant, which has an MHF 4L plug). SIM: any ordinary 4G data subscription works; LTE-M/NB-IoT-only SIMs do not.
