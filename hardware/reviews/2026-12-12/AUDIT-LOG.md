# Audit of the Rev H.3 engineering review of 12 December 2026

The review is a six-page PDF, "Leafy 4G / Rev H.3, Engineering review", with 15 numbered points on the board, the firmware, the server and app, and the release process. It was written against the local H.3 files (base commit `be7617c`). The PDF itself is not in this repository.

This file records, for each point: what the review claims, how the claim was checked, the verdict, what was changed, in which commit, and what is still open. Everything was done on 12 December 2026 on branch `rev-h2-jlcpcb-order`. Nothing was pushed, ordered, deployed, flashed or tested on hardware while this was done. Commit hashes in this file refer to the private working repository; the public repository receives reviewed snapshots without that history.

**Result: all 15 points hold. 14 are fixed in the files; point 13 is a measurement that needs a board. The board is now Rev H.4.**

"Confirmed" below means the board files, the code or a data sheet support the claim. It never means a measurement: no H board exists.

## Summary

| # | Review point | Verdict | Fixed in | Still open |
| ---: | --- | --- | --- | --- |
| 01 | Buck input ceramics below TI's 4.7 µF | Confirmed | `f78bb51` | Input ripple and hot-plug ringing on the bench |
| 02 | Buck output above its input on USB alone | Confirmed | `f78bb51` | Scope the rail through both plug orders |
| 03 | USB budget ignores the modem switch; 3.395 V worst case | Confirmed | `f78bb51`, `11ef119` | Measure at the modem during transmit on USB |
| 04 | 0.040 mm stencil web at C31; vias under paste; paste on unfitted parts | Confirmed (measured 0.043 mm) | `f78bb51` | JLCPCB to confirm the stencil; one land has a smaller opening |
| 05 | Gerber job file states the wrong stack-up for the antenna line | Confirmed | `f78bb51` | Tuning with the real antenna and case |
| 06 | SIM lines reach the protector after 7–18 mm and two vias | Confirmed (same numbers measured) | `f78bb51` | SIM clock edges and ESD on the bench |
| 07 | Low 12 V reading taken as "on USB" | Confirmed | `f78bb51`, `11ef119`, `f90c4db` | Measure the four sense levels |
| 08 | No time for a real shutdown | Confirmed | `11ef119` | Sudden loss of 12 V is not covered by stored energy |
| 09 | No Rev H firmware build | Confirmed | `11ef119` | Never run on a board |
| 10 | On has no single expiry | Confirmed | `1652037` | Deploy server before firmware |
| 11 | Off unavailable while status is stale or busy | Confirmed | `1652037` | — |
| 12 | "Heating" shown for a request, an error or an unknown state | Confirmed | `1652037` | — |
| 13 | Parked consumption with the relay not measured | Confirmed; cannot be closed without a board | `1652037` (keep-alive, logging) | The measurement itself |
| 14 | Export succeeds when checks fail | Confirmed | `f78bb51`, `002cb95` | — |
| 15 | H.2 and H.3 files can be mixed in an order | Confirmed | `002cb95`, `a6e25cd`, the release commit | — (the cart holds the H.6 release since later the same day; see the last section) |

## Commits

| Commit | What |
| --- | --- |
| `fd61528` | Baseline: the H.3 state as reviewed, committed before any change |
| `1652037` | Points 10–13: server, firmware and app |
| `11ef119` | Points 07–09: firmware |
| `f78bb51` | Points 01–06 and the hardware part of 07: Rev H.4 board; build and patch router stop on errors |
| `002cb95` | Points 14–15: exporter, order file names, regenerated outputs |
| `f90c4db` | Point 07 follow-up: server and app pass on the new refusal reasons and supply status |
| `a6e25cd` | Documentation for H.4 and this log |
| `c73292f` | Patch router gives the same board on every run; exporter works in a copy without git; board and exports regenerated |
| the commit after `c73292f` | Release folder `hardware/rev-h/releases/leafy-4g-rev-h4/`, made from `c73292f` with no uncommitted changes; a second `--release` run is refused |

## Point by point

### 01 Buck input capacitors

- **Claim.** C1 and C21 are 2 × 2.2 µF. TI asks for at least 4.7 µF of ceramic plus 220 nF at the LMR36520's input.
- **Check.** `design.py` at `fd61528`: C1, C21 = GRM32ER72A225KA35L, 2.2 µF / 100 V, 1210. TI's data sheet table for 400 kHz designs lists 2 × 4.7 µF + 220 nF.
- **Verdict.** Confirmed. 4.4 µF nominal, about 3.4 µF at 14 V bias.
- **Change.** C1, C21 → GRM32ER71H475KA88L, 4.7 µF / 50 V X7R, same 1210 pads (JLCPCB C86052, in stock). About 3.5 µF each at 14 V. 50 V is enough because the TVS D3 clamps the input below 39 V. C2 (220 nF) stays. The damper C15/R21 still holds more than four times the ceramic capacitance.
- **Open.** Input ripple and ringing when the cable is plugged in live have to be looked at with a scope.

### 02 Buck output above its input on USB power

- **Claim.** On USB alone D10 holds the buck's output 0.20–0.35 V above its input. TI's data sheet forbids output above input.
- **Check.** The H.3 notes state the same 0.2–0.35 V themselves. LMR36520 data sheet section 8.3: "Do not allow the output voltage to exceed the input voltage".
- **Verdict.** Confirmed. H.3 reduced the difference; it did not remove it.
- **Change.** D9 and D10 are removed. U15, a TPS2116 power multiplexer in priority mode, connects the 3.8 V rail either to the buck or to the USB regulator:
  - the buck's inductor, output capacitors and feedback divider stay on their own net `BUCK_OUT`;
  - the buck is used while `BUCK_OUT` is above 3.13 V (R49 100 kΩ / R50 47 kΩ on the 1.0 V reference; 2.84–3.42 V with tolerances), the USB regulator otherwise;
  - the side that is not used is blocked in both directions, so on USB alone `BUCK_OUT` and the 12 V input stay at 0 V, and in the car nothing reaches the USB socket.
- **Open.** The change-over is not seamless. When the car supply goes away with USB plugged in, the rail follows the buck's output down to the threshold before USB takes over; when the car supply arrives, the rail drops to the buck's rising output at the threshold. Each dip is expected to last about a millisecond and reach roughly 3.1 V. The modem (minimum 3.4 V) may reset in that moment and the controller may restart; with USB plugged in the firmware keeps the modem off anyway. Scope TP5 and TP3 through both plug orders and through a supervisor shutdown, as the review asks.

### 03 USB supply budget at the modem

- **Claim.** The 3.45 V figure in the notes was taken before the modem switch U10. With every limit at its worst the modem sees 3.395 V, below its 3.4 V minimum. A USB 2.0 port only has to give 0.5 A.
- **Check.** The review's sum is correct for H.3: 3.998 V − 0.550 V (D9 at 1 A) − 0.053 V (U10) = 3.395 V.
- **Verdict.** Confirmed as a worst case on paper.
- **Change.** The diode is gone (point 02), which was the largest loss. U14 is set to 3.88 V (R44 30.9 kΩ; 3.78–3.99 V with 1 % parts), so the modem never sees more than its 4.2 V limit. At a 1 A peak the 48 mm, 0.5 mm wide track from U14 (about 47 mΩ), U15 (40 mΩ typical) and U10 (71 mΩ) lose about 0.16 V, plus the plane: about 3.6 V at the modem in the worst case. For the USB current: the firmware does not start the modem on USB power unless the build is told the port can feed it (`11ef119`).
- **Not done.** No measurement of what the USB source offers (CC pins): no controller pin is free for it.
- **Open.** Measure TP6 and the modem's supply pins during attach and weak-signal transmit, on 12 V and on USB.

### 04 Stencil around the modem

- **Claim.** 0.040 mm of stencil between C31 and the modem's openings; ten openings lie over via holes; paste on the unfitted C40/C41; C40 0.090 mm from an opening.
- **Check.** Measured in the H.3 board file with a script over the real paste shapes: 0.043 mm between U8 and C31, 0.093 mm at C40, 13 vias with copper inside U8's openings, 9 of them with the hole inside.
- **Verdict.** Confirmed.
- **Change.**
  - C29–C31 and D7 moved 0.25 mm, C26–C28 and C44 0.08 mm. The narrowest web between two parts is now 0.213 mm.
  - No via hole is closer than 0.1 mm to any paste opening. The routing scripts know the openings and keep vias out; vias the saved autorouter session had there are removed and reconnected elsewhere.
  - C40 and C41 use a footprint without paste.
  - SIMCom's recommended openings (0.6 × 2.5 mm, reaching 0.5 mm beyond the lands) are kept, with one exception: land 4 has an opening the size of its land, because the only place for its via is the 0.5 mm in front of it.
  - Ground land 2 of the modem has no via of its own outside the paste; it is joined to ground through the top-layer pour.
- **Open.** Ask JLCPCB to confirm the stencil (0.213 mm web, the 0.5 mm over-print at the modem) when the order is placed. Vias are ordered plugged, as before.

### 05 One stack-up for the antenna line

- **Claim.** The line is sized for 0.21 mm to the ground plane; the Gerber job file says 0.48 mm and 35 µm inner copper.
- **Check.** `leafy-4g-job.gbrjob` at `fd61528`: three dielectrics of 0.48 mm and 35 µm on all four layers. That is KiCad's default, because the board file had no stack-up.
- **Verdict.** Confirmed.
- **Change.** JLC04161H-7628 is written into the board file (35 µm / 0.2104 mm 7628, εr 4.4 / 15.2 µm / 1.065 mm core / 15.2 µm / 0.2104 mm / 35 µm, 1.6062 mm in all). The build checks it, the exporter refuses to run without it, and the exported job file now states 0.2104 mm. The matching positions were already there (R38 in series, C40 and C41 to ground); C41, on the connector side, is noted as the place for an ESD part if one is wanted.
- **Open.** The line is about 50 Ω by formula, and the order is not impedance-controlled. Tuning needs the real antenna in the real case.

### 06 SIM protection at the socket

- **Claim.** From J4 to U11: 17.9 mm (clock), 15.5 mm (data), 12.0 mm (reset), 6.8 mm (supply); data and reset pass two vias each; C36 is 5.6 mm from U11.
- **Check.** Traced in the H.3 board file with a script: 17.9, 15.5, 12.0 and 6.8 mm; two vias each on data and reset; C36 5.6 mm from the supply pin. The same numbers.
- **Verdict.** Confirmed.
- **Change.** U11 sits directly above the socket contacts. Every line reaches its clamp pin on the top layer before any via: clock 1.8 mm, reset 1.8 mm, data 6.2 mm, supply 7.8 mm (through C36 first). C36 is 1.3 mm from the supply pin. U11's ground pin has its own via beside it.
- **Open.** SIM clock rise and fall times at J4 (under 40 ns) and an ESD test.

### 07 USB presence and battery failure

- **Claim.** The planned bench mode treats any low 12 V reading as "on USB". A collapsing battery and a failed ADC conversion read low too.
- **Check.** `DESIGN-NOTES.md` (H.3) says exactly that; the firmware returned 0 for a failed conversion.
- **Verdict.** Confirmed.
- **Change.**
  - Board (`f78bb51`): the multiplexer's status output goes through R52 (470 kΩ) into the GPIO3 sense node. GPIO3 now reads four levels: 0.00 V (USB, modem off), 0.62 V (car, modem off), 1.48 V (USB, modem on), 2.06 V (car, modem on). No controller pin was free for a separate signal.
  - Firmware (`11ef119`): decodes the four levels with a filter; refuses heat on when on USB or when the source cannot be read; a failed conversion is "not valid", never a low voltage.
  - Server and app (`f90c4db`): pass on the reasons `usb_power`, `supply_unknown`, `bench_mode` and the supply status, with their own texts in the app.
- **Open.** Measure the four levels on the first board and test ADC faults, brown-outs and loss of either source with both connected.

### 08 Time for a real shutdown

- **Claim.** The supervisor can cut power 1.27 s after 11.67 V; firmware sampled once a second and waited 10 s; Off needs about 2.4 s.
- **Check.** Supervisor values in `design.py`; the timing in `main.cpp` and `control.hpp` before `11ef119`.
- **Verdict.** Confirmed.
- **Change (`11ef119`).** While heat is requested the 12 V input is sampled ten times a second and Off is sent after three readings below 11.95 V. A mark in flash survives a restart during heating; the status reports it and one Off is sent when 12 V is back.
- **Not done.** A sudden loss of 12 V still cuts power before Off can complete. Covering that needs stored energy on the board, which H.4 does not add.

### 09 Rev H firmware build

- **Claim.** No build for the H board: wrong console, GPIO18/19 not reclaimed, no modem code.
- **Verdict.** Confirmed.
- **Change (`11ef119`).** Environment `leaf_rev_h`: pin map, secondary console off, GPIO18/19 as plain pins, UART1 to the modem, a modem power and attach sequence, PPP. `pio run` without `-e` still builds Rev G.
- **Open.** It compiles; it has never run on a board. Flashing with RI low on GPIO8 and the level shifter's behaviour during reset are bench items. A unit whose private settings use a heat limit of 11.9 V (the tested Rev G unit does) needs a shutdown level below that before the Rev H build accepts the pair; the build says so. The private settings file was not read or changed in this work.

### 10–13 Remote commands

- **Claims.** On is checked for age once and can arrive late (10); Off is not offered in stale or busy states (11); the app shows "Varmer" for a request, an error or an unknown state (12); parked consumption with the relay is an estimate (13).
- **Check.** Read in `server/src`, `firmware/leaf-heat/src/main.cpp` and the iOS model; the late On was reproduced in a test with a controlled clock.
- **Verdict.** All four confirmed.
- **Change (`1652037`).** One 10 s expiry for On from the phone to the board; the board reports what became of each command and Off stays available; request, error and unknown are shown as such; the server keeps the board's connection open and the board logs TLS handshakes.
- **Open.** 13 is a measurement: log the current at 12 V for a day. Deploy the server before the firmware, because new firmware refuses a relayed On from an old server.

### 14 Export stops when a check fails

- **Claim.** The build ignored the netlist comparison; the exporter ignored failed programs, could read old reports, wrote the order files before printing its result, exited 0 on "NOT CLEAN" and left schematic parity out.
- **Check.** Read in `build_rev_h.py`, `patch_route.py` and `export_rev_h.py` at `fd61528`. All as described.
- **Verdict.** Confirmed.
- **Change.** `build_rev_h.py` and `patch_route.py` stop with a non-zero exit code (`f78bb51`). `export_rev_h.py` (`002cb95`) writes to a new staging folder, runs every check on reports made in that run, and copies to `exports/` only when all pass: ERC, netlist against `design.py`, DRC with zone refill (errors, unconnected, parity, and any warning type not listed as reviewed), stencil rules, stack-up, part positions, revision text on the board.
- **Evidence.** Eight copies of the board through the exporter: one untouched (passed, 29 files published) and seven broken on purpose (a track removed, a via moved to a paste opening, a part moved 0.05 mm, paste put on C40, the stack-up removed, a pad on the wrong net, the old revision text). All seven stopped and published nothing.

### 15 H.2 / H.3 mix-up

- **Claim.** README and cart refer to H.2; BOM and CPL have the same file names in every revision; a footprint and the Gerber zip were untracked; rotations for changed parts are assumptions.
- **Check.** All true at `be7617c`. The untracked files came into git with `fd61528`.
- **Verdict.** Confirmed.
- **Change.** The three order files carry the revision in their name (`002cb95`). `export_rev_h.py --release` writes them with a manifest and `SHA256SUMS` to `releases/leafy-4g-rev-h4/`, only from committed sources, and never over an existing release. The READMEs and the order notes describe H.4 and list what to check in JLCPCB's preview.
- **Open.** The JLCPCB cart still holds the H.2 upload. Replacing it, checking the preview and paying are the owner's steps.

### The two boxed remarks

- **"Correct the USB handover test".** The bench plan in `DESIGN-NOTES.md` now applies 13.5–14 V, checks TP3 above 12.68 V, waits out the 12.7 s recovery delay and confirms the buck runs before USB is unplugged, with a cold 12 V start as a separate test.
- **Level shifter during reset, R48, GPIO3 in sleep.** No hardware change. R48 is now 10 kΩ (it is part of the GPIO3 divider). The checks are in the bench plan.

## Checks run on the final files

| Check | Result |
| --- | --- |
| KiCad 10.0.6 ERC | 0 violations |
| Netlist against `design.py` | 0 differences |
| KiCad DRC, all severities, zones refilled | 0 errors, 0 warnings |
| Unconnected items | 0 |
| Schematic parity | 0 differences |
| Stencil rules (vias, unfitted parts, webs) | 0 findings; narrowest web 0.213 mm |
| Stack-up in the board file | JLC04161H-7628, 1.6062 mm |
| Full rebuild from `design.py` in one chain (build, route, patch, silk, export) | exit code 0, in the repository and in a copy outside it |
| Rebuilt board against the committed board (footprints, pads, tracks, vias) | identical after the fix below |
| KiCad ERC and DRC run by hand on the final board, all severities, with parity | 0 / 0 / 0 / 0 |
| Exporter on seven deliberately broken boards | 7 stops, nothing published |
| BOM against JLCPCB's catalogue (part numbers only are sent) | 62 lines found, part numbers match; **3 lines short of stock** |
| Firmware host tests | 108 checks pass |
| Server tests | 54 pass |
| iOS logic tests | 24 pass |

Board: 142 footprints, 117 placed parts, 62 BOM lines, 309 vias, 330 drill hits.

Stock on 12 December 2026, too low for two assembled boards plus JLCPCB's margin: SMBJ24CA (C83268) 2 pieces, TPS3760A012DYYR (C5218894) 1, C1206C106K4RACTU (C2174822) 7. None of the three is new in H.4.

## Found while checking the result

The last step was to rebuild the board from the committed sources in a copy outside the repository and compare it with the committed board. Two defects of my own turned up, and both are fixed:

1. **The rebuild was not repeatable.** One connection, 1.6 mm of MODEM_ON_SENSE beside R52, came out on the top layer in some runs and through an extra via in others. Cause: where a track ends on a via, KiCad's DRC names the top-layer track in some runs and the bottom-layer track in others when it reports the open connection, and the patch router took the layer from that name. It now accepts the copper on both layers at such a point. Six runs from the same starting board then gave the same board, and the board in the repository was regenerated: 309 vias instead of 310. Both versions passed every check.
2. **The exporter crashed in a copy that is not a git checkout** (as someone would have who receives the files as an archive). It now exports there with the source commit recorded as unknown; `--release` still requires git.

## Not verified

- Nothing electrical. No H board exists, so every voltage, current, temperature and timing above is from data sheets and arithmetic.
- JLCPCB's placement angles for the parts that are new or changed since the H.2 preview: U15 (new), U11, C25, C46, C1, C21. U15's and U11's angles are assumptions. (Checked later the same day: U11's was wrong and U15's right. See the last section.)
- The stencil and the stack-up have not been confirmed by JLCPCB.
- The firmware has not run on any board. The server and app changes are not deployed.
- The TPS2116's behaviour at the change-over is taken from its data sheet.
- The two firmware environments were compiled by a sub-agent in a scratch copy with template settings; that build was not repeated afterwards.

## Decisions someone should look at

1. **Power multiplexer instead of diodes (02).** It adds one active part in the car's supply path (40 mΩ, 1.3 µA) and the change-over dips described above.
2. **Four voltage levels on one ADC pin (07)** instead of a separate USB-present signal, because no pin is free.
3. **One modem land with a smaller paste opening (04)** and one ground land joined through the pour only.
4. **No stored energy for a sudden loss of 12 V (08)** and **no USB current detection (03).** Both are stated limits, handled in firmware as far as firmware can.

## After the audit: Rev H.5, Rev H.6 and the order

Later on 12 December 2026 the owner asked for the current files to be put in the JLCPCB cart, for stock to be checked and replacements found, and then decided on **five fully assembled boards**. Two more revisions came out of that. Neither changes the circuit, the copper or the position of a part on the board. The order itself is recorded in [ORDER-H6.md](../../rev-h/ORDER-H6.md).

| Commit | What |
| --- | --- |
| `fe6f56e` | Rev H.5: U5, D3 and C18/C19 exchanged for parts JLCPCB has for five boards; `verify_jlc_bom.py` takes the number of boards |
| `5c62723` | Release folder for H.5. **Not for ordering**: four of its placement lines are wrong |
| `0efa01d` | Rev H.6: placement lines of U11, J2, J5 and J4 corrected; `verify_jlc_placement.py` added |
| `3a9a61d` | Release folder `hardware/rev-h/releases/leafy-4g-rev-h6/`, made from `0efa01d` with no uncommitted changes |
| the commit after `3a9a61d` | Documents, the order record and this section |

**What was found.** JLCPCB's placement preview of the H.5 files showed the SIM protection U11 and the antenna socket J2 a quarter turn off their pads. Comparing every placement line with the footprint JLCPCB itself holds for the part found two more: the USB-C socket J5 was placed 1.57 mm and the SIM holder J4 0.35 mm from where its pads are, because JLCPCB's footprints for them have another origin than KiCad's. The lines for J5, J4 and J2 were the same in H.2, H.3 and H.4. The H.2 order record said these connectors had been checked in the preview; that check did not catch it.

| Check | Result |
| --- | --- |
| Stock for five boards with the H.4 parts | 3 lines short (1, 2 and 7 pieces) |
| Stock for five boards with the H.5 parts (`verify_jlc_bom.py 5`, last run just before the quote was saved) | 62 lines found, part numbers match, none short |
| Full rebuild and export for H.5 and for H.6 | ERC 0, netlist 0, DRC 0 errors and 0 warnings, 0 unconnected, parity 0, stencil 0, positions 0, stack-up present |
| H.5 board against H.4; H.6 board against H.5 (footprints, pads, tracks, vias, zones) | identical; H.5 differs in the revision text and three values, H.6 in the revision text |
| H.5 BOM against H.4; H.6 BOM against H.5 | three lines differ; identical |
| H.6 placement file against H.5 | four lines differ (U11, J2, J5, J4) |
| `verify_jlc_placement.py` on the H.5 placement file | 4 of 117 lines flagged |
| `verify_jlc_placement.py` on the H.6 placement file, export and release | 117 compared, 0 flagged |
| `shasum -c SHA256SUMS` in the H.6 release folder | all five files match |
| H.6 release Gerbers against the export made before the release | the 16 files differ in creation-time lines only |
| JLCPCB's BOM page on the release files | 62 of 62 lines matched and confirmed, none marked short; components USD 193.23 for five boards |
| JLCPCB's placement preview on the H.6 files | U11, J2, J5 and J4 on their pads; D8, C25 and Q2 the right way round |
| The cart entry read back after saving | 5 PCBs and 5 assemblies with the settings in ORDER-H6.md |

**What was done at JLCPCB**, in the owner's signed-in browser: three quotes were filled in (the H.5 files, the H.6 export files, the H.6 release files). Only the last was saved to the cart, which was empty before. Nothing was paid and checkout was not opened. No account setting was changed. JLCPCB's assembly-terms box was ticked by default and was left as it was. Both "Do not confirm automatically" boxes were ticked, so the order will wait for the owner's confirmation of the production file and of the parts placement.

**Still open after this:**

- The two confirmations after payment, and in the production file the question of where JLCPCB puts the assembly rails (two connectors overhang the long edges).
- The right half of the board was not gone through part by part in a preview; it rests on the pad comparison and on JLCPCB's placement review.
- The pad comparison shows that the placement file fits JLCPCB's footprints. It cannot show that a footprint in JLCPCB's library matches the real part.
- Everything under "Not verified" above that needs a board.
