# Order Leafy 4G — Rev H.6

**Status, 14 December 2026: ordered and paid by the owner on 13 December, and in production. Both of JLCPCB's confirmations are answered: the production file was checked against the release and confirmed on 13 December (see [Production file](#production-file-13-december)), the parts placement was checked and confirmed on 14 December (see [Parts placement](#parts-placement-14-december)).** 5 PCBs, all 5 fully assembled. Nothing has been tested. Nothing more is asked of the owner until the boards arrive.

This replaces the H.2 order of 19 November ([ORDER-H2.md](ORDER-H2.md)), which was never paid.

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

That is USD 75.26 per assembled board before shipping and tax. Shipping and Norwegian VAT are added at checkout. The total excludes the antenna, SIM and enclosure.

## Stock

`verify_jlc_bom.py 5` on 12 December 2026, just before the quote was saved: all 62 lines found with matching part numbers, none short for five boards. The thinnest lines:

| Part | LCSC | In stock | Needed |
| --- | --- | ---: | ---: |
| U5 supervisor TPS3760A012DYYRQ1 | C5218886 | 33 | 5 |
| J4 SIM holder | C2943124 | 162 | 5 |
| R22 680 kΩ 0.1 % | C326722 | 342 | 5 |
| C18, C19 10 µF 25 V | C2168111 | 496 | 10 |
| U8 modem SIM7670G-LNGV | C45935408 | 501 | 5 |

The script was run again on 13 December 2026 at 11:00: no problems, and the five lines above unchanged. JLCPCB's own BOM page matched all 62 lines to the same part numbers again, with nothing marked short.

JLCPCB reserves parts only when the order is paid. If payment happens on a later day, run the script once more.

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
- In JLCPCB's preview of the uploaded files: U11's leads lie on its pads with the pin-1 dot at the silkscreen triangle; J2's body is centred on the two ground pads with the signal lead on the signal pad; J5's contacts lie on the pad row and its shell legs in the four slots; J4's contacts lie on its pads. D8, C25 and Q2 show the right polarity or pin 1. In the H.5 preview the left half of the board had been gone through part by part (pin 1 or polarity on every polarised part there, among them the regulator U1, the supervisor U5 and the new multiplexer U15). The right half was gone through in the preview of 13 December (the same files, uploaded again): on U8, U9, U10, U12, U14, U4, Q1, Q2, Q3, U11 and J4 the pin-1 dot sits where [PIN1-REFERENCE.csv](releases/leafy-4g-rev-h6/PIN1-REFERENCE.csv) puts pin 1 and at the silkscreen mark, and D6, D7 and C25 show their cathode or positive end on the pad the reference names. With that, every polarised part on the board has been looked at in one of the previews.

The checker compares pad positions. It cannot see a part whose drawing in JLCPCB's library is wrong, or a reel loaded the wrong way round; JLCPCB's own placement review after payment is the check for that.

## Production file, 13 December

JLCPCB's production file for the PCB was downloaded from the order page on 13 December 2026 and compared with the release. It holds JLCPCB's copy of the uploaded files, its processed layers and its order parameters. On the owner's instruction it was then confirmed on the order page ("Yes, please proceed to production"), and the PCB line now reads "Production file Confirmed".

JLCPCB builds a panel of 89 × 70 mm: the board with a 14 mm rail along each long edge. Its note in the file says the assembly line needs 70 mm, so the 42 mm direction is padded with two 14 mm rails. The rails carry tooling holes, fiducials and a serial code, and join the board along V-cut lines.

| Check | Result |
| --- | --- |
| The uploaded files as JLCPCB holds them | All 16 are byte-identical to the release zip |
| Layer order | F_Cu → top, In1_Cu → layer 2, In2_Cu → layer 3, B_Cu → bottom |
| Parameters in the file | 4 layers, 1.6 mm, 1 oz outer and 0.5 oz inner copper, green, white silkscreen, ENIG, vias plugged, no customer code added |
| Board outline | 89 × 42 mm with 1.5 mm corners, as designed |
| Copper, top and bottom | The same copper islands as the design (277 and 114): none split, merged, added or removed. Apart from the pull-back at the long edges (below), edges differ by less than 0.12 mm |
| Copper, inner layers | Both planes intact. JLCPCB removed the pads that connect to nothing on their layer: 150 on layer 2 and 226 on layer 3, each around a single hole. Connections are unchanged |
| Copper to the board edge | 0.30 mm in the design. 0.40 mm along the two long edges in the production file (pulled back from the V-cut), 0.30 mm on the short edges |
| Holes | All 322 plated and 4 unplated holes at the same positions. Sizes with JLCPCB's allowance: vias 0.30 mm unchanged, 1.0 → 1.15 mm, 3.2 → 3.35 mm, 0.65 → 0.70 mm, 2.7 → 2.75 mm |
| Slots at J5 | All four at the same positions, 0.60 → 0.75 mm wide |
| Via plugging | All 309 vias are in JLCPCB's plug list |
| Solder mask | Every opening of the design is present (561 top, 31 bottom), up to 0.14 mm larger, none merged with a neighbour, none uncovering copper that the design keeps covered. JLCPCB added a thin opening along the board outline on both sides |
| Silkscreen | No difference thicker than 0.12 mm |

The layers were compared by drawing JLCPCB's and the release's Gerbers as bitmaps at 40 and 80 pixels per millimetre and subtracting them, with one-off scripts that are not kept in the repository. The stack-up is not stated in the production file; the paid order's detail page gives JLC04161H-7628.

**Rails under the two connectors.** The rails are on the long edges, under J1 and J5. The design notes had asked for the short edges. That is not available: the board is 42 mm wide and JLCPCB's line needs 70 mm. The rails are judged acceptable from the makers' drawings. CONNFLY's DS1037 drawing shows the front flange ending level with the seating plane, with only the pins and board locks below it. Korean Hroparts' TYPE-C-31-M-12 drawing shows a shell that sits on the board, with only its four legs below. Neither part needs the space a rail occupies. This is a reading of drawings, not a fit check, and the DS1037 drawing's general tolerances are ±0.25 to ±0.6 mm. JLCPCB fits J1 by hand.

**The boards arrive with the rails attached** (the paid order says "Depanel boards & edge rail before delivery: No"). Break each rail off downwards, away from the component side: J1's flange stands 1.6 mm outside the V-cut line, directly above the rail.

**"JLCJLCJLCJLC" stays on the back.** The silkscreen has that text as the place for JLCPCB's order number. The order says "Remove mark", so JLCPCB adds no number and the text is printed as it is. Cosmetic.

## Parts placement, 14 December

JLCPCB's engineer finished the parts placement on 14 December 2026 and asked for confirmation. The placement viewer on the order page was read, together with the placement data behind it (JLCPCB's record of the uploaded line and its engineer's line for every part). On the owner's instruction it was then confirmed in the viewer ("Yes, please proceed to production"); the viewer gives the result as completed, and the order page no longer asks for anything.

| Check | Result |
| --- | --- |
| Parts | 117 to assemble, none left out. 116 by SMT, J1 by wave soldering |
| Part numbers | All 117 are the LCSC numbers of the release BOM |
| The uploaded placement as JLCPCB holds it | All 117 lines identical to the release CPL |
| What the engineer changed | Four lines: U10 turned from 90° to 180°, U14 turned from 0° to 270°, J5 moved 0.127 mm towards the board edge, U1 moved 0.016 mm. The viewer marks U10 and U14 as revised |
| Pin 1, all parts | With the footprint JLCPCB's assembly tool uses for each part, at the engineer's position and angle, pad 1 lies within 0.35 mm of the pin 1 in [PIN1-REFERENCE.csv](releases/leafy-4g-rev-h6/PIN1-REFERENCE.csv) on 111 parts. The other six are accounted for: the LEDs D6 and D8 (JLCPCB numbers the anode 1; anode and cathode sit on the right pads), D3 and L1 (unpolarised, pads spaced a little differently), J5 and J4 (pads named differently; contact A1 and contact C1 sit on pin 1) |
| Pad by pad | [verify_jlc_placement.py](verify_jlc_placement.py) run on the engineer's lines: 107 of 109 fetched parts fit. It flags U10 and U14, as expected (next paragraph). Eight resistor lines (three part numbers) could not be fetched this time; they are unchanged from the upload, where they passed |
| In the viewer | On U10 and U14 the pin-1 dot sits at the silkscreen triangle. The whole board was looked over at a magnification where the dots can be read: the other ICs and the transistors show their dot at the corner the reference names, C15 and C25 their positive end and D1, D6, D7 and D8 their cathode on the pad it names. No part is drawn beside its pads |

**Why U10 and U14 were turned.** The checker uses the footprint EasyEDA publishes for an LCSC number. For five parts JLCPCB's assembly tool uses another footprint: U10, U14, Q3, L1 and C15. For Q3, L1 and C15 the two are drawn the same way round. For U10 and U14 the tool's footprint is drawn a quarter turn from the published one (pin 1 bottom-left, where the published ones have it bottom-right and top-left), so the same position of the part is a different angle: 90° becomes 180° for U10 and 0° becomes 270° for U14. The engineer's angles put pin 1 where the board has it; the uploaded angles would have done the same with the published footprints. Expect the same two revisions on a repeat order.

**J5.** The 0.127 mm (5 mil) move is towards the board edge. The socket locates itself by its two pegs and four shell legs in their holes, so the move does not change where it ends up.

## After payment

1. JLCPCB sends the **production file** (its own Gerber interpretation with rails and fiducials). Check the rails against the two overhanging connectors (first open point), the board outline, the four plated slots at J5 and the plugged vias, then confirm. Checked and confirmed on 13 December, see [Production file](#production-file-13-december).
2. JLCPCB sends the **parts placement** (a rendering of every part on the board). Look at J2, J5, J4 and U11 first, then pin 1 or polarity on every IC, transistor, diode, LED and the tantalum C25, against [PIN1-REFERENCE.csv](releases/leafy-4g-rev-h6/PIN1-REFERENCE.csv). Then confirm. Checked and confirmed on 14 December, see [Parts placement](#parts-placement-14-december).

The order was set up so that neither is confirmed automatically. JLCPCB's e-mail about the placement nevertheless said the order would go into production by itself if the placement was not answered within 72 hours; keep that in mind on a repeat order.

## Open points

- **Connectors past the board edge.** J1 (DE-9) overhangs one long edge by 8.2 mm and J5 (USB-C) the other by 1.3 mm. The production file puts a 14 mm rail along each long edge, under both. Judged acceptable from the connectors' drawings (see [Production file](#production-file-13-december)), but not checked on a real board: look at how J1 and J5 sit on the first board before breaking the rails off.
- **Stencil.** JLCPCB has not been asked whether it accepts the 0.213 mm narrowest web and the paste openings that reach 0.5 mm beyond the modem's lands. No remark was entered in the order.
- **Default terms box.** JLCPCB's assembly-terms checkbox was ticked by default and left as it was, as for H.2.
- **Do not upload the H.5 or H.4 release.** Both have the four wrong placement lines.

## Buy separately

Unchanged from [ORDER-H2.md](ORDER-H2.md#buy-separately), but for five boards: five LTE antennas (Taoglas FXUB63.07.0150C), five nano-SIMs with an ordinary 4G data subscription, and a new enclosure.
