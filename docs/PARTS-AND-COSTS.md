# Parts and prototype costs

Use exact MPNs and packages. Saved quantities can reconstruct a basket; stock and prices must be rechecked.

## Factory components

| Ref | Part | JLC code |
| --- | --- | --- |
| U1 | LMR36510ADDAR | C1858393 |
| U2 | ESP32-C3-WROOM-02U-N4 | C2926676 |
| U4 | USBLC6-2SC6 | C7519 |
| U5 | TPS3760A012DYYR | C5218894 |
| U6 | TMUX1511PWR | C2866750 |
| L1 | SRN6045TA-220M | C2044314 |

One of each is installed on each of two assembled boards. Larger procurement quantities may reflect minimum buys/attrition, not extra placements. These parts are not duplicated in the required Mouser hand-parts list.

## Hand-parts and equipment

- [Required two-board CSV](../hardware/rev-g/exports/MOUSER-TWO-BOARDS.csv): 27 hand-part product types plus antenna; 98 soldered parts and two antennas, **100 pieces total**.
- [Complete basket with supplies](../hardware/rev-g/exports/MOUSER-CART-WITH-SUPPLIES.csv): alternative complete import including spares/tools, not an additional list to add on top.
- [Extras breakdown](../hardware/rev-g/exports/MOUSER-CART-EXTRAS.csv).

The antenna is **Molex 1461530300**, flex type with 300 mm lead and matching MHF I / U.FL-class connector. Mount it outside the box on suitable plastic inside the car, away from metal. The entire lead includes the length routed within the case.

Also needed: correct Nissan OVMS cable, soldering iron, meter, current-limited bench supply, print material, four M2.5 × 12–16 mm screws and four M2.5 nuts for the [v3 case](../enclosure/rev-g-v3/README.md), and a small nylon cable tie per case. (The earlier v2 case instead used four nylon M2.5 × 8 mm screws/nuts for the PCB and four M3 × 10 mm screws/nuts for the lid.) The supplies basket includes 3.3 V UART cable, flux, tweezers, braid, solder wire, jumper wires and grabber leads.

## Rev H (4G draft)

Every part is factory-fitted; there is no hand-parts list. Rev H.6 has 62 BOM lines and 117 placements ([BOM](../hardware/rev-h/releases/leafy-4g-rev-h6/leafy-4g-rev-h6-BOM-JLCPCB.csv)); the parts for one board come to USD 37.65 at single-piece catalogue prices. The JLCPCB cart for H.6, set up on **12 December 2026** (not paid), showed:

| Item | USD |
| --- | ---: |
| Five PCBs, 4 layers, ENIG | 26.35 |
| Five complete Standard assemblies (components 193.23, feeder loading 94.55, setup 25.75, X-ray 16.50, stencil 8.27, rest small) | 349.96 |
| Merchandise | **376.31** |

Shipping and VAT are added at checkout, which was not opened; the quote form estimated USD 18.00 for DHL Express. That is USD 75.26 per assembled board before shipping and tax. Settings, stock and placement checks: [ORDER-H6.md](../hardware/rev-h/ORDER-H6.md).

Buy separately for five boards: five Taoglas **FXUB63.07.0150C** LTE flex antennas (U.FL-compatible, 150 mm cable, about EUR 6.86 each at Mouser on 19 November), five nano-SIMs and an enclosure.

The first Rev H cart, for H.2 (60 BOM lines, 110 placements, two assembled boards), was set up on **19 November 2026** and never paid. It showed:

| Item | USD |
| --- | ---: |
| Five PCBs, 4 layers, ENIG | 26.35 |
| Two complete Standard assemblies | 224.09 |
| Merchandise | **250.44** |
| Shipping to Norway | 29.75 |
| VAT collected at checkout | 70.05 |
| Total | **350.24** |

Settings of that order: [ORDER-H2.md](../hardware/rev-h/ORDER-H2.md).

## Historical costs

The G.5 order viewed on **25 September 2026** showed:

| Item | USD |
| --- | ---: |
| Five PCBs, specified filled/capped process | 76.50 |
| Two partial Standard assemblies, after displayed coupon | 53.95 |
| Rail removal | 2.32 |
| Merchandise | **132.77** |
| Shipping | 17.17 |
| Displayed duties/taxes | 37.03 |
| Total | **186.97** |

This buys **two partially assembled boards and three bare boards**, not complete devices. The earlier $185.45 view omitted the later rail-removal charge and its tax effect. The earlier $21.06 filling/plating estimate was a process surcharge, not a total quote.

The complete Mouser basket on **14 September 2026** showed 35 product lines, **NOK 1,318.08 merchandise**, with free shipping displayed. It included spares/workshop supplies; checkout tax was not verified in that record. A later saved basket check on 16 September showed NOK 1,305.08 for the same 35 product lines and free delivery, again without verified checkout tax. The owner later reported receiving the parts. This is neither today's price nor a verified final invoice.

Cable, print material, fasteners, bench equipment and currency conversion are not included in a combined kit price. Private receipts/account identifiers are omitted. Main savings came from Wi-Fi, UART, partial assembly and reducing the 150 × 150 mm trial board to 100 × 100 mm; the final exposed-pad process adds manufacturing cost.
