# Leafy Wi-Fi — start here

The first version, and the one in use in the car: a 100 × 100 mm board on the home Wi-Fi, with a web page of its own.

**Status, December 2026: works in the car.** Heat on and off have been confirmed from the web page and from the iPhone app. The automatic Off after 15 minutes and long-term reliability are not fully tested. See [validation status](../docs/VALIDATION.md) and the [firmware README](../firmware/leaf-heat/README.md).

This page is a guide to the files. They stay in their own folders because the firmware, server and app are shared with the [4G version](../4g/README.md).

| Part | Where |
| --- | --- |
| Board, Rev G.5 | [hardware/rev-g](../hardware/rev-g/README.md): KiCad files, [schematic](../hardware/rev-g/exports/schematic.pdf) |
| Order and assembly | [Order guide](../hardware/rev-g/ORDER-G5.md), [parts and costs](../docs/PARTS-AND-COSTS.md), [hand assembly](../hardware/rev-g/HAND-ASSEMBLY.md): six parts are fitted at the factory, 49 are soldered by hand |
| Build, step by step | [Build guide](../docs/BUILD-GUIDE.md) |
| How it works | [Overview](../docs/OVERVIEW.md) |
| Case | [enclosure/rev-g-v3](../enclosure/rev-g-v3/README.md), and the earlier [v2](../enclosure/rev-g-v2/README.md) |
| Firmware | [firmware/leaf-heat](../firmware/leaf-heat/README.md), build `leaf_rev_g` (the default) |
| Server (optional) | [server](../server/README.md): on the home network, or in relay mode for use away from home |
| iPhone app and widget (optional) | [ios](../ios/README.md) |
| Test records | [15 November](../docs/COMMISSIONING-2026-11-15.md), [16 November](../docs/WEBSITE-BATTERY-2026-11-16.md) |

Older boards (Rev A to F) and cases are kept as history in `hardware/` and `enclosure/`. Do not order from them.
