# Leafy G.5 enclosure v3 — slim two-part shell

A smaller, smoother case for the **Leafy G.5** board: a shallow tray that holds the board, and a one-piece cover that drops over it. Four screws from underneath close it. The only thing on top is the name: flush in black, or etched in if you print one colour.

**Status — 16 November 2026: digital design, not yet printed.** Every check below is a geometry check. Print the two small fit tests first.

![Closed case, front](previews/01-closed-front.png)

| | v2 | v3 |
| --- | --- | --- |
| Outside size | 124.8 × 129.4 × 39.6 mm | **114 × 114 × 26 mm** |
| Envelope volume | 640 cm³ | 338 cm³ (47 % less) |
| Printed plastic | 131 cm³ | 84 cm³ (35 % less) |
| Fasteners | 8 screws + 8 nuts, two sizes | **4 screws + 4 nuts, one size** |
| Visible from above | 4 screw heads, engraving, LED hole | the name only |

![v2 and v3 at the same scale](previews/09-size-next-to-v2.png)

More views: [rear with antenna lead](previews/02-closed-rear.png) · [open with board](previews/03-open-with-board.png) · [empty tray](previews/04-empty-tray.png) · [exploded](previews/05-exploded.png) · [underside](previews/06-underside.png) · [cover as printed](previews/07-cover-inside-as-printed.png) · [fit tests](previews/08-fit-test-pieces.png) · [side vent](previews/12-side-vent.png) · [name in black](previews/10-text-black-inlay.png) · [name etched, one colour](previews/11-text-etched-one-colour.png)

## What changed, and why

1. **The antenna no longer lives on the board.** v1 was made tall and long to keep plastic 15 mm away from the module's PCB antenna, and v2 kept those dimensions after G.3 moved to an external antenna. That constraint is gone, so the board now sits 5 mm above the floor instead of 16 mm, and the empty space behind it is removed.
2. **Nylon screws are no longer needed.** They were specified only because mounting hole H2 was inside the antenna clearance zone. Any M2.5 machine screw works now.
3. **One set of screws does both jobs.** Each screw passes up through the tray, through a board mounting hole, into a nut held in a cover post. That clamps the board between tray and cover.
4. **The board stays put with the cover off.** Commissioning needed many reflashes. The tray rim is only 1 mm above the board, so J3, BOOT, RESET and every test point are open, and eight ribs keep the board located.
5. **The cable hood stays outside.** A mated DB9 hood cannot come closer than the 4-40 screwlocks allow, so the port only needs to frame the D-shell and screwlocks: 33 mm wide instead of 42 mm. The connector flange sits hidden behind the wall.
6. **The coax tie slot works.** In v2 the slot ran into the rear wall, so a tie could not pass through. The new block has a slot parallel to the wall, open at both ends, and it is on the tray, so the cable is tied down before the cover goes on.
7. **Named Leafy, no LED hole.** The name is etched into the top. The working unit omits D6 and the firmware does not drive a status LED.
8. **Shaped for the printer.** Both large faces print on the bed. All edges start at 45° or steeper, and no part needs support.
9. **Hidden vents.** Along both sides the shadow line between cover and tray opens into a 1 mm slot. See [Ventilation](#ventilation).

## Ventilation

The board itself needs no cooling. The highest supply current recorded on the bench was 9 mA, about 0.1 W, which warms a closed case of this size by roughly 1 °C. That figure predates the battery-reading firmware and has not been remeasured. The heat that matters is a sun-heated car, and holes cannot lower that; the ASA material is what copes with it.

Vents are still worth having so that moisture can leave after cold, damp nights. They are built into the seam:

- On the left and right sides the 0.25 mm shadow gap opens to a slot 72 mm long and 1 mm high.
- Behind each slot the tray's tongue stays as a baffle, 0.8 mm taller than the slot. Air passes up and over it; there is no straight line into the case, so nothing can be seen and drips or dust cannot go straight in.
- The narrowest part of the path is 0.7 mm, giving about 100 mm² of free area. With the connector opening at the front, air can cross the board from three sides.

![Side vent](previews/12-side-vent.png)

To remove the vents, set `vents.sides` to an empty list in `parameters.json` and rebuild.

## Files

| File | Use |
| --- | --- |
| [print/leafy-g5-case-tray.stl](print/leafy-g5-case-tray.stl) | Tray. Print as supplied, floor down. |
| [print/leafy-g5-case-cover.stl](print/leafy-g5-case-cover.stl) | Cover with "Leafy" etched 0.6 mm into the top. Complete on its own. Print as supplied, top face down. |
| [print/leafy-g5-case-cover-text-inlay.stl](print/leafy-g5-case-cover-text-inlay.stl) | Optional. Fills the letters in a second colour. Shares the cover's origin. |
| [print/OPTIONAL-fastener-fit-test.stl](print/OPTIONAL-fastener-fit-test.stl) | One tray standoff and one cover post: screw, head recess and nut pocket. |
| [print/OPTIONAL-port-gauge.stl](print/OPTIONAL-port-gauge.stl) | Flat gauge with the port opening, to try over the real J1. |
| [leafy-g5-enclosure-v3.blend](leafy-g5-enclosure-v3.blend) | Editable Blender scene with the G.5 board inside. |
| [parameters.json](parameters.json), [build_enclosure.py](build_enclosure.py) | Every dimension, and the generator. |
| [wordmark-leafy.json](wordmark-leafy.json), [make_wordmark.py](make_wordmark.py) | Outline of the name, and the script that baked it from the font. |
| [validation.json](validation.json), [manifest.json](manifest.json) | Check results and file hashes. |

STL units are millimetres and each file is already in its print orientation. Do not scale; scaling would move the mounting holes.

## Printing (Bambu Lab H3C)

Parts are 114 × 114 mm, so they fit any bed of 180 mm or more. The settings below are a starting point, not a tested profile.

- **Nozzle and layers:** 0.4 mm nozzle, 0.2 mm layers, 4 walls, 5 top and bottom layers, 15–20 % infill.
- **Supports:** none. **Brim:** none; a brim would mark the cover's top edge.
- **Plate:** textured PEI gives the top and underside the same matte finish.
- **Seam:** set to *Back* or *Aligned*, so it lands on a rear corner.
- **Material:** plain ASA for the car, using the heated chamber. PETG is fine for a first fit check. Plain PLA is not suitable for a parked car.

**Name in black.** The H3C changes tool during a print, so this needs no manual step. In Bambu Studio, select the cover and the text-inlay file together and import them. Answer **Yes** to "load as a single object with multiple parts", then give the inlay part the black filament. Both files share one origin, so the letters land in their pockets. The black is only in the first three layers and sits flush with the top, so the surface stays smooth.

![Name in black](previews/10-text-black-inlay.png)

**Name in one colour.** Print the cover file alone. The letters are then simply etched 0.6 mm into the top, in the cover's own colour.

![Name etched, one colour](previews/11-text-etched-one-colour.png)

The capitals are 8.5 mm high and the strokes 1.5 mm wide. To move or resize the name, change `wordmark` in `parameters.json` and rebuild.

Short bridges to expect in the slicer preview: four screw-head recesses in the tray (6 mm), the tie slot (3.2 mm), four nut pockets in the cover (5.4 mm), and the letter strokes (1.5 mm) when the cover is printed alone.

## Hardware to buy

| Qty | Part | Notes |
| ---: | --- | --- |
| 4 | M2.5 machine screw, 12, 14 or 16 mm long | Pan, button or socket head up to 5.5 mm across. Steel or nylon. |
| 4 | M2.5 hex nut | 5.0 mm across flats, 2.0 mm thick. Not locknuts. |
| 1 | 2.5 mm nylon cable tie | For the antenna lead. |

The earlier M2.5 × 8 nylon screws are too short for this case, and the M3 lid screws are not used. A few spare M2.5 nuts are handy for bench work (see below).

## Assembly

1. **Fit tests.** Print the coupon. A screw should drop through, its head should sink fully into the recess, and a nut should slide into the pocket and not spin. Slide the gauge over J1: the D-shell and both hex screwlocks must pass with room at the sides and top.
2. **Nuts.** Push one nut into each cover post. The slots face the middle of the cover.
3. **Tie.** Thread the cable tie loosely through the slot in the tie block at the back of the tray. This is much easier before the board goes in.
4. **Board.** With power disconnected, lower the board into the tray. J1 rests over the gap in the front rim and the board settles between the ribs onto the four standoffs.
5. **Antenna.** Press the MHF I plug squarely onto U2. Leave a relaxed loop over the board, lay the coax in the groove on the tie block and out over the rim, then close the tie just enough to hold it. Do not crush the coax. A light pull on the lead outside should load the tie, not U2.
6. **Cover.** Lower the cover straight down. The port passes over J1 and the small notch at the back passes over the coax. Check that the coax moves freely in the notch.
7. **Screws.** Hold the halves together, turn the case over and fit the four screws. Tighten until snug. The screws clamp the board, and the cover's edge is designed to stop 0.25 mm above the tray, leaving a fine shadow line all round.
8. **Mounting.** The underside is flat for hook-and-loop or foam tape. Mount the antenna element on plastic outside the box, as before.

**Bench work and reflashing.** Remove the four screws and lift the cover. The board stays in the tray. To hold it down without the cover, put the screws back and spin a spare nut onto each from above.

## What was checked

All results are in [validation.json](validation.json).

- **Board source:** mounting holes, outline and J1 position are read from the native `leaf-heat-v7.kicad_pcb` and its SHA-256 is verified. The 3D reference is the existing G.5 GLB.
- **Solids:** tray, cover and both test pieces are closed, single solids with positive volume. The text inlay is five closed solids, one per letter. Tray and cover do not intersect. Inlay and pockets do not intersect.
- **Collisions:** no surface of the tray or cover touches any component, screw or nut model.
- **Support-free:** measured on the exported STL triangles, no face overhangs more than 45°; only the short bridges listed above.

| Clearance | mm |
| --- | ---: |
| Roof above the tallest part (J1 body) | 2.1 |
| Roof above C15 | 3.4 |
| Floor below J1's solder side | 1.2 |
| Tray rim below the D-shell | 1.3 |
| Port side gap to the screwlock corners | 1.2 |
| Front wall inside face to the J1 flange | 1.5 |
| Front face behind the nearest position a mating flange can reach | 0.9 |
| Coax notch above the cable | 1.2 |
| Vent baffle above the top of the slot | 0.8 |

## Limits

- **Nothing has been printed.** Nut pockets, screw bores and the tongue-and-skirt joint depend on printer tolerance. Adjust the named clearances in `parameters.json` and rebuild; do not scale.
- **J1 is a drawing envelope.** The screwlock projection is assumed to be 5 mm and the real cable hood has not been tried against the case. Check both with the gauge and the actual OVMS cable before printing the full parts.
- **Solder-side depth under J1 comes from the generic KiCad model** (3.83 mm). Trim long hand-soldered leads below 4 mm.
- **One build step used a fallback.** Joining one cover post needed Blender's second boolean solver. The result passed the same closed-solid checks; it is recorded in `validation.json`.
- **Not sliced.** Bambu Studio was not available on the build machine, so the print settings above are untested.
- No weatherproofing, heat, vibration or flammability rating is claimed. The Wi-Fi range must still be checked in the car with the case closed.

## Rebuild

From the repository root, with Blender 5.2.1 LTS:

```sh
/Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python-exit-code 1 --python enclosure/rev-g-v3/build_enclosure.py
```

Add `-- --no-render` to skip the previews. The lettering is Inter SemiBold (Copyright 2016 The Inter Project Authors, SIL Open Font License 1.1), the font bundled with Blender; its outline is stored in `wordmark-leafy.json`, so the build needs no font file. The build stops if the PCB file's hash no longer matches `parameters.json`. The v2 enclosure is unchanged and remains in [../rev-g-v2](../rev-g-v2/README.md).
