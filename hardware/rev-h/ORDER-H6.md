# Order Leafy 4G — Rev H.6

**Status, 12 December 2026: saved in the owner's JLCPCB cart, not paid.** 5 PCBs, all 5 fully assembled. Nothing has been manufactured or tested. Paying is the owner's step. After payment JLCPCB sends the production file and the parts placement for confirmation, and **production does not start until the owner has confirmed both by hand** (see [After payment](#after-payment)).

This replaces the H.2 order of 19 November ([ORDER-H2.md](ORDER-H2.md)), which was never paid. The cart was empty when the H.6 quote was saved: the H.2 entry was already gone, and the H.6 entry is the only one in it.

## Files uploaded

The three files of the release [releases/leafy-4g-rev-h6/](releases/leafy-4g-rev-h6/), made from commit `0efa01d` of the private working repository:

| Upload | File | SHA-256 |
| --- | --- | --- |
| Gerbers | `leafy-4g-rev-h6-gerbers.zip` | `4d18159f9718d1b8c2f09af57799f10c05486a3cbeccb8ec01a23b138eee1cca` |
| BOM | `leafy-4g-rev-h6-BOM-JLCPCB.csv` | `49e254b38b433bff57b33c46a2a5b62a36d365f5fa70f2f9aa56d91628b96bed` |
| CPL | `leafy-4g-rev-h6-CPL-JLCPCB.csv` | `8836dd953053747875997765f38713729a3120a9c59e80605f9b0ecbf21f51d3` |

Nothing was edited at JLCPCB after the upload: no rotation or position was changed in the preview, and no part was exchanged on the BOM page.

JLCPCB detected a 4-layer board of 89 × 42 mm and matched all 62 BOM lines to the exact LCSC numbers, with nothing marked short for five boards.

## Settings used

| Setting | Selection | Note |
| --- | --- | --- |
| Product | Standard PCB/PCBA, FR-4 | |
| Layers / size / thickness | 4 / 89 × 42 mm / 1.6 mm | |
| PCB quantity | 5 | |
| Colour / silk | Green / white | |
| Material | FR4 TG135 (default) | |
| Surface finish | ENIG, 1 U" | For the 0.5 mm-pitch supervisor and the LGA modules |
| Copper | 1 oz outer, 0.5 oz inner | |
| Stack-up | Specified: JLC04161H-7628 | The antenna feed was sized for this stack-up, and the board file names it |
| Impedance control | No requirement | |
| Via covering | Plugged | JLCPCB does not offer Tented for 4-layer boards. No vias are in pads |
| Via plating method | Not specified (default) | |
| Min via | 0.3 mm / 0.4–0.45 mm (default) | |
| Outline tolerance | ±0.2 mm (default) | |
| Electrical test | Flying probe, fully tested (default) | |
| Confirm production file | Yes, **"Do not confirm automatically" ticked** | JLCPCB's cart says: "Production will not start until we have your manual confirmation." H.2 had left automatic confirmation on |
| Mark on PCB | Remove mark | |
| PCBA type / side / quantity | Standard / top / **5** | |
| Edge rails / fiducials | Added by JLCPCB | See [Open points](#open-points) |
| Confirm parts placement | Yes, **"Do not confirm automatically" ticked** | |
| Parts selection | By customer | |
| Advanced PCBA options | All default (no depanel, no function test, no cleaning or coating, high-temperature paste, antistatic bubble film) | |
| Product description (customs) | Research/Education/DIY/Entertainment → Development Board, HS 847330 | As for H.2 |
| Build time | PCB 3 days, assembly 5–6 days | The faster assembly options were not chosen |

## Price shown

From JLCPCB's quote and cart pages, 12 December 2026:

| Item | USD |
| --- | ---: |
| 5 PCBs (board 8.00, ENIG 17.30, production-file confirmation 1.05) | 26.35 |
| 5 Standard assemblies | 349.96 |
| **Merchandise** | **376.31** |

The assembly line, as JLCPCB itemised it:

| Part of the assembly price | USD |
| --- | ---: |
| Components, 62 lines for five boards | 193.23 |
| Feeder loading | 94.55 |
| Setup | 25.75 |
| X-ray inspection | 16.50 |
| Stencil | 8.27 |
| SMT assembly | 6.18 |
| Hand soldering | 3.61 |
| Manual assembly | 0.91 |
| Packaging | 0.51 |
| Parts-placement confirmation | 0.45 |
| **Total** | **349.96** |

That is USD 75.26 per assembled board before shipping and tax. Shipping and Norwegian VAT are added at checkout, which was not opened. The quote form estimated USD 18.00 for DHL Express; for H.2 the checkout showed USD 29.75 shipping and 25 % VAT on top. The total excludes the antenna, SIM and enclosure.

Against the H.2 quote (two assembled boards, USD 250.44 merchandise): the PCB line is the same, and the assembly line is USD 125.87 higher, of which 109.96 is components.

## Stock

`verify_jlc_bom.py 5` on 12 December 2026, just before the quote was saved: all 62 lines found with matching part numbers, none short for five boards. The thinnest lines:

| Part | LCSC | In stock | Needed |
| --- | --- | ---: | ---: |
| U5 supervisor TPS3760A012DYYRQ1 | C5218886 | 33 | 5 |
| J4 SIM holder | C2943124 | 162 | 5 |
| R22 680 kΩ 0.1 % | C326722 | 342 | 5 |
| C18, C19 10 µF 25 V | C2168111 | 496 | 10 |
| U8 modem SIM7670G-LNGV | C45935408 | 501 | 5 |

JLCPCB reserves parts only when the order is paid. Run the script again on the day of payment.

## Placement

The H.5 files went through JLCPCB's placement preview first. Two parts sat a quarter turn off their pads (U11 and J2), and J5 sat visibly beside its pads. That led to a check that does not depend on reading a picture: [verify_jlc_placement.py](verify_jlc_placement.py) fetches the footprint JLCPCB holds for each LCSC number, puts it on the board where the CPL line says, and compares its pads with the pads of the KiCad board. It flagged four lines, and Rev H.6 is the H.5 board with those four lines corrected:

| Part | H.5 line (x, y, angle) | H.6 line | What was wrong |
| --- | --- | --- | --- |
| U11 TPD4E001 (C1973965) | 41.84, 17.25, 0° | 41.84, 17.25, **90°** | The angle carried over from the SMF05C it replaced was an assumption, and wrong |
| J2 U.FL socket (C88374) | 73.00, 35.75, 90° | 73.00, **34.988, 0°** | A quarter turn off, and JLCPCB's footprint has its origin 0.76 mm from KiCad's |
| J5 USB-C socket (C165948) | 59.20, 39.15, 180° | 59.20, **37.579**, 180° | JLCPCB's origin is 1.57 mm from KiCad's: the socket sat that far towards the board edge |
| J4 SIM holder (C2943124) | 41.20, 8.00, 0° | 41.20, **8.35**, 0° | JLCPCB's origin is 0.35 mm from KiCad's |

**The lines for J5, J4 and J2 had been the same since H.2.** The H.2 upload therefore carried the same errors (unless JLCPCB has redrawn those footprints since), and the note in ORDER-H2.md that J2, J4 and J5 were checked in the preview did not catch them. That order was never paid.

On the H.6 files:

- The checker compared all 117 placements with JLCPCB's footprints and flagged none. The largest distance between a library pad and its KiCad pad is 0.44 mm (D3, where the two SMB land patterns differ in size); the modem, the USB-C socket, the SIM holder and the U.FL socket fit within 0.01 mm. One line is off by less than the 0.20 mm limit and was left alone: the cable socket J1, 0.16 mm from its best fit. It is a through-hole part and its pins locate it in the holes.
- In JLCPCB's preview of the uploaded files: U11's leads lie on its pads with the pin-1 dot at the silkscreen triangle; J2's body is centred on the two ground pads with the signal lead on the signal pad; J5's contacts lie on the pad row and its shell legs in the four slots; J4's contacts lie on its pads. D8, C25 and Q2 show the right polarity or pin 1. In the H.5 preview the left half of the board had been gone through part by part (pin 1 or polarity on every polarised part there, among them the regulator U1, the supervisor U5 and the new multiplexer U15). The right half was not gone through part by part in either preview: apart from the parts named here it rests on the checker.

The checker compares pad positions. It cannot see a part whose drawing in JLCPCB's library is wrong, or a reel loaded the wrong way round; JLCPCB's own placement review after payment is the check for that.

## After payment

1. JLCPCB sends the **production file** (its own Gerber interpretation with rails and fiducials). Check the rails against the two overhanging connectors (first open point), the board outline, the four plated slots at J5 and the plugged vias, then confirm.
2. JLCPCB sends the **parts placement** (a rendering of every part on the board). Look at J2, J5, J4 and U11 first, then pin 1 or polarity on every IC, transistor, diode, LED and the tantalum C25, against [PIN1-REFERENCE.csv](releases/leafy-4g-rev-h6/PIN1-REFERENCE.csv). Then confirm.

Neither is confirmed automatically, so the order waits until both are answered.

## Open points

- **Connectors past the board edge.** J1 (DE-9) overhangs one long edge by 8.2 mm and J5 (USB-C) the other by 1.3 mm. JLCPCB's form says the rails go on the shorter sides, but the cart gives the panel as 89 × 70 mm, which would mean material added along the long edges. This is unchanged from H.2 and can only be settled in the production-file confirmation.
- **Stencil.** JLCPCB has not been asked whether it accepts the 0.213 mm narrowest web and the paste openings that reach 0.5 mm beyond the modem's lands. No remark was entered in the order.
- **Default terms box.** JLCPCB's assembly-terms checkbox was ticked by default and left as it was, as for H.2.
- **Do not upload the H.5 or H.4 release.** Both have the four wrong placement lines.

## Buy separately

Unchanged from [ORDER-H2.md](ORDER-H2.md#buy-separately), but for five boards: five LTE antennas (Taoglas FXUB63.07.0150C), five nano-SIMs with an ordinary 4G data subscription, and a new enclosure.
