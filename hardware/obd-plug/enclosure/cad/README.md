# CAD mock-up of the OBD-II plug enclosure

A model of the bought plastic case (ST-SOH-007A-RA / 007B-RA), made to design a
circuit board that fits inside it. It is not a manufacturer's drawing.

![Closed](preview-closed.png)
![Open, base with plug and board on the left, lid turned over on the right](preview-open.png)

| File | What it is |
| --- | --- |
| `pcb-outline.dxf` | Outline and pin holes for a board that fits, in mm |
| `obd-enclosure.step` | Base, lid, plug and blank board, for any CAD program |
| `obd-enclosure.FCStd` | The same four bodies for FreeCAD |
| `parameters.json` | Every dimension in mm, and where it comes from |
| `obd2-male-16pin.step` | The plug, taken from the 3D model of the existing board |
| `build_enclosure.py` | Builds the CAD files and the DXF from the parameters |

To change a dimension, edit `parameters.json` and run:

```powershell
& "C:/Program Files/FreeCAD 1.0/bin/python.exe" build_enclosure.py
```

Axes: X across, Y from the plug end towards the closed end, Z from base to lid.
Z = 0 is the joint between the halves.

## How far to trust it

Each parameter has a `source`:

- `measured`: taken from the real case by its owner.
- `photo`: read from photographs. Expect errors of 0.5 to 1 mm.
- `connector`: from the plug and hole pattern on the existing board.
- `chosen`: a design choice for the new board.
- `assumed`: a guess. The floor thickness (2 mm) is one; it changes the outside
  height but not the space inside.

The plug's position is not a guess. A 2 mm groove behind the plug fits around the
case's front wall, and the plug then sticks out 16.0 mm, which is what was
measured. The model also lines up with a photograph of the plug in the case.

Left out: the OBDII lettering, moulding marks and screws.

## The board

- 40 x 65 mm, with four 9.5 mm slots, open to the sides, around the screw posts.
- The 16 pin holes are the same as on the existing board, which has had this
  plug soldered to it.
- 3.4 mm free below the board and 17 mm above it, going by the measured depths.
- The existing 52 x 40 mm board does not fit. It hits all four posts.
- **Nothing holds the rear end yet.** Only the plug supports the board, so it
  needs supports about 3.4 mm high under the far end.

In the DXF the board is seen from the component side with the plug edge at the
bottom. The existing board has its plug on the left, so turn one of them 90
degrees when comparing. Layers: `OUTLINE`, `PIN_HOLES`, `PIN_NUMBERS`.

Print the DXF at 1:1, cut it out in card and try it in the case before ordering.
