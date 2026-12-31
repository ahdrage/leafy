"""Build the Leafy 4G (H.6) enclosure v1 with Blender's bundled Python.

Run from the repository root:

    /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup \
        --python-exit-code 1 --python enclosure/rev-h-v1/build_enclosure.py

Append "-- --no-render" to rebuild geometry, checks and STLs without the previews.

Same construction as the printed Rev G case v3 (tray, cover, four hidden M2.5 screws).
The native KiCad board is read-only and is the source of the mounting holes and of the
connector positions. Only the STL files are prints; the board, screws, nuts, antenna
and USB plug in the scene are labelled reference objects.

Coordinates are millimetres. X is board-right, Y is board-up (KiCad Y negated), Z is up
from the surface the case stands on. The board occupies X 0..89 and Y -42..0. The DB9
faces -Y (front), the USB-C socket +Y (back); the antenna cable leaves at +X (right).
"""
from pathlib import Path
from math import sin, cos, pi, radians
import bpy
import bmesh
import json
import hashlib
import re
import struct
import sys
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

H = Path(__file__).resolve().parent
P = json.loads((H / 'parameters.json').read_text())
ARGS = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
RENDER = '--no-render' not in ARGS


# ---------------------------------------------------------------- native board
def read_native_board():
    path = (H / P['pcb_source']).resolve()
    blob = path.read_bytes()
    sha = hashlib.sha256(blob).hexdigest()
    assert sha == P['reference_board_sha256'], 'PCB file changed: re-verify the enclosure against it'
    text = blob.decode()
    at = {}
    for block in text.split('\n\t(footprint ')[1:]:
        ref = re.search(r'\(property "Reference" "([^"]+)"', block)
        pos = re.search(r'\(at ([-\d.]+) ([-\d.]+)', block)
        if ref and pos:
            at[ref.group(1)] = (float(pos.group(1)), float(pos.group(2)))
    xs, ys = [], []
    for piece in text.split('\n\t(gr_line')[1:]:
        body = piece.split('\n\t(')[0]
        if '"Edge.Cuts"' not in body:
            continue
        for x, y in re.findall(r'\((?:start|end) ([-\d.]+) ([-\d.]+)\)', body):
            xs.append(float(x)); ys.append(float(y))
    return sha, at, (min(xs), max(xs), min(ys), max(ys))


PCB_SHA, FOOTPRINT_AT, OUTLINE = read_native_board()
assert OUTLINE == (0.0, P['pcb_size'][0], 0.0, P['pcb_size'][1]), OUTLINE
MOUNTS = [(FOOTPRINT_AT[r][0], -FOOTPRINT_AT[r][1]) for r in ('H1', 'H2')]
assert MOUNTS == [tuple(p) for p in P['pcb_mounts']], MOUNTS
CORNERS = [tuple(p) for p in P['corner_screws']]     # beside the board: H.6 has no holes on its front edge
SCREWS = MOUNTS + CORNERS
# J1 pin 1 is the footprint origin; pin 3 is the connector centre line.
assert abs(FOOTPRINT_AT['J1'][0] + 2 * 2.77 - P['port']['center_x']) < 1e-6
assert abs(FOOTPRINT_AT['J5'][0] - P['usb']['center_x']) < 1e-6
FLANGE_Y = -(FOOTPRINT_AT['J1'][1] + 10.94)          # J1 flange plane, from the CONNFLY drawing

# ------------------------------------------------------------ derived geometry
M = P['margin']; W = P['wall']; SEAM = P['seam']
BX, BY = P['pcb_size']
X0, X1 = -(M['left'] + W), BX + M['right'] + W
Y0, Y1 = -(BY + M['front'] + W), M['back'] + W
RC = P['corner_radius']
FLOOR = P['floor']
ZB = FLOOR + P['underside_clearance']          # PCB underside
ZT = ZB + P['pcb_thickness']                   # PCB top
ZR = ZT + P['headroom']                        # roof underside
HT = ZR + P['roof']                            # overall height
ZS = SEAM['z']                                 # top of the tray rim
ZC = ZS + SEAM['gap']                          # bottom edge of the cover
SKIRT = SEAM['skirt']
TONGUE_OUT = SKIRT + SEAM['tongue_clearance']  # inset of the tongue's outer face
TONGUE_TOP = ZS + SEAM['tongue_height']
REBATE_TOP = TONGUE_TOP + SEAM['tongue_top_clearance']
ARC = P['edge_arc_radius']; A0 = radians(P['edge_arc_start_deg'])
ARC_Z = ARC * sin(A0)                          # height of the rounded shoulder
ARC_IN = ARC * (1 - cos(A0))                   # how far the top/bottom face is inset
PORT = P['port']; CX = PORT['center_x']
AXIS_Z = ZT + PORT['connector_axis_above_pcb']
PORT_TOP = AXIS_Z + PORT['top_above_axis']
USB = P['usb']; UX = USB['center_x']; USB_Z = ZT + USB['axis_above_pcb']
ANT = P['antenna_cable']; AY = ANT['exit_y']
SCREW = P['screw']; NUT = P['nut']
NUT_Z = ZT + NUT['above_pcb']
IX0, IX1, IY0, IY1 = X0 + W, X1 - W, Y0 + W, Y1 - W

assert ZT < ZS < AXIS_Z - 4.2, 'the tray rim must sit between the PCB top and the D-sub shell'
assert PORT_TOP + PORT['chamfer'] + 0.5 < HT - ARC_Z, 'port would cut into the rounded shoulder'
assert X0 + RC + 1.0 < CX - PORT['width'] / 2 - PORT['chamfer'], 'port would cut into the rounded corner'
assert USB_Z - USB['height'] / 2 - USB['chamfer'] > ARC_Z + 0.5, 'USB opening would cut into the lower shoulder'

# ----------------------------------------------------------------------- scene
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)
for c in list(bpy.data.collections):
    bpy.data.collections.remove(c)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
scene.unit_settings.scale_length = 0.001
scene.unit_settings.length_unit = 'MILLIMETERS'


def collection(name):
    c = bpy.data.collections.new(name)
    scene.collection.children.link(c)
    return c


case_c = collection('01 PRINTABLE — tray, cover and text inlay')
ref_c = collection('02 REFERENCE — Leafy 4G H.6 PCB, antenna and USB plug, not for printing')
hardware_c = collection('03 REFERENCE — bought screws and nuts, not for printing')
test_c = collection('04 OPTIONAL — opening gauge')
studio_c = collection('05 STUDIO — lights and camera')
scratch_c = collection('scratch')


def material(name, color, metallic=0.0, roughness=0.5):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*color, 1)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get('Principled BSDF')
    bsdf.inputs['Base Color'].default_value = (*color, 1)
    bsdf.inputs['Metallic'].default_value = metallic
    bsdf.inputs['Roughness'].default_value = roughness
    return m


tray_mat = material('Tray — graphite', (0.035, 0.04, 0.045), 0, 0.62)
cover_mat = material('Cover — warm white', (0.80, 0.80, 0.77), 0, 0.58)
text_mat = material('Text inlay — black', (0.012, 0.012, 0.014), 0, 0.5)
steel = material('Screws — stainless', (0.45, 0.47, 0.49), 0.85, 0.3)
black = material('Black component body', (0.025, 0.026, 0.028))
gold = material('Contact metal', (0.66, 0.47, 0.16), 0.75, 0.35)
fuse_mat = material('Fuse body', (0.79, 0.82, 0.83), 0, 0.8)
coax_mat = material('Antenna coax', (0.015, 0.015, 0.017), 0, 0.45)
flex_mat = material('Antenna flex element', (0.55, 0.36, 0.10), 0.2, 0.4)
ground_mat = material('Studio ground', (0.46, 0.48, 0.50), 0, 0.9)


def mat(o, m):
    o.data.materials.clear(); o.data.materials.append(m)
    return o


def active(o):
    bpy.ops.object.select_all(action='DESELECT')
    o.select_set(True); bpy.context.view_layer.objects.active = o


def move(o, c):
    for old in list(o.users_collection):
        old.objects.unlink(o)
    c.objects.link(o)
    return o


def clean(o):
    bm = bmesh.new(); bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=0.00001)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(o.data); bm.free(); o.data.update()
    return o


def open_edges(o):
    bm = bmesh.new(); bm.from_mesh(o.data)
    n = sum(not e.is_manifold for e in bm.edges); bm.free()
    return n


SOLVER_FALLBACKS = []


def boolean(a, b, operation='DIFFERENCE', solvers=('EXACT', 'MANIFOLD')):
    """Exact boolean; if it ever leaves an open edge, redo that step with the Manifold solver."""
    for solver in solvers:
        backup = a.data.copy()
        active(a)
        mod = a.modifiers.new(operation, 'BOOLEAN'); mod.operation = operation; mod.solver = solver; mod.object = b
        bpy.ops.object.modifier_apply(modifier=mod.name)
        clean(a)
        if not open_edges(a):
            bpy.data.meshes.remove(backup)
            break
        assert solver != solvers[-1], ('boolean left open edges', a.name, b.name, solvers)
        SOLVER_FALLBACKS.append('%s %s %s' % (a.name, operation, b.name))
        broken = a.data; a.data = backup; bpy.data.meshes.remove(broken)
    bpy.data.objects.remove(b, do_unlink=True)
    return a


def stitch(name, rings, c=scratch_c):
    """Closed solid from a stack of equally sized vertex rings."""
    n = len(rings[0])
    assert all(len(r) == n for r in rings)
    verts = [tuple(p) for r in rings for p in r]
    last = (len(rings) - 1) * n
    faces = [tuple(reversed(range(n))), tuple(range(last, last + n))]
    for k in range(len(rings) - 1):
        a, b = k * n, (k + 1) * n
        faces += [(a + i, a + (i + 1) % n, b + (i + 1) % n, b + i) for i in range(n)]
    mesh = bpy.data.meshes.new(name); mesh.from_pydata(verts, [], faces); mesh.update()
    o = bpy.data.objects.new(name, mesh); c.objects.link(o)
    return clean(o)


def cube(name, lo, hi, c=scratch_c):
    bpy.ops.mesh.primitive_cube_add(size=1, location=tuple((a + b) / 2 for a, b in zip(lo, hi)))
    o = bpy.context.object; o.name = name
    o.dimensions = tuple(b - a for a, b in zip(lo, hi))
    bpy.ops.object.transform_apply(location=True, rotation=False, scale=True)
    return move(o, c)


def revolve(name, x, y, profile, c=scratch_c, seg=64, phase=0.0):
    """Solid of revolution about a vertical axis; profile is (radius, z) pairs."""
    return stitch(name, [[(x + r * cos(phase + 2 * pi * i / seg), y + r * sin(phase + 2 * pi * i / seg), z)
                          for i in range(seg)] for r, z in profile], c)


def cylinder(name, x, y, z0, z1, radius, c=scratch_c, seg=64, phase=0.0):
    return revolve(name, x, y, [(radius, z0), (radius, z1)], c, seg, phase)


def extrude(name, pts, axis, a0, a1, c=scratch_c):
    """Sweep a vertical polygon of (u, z) points along X or Y."""
    if axis == 'y':
        return stitch(name, [[(u, a, z) for u, z in pts] for a in (a0, a1)], c)
    return stitch(name, [[(a, u, z) for u, z in pts] for a in (a0, a1)], c)


def extrude_z(name, pts, z0, z1, c=scratch_c):
    return stitch(name, [[(x, y, z) for x, y in pts] for z in (z0, z1)], c)


SEG = 32


def outline(inset, z, box=None, radius=None):
    x0, x1, y0, y1 = box or (X0, X1, Y0, Y1)
    r = max((radius or RC) - inset, 0.05)
    x0 += inset; x1 -= inset; y0 += inset; y1 -= inset
    pts = []
    for ox, oy, a0 in [(x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180), (x1 - r, y0 + r, 270)]:
        for i in range(SEG + 1):
            a = radians(a0 + 90 * i / SEG)
            pts.append((ox + r * cos(a), oy + r * sin(a), z))
    return pts


def shell(name, profile, c=scratch_c, box=None, radius=None):
    """Loft the rounded-rectangle footprint through (inset, z) pairs."""
    return stitch(name, [outline(i, z, box, radius) for i, z in profile], c)


def arch(xc, width, ztop, corner, y, grow, zbottom, seg=16):
    """Flat-bottomed opening with rounded top corners in the XZ plane at Y."""
    x0, x1, zt, r = xc - width / 2 - grow, xc + width / 2 + grow, ztop + grow, corner + grow
    pts = [(x0, y, zbottom), (x1, y, zbottom)]
    for start, ox in ((0, x1 - r), (90, x0 + r)):
        for i in range(seg + 1):
            a = radians(start + 90 * i / seg)
            p = (ox + r * cos(a), y, zt - r + r * sin(a))
            if abs(p[0] - pts[-1][0]) > 1e-6 or abs(p[2] - pts[-1][2]) > 1e-6:
                pts.append(p)
    return pts


N_ARC = 12
ARC_BOTTOM = [(ARC - ARC * cos(A0 * (1 - i / N_ARC)), ARC_Z - ARC * sin(A0 * (1 - i / N_ARC))) for i in range(N_ARC + 1)]
ARC_TOP = [(ARC - ARC * cos(A0 * i / N_ARC), HT - ARC_Z + ARC * sin(A0 * i / N_ARC)) for i in range(N_ARC + 1)]


def hex_pocket(x, y, z0, z1, af, direction):
    """Hex nut seat with corners on the X axis plus a side entry channel along X."""
    cutter = cylinder('nut seat', x, y, z0, z1, af / (2 * cos(pi / 6)), seg=6)
    xa, xb = (x, x + 12) if direction == '+x' else (x - 12, x)
    return boolean(cutter, cube('nut entry', (xa, y - af / 2, z0), (xb, y + af / 2, z1)), 'UNION')


def standoff(x, y):
    s = P['standoff']
    return revolve('standoff', x, y, [(s['base_diameter'] / 2, FLOOR - 0.2),
                                      (s['base_diameter'] / 2, ZB - s['land_height'] - s['cone_height']),
                                      (s['land_diameter'] / 2, ZB - s['land_height']),
                                      (s['land_diameter'] / 2, ZB)])


def screw_cutter(x, y, top):
    """Head recess from below, stepping down to the clearance bore."""
    return revolve('screw recess and bore', x, y, [(SCREW['head_bore'] / 2, -1), (SCREW['head_bore'] / 2, SCREW['head_recess']),
                                                   (SCREW['bore'] / 2, SCREW['head_recess']), (SCREW['bore'] / 2, top)])


def post(x, y, direction, tip=ZT, root=ZR + 0.2, bore_top=None):
    """Cover post, built tip-down as assembled: land on the PCB, captive nut above it."""
    q = P['post']
    o = revolve('post', x, y, [(q['land_diameter'] / 2, tip), (q['land_diameter'] / 2, tip + q['land_height']),
                               (q['diameter'] / 2, tip + q['land_height'] + q['cone_height']), (q['diameter'] / 2, root)])
    bore_top = bore_top if bore_top is not None else ZR - q['bore_stop_below_roof']
    boolean(o, cylinder('post bore', x, y, tip - 1, bore_top, SCREW['bore'] / 2))
    nz = tip + NUT['above_pcb']
    boolean(o, hex_pocket(x, y, nz, nz + NUT['pocket_height'], NUT['pocket_af'], direction))
    return o



NUT_SIDE = ['+x', '-x', '+x', '-x']   # every slot opens toward the middle of the case

# ------------------------------------------------------------------------ tray
c = SEAM['chamfer']
tray = shell('TRAY — print floor down', ARC_BOTTOM + [(0, ZS - c), (c, ZS), (TONGUE_OUT, ZS),
                                                      (TONGUE_OUT, TONGUE_TOP - 0.3), (TONGUE_OUT + 0.3, TONGUE_TOP)], case_c)
boolean(tray, shell('tray cavity', [(W, FLOOR), (W, TONGUE_TOP + 1)]))
for x, y in MOUNTS:
    boolean(tray, standoff(x, y), 'UNION')
s = P['standoff']
for x, y in CORNERS:   # no board here: the boss itself rises to the level of the PCB top and meets the cover post
    boolean(tray, cylinder('corner boss', x, y, FLOOR - 0.2, ZT, s['base_diameter'] / 2), 'UNION')
    # Square ends: a round cutter would leave knife edges on the tongue that cannot be printed.
    xa, xb = (X0 - 1, x) if x < 0 else (x, X1 + 1)
    boolean(tray, cube('tongue relief at post', (xa, y - 4.3, ZS), (xb, y + 4.7, TONGUE_TOP + 1)))
# Board rests: a shelf under the edge and a guide beside it. They carry the edges that
# have no screw, and centre the board while the cover is off.
R = P['rests']; rt, rc, ru, rl = R['thickness'] / 2, R['pcb_clearance'], R['under_board'], R['lead_in']


def rest(wall, edge):
    s_ = 1 if edge > wall else -1       # direction from the wall towards the board
    out = edge - s_ * rc
    return [(wall - 0.2 * s_, FLOOR - 0.2), (edge + s_ * ru, FLOOR - 0.2), (edge + s_ * ru, ZB), (out, ZB),
            (out, ZT - rl), (out - s_ * rl, ZT), (wall - 0.2 * s_, ZT)]


for y in R['left_y']:
    boolean(tray, extrude('rest', rest(IX0, 0), 'y', y - rt, y + rt), 'UNION')
for y in R['right_y']:
    boolean(tray, extrude('rest', rest(IX1, BX), 'y', y - rt, y + rt), 'UNION')
for x in R['front_x']:
    boolean(tray, extrude('rest', rest(IY0, -BY), 'x', x - rt, x + rt), 'UNION')
# Coax strain relief beside the board: the cable lies in the groove on top, a 2.5 mm tie
# passes through the slot underneath. The slot runs parallel to the wall, open at both ends.
bw = ANT['block_width'] / 2
block = cube('coax tie block', (ANT['block_inner_x'], AY - bw, FLOOR - 0.2), (IX1 + 0.2, AY + bw, ANT['block_top_z']))
ts0 = ANT['tie_slot_inner_x']
boolean(block, cube('tie slot', (ts0, AY - bw - 1, ANT['tie_slot_bottom_z']),
                    (ts0 + ANT['tie_slot_width'], AY + bw + 1, ANT['tie_slot_bottom_z'] + ANT['tie_slot_height'])))
boolean(block, cube('coax groove', (ANT['block_inner_x'] - 1, AY - ANT['groove_width'] / 2, ZS), (IX1 + 1, AY + ANT['groove_width'] / 2, ANT['block_top_z'] + 1)))
boolean(tray, block, 'UNION')
# The tongue is interrupted where the D-sub and the antenna coax cross the rim.
g = PORT['tongue_gap_half_width']
boolean(tray, cube('tongue gap at port', (max(CX - g, X0 + RC), Y0 - 1, ZS), (CX + g, Y0 + W + 0.5, TONGUE_TOP + 1)))
gw = ANT['tongue_gap_width'] / 2
boolean(tray, cube('tongue gap at coax', (X1 - W - 0.5, AY - gw, ZS), (X1 + 1, AY + gw, TONGUE_TOP + 1)))


def usb_cutter():
    """The USB-C opening: large enough for the plug's plastic body, half in the tray and half in the cover."""
    def ring(y, grow):
        w, h, r = USB['width'] / 2 + grow, USB['height'] / 2 + grow, USB['corner_radius'] + grow
        return [(UX + sx * (w - r) + r * cos(a), y, USB_Z + sz * (h - r) + r * sin(a))
                for q, (sx, sz) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1)))
                for a in [radians(90 * q + 90 * i / 12) for i in range(13)]]
    k = USB['chamfer']
    return stitch('USB cutter', [ring(Y1 - W - 1.0, 0), ring(Y1 - k, 0), ring(Y1, k), ring(Y1 + 2, k)])


boolean(tray, usb_cutter())
# Hidden vents. The shadow gap between cover and tray opens into a slim slot on each short side.
# Behind it the tongue stays as a baffle, only lower and thinner, so air gets a clear path
# up and over it while nothing can be seen, or fall, straight into the case.
V = P['vents']
VENTS = [((X0, 1) if v['side'] == 'left' else (X1, -1)) + (v['center_y'], v['length']) for v in V['openings']]
assert (V['baffle_top_z'] - ZS) / V['baffle_outer_inset'] > (V['slot_top_z'] - ZS) / SKIRT, 'a sight line would pass over the baffle'
assert W - V['baffle_outer_inset'] >= 0.6 and REBATE_TOP - V['baffle_top_z'] >= 0.6
for wall, s_, vy, vl in VENTS:
    assert Y0 + RC < vy - vl / 2 and vy + vl / 2 < Y1 - RC, 'vents must stay on the straight part of the side walls'
    boolean(tray, extrude('vent baffle cutter', [(wall + s_ * SKIRT, ZS), (wall + s_ * V['baffle_outer_inset'], ZS),
                                                  (wall + s_ * V['baffle_outer_inset'], V['baffle_top_z']), (wall + s_ * (W + 0.5), V['baffle_top_z']),
                                                  (wall + s_ * (W + 0.5), TONGUE_TOP + 1), (wall + s_ * SKIRT, TONGUE_TOP + 1)], 'y', vy - vl / 2, vy + vl / 2))
for x, y in SCREWS:
    boolean(tray, screw_cutter(x, y, ZT + 1))


def text_cutter(text, size, loc, depth, flip):
    curve = bpy.data.curves.new('label', 'FONT'); curve.body = text; curve.size = size
    curve.align_x = 'CENTER'; curve.extrude = depth; curve.resolution_u = 4
    o = bpy.data.objects.new('label cutter', curve); scratch_c.objects.link(o); o.location = loc
    if flip:
        o.rotation_euler.y = pi
    active(o); bpy.ops.object.convert(target='MESH')
    return bpy.context.object




LABEL = P['label']
boolean(tray, text_cutter(LABEL['text'], LABEL['size'], ((X0 + X1) / 2, (Y0 + Y1) / 2 - LABEL['size'] * 0.35, 0), LABEL['depth'], True))
clean(tray); mat(tray, tray_mat)

# ----------------------------------------------------------------------- cover
cover = shell('COVER — print top face down', [(c, ZC), (0, ZC + c)] + ARC_TOP, case_c)
boolean(cover, shell('cover cavity', [(SKIRT, ZS - 0.5), (SKIRT, REBATE_TOP), (W, REBATE_TOP), (W, ZR)]))
ch = PORT['chamfer']
boolean(cover, stitch('port cutter', [arch(CX, PORT['width'], PORT_TOP, PORT['corner_radius'], y, grow, ZS - 1)
                                      for y, grow in ((Y0 + W + 2, 0), (Y0 + ch, 0), (Y0, ch), (Y0 - 2, ch))]))
boolean(cover, usb_cutter())
boolean(cover, stitch('coax notch cutter', [[(x, along, z) for along, _, z in arch(AY, ANT['notch_width'], ANT['notch_top_z'], ANT['notch_width'] / 2, 0, 0, ZS - 1)]
                                            for x in (X1 - W - 0.7, X1 + 2)]))
for wall, s_, vy, vl in VENTS:   # the visible half of each vent: the cover's edge lifts by a millimetre
    boolean(cover, stitch('vent slot cutter', [[(x, along, z) for along, _, z in arch(vy, vl, V['slot_top_z'], V['end_radius'], 0, 0, ZS - 1)]
                                               for x in (wall - s_ * 1.0, wall + s_ * (SKIRT + 0.5))]))
for (x, y), side in zip(SCREWS, NUT_SIDE):
    # Built once per direction where the booleans are known to close, then moved: the exact
    # solver leaves an open edge at some of these positions.
    ox, oy = (4.0, -4.0) if side == '+x' else (96.0, -4.0)
    o = post(ox, oy, side)
    o.data.transform(Matrix.Translation((x - ox, y - oy, 0)))
    boolean(cover, o, 'UNION')
# Two ribs on the front wall end just above the board's front edge, so a pull on the
# vehicle cable cannot lift the edge that has no screws.
HD = P['hold_downs']
for x in HD['x']:
    (ya, yb), z0, zf = HD['tip_y'], ZT + HD['gap_above_pcb'], HD['full_above_z']
    boolean(cover, extrude('hold-down', [(IY0 - 0.2, zf), (ya, zf), (ya, z0), (yb, z0), (yb, ZR + 0.2), (IY0 - 0.2, ZR + 0.2)],
                           'x', x - HD['thickness'] / 2, x + HD['thickness'] / 2), 'UNION')


WM = P['wordmark']
WORD = json.loads((H / WM['file']).read_text())


def wordmark(z0, z1, name, c=scratch_c):
    """The name as one closed solid per letter, from the baked Inter outline (see make_wordmark.py)."""
    cap, track = WM['cap_height'], WM['tracking']
    glyphs = list(enumerate(WORD['glyphs']))
    xs = [p[0] + g['x'] + i * track for i, g in glyphs for loop in g['contours'] for p in loop['points']]
    x_mid = (min(xs) + max(xs)) / 2
    ox, oy = (X0 + X1) / 2 + WM['offset'][0], (Y0 + Y1) / 2 + WM['offset'][1]

    def area(pts):
        return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1])) / 2

    letters = []
    for i, g in glyphs:
        def place(loop):
            return [(ox + (p[0] + g['x'] + i * track - x_mid) * cap, oy + (p[1] - WM['vertical_centre']) * cap) for p in loop['points']]
        fills = sorted((place(k) for k in g['contours'] if not k['hole']), key=lambda q: -abs(area(q)))
        o = extrude_z('%s %s' % (name, g['char']), fills[0], z0, z1, c)
        for q in fills[1:]:       # strokes that overlap the main outline, e.g. the bar of "f"
            boolean(o, extrude_z('letter overlap', q, z0, z1), 'UNION')
        for k in g['contours']:   # enclosed counters of "e" and "a"
            if k['hole']:
                boolean(o, extrude_z('letter counter', place(k), z0 - 1, z1 + 1))
        letters.append(clean(o))
    return letters


TEXT_Z = HT - WM['depth']
for letter in wordmark(TEXT_Z, HT + 1, 'text pocket cutter'):
    boolean(cover, letter)
clean(cover); mat(cover, cover_mat)
# Optional second-colour fill: the same letters, exactly as deep as the pocket.
inlay_bm = bmesh.new()
for letter in wordmark(TEXT_Z, HT, 'text fill'):
    inlay_bm.from_mesh(letter.data); bpy.data.objects.remove(letter, do_unlink=True)
inlay_mesh = bpy.data.meshes.new('text inlay'); inlay_bm.to_mesh(inlay_mesh); inlay_bm.free()
inlay = bpy.data.objects.new('TEXT INLAY — optional second colour, same origin as cover', inlay_mesh); case_c.objects.link(inlay)
mat(inlay, text_mat)


# ------------------------------------------------------------------- fit gauge
gh = PORT_TOP - ZS
gauge = cube('TEST — gauge for the DB9 and USB-C openings', (0, 0, 0), (PORT['width'] + USB['width'] + 18, gh + 6, 2.4), test_c)

gauge_cut = stitch('gauge port', [arch(PORT['width'] / 2 + 6, PORT['width'], gh, PORT['corner_radius'], y, 0, -1) for y in (-4, 1)])
gauge_cut.data.transform(Matrix.Rotation(-pi / 2, 4, 'X')); clean(gauge_cut)   # XZ outline -> XY, extruded through the plate
boolean(gauge, gauge_cut)
w2, h2, r2 = USB['width'] / 2, USB['height'] / 2, USB['corner_radius']
gx = PORT['width'] + 12 + w2
pts = [(gx + sx * (w2 - r2) + r2 * cos(a), 9.0 + sz * (h2 - r2) + r2 * sin(a))
       for q, (sx, sz) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))) for a in [radians(90 * q + 90 * i / 12) for i in range(13)]]
boolean(gauge, extrude_z('gauge USB', pts, -1, 4))
clean(gauge); mat(gauge, cover_mat)
gauge.location.y = 30

# ------------------------------------------------------------ reference board
glb = (H / P['reference_glb']).resolve()
assert hashlib.sha256(glb.read_bytes()).hexdigest() == P['reference_glb_sha256'], 'reference GLB changed'
before = set(bpy.data.objects)
scene.unit_settings.scale_length = 1.0           # the KiCad GLB is in metres
bpy.ops.import_scene.gltf(filepath=str(glb))
bpy.context.view_layer.update()
imported = [o for o in bpy.data.objects if o not in before]
refs = []
for o in imported:
    if o.type != 'MESH' or not o.data.vertices:
        continue
    mesh = o.data.copy(); mesh.transform(Matrix.Scale(1000, 4) @ o.matrix_world)
    for v in mesh.vertices:
        v.co.z += ZB
    n = bpy.data.objects.new('REF ' + o.data.name, mesh); ref_c.objects.link(n); refs.append(n)
for o in imported:
    bpy.data.objects.remove(o, do_unlink=True)
scene.unit_settings.scale_length = 0.001


def bounds(o):
    pts = [o.matrix_world @ v.co for v in o.data.vertices]
    return [[min(v[i] for v in pts), max(v[i] for v in pts)] for i in range(3)]


pcb_ref = next(o for o in refs if o.name.endswith('_PCB'))
pcb_bounds = bounds(pcb_ref)
assert all(abs(pcb_bounds[i][j] - [[0, BX], [-BY, 0], [ZB, ZB + 1.52]][i][j]) < 0.03 for i in range(3) for j in range(2)), pcb_bounds
usb_bounds = bounds(next(o for o in refs if 'USB_C' in o.name))
assert abs(sum(usb_bounds[0]) / 2 - UX) < 0.03 and abs(sum(usb_bounds[2]) / 2 - USB_Z) < 0.03 and usb_bounds[1][1] <= USB['socket_face_y'] + 0.01, usb_bounds
for name, m in (('SIM7670G', steel), ('ESP32', steel), ('nanoSIM', steel), ('USB_C', steel)):
    for o in refs:
        if name in o.name and not o.name.endswith('(Shell)') or name in o.name and name in ('nanoSIM', 'USB_C'):
            mat(o, black if name == 'USB_C' and '.001' in o.name else m)
# KiCad's generic D-sub model is replaced by an envelope from the CONNFLY drawing; its solder-side depth is kept.
dsub_depth = ZB - min(bounds(o)[2][0] for o in refs if 'DSUB' in o.name)
for o in list(refs):
    if 'DSUB' in o.name:
        refs.remove(o); bpy.data.objects.remove(o, do_unlink=True)


def refbox(name, lo, hi, m):
    o = mat(cube('REF ' + name, lo, hi, ref_c), m); refs.append(o); return o


def refcyl(name, x, y, z0, z1, r, m, seg=48, c=ref_c, phase=0.0):
    o = mat(cylinder('REF ' + name, x, y, z0, z1, r, c, seg, phase), m)
    if c is ref_c:
        refs.append(o)
    return o


FY = FLANGE_Y; LOCK = 24.99 / 2
refbox('J1 insulating body — drawing envelope', (CX - 15.4, FY + 0.4, ZT), (CX + 15.4, FY + 12.4, ZT + 12.55), black)
refbox('J1 flange — drawing envelope', (CX - 15.4, FY, ZT), (CX + 15.4, FY + 0.4, ZT + 12.55), steel)
d_shell = refbox('J1 male shell — envelope', (CX - 8.46, FY - 6.1, AXIS_Z - 4.025), (CX + 8.46, FY + 0.02, AXIS_Z + 4.025), steel)
boolean(d_shell, cube('connector face opening', (CX - 7.65, FY - 6.3, AXIS_Z - 3.275), (CX + 7.65, FY + 0.2, AXIS_Z + 3.275)))
for xx in (CX - LOCK, CX + LOCK):
    lock = refcyl('J1 4-40 jack screw — about 5 mm projection', 0, 0, -2.5, 2.5, 4.8 / (2 * cos(pi / 6)), steel, seg=6)
    lock.data.transform(Matrix.Translation((xx, FY - 2.5, AXIS_Z)) @ Matrix.Rotation(pi / 2, 4, 'X'))
for row_z, xs in ((AXIS_Z + 1.42, [CX + 2.77 * k for k in (-2, -1, 0, 1, 2)]), (AXIS_Z - 1.42, [CX + 2.77 * k for k in (-1.5, -0.5, 0.5, 1.5)])):
    for xx in xs:
        pin = refcyl('J1 contact', 0, 0, -1.6, 1.6, 0.32, gold, seg=16)
        pin.data.transform(Matrix.Translation((xx, FY - 4.2, row_z)) @ Matrix.Rotation(pi / 2, 4, 'X'))
for xx in (CX - LOCK, CX + LOCK):
    refcyl('J1 board lock — KiCad model depth', xx, -34.08, ZB - dsub_depth, ZB, 1.6, steel)
refbox('J1 solder tails — KiCad model depth', (9.7, -36.3, ZB - dsub_depth), (22.4, -31.9, ZB), steel)

# Bought hardware, shown assembled. M2.5 x 16 is drawn; 12 and 14 mm also reach the nut.
hardware = []
for x, y in SCREWS:
    seat = SCREW['head_recess']
    hardware.append(refcyl('M2.5 x 16 screw shank', x, y, seat, seat + 16, 1.25, steel, 24, hardware_c))
    hardware.append(refcyl('M2.5 pan head', x, y, seat - 2.05, seat - 0.05, 2.5, steel, 32, hardware_c))
nuts = [refcyl('M2.5 nut', x, y, NUT_Z + 0.05, NUT_Z + 0.05 + NUT['thickness_nominal'], NUT['af_nominal'] / (2 * cos(pi / 6)), steel, 6, hardware_c)
        for x, y in SCREWS]

# Antenna for the pictures: J2, slack loop, tie block, out through the notch. Taoglas FXUB63, 96 x 21 mm.
cable_z = ZS + ANT['diameter'] / 2
JX, JY = FOOTPRINT_AT['J2'][0], -FOOTPRINT_AT['J2'][1]
coax_pts = [(JX, JY, ZT + 2.3), (JX - 6, JY - 1, ZT + 3.4), (JX - 10, JY - 8, ZT + 4.6), (JX - 4, JY - 16, ZT + 4.6), (JX + 7, JY - 13, ZT + 4.0),
            (87.5, AY, cable_z + 1.0), (91, AY, cable_z + 0.05), (X1 + 1, AY, cable_z), (X1 + 10, AY, cable_z - 2.0), (X1 + 22, AY + 6, 1.0),
            (X1 + 27, AY + 24, 0.75), (X1 + 14, AY + 42, 0.75), (X1 + 2, AY + 46, 0.75)]
curve = bpy.data.curves.new('REF antenna coax', 'CURVE'); curve.dimensions = '3D'
curve.bevel_depth = ANT['diameter'] / 2; curve.bevel_resolution = 4; curve.resolution_u = 16
sp = curve.splines.new('NURBS'); sp.points.add(len(coax_pts) - 1)
for p, co in zip(sp.points, coax_pts):
    p.co = (*co, 1)
sp.use_endpoint_u = True; sp.order_u = 4
coax = bpy.data.objects.new('REF Taoglas FXUB63 coax — routing sketch', curve); ref_c.objects.link(coax)
coax.data.materials.append(coax_mat)
plug = mat(cylinder('REF U.FL plug', JX, JY, ZT + 1.2, ZT + 2.7, 1.6, ref_c), gold)
flex = mat(cube('REF antenna flex element 96 x 21', (X1 + 3 - 96, AY + 38, 0.1), (X1 + 3, AY + 59, 0.35), ref_c), flex_mat)
antenna = [coax, plug, flex]
# A USB-C plug, fully seated: its plastic body stops at the socket face.
pw, ph = USB['plug_body']
usb_plug = mat(shell('REF USB-C plug body, 12.35 x 6.5', [(0.6, 0), (0, 0.6), (0, 24), (0.6, 24.6)], ref_c, (-pw / 2, pw / 2, -ph / 2, ph / 2), 3.0), black)
usb_plug.data.transform(Matrix.Translation((UX, USB['socket_face_y'] + 0.05, USB_Z)) @ Matrix.Rotation(-pi / 2, 4, 'X')); clean(usb_plug)
usb_wire = cylinder('REF USB cable', 0, 0, 24.6, 70, 1.9, ref_c)
usb_wire.data.transform(Matrix.Translation((UX, USB['socket_face_y'], USB_Z)) @ Matrix.Rotation(-pi / 2, 4, 'X')); mat(clean(usb_wire), black)
usb_demo = [usb_plug, usb_wire]


# ---------------------------------------------------------------------- checks
def mesh_report(o):
    bm = bmesh.new(); bm.from_mesh(o.data)
    invalid = sum(not e.is_manifold for e in bm.edges)
    volume = bm.calc_volume(signed=True)
    unseen = set(bm.verts); components = 0
    while unseen:
        components += 1; stack = [unseen.pop()]
        while stack:
            v = stack.pop()
            for e in v.link_edges:
                w = e.other_vert(v)
                if w in unseen:
                    unseen.remove(w); stack.append(w)
    if invalid:
        for e in bm.edges:
            if not e.is_manifold:
                print('NON-MANIFOLD', o.name, [tuple(round(c, 3) for c in v.co) for v in e.verts], len(e.link_faces))
    b = bounds(o)
    result = {'bounds_mm': b, 'dimensions_mm': [v[1] - v[0] for v in b], 'nonmanifold_edges': invalid,
              'connected_solids': components, 'volume_mm3': volume, 'faces': len(bm.faces), 'vertices': len(bm.verts)}
    bm.free(); return result


def bvh(o):
    return BVHTree.FromPolygons([o.matrix_world @ v.co for v in o.data.vertices],
                                [list(f.vertices) for f in o.data.polygons], all_triangles=False, epsilon=0.00001)


def volume(o):
    bm = bmesh.new(); bm.from_mesh(o.data)
    v = abs(bm.calc_volume(signed=True)); bm.free()
    return v


def overlap_volume(a, b):
    """Shared volume of two parts: V(a) + V(b) - V(a union b).

    The union of parts that only touch is still a closed solid, so this stays exact where a
    direct intersection would return zero-thickness sheets.
    """
    x = a.copy(); x.data = a.data.copy(); scratch_c.objects.link(x)
    y = b.copy(); y.data = b.data.copy(); scratch_c.objects.link(y)
    separate = volume(x) + volume(y)
    boolean(x, y, 'UNION')
    shared = separate - volume(x)
    bpy.data.objects.remove(x, do_unlink=True)
    return max(shared, 0.0)


bpy.context.view_layer.update()
printable = [tray, cover, inlay, gauge]
reports = {o.name: mesh_report(o) for o in printable}
for name, r in reports.items():
    assert r['nonmanifold_edges'] == 0, (name, r)
    assert r['connected_solids'] == (len(WORD['glyphs']) if name == inlay.name else 1), (name, r)   # the inlay is one solid per letter
    assert r['volume_mm3'] > 0, (name, r)
case_overlap = overlap_volume(tray, cover)
assert case_overlap < 0.01, case_overlap
inlay_overlap = overlap_volume(cover, inlay)
assert inlay_overlap < 0.01, inlay_overlap
collisions = []
for part in (tray, cover):
    tree = bvh(part)
    for o in refs + hardware + nuts + [usb_plug]:
        # The board intentionally rests on the standoffs and shelves and under the cover posts.
        if any(s_ in o.name for s_ in ('_PCB', 'silkscreen', '_pad', 'soldermask')):
            continue
        if tree.overlap(bvh(o)):
            collisions.append({'case': part.name, 'reference': o.name})
assert not collisions, collisions


def nearest(part, skip=()):
    """Smallest distance from any component surface vertex to a printed part, per component."""
    tree = bvh(part); found = []
    for o in refs:
        if any(s_ in o.name for s_ in ('_PCB', 'silkscreen', '_pad', 'soldermask')):
            continue
        found.append((min(tree.find_nearest(o.matrix_world @ v.co)[3] for v in o.data.vertices), o.name))
    return [(round(d, 2), n) for d, n in sorted(found)[:6]]


def copper_under(points):
    """Pads or test points that a printed contact patch would touch, from the exported pad layer."""
    tree = [bvh(o) for o in refs if '_pad' in o.name]
    hits = []
    for x0, x1, y0, y1, z in points:
        probe = cube('probe', (x0, y0, z - 0.3), (x1, y1, z + 0.3)); t = bvh(probe)
        if any(k.overlap(t) for k in tree):
            hits.append((x0, x1, y0, y1, z))
        bpy.data.objects.remove(probe, do_unlink=True)
    return hits


ru_ = P['rests']['under_board']
patches = [(0.02, ru_, y - rt, y + rt, ZB) for y in R['left_y']] + [(BX - ru_, BX - 0.02, y - rt, y + rt, ZB) for y in R['right_y']] + \
          [(x - rt, x + rt, -BY + 0.02, -BY + ru_, ZB) for x in R['front_x']] + \
          [(x - HD['thickness'] / 2, x + HD['thickness'] / 2, *HD['tip_y'], ZT) for x in HD['x']]
assert not copper_under(patches), copper_under(patches)


def top_of(fragment):
    return max(bounds(o)[2][1] for o in refs if fragment in o.name)


tallest = max(bounds(o)[2][1] for o in refs)
clearances = {
    'roof_above_tallest_part': ZR - tallest,
    'roof_above_db9_body': ZR - top_of('J1 insulating body'),
    'roof_above_c15': ZR - top_of('CP_Elec'),
    'floor_below_db9_solder_side': (ZB - dsub_depth) - FLOOR,
    'tray_rim_below_dsub_shell': (AXIS_Z - 4.025) - ZS,
    'port_side_gap_to_screwlock_corners': PORT['width'] / 2 - (LOCK + 4.8 / (2 * cos(pi / 6))),
    'port_top_above_dsub_shell': PORT_TOP - (AXIS_Z + 4.025),
    'front_wall_inside_face_to_db9_flange': FY - IY0,
    'db9_shell_beyond_front_face': Y0 - (FY - 6.1),
    'front_face_to_nearest_possible_mating_flange': Y0 - (FY - 4.8),
    'usb_opening_around_plug_sides': (USB['width'] - pw) / 2,
    'usb_opening_around_plug_height': (USB['height'] - ph) / 2,
    'rear_wall_inside_face_to_usb_socket': IY1 - USB['socket_face_y'],
    'coax_notch_above_cable': ANT['notch_top_z'] - (ZS + ANT['diameter']),
    'vent_baffle_above_slot_top': V['baffle_top_z'] - V['slot_top_z'],
    'screw_tip_below_bore_end': {str(n): (ZR - P['post']['bore_stop_below_roof']) - (SCREW['head_recess'] + n) for n in SCREW['lengths_mm']},
    'thread_past_nut': {str(n): (SCREW['head_recess'] + n) - (NUT_Z + NUT['thickness_nominal']) for n in SCREW['lengths_mm']},
}
assert all(v > 0.5 for k, v in clearances.items() if not isinstance(v, dict)), clearances
assert all(v >= 0.9 for v in clearances['screw_tip_below_bore_end'].values()), clearances
assert all(v >= 0.9 for v in clearances['thread_past_nut'].values()), clearances
close = {'tray': nearest(tray), 'cover': nearest(cover)}


# --------------------------------------------------------------------- exports
(H / 'print').mkdir(exist_ok=True)
FLIP = Matrix.Rotation(pi, 4, 'X')


def export_stl(o, name, orientation, flip=False, shift=None):
    out = o.copy(); out.data = o.data.copy(); scratch_c.objects.link(out)
    out.data.transform(out.matrix_world); out.matrix_world = Matrix.Identity(4)
    if flip:
        out.data.transform(FLIP)
    b = [[min(v.co[i] for v in out.data.vertices), max(v.co[i] for v in out.data.vertices)] for i in range(3)]
    shift = Vector(shift) if shift is not None else Vector([v[0] for v in b])
    out.data.transform(Matrix.Translation(-shift)); out.data.update(); bpy.context.view_layer.update()
    active(out)
    path = H / 'print' / name
    bpy.ops.wm.stl_export(filepath=str(path), export_selected_objects=True, use_scene_unit=False, global_scale=1.0, apply_modifiers=True)
    blob = path.read_bytes(); n = struct.unpack_from('<I', blob, 80)[0]
    assert len(blob) == 84 + 50 * n
    coords = []
    for i in range(n):
        coords.extend(struct.unpack_from('<9f', blob, 84 + 50 * i + 12))
    bb = [[min(coords[j::3]), max(coords[j::3])] for j in range(3)]
    assert all(abs((bb[i][1] - bb[i][0]) - (b[i][1] - b[i][0])) < 0.01 for i in range(3))
    assert abs(bb[2][0]) < 0.01, bb
    bpy.data.objects.remove(out, do_unlink=True)
    return {'file': str(path.relative_to(H)), 'sha256': hashlib.sha256(blob).hexdigest(), 'triangles': n,
            'bounds_mm': bb, 'print_orientation': orientation, 'support_free_check': overhangs(coords)}, shift


def overhangs(coords):
    """Downward-facing area in the exported print orientation, from the STL triangles themselves.

    Faces on the bed are ignored. "Ceilings" are flat, bridged roofs (nut seats, tie slot,
    screw-head recesses, text pockets); "steep" is anything else more than 45 degrees
    from vertical, which would need support.
    """
    ceilings, steep = {}, 0.0
    for i in range(0, len(coords), 9):
        a, b, c3 = Vector(coords[i:i + 3]), Vector(coords[i + 3:i + 6]), Vector(coords[i + 6:i + 9])
        normal = (b - a).cross(c3 - a); area = normal.length / 2
        if area < 1e-9 or min(a.z, b.z, c3.z) < 0.05:
            continue
        nz = normal.z / normal.length
        if nz < -0.999:
            level = ceilings.setdefault(round(a.z, 2), {'area_mm2': 0.0, 'x': [a.x, a.x], 'y': [a.y, a.y]})
            level['area_mm2'] += area
            for v in (a, b, c3):
                level['x'] = [min(level['x'][0], v.x), max(level['x'][1], v.x)]
                level['y'] = [min(level['y'][0], v.y), max(level['y'][1], v.y)]
        elif nz < -0.7072:
            steep += area
    return {'steep_overhang_area_mm2': round(steep, 3),
            'bridged_ceilings': [{'z_mm': z, 'area_mm2': round(v['area_mm2'], 2)} for z, v in sorted(ceilings.items()) if v['area_mm2'] > 0.01]}


exports = []
e, _ = export_stl(tray, 'leafy-4g-case-tray.stl', 'floor down, as modelled'); exports.append(e)
e, cover_shift = export_stl(cover, 'leafy-4g-case-cover.stl', 'top face down', flip=True); exports.append(e)
# The inlay shares the cover's origin so the slicer can load both files as one object.
e, _ = export_stl(inlay, 'leafy-4g-case-cover-text-inlay.stl', 'top face down, same origin as the cover', flip=True, shift=cover_shift); exports.append(e)
e, _ = export_stl(gauge, 'OPTIONAL-opening-gauge.stl', 'flat'); exports.append(e)
assert all(x['support_free_check']['steep_overhang_area_mm2'] < 0.5 for x in exports), [(x['file'], x['support_free_check']) for x in exports]

passage = min(V['slot_top_z'] - ZS, V['baffle_outer_inset'] - SKIRT, REBATE_TOP - V['baffle_top_z'])
validation = {
    'revision': P['revision'], 'units': 'mm', 'pcb_sha256': PCB_SHA, 'reference_glb_sha256': P['reference_glb_sha256'],
    'mounts_from_native_pcb': MOUNTS, 'corner_screws_beside_board': CORNERS, 'imported_pcb_bounds_mm': pcb_bounds, 'imported_usb_bounds_mm': usb_bounds,
    'external_dimensions_mm': [X1 - X0, Y1 - Y0, HT],
    'levels_mm': {'floor_top': FLOOR, 'pcb_underside': ZB, 'pcb_top': ZT, 'tray_rim': ZS, 'cover_edge': ZC,
                  'connector_axis': AXIS_Z, 'port_top': PORT_TOP, 'usb_axis': USB_Z, 'roof_underside': ZR, 'top': HT},
    'clearances_mm': clearances, 'closest_components_mm': close,
    'vents': {'openings': V['openings'], 'visible_slot_height_mm': V['slot_top_z'] - ZS, 'narrowest_passage_mm': round(passage, 3),
              'free_area_mm2': round(passage * sum(v['length'] for v in V['openings']), 1)},
    'mesh_reports': reports, 'printed_volume_cm3': round((reports[tray.name]['volume_mm3'] + reports[cover.name]['volume_mm3']) / 1000, 1),
    'tray_cover_intersection_mm3': case_overlap, 'cover_inlay_intersection_mm3': inlay_overlap,
    'reference_surface_collisions': collisions, 'copper_under_contact_patches': [],
    'boolean_steps_redone_with_manifold_solver': SOLVER_FALLBACKS, 'stl_exports': exports,
}
(H / 'validation.json').write_text(json.dumps(validation, indent=2) + '\n')
print('CLOSEST', json.dumps(close)); print('CLEAR', json.dumps(clearances)); print('FALLBACK', SOLVER_FALLBACKS)
for x in exports:
    print('STL', x['file'], x['bounds_mm'], x['support_free_check'])


# --------------------------------------------------------------------- studio
def shade(o, angle=32):
    bm = bmesh.new(); bm.from_mesh(o.data)
    for f in bm.faces:
        f.smooth = True
    for e in bm.edges:
        e.smooth = len(e.link_faces) == 2 and e.calc_face_angle(0) < radians(angle)
    bm.to_mesh(o.data); bm.free()


for o in [tray, cover, inlay, gauge] + hardware + nuts + usb_demo:
    shade(o)
bpy.data.collections.remove(scratch_c)
test_c.hide_render = True

groups = {}
for key, members in (('tray', [tray]), ('board', refs + antenna + usb_demo), ('cover', [cover, inlay] + nuts), ('screws', hardware)):
    e = bpy.data.objects.new('GROUP ' + key, None); scene.collection.objects.link(e)
    e.empty_display_type = 'PLAIN_AXES'; e.empty_display_size = 6
    for o in members:
        o.parent = e
    groups[key] = e
assembly = bpy.data.objects.new('ASSEMBLY', None); scene.collection.objects.link(assembly)
for e in groups.values():
    e.parent = assembly
MX, MY = (X0 + X1) / 2, (Y0 + Y1) / 2


def show(objects, visible):
    for o in objects:
        o.hide_render = not visible


show(usb_demo, False)
if RENDER:
    (H / 'previews').mkdir(exist_ok=True)
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 64
    scene.cycles.use_denoising = True
    prefs = bpy.context.preferences.addons['cycles'].preferences
    try:                                  # the Mac's GPU when there is one
        prefs.compute_device_type = 'METAL'; prefs.get_devices()
        for d in prefs.devices:
            d.use = True
        scene.cycles.device = 'GPU'
    except TypeError:
        scene.cycles.device = 'CPU'
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = 1800, 1350, 100
    scene.view_settings.view_transform = 'AgX'
    try:
        scene.view_settings.look = 'AgX - Medium High Contrast'
    except TypeError:
        pass
    scene.render.image_settings.file_format = 'PNG'
    world = scene.world or bpy.data.worlds.new('World'); scene.world = world
    world.use_nodes = True
    world.node_tree.nodes['Background'].inputs['Color'].default_value = (0.62, 0.64, 0.66, 1)
    world.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.42
    mat(cube('STUDIO ground', (-900, -900, -1.5), (900, 900, -0.02), studio_c), ground_mat)
    CENTRE = Vector((MX, MY, HT / 2))

    def area(name, loc, power, size):
        d = bpy.data.lights.new(name, 'AREA'); d.energy = power; d.shape = 'DISK'; d.size = size
        o = bpy.data.objects.new(name, d); studio_c.objects.link(o); o.location = loc
        o.rotation_euler = (CENTRE - o.location).to_track_quat('-Z', 'Y').to_euler()
        return o

    area('Key softbox', (-210, -230, 330), 1500000, 260)
    area('Fill softbox', (330, -90, 190), 450000, 240)
    area('Rear rim', (60, 360, 240), 800000, 220)
    camdata = bpy.data.cameras.new('Camera'); cam = bpy.data.objects.new('Camera', camdata)
    studio_c.objects.link(cam); scene.camera = cam
    camdata.clip_start = 1; camdata.clip_end = 5000
    ONLY = [a.split('=')[1].split(',') for a in ARGS if a.startswith('--only=')]

    def shot(name, loc, target, lens=90):
        if ONLY and name[:2] not in ONLY[0]:
            return
        cam.location = loc; camdata.lens = lens
        cam.rotation_euler = (Vector(target) - cam.location).to_track_quat('-Z', 'Y').to_euler()
        scene.render.filepath = str(H / 'previews' / name)
        bpy.ops.render.render(write_still=True)

    lid = [cover, inlay] + nuts
    show(antenna, False)
    shot('01-closed-front.png', (-190, -350, 200), (MX, MY, 9), 95)
    shot('08-side-vent.png', (-260, -110, 50), (X0, -22, 11), 150)
    show(antenna, True); show(usb_demo, True)
    shot('02-closed-rear.png', (250, 330, 190), (MX + 8, MY + 18, 6), 80)
    show(usb_demo, False)
    show(lid + hardware, False)
    shot('03-open-with-board.png', (-140, -290, 260), (MX + 6, MY + 10, 6), 80)
    show(refs + antenna, False)
    shot('04-empty-tray.png', (-140, -290, 260), (MX, MY, 3), 95)
    show(refs + hardware + lid, True)
    groups['tray'].location.z = 22; groups['board'].location.z = 38; groups['cover'].location.z = 72; groups['screws'].location.z = 0
    shot('05-exploded.png', (-250, -430, 260), (MX, MY, 50), 85)
    for e in groups.values():
        e.location.z = 0
    # Upside down on the bench: the hidden screws and the label.
    assembly.rotation_euler.y = pi; assembly.location = (X0 + X1, 0, HT)
    shot('06-underside.png', (-190, -350, 240), (MX, MY, 12), 95)
    show(refs + hardware + [tray], False)
    shot('07-cover-inside-as-printed.png', (-170, -310, 290), (MX, MY, 6), 95)
    assembly.rotation_euler.y = 0; assembly.location = (0, 0, 0)
    show(refs + hardware + [tray], True)
    # Same scale, side by side with the printed Rev G case v3 (its STLs, unchanged).
    old = []
    for stl, m, flipped in (('leafy-g5-case-tray.stl', tray_mat, False), ('leafy-g5-case-cover.stl', cover_mat, True), ('leafy-g5-case-cover-text-inlay.stl', text_mat, True)):
        before_import = set(bpy.data.objects)
        bpy.ops.wm.stl_import(filepath=str((H / '../rev-g-v3/print' / stl).resolve()))
        o = next(x for x in bpy.data.objects if x not in before_import)
        if flipped:   # undo the print orientation
            o.data.transform(Matrix.Translation((0, 114, 26)) @ Matrix.Rotation(pi, 4, 'X'))
        o.data.transform(Matrix.Translation((X0 - 22 - 114, Y0, 0)))
        o.name = 'COMPARISON v3 ' + stl; move(o, studio_c); shade(o); old.append(mat(o, m))
    shot('09-size-next-to-rev-g.png', (-160, -520, 330), (-24, 2, 6), 72)
    for o in old:
        bpy.data.objects.remove(o, do_unlink=True)

# Saved scene: cover lifted so the board is visible; set GROUP cover Z to 0 to close it.
show(antenna + usb_demo, True)
groups['cover'].location.z = 45
groups['cover'].name = 'GROUP cover — Z=0 closed, Z=45 lifted'
studio_c.hide_viewport = True
test_c.hide_viewport = True
scene['Assembly instructions'] = ('Millimetres. Select "GROUP cover" and set Location Z to 0 mm to close the case. '
                                  'Only the STL files in print/ are printable; the board, screws, nuts, antenna and USB plug are references.')
bpy.context.preferences.filepaths.save_version = 0   # no .blend1 backup beside the scene
if not any(a.startswith('--only=') for a in ARGS):
    bpy.ops.wm.save_as_mainfile(filepath=str(H / 'leafy-4g-enclosure-v1.blend'), compress=True)
print('SUCCESS: %s — %.1f x %.1f x %.1f mm' % (P['revision'], X1 - X0, Y1 - Y0, HT))
