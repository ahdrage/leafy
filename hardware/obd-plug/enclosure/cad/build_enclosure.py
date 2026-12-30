"""Build the OBD-II plug enclosure from parameters.json.

Run with FreeCAD's own Python (1.0 or later):
    "C:/Program Files/FreeCAD 1.0/bin/python.exe" build_enclosure.py

Axes, in mm: X across, Y from the plug end (0) to the closed end, Z up from
the base to the lid. Z = 0 is the joint between the halves.
"""
import json
import pathlib

import FreeCAD
import Part
from FreeCAD import Vector as V

HERE = pathlib.Path(__file__).resolve().parent
P = {k: v["value"] for k, v in json.loads((HERE / "parameters.json").read_text()).items()}

W, L = P["outer_width"], P["outer_length"]
END = (L - P["inner_length"]) / 2
POSTS = [(sx * P["post_pitch_x"] / 2, P["front_to_post"] + dy)
         for dy in (0, P["post_pitch_y"]) for sx in (-1, 1)]
PEGS = [(sx * (W + P["inner_width"]) / 4, y)
        for y in (P["peg_front_y"], P["peg_rear_y"]) for sx in (-1, 1)]


def box(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))


def cyl(d, x, y, z0, z1, d_top=None):
    if d_top is None or d_top == d:
        return Part.makeCylinder(d / 2, z1 - z0, V(x, y, z0))
    return Part.makeCone(d / 2, d_top / 2, z1 - z0, V(x, y, z0))


def shell(depth, floor, opening):
    """An open half with its rim at Z = 0 and its floor below."""
    h, c, w = depth + floor, P["corner_chamfer"], W / 2
    pts = [(-w + c, 0), (w - c, 0), (w, c), (w, L), (-w, L), (-w, c)]
    outline = Part.makePolygon([V(x, y, -h) for x, y in pts + pts[:1]])
    body = Part.Face(outline).extrude(V(0, 0, h))
    body = body.makeChamfer(P["face_chamfer"], [
        e for e in body.Edges if all(abs(v.Z + h) < 1e-6 for v in e.Vertexes)])
    for i in range(P["rib_count"]):
        y = P["rib_first_y"] + i * P["rib_pitch"]
        for s in (-1, 1):
            r, rw = P["rib_projection"], P["rib_width"] / 2
            tri = [V(s * (w - 0.2), y - rw, 0), V(s * (w + r), y, 0), V(s * (w - 0.2), y + rw, 0)]
            body = body.fuse(Part.Face(Part.makePolygon(tri + tri[:1])).extrude(V(0, 0, -P["rib_length"])))
    iw = P["inner_width"] / 2
    body = body.cut(box(-iw, iw, END, L - END, -depth, 1))
    ow = P["opening_width"] / 2
    return body.cut(box(-ow, ow, -1, END + 1, -opening, 1))


def make_base():
    d, h = P["base_depth"], P["base_depth"] + P["base_floor"]
    top = P["base_post_above_rim"]
    shelf_top = top - P["base_socket_depth"]
    body = shell(d, P["base_floor"], P["base_opening_depth"])
    for x, y in POSTS:
        body = body.fuse(cyl(P["base_post_foot_d"], x, y, -d - 0.5, top, P["base_post_top_d"]))
    for x, y in PEGS:
        body = body.fuse(cyl(P["peg_d"], x, y, -0.5, P["peg_height"]))
    for x, y in POSTS:
        body = body.cut(cyl(P["base_socket_d"], x, y, shelf_top, top + 1))
        body = body.cut(cyl(P["base_bore_d"], x, y, -h - 1, top + 1))
        body = body.cut(cyl(P["base_screw_head_d"], x, y, -h - 1, shelf_top - P["base_shelf"]))
    for i in range(P["port_count"]):
        body = body.cut(cyl(P["port_d"], P["port_x"], P["port_first_y"] + i * P["port_pitch"], -h - 1, -d + 1))
    return body.removeSplitter()


def make_lid():
    """Modelled rim up like the base, then turned over onto it."""
    d = P["lid_depth"]
    tip = -P["lid_post_below_rim"]
    body = shell(d, P["lid_floor"], P["lid_opening_depth"])
    for x, y in POSTS:
        body = body.fuse(cyl(P["lid_post_d"], x, y, -d - 0.5, tip))
    for x, y in POSTS:
        body = body.cut(cyl(P["lid_pilot_d"], x, y, tip - P["lid_pilot_depth"], tip + 1))
    for x, y in PEGS:
        gap = P["peg_clearance"]
        body = body.cut(cyl(P["peg_d"] + gap, x, y, -P["peg_height"] - gap, 1))
    body = body.removeSplitter()
    return body.mirror(V(0, 0, 0), V(0, 0, 1))


def make_plug():
    """The plug from the board's 3D model, its groove around the case wall."""
    plug = Part.Shape()
    plug.read(str(HERE / "obd2-male-16pin.step"))
    plug.rotate(V(0, 0, 0), V(0, 0, 1), 90)
    plug.translate(V(0, P["plug_groove_y"], -P["plug_axis_z"]))
    return plug


def pcb_2d():
    """Outline as (kind, ...) items, and the pin holes as {number: (x, y)}."""
    w = P["pcb_width"] / 2
    y0, y1 = P["plug_groove_y"], L - END - P["pcb_rear_gap"]
    r = P["base_post_foot_d"] / 2 + P["pcb_post_gap"]
    px = P["post_pitch_x"] / 2
    ys = [P["front_to_post"], P["front_to_post"] + P["post_pitch_y"]]
    items = [("line", (-w, y0), (w, y0)), ("line", (w, y1), (-w, y1))]
    for s in (1, -1):
        y = y0
        for c in ys:
            items += [("line", (s * w, y), (s * w, c - r)), ("line", (s * w, c - r), (s * px, c - r)),
                      ("arc", (s * px, c), r, 90 if s > 0 else 270),
                      ("line", (s * px, c + r), (s * w, c + r))]
            y = c + r
        items.append(("line", (s * w, y), (s * w, y1)))
    holes = {}
    for i in range(8):
        x = (i - 3.5) * P["pin_pitch"]
        holes[i + 1] = (x, y0 + P["row_1_8_from_edge"])
        holes[i + 9] = (x, y0 + P["row_9_16_from_edge"])
    return items, holes


def make_pcb():
    items, holes = pcb_2d()
    edges = []
    for it in items:
        if it[0] == "line":
            edges.append(Part.makeLine(V(*it[1], 0), V(*it[2], 0)))
        else:
            _, (x, y), r, a = it
            edges.append(Part.makeCircle(r, V(x, y, 0), V(0, 0, 1), a, a + 180))
    wire = Part.Wire(Part.__sortEdges__(edges))
    body = Part.Face(wire).extrude(V(0, 0, P["pcb_thickness"]))
    for x, y in holes.values():
        body = body.cut(cyl(P["pin_hole_d"], x, y, -1, 5))
    body.translate(V(0, 0, -P["plug_axis_z"]))
    return body


def write_dxf(path):
    """Plain R12 DXF in mm. Origin: front left corner of the board, seen from above."""
    items, holes = pcb_2d()
    ox, oy = -P["pcb_width"] / 2, P["plug_groove_y"]
    out = ["0", "SECTION", "2", "HEADER", "9", "$ACADVER", "1", "AC1009", "9", "$INSUNITS", "70", "4",
           "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES"]

    def add(kind, layer, *pairs):
        out.extend(["0", kind, "8", layer])
        for code, value in pairs:
            out.extend([str(code), value if isinstance(value, str) else f"{value:.4f}"])

    for it in items:
        if it[0] == "line":
            (xa, ya), (xb, yb) = it[1:]
            add("LINE", "OUTLINE", (10, xa - ox), (20, ya - oy), (11, xb - ox), (21, yb - oy))
        else:
            _, (x, y), r, a = it
            add("ARC", "OUTLINE", (10, x - ox), (20, y - oy), (40, r), (50, float(a)), (51, float((a + 180) % 360)))
    for n, (x, y) in holes.items():
        add("CIRCLE", "PIN_HOLES", (10, x - ox), (20, y - oy), (40, P["pin_hole_d"] / 2))
        add("TEXT", "PIN_NUMBERS", (10, x - ox + 0.9), (20, y - oy - 0.4), (40, 0.9), (1, str(n)))
    out += ["0", "ENDSEC", "0", "EOF"]
    path.write_text("\n".join(out) + "\n", newline="\n")


def build():
    return {"Base": make_base(), "Lid": make_lid(), "Plug": make_plug(), "PCB": make_pcb()}


if __name__ == "__main__":
    doc = FreeCAD.newDocument("obd_enclosure")
    objects = []
    for name, shape in build().items():
        obj = doc.addObject("Part::Feature", name)
        obj.Shape = shape
        objects.append(obj)
    doc.recompute()
    target = HERE / "obd-enclosure.FCStd"
    target.unlink(missing_ok=True)  # otherwise FreeCAD leaves a .FCBak copy
    doc.saveAs(str(target))
    write_dxf(HERE / "pcb-outline.dxf")
    import Import
    Import.export(objects, str(HERE / "obd-enclosure.step"))
    for o in objects:
        b = o.Shape.BoundBox
        print(f"{o.Name:16} valid={o.Shape.isValid()} solids={len(o.Shape.Solids)} "
              f"X {b.XMin:.2f}..{b.XMax:.2f}  Y {b.YMin:.2f}..{b.YMax:.2f}  Z {b.ZMin:.2f}..{b.ZMax:.2f}")
    for i, a in enumerate(objects):
        for b in objects[i + 1:]:
            print(f"overlap {a.Name}/{b.Name}: {a.Shape.common(b.Shape).Volume:.3f} mm3")
