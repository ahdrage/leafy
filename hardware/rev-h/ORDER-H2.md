# Order Leafy 4G — Rev H.2

> **Superseded on 12 December 2026.** This file records the H.2 order as it was set up on 19 November. It was never paid. On 12 December the JLCPCB cart was empty (the entry was gone; nobody working on H.6 removed it), and it now holds Rev H.6, five assembled boards, recorded in [ORDER-H6.md](ORDER-H6.md). Since H.2 the board has been through two design reviews (H.3, H.4), three part exchanges for stock (H.5) and four corrected placement lines (H.6). The files, hashes, 60 lines / 110 placements and the price below are H.2's. The BOM and CPL were called `BOM-JLCPCB.csv` and `CPL-JLCPCB.csv` until H.3; those names are no longer written, so the two files named below exist only in git history.
>
> **Correction to the placement section below.** It says J2, J4 and J5 were checked in JLCPCB's preview. Their three CPL lines were in fact wrong in H.2 and stayed wrong until H.6: J5 sat 1.57 mm and J4 0.35 mm beside its pads, and J2 was a quarter turn off and 0.76 mm beside. They were found on 12 December by comparing every line with JLCPCB's own footprints ([verify_jlc_placement.py](verify_jlc_placement.py)).

**Status on 19 November 2026 (no longer current): saved in the owner's JLCPCB cart, not paid.** 5 PCBs, 2 of them fully assembled. Nothing has been manufactured or tested. Paying is the owner's step; then JLCPCB sends the production file and the parts placement for manual confirmation.

## Files uploaded

| Upload | File | SHA-256 at upload |
| --- | --- | --- |
| Gerbers | `exports/leafy-4g-rev-h2-gerbers.zip` | `28b51ada44ddeffcdb3fe1cf46fc42e43118fe2431d6963a89eb0cd5bf5e092c` |
| BOM | `exports/BOM-JLCPCB.csv` | `7924fd70942380428ff291e4500a139e8d2af5bca637d0f917a55b76afe7215d` |
| CPL | `exports/CPL-JLCPCB.csv` (before the rotation fix below) | `ac84adf73a34da43dbf1a2601a534a4c88bb033ea7fe4ff05c3886c21c683403` |

Seven rotations were then corrected by hand in JLCPCB's placement preview. The CPL in this directory has since been regenerated with the same corrections (see [Placement preview](#placement-preview)), so a fresh upload of the current CPL should not need them again.

JLCPCB detected a 4-layer board of 89 × 42 mm. It matched all 60 BOM lines to the exact LCSC numbers, all in stock, and confirmed 110 placements.

## Settings used

| Setting | Selection | Note |
| --- | --- | --- |
| Product | Standard PCB/PCBA, FR-4 | |
| Layers / size / thickness | 4 / 89 × 42 mm / 1.6 mm | |
| PCB quantity | 5 | |
| Colour / silk | Green / white | |
| Material | FR4 TG135 (default) | |
| Surface finish | ENIG, 1 U" | Preferred in the design notes for the 0.5 mm-pitch supervisor and the LGA modules |
| Copper | 1 oz outer, 0.5 oz inner | |
| Stack-up | Specified: JLC04161H-7628 | The antenna feed was sized for this stack-up |
| Impedance control | No requirement | |
| Via covering | **Plugged** | JLCPCB no longer offers Tented for 4-layer boards. No vias are in pads, so this is acceptable |
| Min via | 0.3 mm / 0.4–0.45 mm (default) | |
| Confirm production file | Yes | JLCPCB confirms automatically after 48 h if not answered (default left on) |
| Mark on PCB | Remove mark | |
| PCBA type / side / quantity | Standard / top / 2 | |
| Edge rails / fiducials | Added by JLCPCB | See [Open points](#open-points) |
| Confirm parts placement | Yes | Auto-confirms after 72 h if not answered (default left on) |
| Parts selection | By customer | |
| Advanced PCBA options | All default (no depanel, no function test, high-temp paste) | |
| Product description (customs) | Research/Education/DIY/Entertainment → Development Board, HS 847330 | |
| Build time | PCB 3–4 days, assembly 5–6 days | |

## Price shown

From JLCPCB's cart and checkout pages, 19 November 2026, shipping to Norway:

| Item | USD |
| --- | ---: |
| 5 PCBs | 26.35 |
| 2 Standard assemblies (components 83.27, feeder loading 91.45, setup 25.75, stencil 8.27, X-ray 6.60, rest small) | 224.09 |
| Merchandise | **250.44** |
| Shipping (checkout estimate; the cart estimated 26.97 for DHL Express) | 29.75 |
| VAT, 25 %, collected by JLCPCB at checkout | 70.05 |
| **Total** | **350.24** |

No customs duty was shown. The total excludes the antenna, SIM and enclosure.

## Placement preview

The design notes say every part must be checked in JLCPCB's preview. With the package rotations alone, seven parts sat 90° off their pads: the body lay across the pads and the pin-1 marker was on the wrong corner. They were rotated in the preview:

| Part | Package | CPL before | Fix in preview | CPL now |
| --- | --- | ---: | --- | ---: |
| D4 PESD2CAN | SOT-23 | 270° | 90° clockwise | 180° |
| Q1 MMUN2233L | SOT-23 | 270° | 90° clockwise | 180° |
| Q2 MMUN2233L | SOT-23 | 0° | 90° clockwise | 270° |
| Q3 UMH3N | SOT-363 | 270° | 90° clockwise | 180° |
| U11 SMF05C | SOT-363 | 270° | 90° clockwise | 180° |
| U10 TPS22918 | SOT-23-6 | 180° | 90° clockwise | 90° |
| U14 TLV75901P | WSON-6 | 270° | 90° anticlockwise | 0° |

The CPL values in the last column come from `JLC_ROT_PART` in [export_rev_h.py](export_rev_h.py) (JLC angles are anticlockwise). They follow from the preview edits but were not read back from JLCPCB.

After the fixes, pin 1 or polarity was checked against [PIN1-REFERENCE.csv](exports/PIN1-REFERENCE.csv) on every IC, transistor, diode, LED, polarised capacitor and connector: U1–U12, U14, Q1–Q3, D1, D4, D6–D9, C15, C25, J1, J2, J4 and J5. U4 and U7 were already correct with the package value. JLCPCB's own engineering check of the placement still follows, because manual confirmation was selected.

## Open points

- **Connectors past the board edge.** J1 (DE-9) overhangs the bottom long edge by 8.2 mm and J5 (USB-C) the top long edge by 1.3 mm. JLCPCB's form says the rails go "on the shorter sides" but also gives the panel as 89 × 70 mm, which would mean rails along the long edges. Check this in the production-file confirmation.
- **Thin stock.** On 19 November: modem 56, SIM holder 117, supervisor 172. JLCPCB reserves parts only when the order is paid.
- **Default terms box.** JLCPCB's assembly-terms checkbox was ticked by default and left as it was.

## Buy separately

- **LTE antenna:** Taoglas **FXUB63.07.0150C**. Flexible adhesive 96 × 21 mm antenna, 698–3000 MHz (Taoglas's datasheet gives 600–6000 MHz), 150 mm Ø1.37 mm coax, I-PEX MHF I (U.FL-compatible) plug for J2. Mouser Europe on 19 November: 1,815 in stock, EUR 6.86 each. Two are needed. Do not order FXUB63.54.0150C: it has an MHF 4L plug that does not fit J2. LCSC lists the U.FL version but had none in stock. Stick it inside the case lid or on plastic near the unit, away from metal; the 150 mm cable does not reach a windscreen.
- **Nano-SIM** with an ordinary 4G data subscription (LTE-M/NB-IoT-only SIMs do not work). The owner is ordering this separately.
- **Enclosure:** new design needed; the Rev G cases do not fit.
