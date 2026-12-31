# Leafy — DIY Climate Controller for Nissan Leaf

**Turn the heat in a Nissan Leaf on and off from a phone.** Leafy is a small ESP32-C3 board in the car. It requests climate operation over CAN; it does not carry or switch heater power. The intended profile is the **2013–2015 Leaf EV-CAN implementation**, subject to checking the actual vehicle and TCU configuration.

## Two versions

| | [**Leafy 4G**](4g/README.md) | [**Leafy Wi-Fi**](wifi/README.md) |
| --- | --- | --- |
| Start here | **[4g/](4g/README.md)** | **[wifi/](wifi/README.md)** |
| Board | Rev H.6, 89 × 42 mm | Rev G.5, 100 × 100 mm |
| Connection | Mobile data (4G), through a small server | Home Wi-Fi: its own web page, or the app |
| Needs a SIM | Yes | No |
| Soldering | None, fully assembled at the factory | 49 parts by hand |
| Status, 31 December 2026 | Works on the bench on 12 V and USB, with data over 4G. **Not yet tried in a car** | **Works in the car.** Long-term reliability not fully tested |
| Firmware build | `leaf_rev_h` | `leaf_rev_g` (default) |

Firmware, server and iPhone app are shared; the two versions differ in the board, the case and the firmware build. CAN transmission is disabled in the public configuration template.

| 4G | Wi-Fi |
| --- | --- |
| ![Leafy 4G H.6 PCB render](hardware/rev-h/exports/leafy-4g-3d.png) | ![Leafy G.5 PCB render](hardware/rev-g/exports/leafy-g5-3d.png) |

## More documentation

| Goal | Documentation |
| --- | --- |
| Understand the project | [How it works](docs/OVERVIEW.md) |
| Build the Wi-Fi version | [Build guide](docs/BUILD-GUIDE.md) |
| Understand the decisions | [Development history](docs/DEVELOPMENT-HISTORY.md) |
| Inspect the Wi-Fi circuit | [G.5 design](hardware/rev-g/README.md), [schematic PDF](hardware/rev-g/exports/schematic.pdf), [KiCad project](hardware/rev-g/leaf-heat-v7.kicad_pro) |
| Buy components for the Wi-Fi version | [Parts and costs](docs/PARTS-AND-COSTS.md) |
| Order the Wi-Fi PCB / partial assembly | [G.5 order guide](hardware/rev-g/ORDER-G5.md) |
| Test the 4G board on the bench | [Bench test with pictures and results](hardware/rev-h/bench/README.md) |
| Build or test firmware | [Firmware instructions](firmware/leaf-heat/README.md) |
| Run the iPhone app / use the API | [iOS app and simulator setup](ios/README.md), [API server, hosted on Railway in relay mode](server/README.md#cloud-hosting-on-railway-relay-mode) |
| Print the case | 4G: [case v1](enclosure/rev-h-v1/README.md) (not yet printed). Wi-Fi: [slim v3 case](enclosure/rev-g-v3/README.md) and the [previous v2 case](enclosure/rev-g-v2/README.md) |
| Check the evidence | [Validation status](docs/VALIDATION.md) |

Wi-Fi version, website update of 16 November: [dashboard and BMS battery percentages, sample ages and Off-request countdown](docs/WEBSITE-BATTERY-2026-11-16.md). The owner has also reported successful Heat On without the charging cable; unplugged Off remains to be recorded. A native [iOS app](ios/README.md) has subsequently been built and exercised in the simulator against a fake car; physical iPhone/vehicle validation remains outstanding.

Earlier progress: [bench observations, firmware fixes and successful in-car On/Off test](docs/COMMISSIONING-2026-11-15.md). The tested unit omits D6, so it has 48 hand-fitted parts plus six factory-fitted parts; the full BOM still specifies 49 hand parts.

## Wi-Fi version: deliberately small scope

- **Heat on / Heat off** from a browser on the same home network.
- Optional local API bridge for an iOS app, with voltage and battery-SOC support. SOC reception is now demonstrated on the normal website; comparison, parked-current and new-image heater regression checks remain. The native app is simulator-tested; see [app setup and limits](ios/README.md).
- Wi-Fi only, external antenna, no SIM or subscription. The server is optional.
- One CAN channel and the specified Nissan OVMS cable pinout.
- A 100 × 100 mm, four-layer PCB with generous hand-solder spacing.
- Factory assembly of **U1/U2/U4/U5/U6/L1**; **49 other components per board** are hand-soldered and the antenna plugs in.
- Independent low-battery cutoff, input damping and protected power/CAN interfaces.

Normal operation keeps Wi-Fi associated and retries after outages. **Battery protection cuts the board's power when voltage is too low**, so it becomes unreachable until the supply recovers. Availability also depends on the router and signal. Before battery sampling was installed, the bench supply displayed roughly 4–9 mA during connected operation. Current must be remeasured with the new receive windows; average/peak, shutdown and router-loss current and long-term reliability remain unqualified.

The commands request the vehicle's climate function, not a particular heater element or temperature setpoint. The page reports requests, not independently verified heating.

## Thanks to OVMS

Leafy was inspired by the [Open Vehicle Monitoring System (OVMS)](https://www.openvehicles.com/). Its Leaf wake-up/climate sequence and dashboard/BMS percentage decoding are **derived from the OVMS Nissan Leaf implementation**, pinned to revision `85074a0ae7a983b308c6e2e081185492527ee073`.

Thank you to the OVMS authors and contributors for making this work available. The original MIT notice is retained in [OVMS-NOTICE.txt](firmware/leaf-heat/OVMS-NOTICE.txt). [Credits and provenance](CREDITS.md) explain the relationship and other sources. Leafy is an independent prototype, with no claimed OVMS or Nissan endorsement.

## Repository map

- `4g/` and `wifi/`: one entry page for each version, with links to everything that belongs to it.
- `hardware/rev-g/`: **Wi-Fi.** Current G.5 CAD, BOMs, manufacturing files, reviews and audit tools. The internal filename `leaf-heat-v7` is intentional.
- `hardware/rev-h/`: **4G.** Rev H.6 design files, checks, the numbered release for JLCPCB, and the [bench test](hardware/rev-h/bench/README.md) of the first of five assembled boards. CAN and the car are untested.
- `hardware/reviews/`: outside design reviews and what was done about each point.
- `firmware/leaf-heat/`: **shared.** ESP-IDF firmware, one build for each board, settings template, host tests and an isolated real-browser regression.
- `enclosure/rev-g-v3/`: **Wi-Fi.** Current case design for G.5 — 114 × 114 × 26 mm tray and cover, four hidden screws, generator, STLs and renders. Digital checks only; not yet printed.
- `enclosure/rev-h-v1/`: **4G.** Case for H.6 — 108.8 × 51.5 × 26 mm, same construction as the Rev G case v3. Digital checks only; not yet printed.
- `enclosure/rev-g-v2/`: **Wi-Fi.** Previous, larger case with Blender source, STLs, renders and G.5 compatibility. Its renders retain their G.3 artwork provenance.
- `server/` and `ios/`: **shared.** Authenticated API server for the home network or, in relay mode, for hosting behind HTTPS; OpenAPI specification, native SwiftUI app with a home-screen widget, Xcode project and simulator fixture. The hosted relay runs with the Wi-Fi board in the car, and a separate test server with the 4G board on the bench.
- `docs/`: project history, construction, costs, validation and publication notes.
- Earlier revisions and research: development history, **not current manufacturing instructions**. Always use matching files for one version.

The public snapshot excludes personal supplier records, credentials, configured firmware images, downloaded toolchains and unrelated projects. Originals remain local. See [publication scope](docs/PUBLICATION.md).

## Licences

See [LICENSE.md](LICENSE.md) for the project licence boundaries and retained third-party notices.
