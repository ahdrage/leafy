# Leafy 4G Rev H.6 — design notes

Written 17 November 2026 with the design files. Same-day revisions of the first draft (H.0): H.1 added the USB-C programming port, removed the UART header and changed how pads join copper pours; H.2 lets the USB-C port power the board. H.3 (5 December 2026) applied an outside design review of the H.2 files. H.4 (12 December 2026) applies a second review, of the H.3 files. H.5 and H.6 (the same day) came out of preparing the order: three parts exchanged for stock, and four lines of the placement file corrected. See the next three sections. Everything here is calculation or datasheet reading unless it says "measured". Nothing on this revision has been measured, because nothing has been built.

## Rev H.5 and H.6: parts for stock, placement against JLCPCB's footprints

Neither revision changes the circuit, the copper or the position of a part on the board. The H.5 board is the H.4 board object by object except for the revision text and three values; the H.6 board differs from H.5 in the revision text only. The order they led to is in [ORDER-H6.md](ORDER-H6.md).

**H.5: three catalogue parts.** The order grew from two assembled boards to five, and JLCPCB held 1, 2 and 7 pieces of three parts.

| Part | Was | Now | Checked against |
| --- | --- | --- | --- |
| U5 | TPS3760A012DYYR (C5218894) | TPS3760A012DYYRQ1 (C5218886) | TI's data sheets [SBVS420](https://www.ti.com/lit/gpn/tps3760) (TPS3760) and [SBVS419](https://www.ti.com/lit/pdf/SBVS419) (TPS3760-Q1): same DYY pinout, same electrical and timing tables, same A012 variant (adjustable 0.8 V undervoltage sense, active-low open-drain output, not latching). The thresholds and delays in these notes are unchanged. This is the automotive-qualified part Rev G started with; [G.1](../rev-g/U5-G1-CHANGE.md) had left it for stock |
| D3 | Littelfuse SMBJ24CA (C83268) | Vishay SMBJ24CA-E3/52 (C425875) | [Vishay's data sheet](https://www.vishay.com/docs/88392/smbj.pdf): 24 V stand-off, 26.7–29.5 V breakdown, 38.9 V clamp at 15.4 A, 600 W, bidirectional, SMB. The same figures as the Littelfuse part |
| C18, C19 | KEMET C1206C106K4RACTU, 16 V (C2174822) | KEMET C1206C106K3RACTU, 25 V (C2168111) | KEMET's X7R series table: the same 10 µF and 1206 case, and the same insulation-resistance limit for 16 V and 25 V (100 MΩ·µF, so 10 MΩ at 10 µF). These are the supervisor's delay capacitors. Not compared: the two parts' capacitance over bias and temperature; the delays have not been measured with either |

`verify_jlc_bom.py` now takes the number of assembled boards (5 when left out) and calls a line short when the stock is below twice what the order places.

**H.6: four lines of the placement file.** JLCPCB places a part by the origin and the zero angle of its own library footprint (the EasyEDA footprint of the LCSC number). KiCad's footprint for the same part can have another origin and another zero angle. Up to H.5 the exporter corrected angles only: one value per package (`JLC_ROT`) and a per-part correction where the H.2 preview had shown one to be needed (`JLC_ROT_PART`). Two things were wrong with that:

- A correction found for one catalogue part was carried over to its replacement. U11's entry was written for the SMF05C and kept for the TPD4E001 that replaced it in H.3; the TPD4E001 needs none.
- Nothing corrected the origin. For most parts both libraries put it at the centre of the pads. For three connectors they do not: JLCPCB's origin for the USB-C socket J5 is the middle of its pad row and KiCad's the socket body (1.571 mm apart); for the SIM holder J4 the two are 0.350 mm apart; for the U.FL socket J2 0.762 mm apart, and that footprint is also drawn a quarter turn from KiCad's.

In JLCPCB's preview of the H.5 files U11 and J2 lay across their pads and J5 sat towards the board edge. Rather than read the rest off a picture, [verify_jlc_placement.py](verify_jlc_placement.py) does the comparison with numbers: for every placed part it fetches JLCPCB's footprint, puts it on the board at the position and angle of the CPL line, and compares its pads with the pads in the KiCad board. It also works out the position and angle at which the library pads fit best, so a wrong line comes with its correction. Pads are matched by number, diodes and LEDs by anode and cathode, and a part whose pads are numbered differently in the two libraries (J2, J4) by its pad pattern. A line is flagged when it is at another angle than the best fit or more than 0.20 mm from it, or when a library pad then lies more than 0.45 mm from its KiCad pad. Only LCSC numbers are sent to the footprint service.

On the H.5 file it flagged U11, J2, J5 and J4. The corrections are in `export_rev_h.py`: U11's entry is removed from `JLC_ROT_PART`, J2 gets one, and the new `JLC_ORIGIN_PART` holds the three origin offsets by LCSC number. On the H.6 file: 117 lines, 0 flagged. The lines for J5, J4 and J2 had not changed since H.2, so the H.2 upload had the same three errors.

One line is off by less than the limit and was left alone: the cable socket J1 is 0.16 mm from its best fit. It is a through-hole part and its pins locate it in the holes.

What the check adds beyond placement: the pads of the footprints drawn here from data sheets lie on the pads of JLCPCB's footprints (modem and USB-C socket within 0.01 mm, MCU module 0.05 mm, the DFN TVS D7 0.05 mm with anode and cathode the same way round). That is agreement between two drawings, not with the part itself.

**Release files and the preview.** `--release` needs committed sources, and a preview can only be judged after an upload. So the sequence is: export, upload the files in `exports/` and go through the preview, commit, `--release`, then make the quote for the order from the release files. KiCad writes the creation time into every Gerber, so the release's Gerber archive is never byte-identical to the export before it: for H.6 the 16 fabrication files differ in the time-stamp lines only, and the BOM and the CPL are byte-identical. The quote in the cart was made from the release files, and the four corrected parts were looked at again in the preview of those files.

## Rev H.4: second design review and what changed

The second review listed 15 numbered points against H.3: six on the board, three on the firmware, four on the server and app, two on the release process. Each was checked against the board files, the code and the manufacturers' datasheets before anything was changed. All 15 held. The full record (claim, check, verdict, change, commit) is the [audit log](../reviews/2026-12-12/AUDIT-LOG.md); this table covers what touches the board and its files.

| Point | Verdict | What H.4 does |
| --- | --- | --- |
| **01 Buck input capacitors** | **Confirmed.** C1 + C21 were 2 × 2.2 µF. TI's 400 kHz examples use 2 × 4.7 µF plus 220 nF | C1, C21 → **GRM32ER71H475KA88L** (4.7 µF / 50 V X7R, 1210, same pads). The TVS D3 clamps the input below 39 V, so 50 V parts are enough |
| **02 Buck output above its input on USB alone** | **Confirmed.** D10 held the difference to 0.2–0.35 V; TI's sentence allows none | D9 and D10 removed. **U15 (TPS2116)** connects the rail to the buck or to the USB regulator and blocks the other in both directions. The buck keeps its own output net, `BUCK_OUT` |
| **03 USB voltage budget** | **Confirmed.** 3.998 V − 0.550 V (D9) − 0.053 V (U10) = 3.395 V at the modem with every limit at its worst; the modem needs 3.4 V | No diode in the path. U14 → **3.88 V** (R44 30.9 kΩ). About 3.6 V at the modem at a 1 A peak. Firmware keeps the modem off on USB unless told otherwise, because a USB 2.0 port only has to give 0.5 A |
| **04 Stencil around the modem** | **Confirmed.** Measured in the H.3 board: 0.043 mm between the openings of U8 and C31, 0.093 mm at C40, 13 vias with copper inside U8's openings (9 with the hole inside), paste on the unfitted C40/C41 | See "Stencil" under [Numbers](#numbers) |
| **05 Stack-up for the antenna line** | **Confirmed.** The Gerber job file said 0.48 mm to the plane and 35 µm inner copper, because the board file had no stack-up | JLC04161H-7628 is written into the board file and checked by the build and the exporter |
| **06 SIM protection far from the socket** | **Confirmed.** 6.8–17.9 mm from J4 to U11, two vias each on data and reset, C36 5.6 mm from U11 | U11 and C36 moved to the socket contacts. See "SIM lines" |
| **07 USB presence against battery failure** | **Confirmed.** These notes planned to read a low 12 V value as "on USB" | The multiplexer's status output reaches GPIO3 through R52. See "Supply sense" |
| **08, 09 Shutdown time; Rev H firmware build** | **Confirmed** | Firmware. See [Firmware and server work](#firmware-and-server-work) |
| **14 Export succeeds when checks fail** | **Confirmed** | See [Regenerating](#regenerating) |
| **15 H.2 and H.3 files can be mixed in an order** | **Confirmed** | Revision in the order file names and a numbered release folder with hashes. See [Ordering](#ordering-at-jlcpcb) |

The review also corrected the USB handover test in the bench plan: it applied 12 V and expected the buck to take over at once, but the supervisor needs 12.68 V and then waits 12.7 s. The plan below is rewritten. The level shifter's behaviour during reset and GPIO3 in the modem's sleep modes stay as bench checks.

## Rev H.3: first design review and what changed

A reviewer went through the H.2 files and listed points A to H plus a set of smaller remarks. Each one was checked against the board files and the manufacturers' datasheets before anything was changed. "Confirmed" means the datasheet or the board files support the point; it does not mean a measurement.

| Point | Verdict | What H.3 does |
| --- | --- | --- |
| **A. SIM ESD array.** U11 (SMF05C) adds too much capacitance; SIM traces are long; U11 sits far from J4 | **Confirmed for the capacitance.** SMF05C: 80 pF typical, 130 pF maximum per line. SIMCom's *SIM7672X Series Hardware Design* V1.02 asks for a TVS of at most 15 pF (33 pF in V1.01) and SIM clock edges of at most 40 ns. Trace length: SIMCom says "as short as possible" and gives no number | U11 → **TPD4E001DCKR** (1.5 pF typical, same SC-70-6 pads, same nets, pin 6 unused). The traces and U11's position stayed in H.3 (H.4 moved them). C37–C39 stay 22 pF |
| **B. D9.** B5819WS in SOD-323 is thermally undersized and leaks when hot | **Confirmed for heat.** 0.85 A × about 0.47 V is 0.4 W in a package rated 250 mW at 400 °C/W. **Leakage: partly.** Any Schottky here leaks more when hot; R47 already sinks it | D9 → **DSK14** (40 V, 1 A, SOD-123FL, 100 °C/W typical, VF at most 0.55 V at 1 A). Its cathode has three vias into the 3.8 V plane |
| **C. C25.** 100 µF / 6.3 V tantalum on a rail of up to 4.2 V | **Confirmed.** Kyocera AVX's derating table for low-impedance rails pairs a 3.3 V rail with 6.3 V parts and a 5 V rail with 10 V parts | C25 → **TAJB107M010RNJ** (10 V, same case B) |
| **D. U14.** Poor thermal path, 1 µF 0402 output capacitor, little headroom for U7 on USB | **Partly.** The ground path from the exposed pad was thin, though not a single 0.25 mm track as stated, and TI forbids vias under this pad. A 1 µF 0402 at 4.1 V bias can fall below TI's 0.47 µF minimum. U7's headroom on USB is small but sufficient at the MCU's current | Ground bar of 0.7 mm from the pad with **three vias** beside it. C46 → **10 µF / 10 V 0603**. U7 unchanged |
| **E. Buck back-biased on USB alone.** | **Confirmed.** LMR36520 datasheet, section 8.3: "Do not allow the output voltage to exceed the input voltage, nor go below ground." H.2's notes had wrongly said no limit was found | **D10** (DSK16, 60 V, 1 A) from the 3.8 V rail to VPWR. Replaced by the multiplexer in H.4 |
| **F. Level shifter U9 (TXS0104E).** OE needs a pull-down; external pull-ups are not allowed; boot-strap hazard through GPIO8/GPIO2; use a TXU0204 | **OE: valid.** TI asks for OE to be held low through a resistor during power-up. **Pull-ups: not valid.** The ">50 kΩ" rule is for the TXB0104; the TXS0104E datasheet allows external pull-ups beside its internal 10 kΩ. **Boot hazard: marginal.** A normal boot needs only GPIO9 high. Entering download mode needs GPIO8 high, so flashing can fail if the modem happens to hold RI low at that moment; a retry cures it | **R48** (100 kΩ) from MODEM_1V8 to ground, so OE and VCCA are held at 0 V whenever the modem's 1.8 V output is off. No change of part: the TXU0204's fixed directions (two each way, in a different order) would need the RI and DTR pins reassigned |
| **G. Track widths.** USB_VBUS at 0.2 mm and outside the Power class; CAR_12V, CAR_FUSED, VPWR links and BULK_DAMPED at 0.3 mm | **Confirmed** from the board file | All drawn by hand in H.3. See "Input and USB copper" below |
| **H. Firmware.** GPIO18/19 start as USB-Serial-JTAG pads; GPIO3 must be read with the ADC | **Valid, no hardware change** | Written into [Firmware and server work](#firmware-and-server-work) |

Smaller remarks:

| Remark | Verdict | Action |
| --- | --- | --- |
| TP8 (CANL) has no silkscreen label | Confirmed. The 0.8 mm "CANH" text covered the only free spot | Both labels are now 0.7 mm and both are printed |
| D9's silkscreen runs into U14 | Not re-checked on H.2 | D9 has a new footprint and position in H.3; DRC reports no silkscreen overlap |
| Bottom silkscreen text runs over vias | Confirmed: 48 vias lie inside the text lines on the bottom. Cosmetic: the vias are plugged and covered by solder mask, so the text prints over them and stays readable | None. About half are ground vias that belong to parts on the top side; moving the rest would mean re-routing |
| J4 (SIM holder) is rated only from −20 °C | **Not confirmed.** GCT's SIM8060 specification (Rev B2) gives −40 to +85 °C | None |
| SW1/SW2 are rated −25 to +70 °C | Confirmed (Omron B3U). They are passive, pressed only on the bench, and already listed below | None |
| USB D+/D− lengths differ | True and harmless at full speed (12 Mbit/s) | None |
| `JLC_ROT_PART` must be re-verified | Agreed. Five parts changed | See "What I could not verify" |
| SIM lid clearance, button access, third mounting hole, panel rails | Notes for the enclosure and the order | See [Mechanical notes](#mechanical-notes) |
| BOM cost | Informational | H.3: 61 lines, 37 extended (H.2: 60 and 35). H.4: 62 and 38 |

## Decisions and why

| Decision | Reason | Alternative considered |
| --- | --- | --- |
| Keep the ESP32-C3 | The working firmware (CAN transport, command sequencer, battery logic, 48 host checks) is written for it. ESP-IDF already has PPP-over-UART, MQTT, TLS and OTA | A different MCU means rewriting and re-validating the part that works |
| ESP32-C3-MINI-1U-H4 | 13.2 × 12.5 mm against 18 × 14.3 mm for the WROOM-02U; no antenna keepout; 105 °C grade; in stock (2,259) | Bare ESP32-C3 chip: smaller, but adds crystal and RF parts for no benefit |
| SIM7670G-LNGV modem | LTE-only Cat 1 bis: works on an ordinary 4G SIM, no 2 A GSM bursts, 0.48 mA sleep, bands for Telenor/Telia/Ice including B20 and B28 | A7670G (same footprint, adds 2G, 3 mA sleep, 2 A peaks); Quectel EG915U/N (similar size, 2G); LTE-M modules (need an IoT SIM) |
| 3.8 V buck + 3.3 V LDO | The modem wants 3.4–4.2 V at up to 0.75 A; the MCU wants a quiet 3.3 V. One switcher, 0.5 V LDO headroom | Two switchers: more parts and a second noise source |
| Load switch on the modem rail | SIMCom asks for a way to cut modem power when it stops responding. TPS22918 adds soft start and output discharge | Rely on PWRKEY/RESET only |
| TXS0104E level shifter | Four signals, two each way, 1.8 V ↔ 3.3 V. Powered from the modem's 1.8 V so nothing back-feeds a powered-down modem. Strong enough to pull the ESP32 strap pull-ups low (TXB types are not) | Discrete transistors: SIMCom limits them to 115200 baud |
| Same DE-9 connector | Works with the cable already in the car | A smaller connector needs a new cable |
| Hinged nano-SIM holder (GCT SIM8060) | Official KiCad footprint, in JLCPCB stock | Push-pull holders in stock had no verified land pattern |
| Everything on the top side | One assembly pass | Two-sided assembly could shrink the board further at higher cost |
| 0402 for ordinary resistors and capacitors | Size. Parts on VPWR and the precision dividers stay 0603; timing capacitors stay 1206 X7R for low leakage | 0603 everywhere: about 5 mm more board length |
| No vias in pads | Avoids the filled/capped-via process that Rev G.5 needed | — |
| USB-C through a CH343P bridge (H.1) | Programming and logs with an ordinary USB cable, same UART0 pins and firmware. The bridge core is powered from the cable and only its I/O from the board, so it adds about 2 µA when unplugged. −40 to 85 °C | Native USB on the ESP32-C3: no extra chip, but GPIO18/19 are needed for the modem and a crashed or sleeping firmware drops the port. CP2102N: also suitable |
| Automatic reset (Q3, H.1) | The standard DTR/RTS pair used on Espressif dev boards, in one SOT-363. No button presses to flash | Buttons only |
| USB powers the whole board (H.2) | Setup and flashing on a desk with one cable. VBUS → regulator (U14) → the 3.8 V rail, so MCU and modem can both run. The fuse, D1 and the supervisor are not touched, so the low-battery cutoff stays independent. H.2 and H.3 joined the two sources with Schottky diodes; H.4 uses a multiplexer (below) | See the rejected options below |
| Not: VBUS into the buck input | — | The buck would have to be enabled past the supervisor on USB, and would then also run from a low battery whenever a cable is plugged in |
| Not: VBUS through a Schottky straight into the rail | — | About 4.6 V unregulated exceeds the modem's 4.2 V limit |
| Not: an ideal-diode chip in place of D9 (H.2) | — | Worked through on paper (LM66100 ahead of a 3.6 V regulator sitting directly on the rail). Switching off when the cable is pulled then depended on the regulator's setpoint staying a few tens of mV below the buck's across all tolerances. H.4's multiplexer has no such condition: it decides from the buck's output voltage alone |
| Bypass diode across the buck (D10, H.3; removed in H.4) | On USB alone the rail is powered and the buck's input is not. TI does not allow the output above the input: the current would run backwards through the high-side switch's body diode. A Schottky from output to input is the usual remedy: it carries that current instead and holds the difference to its own forward drop. One part, nothing added in series with the car supply | A series ideal-diode stage between the buck and the rail, or in the 12 V input: removes the back-feed completely, but puts a new active part in the path that works today, with its own failure modes and a setpoint to manage. D10 limits the excess to about 0.2–0.35 V; it does not make it zero. The second review did not accept that, and H.4 takes the series stage after all |
| Power multiplexer between the buck and the rail (U15, H.4) | TI's rule for the buck is met outright: on USB alone the buck's output and input are both at 0 V. The same part keeps car power out of the USB socket, removes the diode drop from the USB budget and tells the firmware which source is in use. Priority mode: the buck is used whenever its output is above about 3.1 V, so the choice does not depend on which source has the higher voltage | Two diodes (H.3): simpler, but the buck is back-fed and the USB path loses up to 0.55 V. Two ideal-diode chips: they pick the higher voltage, which ties the choice to the two setpoints. The price of U15: one active part in the car's supply path (40 mΩ, 1.3 µA) and a short dip of the rail at each change-over |
| Supply source and modem state on one ADC pin (H.4) | The firmware has to know that it is on USB, and every controller pin is used. The multiplexer's status output is added to the GPIO3 node through 470 kΩ, which gives four well-separated levels | A separate "USB present" input: needs a pin. Reading it from the 12 V measurement (the H.3 plan): a failing battery and a failed conversion look the same |
| SIMCom's paste openings kept at the modem (H.4) | SIMCom's land pattern asks for openings that reach 0.5 mm beyond the lands. The review asked for the stencil to be agreed, not for smaller openings. Vias and neighbouring parts were moved out of their way instead. One land (pin 4, RI) has an opening the size of its land, because its via has nowhere else to go | Land-size openings on all pads: less solder at every modem joint than its maker recommends |
| TPD4E001 on the SIM lines (U11, H.3) | 1.5 pF per line against SIMCom's 15 pF limit; drops onto the existing SC-70-6 pads with the same pin use; in JLCPCB stock | Discrete low-capacitance TVS diodes at J4, as in SIMCom's reference: three more parts and a re-route |
| Keep the TXS0104E, add R48 (H.3) | The part is right for open-drain-style, mixed-direction signals and its datasheet permits the pull-ups used here. R48 defines OE when the modem is off | TXU0204: push-pull and tidier at reset, but its channel directions are fixed in a different order, so RI and DTR would have to move |
| Power copper drawn by hand (H.3) | The autorouter treated the 12 V input and VBUS like signals. These paths are now written out in `route_rev_h.py`, and the router's own copper for those nets is dropped when its session is replayed | Asking the autorouter for wider tracks: it left connections open in the USB corner even at 0.2 mm |
| Solid pad-to-pour connections (H.1) | Lower resistance and inductance on ground and supply pads, better heat spreading, simpler copper. Everything is reflow-soldered, so spokes are not needed to make joints solderable | H.0: spokes on every pad joining a ground pour except the modules and the regulator |
| Spokes kept on 0402 ground pads and on the cable-socket pins (H.1) | A 0402 with one pad on a solid pour and the other on a thin track heats unevenly and can tombstone. The DE-9 pins are wave- or hand-soldered and touch up to four copper layers; H.0 joined them solidly to the inner planes, H.1 uses spokes there too | Solid everywhere: possible, at the cost of those two risks |
| Smaller buttons behind the cable socket (H.1) | The USB-C socket took the buttons' place, and they are now only a fallback | — |

## Numbers

**3.8 V rail.** `VOUT = 1.0 V × (1 + R1/R2) = 1.0 × (1 + 100k/35.7k) = 3.80 V` at the buck's output (`BUCK_OUT`); the rail behind the multiplexer is 40 mΩ × load lower, about 30 mV at a transmit peak. L1 = 10 µH (4.6 A saturation): ripple at 14 V in is `3.8 × (1 − 3.8/14) / (10 µH × 400 kHz) ≈ 0.69 A` peak-to-peak. TI's table gives 6.8 µH for 3.3 V and 10 µH for 5 V at 2 A. Output capacitance at the regulator is 3 × 22 µF; the modem adds 100 µF tantalum (10 V since H.3) + 2 × 22 µF + 1 µF + 100 nF + 33 pF + 10 pF behind the load switch (SIMCom asks for at least 100 µF in total).

**Modem inrush.** TPS22918 slew rate is `0.55 × CT + 30 µs/V` with CT in pF. CT = 4.7 nF gives 2.6 ms/V, so about 10 ms from 0 to 3.8 V. Charging roughly 145 µF at that rate draws about 0.06 A.

**Battery supervisor.** Unchanged from Rev G: `0.8 V × (1 + (680k ∥ 10.47M)/47k) = 11.67 V` falling, `0.816 V × (1 + 680k/(47k ∥ 10M)) = 12.68 V` rising, at VPWR (after D1). Rev G measured 11.66 V / 12.25 V on one board.

**ADC.** Unchanged: R7 = 1 MΩ, R8 = 47 kΩ in parallel with R26 = 100 kΩ gives a multiplier of 32.2766.

**Antenna line.** 0.36 mm wide, 0.3 mm gap to the top-layer ground, 0.21 mm above the layer-2 ground plane (JLC04161H-7628 stack-up, εr about 4.4). That is close to 50 Ω by the usual microstrip formulas; it is not an impedance-controlled order and the line is only 6 mm long. Since H.4 the board file carries that stack-up (35 µm copper, 0.2104 mm 7628 prepreg, 15.2 µm inner copper, 1.065 mm core, and the mirror image; 1.6062 mm in all), so the Gerber job file states the same 0.21 mm. H.3's job file said 0.48 mm, which is KiCad's default for a board without a stack-up. R38 (0 Ω, in series) and the unfitted C40 and C41 (to ground on either side of it) are the matching positions; C41, on the connector side, can take an ESD part instead.

**Parked current (estimate).** *Measured on 31 December 2026: about 6 mA at 13.5 V, online over LTE, with modem sleep not used by the firmware ([bench test](bench/README.md)).* Modem asleep on the network: 0.48 mA at 3.8 V typical. ESP32-C3 in light sleep with periodic CAN listening: well under 1 mA average at 3.3 V. Regulator, supervisor and dividers: about 0.1 mA at 12 V. Converted to the 12 V side that is roughly 1–2 mA, against 4–9 mA observed on the Wi-Fi board. This depends entirely on firmware using modem sleep (`AT+CSCLK=1` with DTR) and keeping the data connection quiet. H.4 adds to it: R48 (10 kΩ since H.4) takes 0.18 mA from the modem's 1.8 V output whenever that output is on, and the multiplexer with its divider takes about 0.03 mA at 3.8 V; together roughly 0.1 mA more on the 12 V side.

**USB power (H.4).** `V(U14) = 0.55 V × (1 + 30.9k/5.1k) = 3.88 V` (3.78–3.99 V with a 1 % reference and 1 % resistors). Nothing but resistance lies between the regulator and the modem now. At a 1 A peak: the 48 mm, 0.5 mm wide track from U14 to the multiplexer about 47 mΩ, U15 40 mΩ typical, the modem switch U10 71 mΩ, together about 0.16 V. That leaves about 3.6 V at the modem from the lowest regulator setting, against its 3.4–4.2 V range; the highest setting stays under 4.2 V. H.3: 4.11 V at the regulator and a diode, 3.395 V in the worst case. Regulation needs about 4.1 V on VBUS at 0.85 A. U14's current limit is at least 1.22 A; modem peak plus MCU is about 0.85 A, which is more than the 0.5 A a plain USB 2.0 port has to deliver, so the firmware leaves the modem off on USB by default. Heat in U14: `(5.0 − 3.88) V × I`, 0.34 W at 0.3 A and 0.95 W at 0.85 A (about +75 °C at 80 °C/W if it lasted; transmit peaks are short). C46 (10 µF / 10 V 0603) is U14's output capacitor, C48 (1 µF) sits at the multiplexer's input at the other end of the track. In the car with USB unplugged, U14 is unpowered and R47 (1 kΩ) holds VBUS at 0 V.

**Power multiplexer (U15, H.4).** TPS2116 in priority mode: MODE is tied to input 1 (`BUCK_OUT`) and PR1 sits on a divider from it. While PR1 is above the 1.0 V reference, input 1 feeds the rail; otherwise input 2 (`USB_REG`). `1.0 V × (1 + 100k/47k) = 3.13 V` at the buck's output, 2.84–3.42 V with the tolerances of the reference and the resistors, against a buck output of 3.80 V. The input that is not selected is blocked in both directions (0.15 µA at 105 °C by the datasheet). So:

- **USB alone:** the buck's output and VPWR stay at 0 V. H.3 held them one diode drop below the rail.
- **Car, with or without USB:** the buck feeds the rail, nothing is taken from USB and nothing reaches the USB socket.
- **Car supply cut off by the supervisor, no USB:** the rail is dead. D10's leakage into the dead rail (an H.3 concern) no longer exists.

The status pin is open-drain, pulled up to 3.3 V by R51: high on the car supply, low on USB. C49 (10 µF) is on the rail at the multiplexer.

**Change-over (calculated, not measured).** The multiplexer breaks before it makes, in about 8 µs by its datasheet. The dip comes from the threshold, not from that gap:

- *Car supply lost with USB connected.* The buck stops and its 66 µF discharge into the load. The rail follows until the buck's output reaches the threshold, then jumps to the USB level. From 3.8 V to 3.13 V at 50 mA that takes about 0.9 ms, of which 0.4 ms is below the modem's 3.4 V minimum.
- *Car supply arrives with USB connected.* The rail is at 3.88 V. When the starting buck passes the threshold, the rail is switched to it at about 3.1 V and rises with the buck's soft start to 3.8 V, again within about a millisecond.

At 3.1 V on the rail the 3.3 V regulator is out of regulation, so the MCU may see a brown-out reset; the modem may reset if it is on. With USB connected the firmware keeps the modem off by default. In the car without a USB cable none of this happens. A threshold nearer 3.8 V would make the dips shallower but would let ripple and load steps on the buck trigger a change-over; 3.13 V keeps 0.3 V between the worst-case threshold and the buck's output.

**Supply sense (GPIO3, H.4).** The node has R34 (100 kΩ) from the modem's 1.8 V output, R52 (470 kΩ) from the multiplexer's status pin (R51, 10 kΩ, to 3.3 V), and C33 (10 nF). R48 (10 kΩ) holds the 1.8 V output at ground while the modem is off. Nominal levels:

| | Modem off | Modem on |
| --- | ---: | ---: |
| USB supply (status low) | 0.00 V | 1.48 V |
| Car supply (status high) | 0.62 V | 2.06 V |

`3.3 V × 110k / (480k + 110k) = 0.62 V`; `1.8 V × 470k / 570k = 1.48 V`; both sources together give 2.06 V. The firmware's limits are 0.31, 1.05 and 1.77 V, at least 0.29 V from every level. The node's source impedance is up to 90 kΩ, which is why C33 is there. With the modem off, R52 lifts the modem's 1.8 V pin by 0.06 V through R34 and R48; that was the reason for lowering R48 from 100 kΩ.

**Stencil (H.4).** SIMCom's land pattern gives the modem's edge lands paste openings of 0.6 × 2.5 mm, 0.5 mm longer than the lands on the outside. In H.3 the autorouter had put vias in that strip and C31 stood 0.043 mm from an opening. H.4:

- no via hole is closer than 0.1 mm to any paste opening on the board (0.3 mm holes; the routing scripts keep a via's centre 0.25 mm away). Vias are ordered plugged, as before;
- at least 0.2 mm of stencil between the openings of two different parts. The narrowest is 0.213 mm between the modem and C44, then 0.223 mm at C28;
- C40 and C41, which are not fitted, have no openings;
- one exception: land 4 of the modem (RI) has an opening the size of its land, 2.0 × 0.6 mm, because the via of that net sits 0.47 mm in front of the land;
- ground land 2 of the modem has no via of its own; the top-layer pour joins it to its neighbours' vias.

`route_rev_h.stencil_findings()` measures all of this on the real opening shapes, and the exporter stops if it finds anything.

**SIM lines.** Per line in H.2: 80–130 pF (SMF05C) + 22 pF + trace. Since H.3: 1.5 pF (TPD4E001) + 22 pF + trace, behind the 22 Ω series resistors. In H.3 the array sat 6.8–17.9 mm of track from the holder's contacts, with two vias on data and on reset. In H.4 it sits directly above the contacts: clock and reset reach their clamp pins after 1.8 mm, data after 6.2 mm, the supply after 7.8 mm (it passes C36 first), all on the top layer with no via before the clamp. C36 (100 nF) is 1.3 mm from the array's supply pin, and the array's ground pin has a via beside it. This is SIMCom's reference circuit with an array in place of discrete diodes.

**Input and USB copper (H.3, unchanged in H.4).** Measured in the board file. CAR_12V: 0.7 mm on both outer layers from cable pin 9 to the +12 V pad, 1.2 mm on to the fuse (H.2: 0.3 mm). CAR_FUSED: one 1.5 mm link, 3 mm long, fuse to D1 (H.2: 11 mm of 0.3 mm with two vias); CAN_TX now passes under it on the bottom layer. VPWR: D1's cathode joins the TVS and the damping resistor in copper 0.9–1.2 mm wide and reaches the plane through four more vias. BULK_DAMPED: 0.8 mm. The TVS has two more ground vias. USB_VBUS: 0.5 mm on the top layer from the socket pads to the input capacitor and 0.4 mm into the regulator, with no via in that path (H.2: a 0.2 mm neck and two vias); the socket's two VBUS pad pairs are joined by a 0.3 mm link; the 0.2–0.25 mm pieces that remain go only to the bridge chip, the ESD array, the bleed resistor and the regulator's enable pin. USB_VBUS is in the Power net class (0.2 mm clearance).

**Input capacitors (H.4).** C1 and C21 are 4.7 µF / 50 V X7R in 1210. At 14 V bias such a part keeps roughly three quarters of its value, so about 7 µF is at the buck's input, plus C2 (220 nF) at the pins. H.3 had 2 × 2.2 µF / 100 V. The bulk capacitor C15 with R21 in series damps the input; it still holds several times the ceramic capacitance.

**3.8 V feed under the USB-C socket.** The socket's four shell stakes are plated slots through all layers, so the 3.8 V plane on layer 3 narrows to a 1.5 mm band, about 13 mm long, between the front and rear stakes on its way to the modem switch. At 0.5 oz that is roughly 10 mΩ, under 10 mV at the 0.75 A transmit peak. A rule area forbids vias in the band, so nothing can cut it.

**Transmit peak.** 0.75 A at 3.8 V is about 0.27 A at 12 V. The 1 A fuse and SS210 diode have ample margin.

## What I could not verify

- **Footprints drawn from datasheets.** The SIM7670G land pattern (124 pads, two via keepouts, stencil apertures) follows figures 2, 4 and 5 of SIMCom's *SIM7672X Series Hardware Design V1.02*; the pin numbers match LILYGO's SIM7670G reference schematic. Since H.6 its pads are compared with JLCPCB's own footprint and lie within 0.01 mm of them. The ESP32-C3-MINI-1U pads are identical to KiCad's ESP32-C6-MINI-1 footprint and match Espressif's figure 11-2; only the outline is mine. The DE-9 pad pattern is the proven Rev G one; the body outline follows the CONNFLY drawing. The DFN1610 TVS (D7) pad 1 is taken to be the cathode; JLCPCB's library has it the same way round.
- **USB power path and the multiplexer.** All of it is from datasheets and arithmetic: the rail voltage on USB, the threshold, the blocking of the unused input, the depth and length of the change-over dips, and whether the MCU or the modem rides through them. The polarity of the status pin (high on the car supply) is read from the datasheet's description of priority mode and has to be confirmed on the first board, together with the four GPIO3 levels. The hot-plug damper (R46/C47) is sized by rule of thumb. Whether a given USB port holds up during modem transmit peaks depends on the port.
- **Stencil and stack-up.** The rules above are checked in the files. JLCPCB has not been asked whether it accepts a 0.213 mm web and the 0.5 mm over-print at the modem, and the order is not impedance-controlled.
- **USB parts.** The CH343P uses KiCad's generic 3 × 3 mm QFN-16 land pattern and the USB-C socket uses KiCad's footprint for the HRO TYPE-C-31-M-12; since H.6 both are compared with JLCPCB's own and their pads agree within 0.01 mm (the socket after its origin was corrected). The socket has four 0.6 mm plated slots, which JLCPCB's review may comment on. The pinout of the Changjing UMH3N was checked against its datasheet. Reset timing with `esptool` and the 1 µF on EN is the usual dev-board arrangement but is untested here. The buttons (Omron B3U) are rated −25 to 70 °C and the socket −30 to 80 °C, below the other parts.
- **3D bodies.** The modem, MCU module, SIM holder and buttons use plain boxes from `Leafy.3dshapes/`; they are for renders, not for final enclosure clearances. The DE-9 model is KiCad's generic one.
- **SIM interface.** The TPD4E001's capacitance and SIMCom's limits are datasheet figures. The clock edges at the holder have not been measured, and the SIMCom document is the SIM7672X series guide that module makers ship for the SIM7670G; I found none that names the SIM7670G itself.
- **JLCPCB placement.** The CPL applies +270° to the SOT-23 family, SOT-363, SOIC-8, TSSOP-14, QFN-16, WSON-6, the DDA regulator and the DYY supervisor, per-part angle corrections where JLCPCB draws a catalogue part at another zero angle (`JLC_ROT_PART`), and since H.6 per-part origin corrections (`JLC_ORIGIN_PART`); see the H.6 section above. All 117 lines fit JLCPCB's footprints in `verify_jlc_placement.py`, and the four corrected parts were looked at in JLCPCB's preview. Not verified: that JLCPCB's footprint and its drawing match the real part and the way it comes off the reel. Only the left half of the board was gone through part by part in a preview (H.5); on the modem side J2, J5, C25, D8 and Q2 were looked at and the rest rests on the checker. JLCPCB's own placement review after payment is the remaining check, and the order is set to wait for a manual answer to it. JLCPCB redraws library footprints now and then: run the checker again before any new upload.
- **RF.** No matching has been done. C40/C41 are unfitted positions (without paste since H.4) and R38 is 0 Ω.
- **Thermal.** U1 has six ground vias beside its pad and a solid pour instead of vias in the pad. At under 0.4 W peak that should be comfortable, but it is untested.
- **Modem I/O behaviour at reset.** GPIO18 floats and GPIO19 is pulled up while the ESP32 is in reset. The circuit is arranged so that this leaves PWRKEY released and modem power on. That reading of the ESP32-C3 reset state should be confirmed on the first board before trusting it.

## Bench plan for the first board

**Done on 31 December 2026, with a multimeter: most of steps 2–6 and part of 7.** The results are in [bench/README.md](bench/README.md). The oscilloscope steps and the CAN tests remain.

There is no test pad on the buck's own output or on the USB regulator's output. Probe `BUCK_OUT` at C5–C7 or L1, and `USB_REG` at C46 or C48. TP3 is VPWR (after D1), TP5 the 3.8 V rail behind the multiplexer, TP4 3.3 V, TP6 the switched modem supply. The GPIO3 node can be probed at C33.

1. Visual check of U8, U2, J4, U15, U11 and C25 orientation and the DE-9 fit, and that J5, J4, J2 and U11 sit squarely on their pads (their placement lines were corrected in H.6). Measure for shorts on VPWR, 3V8, 3V3 and VBAT_MODEM (test pads).
2. **Car supply alone, cold start.** Current-limited 13.5–14 V on TP2 (+) and TP1 (GND). The supervisor may hold the buck off for its 12.7 s recovery delay first; note the time. Then expect 3.80 V on `BUCK_OUT` and a few millivolts less on TP5, 3.3 V on TP4, and 0.62 V at C33 with the modem off. VBUS at the USB socket (C45) must read 0 V.
3. Sweep the input down and up: cutoff and restart at TP3 should match Rev G (about 11.7 V and 12.2–12.7 V). Then two separate starts, as the review asks: from 0 V straight to 12.0 V the buck must stay off (the restart level is 12.68 V); started at 13.5 V and lowered to 12.0 V it must keep running.
4. **USB alone.** Disconnect 12 V and plug in USB-C (a current-limited or metered port for the first try). Expect 3.78–3.99 V on TP5, 3.3 V on TP4, a serial port on the computer, and **0 V on both TP3 and `BUCK_OUT`**: more than a few tens of millivolts there means the multiplexer is not blocking. C33 should read 0 V and the status should say `supplySource: usb`; Heat on must be refused with `usb_power`. With 10 kΩ from cable pin 9 to ground the pin should read 0 V. `pio run -e leaf_rev_h -t upload` should reset and flash without touching the buttons; if not, hold BOOT and tap RESET.
5. **Car supply arrives with USB connected** (the corrected handover test). With USB still in, apply current-limited 13.5–14 V. Check that TP3 is above 12.68 V after D1. Wait through the 12.7 s recovery delay and confirm on `BUCK_OUT` that the buck has started. Scope TP5 and `BUCK_OUT` over the change-over: expect a dip to about 3.1 V for about a millisecond. Note whether the MCU restarts (reset reason in the log). Afterwards the USB current should fall to what the bridge chip and the idle regulator take, C33 should read 0.62 V and the status `car`. Check the ADC's 12 V reading against a meter.
6. **USB unplugged with the car supply on.** The board must keep running with no dip on TP5, and VBUS at the socket must fall to 0 V. The 12 V input current should be what it was in step 2.
7. **Car supply lost with USB connected.** Plug USB in again, then (a) lower the input slowly through the cutoff and (b) pull the 12 V plug. Scope TP5, TP3 and `BUCK_OUT` each time: the rail should fall to the threshold (2.84–3.42 V) and jump to the USB level. Note whether the MCU and the modem ride through, and that the firmware reports `usb` afterwards. With heat requested (CAN writes locked or on a bench bus), the Off it owes must still go out.
8. **Car supply cut off without USB.** Lower the input below the cutoff and wait for the supervisor. TP5 must fall to 0 V and the input current to the supervisor's and the dividers' own, cold and warmed to about 60 °C.
9. Fit SIM and antenna. Pulse PWRKEY, watch the NET LED and C33: 2.06 V on the car supply with the modem on. Scope TP6 during network attach: it must stay above 3.4 V. Scope the SIM clock at J4 while the modem reads the card: rise and fall times should be under 40 ns.
10. Measure input current asleep, idle and transmitting. Then the modem on USB alone, with a build that allows it (`LEAF_LTE_ON_USB`) and a port rated for at least 1 A: C33 should read 1.48 V; watch TP6 and the modem's supply pins (55–57) during attach and weak-signal transmission, and U14's temperature.
11. Supply faults the firmware has to survive: a failed or missing ADC reading, brown-outs, and loss of either source with both connected. The list is in [firmware/leaf-heat/README.md](../../firmware/leaf-heat/README.md#not-verified-on-hardware).
12. Level shifter during reset and flashing: watch U9's outputs and GPIO8 while `esptool` connects with the modem on. If flashing fails with the modem holding RI low, switch the modem off first. Check the modem's 1.8 V output in each sleep mode before trusting GPIO3 there.
13. CAN tests exactly as for Rev G, receive-only first.

## Firmware and server work

Written and tested on a computer; never run on a board. `firmware/leaf-heat` has a Rev H build (`pio run -e leaf_rev_h`), and `server/` has a relay for a board that sits behind a mobile network. Build options, rules and the list of what is not verified are in [firmware/leaf-heat/README.md](../../firmware/leaf-heat/README.md) and [server/README.md](../../server/README.md). These parts of the firmware are the same as on Rev G: `control.hpp`, `telemetry.hpp`, CAN transport, the 12 V measurement, flashing over UART0.

What the hardware asks of the firmware:

- Modem: power enable (GPIO19), PWRKEY pulse (GPIO18), state from GPIO3, UART1 on GPIO6/10, sleep via DTR (GPIO2), wake via RI (GPIO8).
- Reachability. Mobile networks put the unit behind NAT, so the web page on the board cannot be opened from a phone. The board runs PPP over the modem UART and holds an outbound TLS connection to the relay, which the app talks to.
- Shutdown before the supervisor cuts power: while heat is requested the 12 V input is sampled ten times a second, and Off is sent after three readings below 11.95 V. The supervisor acts 1.27 s after 11.67 V. A sudden loss of 12 V is not covered: the board stores no energy for it.
- Supply source. **It is read from GPIO3 only, never guessed from a low 12 V reading.** (H.3's plan here was a "bench mode" that took any reading below the cutoff as USB power. A failing battery and a failed conversion read low too.) On USB, or when the level cannot be read, Heat on is refused; Off is never locked.
- GPIO18 and GPIO19 come out of reset as the chip's USB-Serial-JTAG pads, with the D+ pull-up on GPIO19 enabled. That pull-up is what keeps the modem rail on through a reset, as intended. Firmware must switch both pins from the USB function to plain GPIO before driving them, and the console must not be set to USB-Serial-JTAG in `sdkconfig`. Espressif lists a power-up glitch of about 50 µs on GPIO18: PWRKEY needs tens of milliseconds, so it has no effect.
- GPIO3 is an analogue input: four levels between 0 and 2.06 V (see "Supply sense"). 1.8 V is below the ESP32-C3's logic-high threshold, so a digital read was never valid.
- Flashing: download mode needs GPIO8 high while GPIO9 is low, and GPIO8 is the modem's RI line. If the modem pulls RI low at that instant (an incoming SMS or URC), `esptool` fails to connect; retry, or switch the modem off first.

## Ordering at JLCPCB

| Setting | Value |
| --- | --- |
| Layers / size / thickness | 4 / 89 × 42 mm / 1.6 mm |
| Stack-up | JLC04161H-7628 (standard) |
| Copper | 1 oz outer, 0.5 oz inner is acceptable (planes only) |
| Via covering | Tented if offered; JLCPCB no longer offers it for 4 layers, so Plugged (no extra cost). No filled or capped vias |
| Surface finish | ENIG preferred for the 0.5 mm-pitch supervisor and LGA modules; lead-free HASL is the minimum |
| Assembly | Standard PCBA, top side, all parts in `leafy-4g-rev-h6-BOM-JLCPCB.csv` |
| Through-hole | J1 is through-hole and is in the BOM. J5 (USB-C) is surface-mount with four through-hole shell stakes |
| Not fitted | C40, C41 (no paste on their pads) |
| Stencil | From the paste layer as exported. Ask JLCPCB to confirm it: 0.213 mm narrowest web, openings 0.5 mm beyond the modem's lands |
| Confirm | Production file and parts placement: manual confirmation, with "Do not confirm automatically" ticked for both |

**The order is set up: Rev H.6, five assembled boards, in the cart since 12 December 2026 and not paid.** Files, hashes, settings, the itemised price (USD 376.31 before shipping and VAT), stock and the placement checks are in [ORDER-H6.md](ORDER-H6.md).

The files are the three in [releases/leafy-4g-rev-h6/](releases/leafy-4g-rev-h6/): `leafy-4g-rev-h6-gerbers.zip`, `leafy-4g-rev-h6-BOM-JLCPCB.csv` and `leafy-4g-rev-h6-CPL-JLCPCB.csv`. All three carry the revision in their name and are listed with their SHA-256 in `SHA256SUMS` and `manifest.json` beside them; a mixed upload shows up as a wrong name. Older Gerber archives (`rev-h0` to `rev-h5`) are kept in `exports/` for reference only. The H.4 and H.5 release folders must not be used for an order: their placement files have the four wrong lines.

Stock on 12 December 2026, with the H.5 parts: all 62 lines found, none short for five boards. The thinnest are the supervisor (33 pieces) and the SIM holder (162). Stock moves daily and parts are reserved only when the order is paid, so run `verify_jlc_bom.py` again on the day (with the system `python3`; KiCad's Python has no certificate store). It ends with an error when a line is short. 38 of the 62 BOM lines are "extended" parts. Parts alone come to USD 37.65 per board at single-unit catalogue prices (the modem is USD 14.64 of that).

Buy separately: an adhesive LTE antenna with U.FL plug (chosen: Taoglas FXUB63.07.0150C), a nano-SIM with a normal 4G data subscription, and a new enclosure.

If anything has to be uploaded again (a part goes out of stock before payment, or the design changes):

1. `verify_jlc_bom.py 5`, and exchange what is short in `design.py`.
2. Rebuild and export. The export runs `verify_jlc_placement.py` on the finished placement file and publishes nothing unless every line fits JLCPCB's footprint (since 28 December 2026; the service refuses a client that asks too fast, so a run can need repeating). A new catalogue part can need its own entry in `JLC_ROT_PART` or `JLC_ORIGIN_PART` even in the same package.
3. Upload the files from `exports/` and go through the placement preview with [PIN1-REFERENCE.csv](exports/PIN1-REFERENCE.csv): the changed parts first, then pin 1 or polarity on every IC, transistor, diode, LED, the tantalum C25 and the connectors, J5's four plated slots, and the assembly rails.
4. Commit, `export_rev_h.py --release`, and make the quote that goes into the cart from the release files, with the settings in ORDER-H6.md.

The first order of 19 November (H.2, two assembled boards, USD 350.24 with shipping and VAT, never paid) is recorded in [ORDER-H2.md](ORDER-H2.md).

## Mechanical notes

From the first review (of H.2); none of these changed the board. The second review repeats them for the new case: SIM lid, cable and buttons, panel rails.

- **SIM holder lid.** J4's contact tails face the middle of the board and its free end is at the board edge beside the cable socket. By GCT's drawing the lid slides towards the tails to unlock and then swings up about the hinge at that end. Estimated from the footprint outlines: only low parts (0402s, a TSSOP) lie behind the hinge, except the 7.7 mm bulk capacitor C15, which is about 3 mm behind the hinge line and overlaps the lid's width by 2 mm, so the lid can pass vertical by about 20° before it could touch. An enclosure must either leave that swing free above J4 or be opened to change the SIM. Check on the first board; the 3D model of J4 is a plain box. H.4 moved U11 (about 1 mm tall) and the SIM capacitors next to J4's contact tails; check the lid's swing over them too.
- **Buttons.** SW1/SW2 sit behind the cable socket and are hard to reach with the cable plugged in. They are a fallback since H.1: USB resets and flashes without them. Rated −25 to +70 °C.
- **Mounting.** Two 2.7 mm holes in the corners of the antenna-side long edge (H1, H2). On the other long edge the cable socket's screw locks can hold the board against the case wall. A third hole on that edge was suggested and not added: it needs a placement change near the SIM holder or the modem, which is better decided together with the enclosure.
- **Panel rails.** J1 overhangs one long edge by 8.2 mm and J5 the other by 1.3 mm, so the reviews asked for JLCPCB's assembly rails on the short edges. JLCPCB's production file of 13 December 2026 has a 14 mm rail along each long edge instead, because its assembly line needs a panel of 70 mm and the board is 42 mm wide. By the makers' drawings both connectors sit on the board surface and do not need the space a rail occupies, so this is judged acceptable; see "Production file" in ORDER-H6.md. Not checked on a real board.

## Regenerating

All commands use KiCad's Python from the repository root (`tools/KiCAD-MCP-Server/venv/bin/python3`) and KiCad 10.0.6.

```sh
python3 hardware/rev-h/make_footprints.py      # Leafy.pretty
PY=tools/KiCAD-MCP-Server/venv/bin/python3
$PY hardware/rev-h/build_rev_h.py sch board     # schematic, netlist, ERC, placed board; stops on any ERC violation or netlist difference
$PY hardware/rev-h/route_rev_h.py pre           # planes, power stage, antenna feed, USB corner, SIM cluster, plane vias
$PY hardware/rev-h/route_rev_h.py import        # replay the saved router session (exports/leafy-4g.ses)
$PY hardware/rev-h/route_rev_h.py finish        # ground pours, stitching
$PY hardware/rev-h/patch_route.py               # planned runs, then whatever is still open; stops if anything stays open
$PY hardware/rev-h/silk_rev_h.py                # labels and references
$PY hardware/rev-h/export_rev_h.py              # checks first; Gerbers, BOM, CPL, images only if all pass
$PY hardware/rev-h/export_rev_h.py --release    # the same, plus releases/leafy-4g-rev-h6/ (committed sources only)
python3 hardware/rev-h/verify_jlc_bom.py 5      # BOM against JLCPCB's catalogue for 5 assembled boards; error exit when a line is short
$PY hardware/rev-h/verify_jlc_placement.py      # every CPL line against JLCPCB's own footprint; error exit when one is flagged
```

The files in this directory were produced by exactly that sequence. `route_rev_h.py auto` instead of `import` runs a fresh pass of the local Freerouting 2.4.1 (analytics and API server switched off by the flags in the script; it checks online for a newer version when it starts, and no board data leaves the machine). Autorouter results differ between runs: for H.2 it took several attempts, and the area around the USB-C socket (VBUS feed, regulator, feedback divider, the modem power-enable line) is hand-routed in `route_rev_h.py` because the router kept leaving two to six connections open there. After any change, the native DRC is the authority.

H.3 and H.4 reuse the H.2 router session instead of routing again. `import` works on a copy of the session in which parts that moved get their new positions. It drops the router's copper on the nets that are now drawn by hand (`HAND_NETS`: the 12 V input, USB_VBUS and, since H.4, the SIM nets), moves one stretch of CAN_TX to the bottom layer where the wide fuse link crosses it (`HOPS`), and since H.4 removes every router via whose hole would be within 0.1 mm of a paste opening. `patch_route.py` then routes what is new or was opened: first the long runs listed in `PLANNED` (the USB regulator's output to the multiplexer, 48 mm at 0.5 mm, and the SIM nets under the modem), then the rest with a grid search that knows the paste openings. It trims dangling ends of its own tracks, never hand-made copper, and ends with an error if anything is still unconnected. The sequence is repeatable: a rebuild in a copy of this folder (with `../rev-g/Leaf.pretty` beside it, which `make_footprints.py` reads) gives the same tracks and vias. The hand routes are written against the session's copper, so a fresh `auto` pass would need them checked again.

**The exporter is the gate (H.4).** `export_rev_h.py` writes everything to a new temporary folder and runs the checks on reports made in that run: ERC, the exported netlist against `design.py`, DRC with zones refilled (errors, unconnected items, schematic parity, and any warning type that is not listed in `REVIEWED_WARNINGS`, which is empty), the stencil rules, the stack-up, every part's position against `design.py`, and the revision text on the board. A program that fails or a file that is missing also stops it. Only when everything passes are the files copied to `exports/`, with `manifest.json` (checks, source commit, SHA-256 of the order files). Otherwise it ends with an error and `exports/` is left as it was. In H.3 the exporter printed "NOT CLEAN" and still wrote the order files and returned success. `--release` additionally refuses to run with uncommitted changes in this directory and never overwrites an existing release folder.

`build_rev_h.py board` discards routing, and the saved session is only valid while placement and pre-routes are unchanged. Pad-to-pour connections are set in two places: per pad in `build_rev_h.py` and per zone in `route_rev_h.py`.

`design.py` holds every part, net, JLCPCB number and position. `verify_jlc_bom.py` checks the BOM against JLCPCB's public catalogue, and `verify_jlc_placement.py` the placement file against JLCPCB's footprints. Both send LCSC part numbers and nothing else.
