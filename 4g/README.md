# Leafy 4G — start here

The new version: a smaller board with a mobile data modem. It reaches the car wherever there is 4G coverage, through a small server, and is used from the iPhone app.

**Status, 31 December 2026: works on the bench, not yet tried in a car.** The first of five assembled boards runs on 12 V and on USB, and reports over LTE. CAN and heating are untested on this board. See the [bench results](../hardware/rev-h/bench/README.md).

This page is a guide to the files. They stay in their own folders because the firmware, server and app are shared with the [Wi-Fi version](../wifi/README.md).

| Part | Where |
| --- | --- |
| Board, Rev H.6 | [hardware/rev-h](../hardware/rev-h/README.md): KiCad files, circuit, pin map |
| Files for ordering | [releases/leafy-4g-rev-h6](../hardware/rev-h/releases/leafy-4g-rev-h6/) and the [order record](../hardware/rev-h/ORDER-H6.md). Fully assembled at the factory, nothing to solder |
| Why it is built this way | [Design notes](../hardware/rev-h/DESIGN-NOTES.md), [review log](../hardware/reviews/2026-12-12/AUDIT-LOG.md), [fixes after the second review](../hardware/reviews/2026-12-12/REVIEW-2-FIXES.md) |
| Bench test, step by step | [hardware/rev-h/bench](../hardware/rev-h/bench/README.md) |
| Case | [enclosure/rev-h-v1](../enclosure/rev-h-v1/README.md): 108.8 × 51.5 × 26 mm, not yet printed |
| Firmware | [Rev H section](../firmware/leaf-heat/README.md#rev-h4-4g-board-supply-rules-shutdown-and-lte--12-december-2026), build `leaf_rev_h` |
| Server (required) | [server](../server/README.md#cloud-hosting-on-railway-relay-mode), relay mode |
| iPhone app and widget | [ios](../ios/README.md) |

You also need a nano-SIM with ordinary 4G data and no PIN, an LTE antenna with a U.FL plug, and the same Nissan cable as the Wi-Fi version.

**Build with `-e leaf_rev_h`.** Plain `pio run` builds for the Wi-Fi board. An image for one board must not be flashed to the other.
