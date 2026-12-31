# Leafy 4G (H.6) enclosure v1

Case for the **Leafy 4G, Rev H.6** board (89 × 42 mm). Same construction and look as the Rev G case v3: a dark tray, a light cover, the name on top and four hidden screws from below.

**Status, 28 December 2026: digital design, not printed.** Every check below is a geometry check against the board file and drawings.

![Closed case](previews/01-closed-front.png)

| | Rev G case v3 | This case |
| --- | --- | --- |
| Outside size | 114 × 114 × 26 mm | **108.8 × 51.5 × 26 mm** |
| Plastic, solid volume | 84 cm³ | **43 cm³** |
| Screws | 4 × M2.5 with nuts | the same |

More views: [rear, with USB plug and antenna](previews/02-closed-rear.png) · [open with board](previews/03-open-with-board.png) · [empty tray](previews/04-empty-tray.png) · [exploded](previews/05-exploded.png) · [underside](previews/06-underside.png) · [cover as printed](previews/07-cover-inside-as-printed.png) · [side vent](previews/08-side-vent.png) · [next to the Rev G case](previews/09-size-next-to-rev-g.png)

## How it is built

- **Vehicle cable** at the front, with the opening of the Rev G case (33 mm wide).
- **USB-C** at the back. The opening is 14 × 8 mm so that the plug's plastic body can enter; the socket sits 3.2 mm inside the outer face.
- **Antenna cable** out through a notch in the right side. A cable tie on the block inside takes the pull instead of the small U.FL plug.
- **Board.** The two rear screws go through H1 and H2. The board has no holes at the front, so the two front screws pass beside it. Four shelves carry the free edges, and two ribs in the cover end 0.3 mm above the front edge, so the vehicle cable cannot lift it.
- **SIM and buttons** need the cover off (four screws). The board stays in the tray.

## Vents

One hidden slot on each short side: 24 mm on the left, 13 mm on the right (the antenna cable takes the rest), 1 mm high, about 26 mm² of free passage together. They are part of the seam between cover and tray, with a low wall behind them, so nothing can be seen or fall straight in.

They are there to let moisture out after cold nights. Cooling has not been calculated for the 4G board, and its temperature in the closed case has not been measured. To remove a vent, delete it from `vents.openings` in `parameters.json` and rebuild.

## Print (Bambu Lab H3C)

| File | Use |
| --- | --- |
| [print/leafy-4g-case-tray.stl](print/leafy-4g-case-tray.stl) | Tray, dark |
| [print/leafy-4g-case-cover.stl](print/leafy-4g-case-cover.stl) | Cover, light, with the name etched 0.6 mm deep |
| [print/leafy-4g-case-cover-text-inlay.stl](print/leafy-4g-case-cover-text-inlay.stl) | Optional: fills the letters in black |
| [print/OPTIONAL-opening-gauge.stl](print/OPTIONAL-opening-gauge.stl) | Small plate to try over the vehicle connector and the USB plug |

- Units are millimetres and every file lies in its print orientation. Do not scale, rotate or flip. **No supports, no brim.**
- ASA for the car. PETG is fine for a first fit; not PLA.
- 0.4 mm nozzle, 0.2 mm layers, 4 walls, 5 top and bottom layers, 15–20 % infill, textured plate, seam *Back* or *Aligned*. These are the settings suggested for the Rev G case. The files have not been opened in Bambu Studio, which is not on the build machine.
- **Black letters:** select the cover and the text-inlay file together, import them, answer **Yes** to "load as a single object with multiple parts", and give the inlay the black filament.

Print the **tray first** and lay the board in it: that tests the screw holes, the shelves and the USB opening before the cover is printed.

## To buy

Four M2.5 machine screws (12, 14 or 16 mm, head up to 5.5 mm), four plain M2.5 nuts (not locknuts) and one 2.5 mm cable tie. The same as for the Rev G case.

## Assembly

Disconnect the vehicle cable and USB first.

1. Push one nut into each post in the cover. All the slots face the middle.
2. Thread the cable tie loosely through the block in the tray.
3. Insert the SIM. Lay the board in the tray, USB-C towards the notch in the back wall.
4. Press the antenna plug straight down onto J2. Leave a relaxed loop, lay the cable in the groove on the block and close the tie just enough to hold it.
5. Lower the cover straight down. The antenna cable must move freely in its notch.
6. Hold the halves together, turn the case over and fit the four screws. Tighten until snug. A 0.25 mm shadow line between the halves is intended.
7. Stick the antenna (Taoglas FXUB63, 96 × 21 mm, 150 mm cable) on plastic outside the case. The maker asks for at least 10 mm to metal, ideally 20 mm.

## What was checked

Results are in [validation.json](validation.json); the build stops if one of these fails.

- Holes, outline and the positions of J1 and J5 are read from `leafy-4g.kicad_pcb`, and the file's SHA-256 is compared.
- Every part is one closed solid (the inlay is one per letter). Tray and cover do not intersect.
- No printed surface touches a component, screw, nut or a fully seated USB plug. The shelves and ribs meet the board where there are no pads.
- No face overhangs more than 45° in the print orientation, apart from short bridges (screw recesses, tie slot, nut pockets, letters).
- Checked separately: slices every 0.4 mm showed no wall thinner than about 0.45 mm.

| Clearance | mm |
| --- | ---: |
| Cover roof above the vehicle connector | 2.1 |
| Floor below its solder pins | 1.2 |
| Front face behind the closest a cable hood can come | 0.9 |
| USB opening around a 12.35 × 6.5 mm plug body, sides / height | 0.8 / 0.75 |
| Antenna notch above the cable | 1.2 |

## Not known yet

- **The real connector.** H.6 uses a CONNFLY DE-9, drawn here from the maker's drawing (with the body height of the Rev G part). The cable hood has not been tried against this case.
- **Modem, SIM holder and USB socket** are plain boxes in the 3D model. There is 10 mm or more of air above them.
- **USB plugs** with a body wider than about 13 mm will not go in. The 12.35 × 6.5 mm body is the size commonly given as the maximum, not looked up in the specification.
- Nothing here is rated for water, vibration or fire.

## Rebuild

From the repository root, with Blender 5.2.1 LTS (about 80 seconds; add `-- --no-render` for geometry only):

```sh
/Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python-exit-code 1 --python enclosure/rev-h-v1/build_enclosure.py
```

Dimensions are in [parameters.json](parameters.json). The editable scene is [leafy-4g-enclosure-v1.blend](leafy-4g-enclosure-v1.blend). The lettering is Inter SemiBold (SIL Open Font License 1.1), as in the Rev G case.
