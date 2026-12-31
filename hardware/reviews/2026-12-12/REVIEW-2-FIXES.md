# Second review of Rev H.6: what was fixed

The review is dated 12 December 2026 and read the repository at 953a352. Its ten points were confirmed the same day and put off until the order was placed. They were fixed on 28 December 2026. None of them changes the board or the order files.

| Point | Fault | Fix | Test |
| --- | --- | --- | --- |
| 01 | The Off owed after a restart, and its warning, were lost when a manual Off failed while the 12 V reading turned valid | The owed Off waits until no sequence runs | battery_task |
| 02 | On was decided on a 12 V reading up to a second old | New reading when the On is handled and again after the flash write; fast sampling starts at once. Rev H: the newest source reading must agree | battery_task, supply |
| 03 | Off was refused while an On waited on the server | The waiting On is withdrawn (`cancelled`), and only the Off goes out | server relay |
| 04 | A second stop trigger restarted a running Off | A running Off finishes. The timer and the low-voltage rule keep their own attempt | control, battery_task |
| 05 | The modem's supply was cut without asking when its state could not be read | It is asked first, then switched off with a pulse if it answers | modem |
| 06 | Dial and command deadlines were shorter than the module's own | 55 s and 6 s; `ATH` once, 55 s | modem |
| 07 | AT text was sent while PPP still owned the UART, if its end was never reported | The UART is taken back 15 s after the stop | ppp |
| 08 | App and widget did not show the uncertainty after a restart | Shown as uncertain, with Stop as the main button | iOS model |
| 09 | A repeated status report counted as new | The board builds a new report for each try; the server keeps the age of one it already has | ppp, server relay |
| 10 | The exporter did not check the finished placement file | It runs `verify_jlc_placement.py` and publishes nothing on a finding | tried by hand, below |

**Where this differs from the review.**

- 01: the heat mark is not tied to a completed Off alone. A mark for an On that was never sent must go too.
- 07: the PPP interface is not torn down, and there is a time limit. Waiting for a report that is lost would never end.
- 08: On is not blocked in the app while the state is uncertain. A new On is one of the two ways out of it, and the board applies its own checks. The supply source is still shown only as the reason for a refusal.
- 09: no boot identifier. The uptime in each report is enough to recognise a repeat.

**What ran on 28 December.** The main tests for 01 to 06 and for the server were first run against the old code, where they failed. The tests for 07, for the board side of 09 and for the app need code that did not exist before, so they have only run on the new code. After the fixes all host tests, 58 server tests and 26 app tests pass, and both firmware builds, the app and the widget compile.

- Bench board (USB power, CAN locked, separate test server): see the [bench table](../../../firmware/leaf-heat/README.md#first-bench-run-28-december-2026). With the board held in reset, an On followed by an Off gave `cancelled` for the On.
- Point 10: the exporter's own placement step reproduces the released H.6 file byte for byte, and all 117 lines fit JLCPCB's footprints. A quarter-turn error, a missing part and a part listed twice each stopped it. The full export was not run.

**Not tried on hardware:** 01, 02 and 04 (they need 12 V and CAN), and the fault cases in 05, 06 and 07. The board, server and app in use with the car have not been updated.
