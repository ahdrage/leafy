"""Build the Leafy G.5 enclosure v3 with Blender's bundled Python.

Run from the repository root:

    /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup \
        --python-exit-code 1 --python enclosure/rev-g-v3/build_enclosure.py

Append "-- --no-render" to rebuild geometry, checks and STLs without the previews.

The native KiCad board is read-only and is the source of the mounting holes.
Every printable solid is exported alone; the board, screws, nuts and antenna in
the scene are labelled reference objects, never prints.

Coordinates are millimetres. X is board-right, Y is board-up (KiCad Y negated),
Z is up from the surface the case stands on. The board occupies X 0..100 and
Y -100..0. The DB9 faces -Y (front); the antenna cable leaves at +Y (back).
"""
from pathlib import Path
from math import sin, cos, pi, radians, sqrt, asin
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
MOUNTS = [(FOOTPRINT_AT[r][0], -FOOTPRINT_AT[r][1]) for r in ('H1', 'H2', 'H3', 'H4')]
assert MOUNTS == [tuple(p) for p in P['pcb_mounts']], MOUNTS
# J1 pin 1 is the footprint origin; pin 3 is the connector centre line.
assert abs(FOOTPRINT_AT['J1'][0] + 2 * 2.77 - P['port']['center_x']) < 1e-6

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
ANT = P['antenna_cable']; AX = ANT['exit_x']
SCREW = P['screw']; NUT = P['nut']
NUT_Z = ZT + NUT['above_pcb']

assert ZT < ZS < AXIS_Z - 4.2, 'the tray rim must sit between the PCB top and the D-sub shell'
assert PORT_TOP + PORT['chamfer'] + 0.5 < HT - ARC_Z, 'port would cut into the rounded shoulder'
assert X0 + RC + 1.0 < CX - PORT['width'] / 2 - PORT['chamfer'], 'port would cut into the rounded corner'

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
ref_c = collection('02 REFERENCE — Leafy G.5 PCB and antenna, not for printing')
hardware_c = collection('03 REFERENCE — bought screws and nuts, not for printing')
test_c = collection('04 OPTIONAL — fit test pieces')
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
# Locating ribs centre the board over the standoffs and keep it there with the cover off.
R = P['ribs']; rt, rc, rl = R['thickness'] / 2, R['pcb_clearance'], R['lead_in']
IX0, IX1, IY0, IY1 = X0 + W, X1 - W, Y0 + W, Y1 - W


def rib(wall, edge):
    s = 1 if edge > wall else -1
    return [(wall - 0.2 * s, FLOOR - 0.2), (edge, FLOOR - 0.2), (edge, ZT - rl), (edge - rl * s, ZT), (wall - 0.2 * s, ZT)]


for y in R['left_y']:
    boolean(tray, extrude('rib', rib(IX0, -rc), 'y', y - rt, y + rt), 'UNION')
for y in R['right_y']:
    boolean(tray, extrude('rib', rib(IX1, BX + rc), 'y', y - rt, y + rt), 'UNION')
for x in R['back_x']:
    boolean(tray, extrude('rib', rib(IY1, rc), 'x', x - rt, x + rt), 'UNION')
for x in R['front_x']:
    boolean(tray, extrude('rib', rib(IY0, -BY - rc), 'x', x - rt, x + rt), 'UNION')
# Coax strain relief: the cable lies in the groove on top, a 2.5 mm tie passes
# through the slot underneath. The slot runs parallel to the wall and is open at both ends.
bw = ANT['block_width'] / 2
block = cube('coax tie block', (AX - bw, 0.6, FLOOR - 0.2), (AX + bw, IY1 + 0.2, ANT['block_top_z']))
ts0 = 1.6
boolean(block, cube('tie slot', (AX - bw - 1, ts0, ANT['tie_slot_bottom_z']),
                    (AX + bw + 1, ts0 + ANT['tie_slot_width'], ANT['tie_slot_bottom_z'] + ANT['tie_slot_height'])))
boolean(block, cube('coax groove', (AX - ANT['groove_width'] / 2, 0, ZS), (AX + ANT['groove_width'] / 2, IY1 + 1, ANT['block_top_z'] + 1)))
boolean(tray, block, 'UNION')
# The tongue is interrupted where the D-sub and the antenna coax cross the rim.
g = PORT['tongue_gap_half_width']
boolean(tray, cube('tongue gap at port', (CX - g, Y0 - 1, ZS), (CX + g, Y0 + W + 0.5, TONGUE_TOP + 1)))
gw = ANT['tongue_gap_width'] / 2
boolean(tray, cube('tongue gap at coax', (AX - gw, Y1 - W - 0.5, ZS), (AX + gw, Y1 + 1, TONGUE_TOP + 1)))
# Hidden vents. Along both sides the shadow gap between cover and tray opens into a slim slot.
# Behind it the tongue stays as a baffle, only lower and thinner, so air gets a clear path
# up and over it while nothing can be seen, or fall, straight into the case.
V = P['vents']
VENT_SIDES = [(X0, 1) if side == 'left' else (X1, -1) for side in V['sides']]
VY0, VY1 = V['center_y'] - V['length'] / 2, V['center_y'] + V['length'] / 2
assert Y0 + RC < VY0 and VY1 < Y1 - RC, 'vents must stay on the straight part of the side walls'
assert (V['baffle_top_z'] - ZS) / V['baffle_outer_inset'] > (V['slot_top_z'] - ZS) / SKIRT, 'a sight line would pass over the baffle'
assert W - V['baffle_outer_inset'] >= 0.6 and REBATE_TOP - V['baffle_top_z'] >= 0.6
for wall, s_ in VENT_SIDES:
    boolean(tray, extrude('vent baffle cutter', [(wall + s_ * SKIRT, ZS), (wall + s_ * V['baffle_outer_inset'], ZS),
                                                  (wall + s_ * V['baffle_outer_inset'], V['baffle_top_z']), (wall + s_ * (W + 0.5), V['baffle_top_z']),
                                                  (wall + s_ * (W + 0.5), TONGUE_TOP + 1), (wall + s_ * SKIRT, TONGUE_TOP + 1)], 'y', VY0, VY1))
for x, y in MOUNTS:
    boolean(tray, screw_cutter(x, y, ZB + 1))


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
boolean(cover, stitch('coax notch cutter', [arch(AX, ANT['notch_width'], ANT['notch_top_z'], ANT['notch_width'] / 2, y, 0, ZS - 1)
                                            for y in (Y1 - SKIRT - 0.7, Y1 + 2)]))
for wall, s_ in VENT_SIDES:   # the visible half of each vent: the cover's edge lifts by a millimetre
    boolean(cover, stitch('vent slot cutter', [[(x, along, z) for along, _, z in arch(V['center_y'], V['length'], V['slot_top_z'], V['end_radius'], 0, 0, ZS - 1)]
                                               for x in (wall - s_ * 1.0, wall + s_ * (SKIRT + 0.5))]))
for (x, y), side in zip(MOUNTS, NUT_SIDE):
    boolean(cover, post(x, y, side), 'UNION')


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

# ------------------------------------------------------------------ fit tests
coupon_box = (0, 40, 0, 20)
coupon = shell('TEST — screw, head recess and captive nut', [(0, 0), (0, FLOOR)], test_c, coupon_box, 4)
boolean(coupon, standoff(10, 10), 'UNION')
boolean(coupon, screw_cutter(10, 10, ZB + 1))
# The cover post is printed tip-up, exactly as it is in the real cover.
tip = FLOOR + 10
replica = post(30, 10, '+x', tip=-tip, root=-FLOOR + 0.2, bore_top=-FLOOR - 0.5)
replica.data.transform(Matrix.Scale(-1, 4, (0, 0, 1))); clean(replica)
boolean(coupon, replica, 'UNION')
clean(coupon); mat(coupon, cover_mat)

gh = PORT_TOP - ZS
gauge = cube('TEST — DB9 port gauge', (0, 0, 0), (PORT['width'] + 12, gh + 6, 2.4), test_c)
gauge_cut = stitch('gauge opening', [arch(PORT['width'] / 2 + 6, PORT['width'], gh, PORT['corner_radius'], y, 0, -1) for y in (-4, 1)])
gauge_cut.data.transform(Matrix.Rotation(-pi / 2, 4, 'X')); clean(gauge_cut)   # XZ outline -> XY, extruded through the plate
boolean(gauge, gauge_cut)
clean(gauge); mat(gauge, cover_mat)
gauge.location.y = 30   # beside the coupon in the scene; the STL is exported at its own origin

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
    if o.type != 'MESH':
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
    if not pts:
        return [[0, 0], [0, 0], [0, 0]]
    return [[min(v[i] for v in pts), max(v[i] for v in pts)] for i in range(3)]


pcb_ref = next(o for o in refs if o.name.endswith('_PCB'))
pcb_bounds = bounds(pcb_ref)
assert all(abs(pcb_bounds[i][j] - [[0, BX], [-BY, 0], [ZB, ZB + 1.49]][i][j]) < 0.03 for i in range(3) for j in range(2)), pcb_bounds
radio = next(o for o in refs if 'ESP32-C3-WROOM-02U' in o.name)
radio_bounds = bounds(radio)
assert all(abs(radio_bounds[i][j] - [[64, 82], [-14.9, -0.6]][i][j]) < 0.03 for i in range(2) for j in range(2)), radio_bounds
# KiCad's generic D-sub and radial-capacitor models are replaced by drawing-based
# envelopes (NorComp 182-009-113R561, actual C15 body). Their solder-side depth is kept.
dsub_depth = ZB - min(bounds(o)[2][0] for o in refs if 'DSUB' in o.name)
for o in list(refs):
    if 'DSUB' in o.name or 'CP_Radial' in o.name:
        refs.remove(o); bpy.data.objects.remove(o, do_unlink=True)


def refbox(name, lo, hi, m):
    o = mat(cube('REF ' + name, lo, hi, ref_c), m); refs.append(o); return o


def refcyl(name, x, y, z0, z1, r, m, seg=48, c=ref_c, phase=0.0):
    o = mat(cylinder('REF ' + name, x, y, z0, z1, r, c, seg, phase), m)
    if c is ref_c:
        refs.append(o)
    return o


refbox('J1 insulating body — drawing envelope', (CX - 15.4, -101.72, ZT), (CX + 15.4, -89.41, ZT + 12.55), black)
refbox('J1 flange — drawing envelope', (CX - 15.4, -102.12, ZT), (CX + 15.4, -101.72, ZT + 12.55), steel)
d_shell = refbox('J1 male shell — envelope', (CX - 8.46, -108.12, AXIS_Z - 4.025), (CX + 8.46, -102.1, AXIS_Z + 4.025), steel)
boolean(d_shell, cube('connector face opening', (CX - 7.65, -108.3, AXIS_Z - 3.275), (CX + 7.65, -101.9, AXIS_Z + 3.275)))
for xx in (CX - 12.495, CX + 12.495):
    lock = refcyl('J1 4-40 female screwlock — assumed 5 mm projection', 0, 0, -2.5, 2.5, 4.8 / (2 * cos(pi / 6)), steel, seg=6)
    lock.data.transform(Matrix.Translation((xx, -104.62, AXIS_Z)) @ Matrix.Rotation(pi / 2, 4, 'X'))
for row_z, xs in ((AXIS_Z + 1.42, [CX + 2.77 * k for k in (-2, -1, 0, 1, 2)]), (AXIS_Z - 1.42, [CX + 2.77 * k for k in (-1.5, -0.5, 0.5, 1.5)])):
    for xx in xs:
        pin = refcyl('J1 contact', 0, 0, -1.6, 1.6, 0.32, gold, seg=16)
        pin.data.transform(Matrix.Translation((xx, -106.3, row_z)) @ Matrix.Rotation(pi / 2, 4, 'X'))
for xx in (CX - 12.495, CX + 12.495):
    refcyl('J1 board lock — KiCad model depth', xx, -92.42, ZB - dsub_depth, ZB, 1.6, steel)
refbox('J1 solder tails — KiCad model depth', (15.2, -94.7, ZB - dsub_depth), (27.9, -90.2, ZB), steel)
refbox('F1 fuse body — conservative proxy', (41.5, -85.1, ZT), (44.5, -78.9, ZT + 3.5), fuse_mat)
refcyl('C15 FR47u63V — 6.3 mm x 11.2 mm', 12.25, -32, ZT, ZT + 11.2, 3.15, black)
refbox('U5 DYY14 — body envelope', (15.95, -45.15, ZT), (18.05, -40.85, ZT + 1.1), black)

# Bought hardware, shown assembled. M2.5 x 16 is drawn; 12 and 14 mm also reach the nut.
hardware = []
for x, y in MOUNTS:
    seat = SCREW['head_recess']
    hardware.append(refcyl('M2.5 x 16 screw shank', x, y, seat, seat + 16, 1.25, steel, 24, hardware_c))
    hardware.append(refcyl('M2.5 pan head', x, y, seat - 2.05, seat - 0.05, 2.5, steel, 32, hardware_c))
nuts = [refcyl('M2.5 nut', x, y, NUT_Z + 0.05, NUT_Z + 0.05 + NUT['thickness_nominal'], NUT['af_nominal'] / (2 * cos(pi / 6)), steel, 6, hardware_c)
        for x, y in MOUNTS]

# Antenna lead for the pictures: U2 socket, slack loop, tie block, out through the notch.
cable_z = ZS + ANT['diameter'] / 2
coax_pts = [(80.3, -2.9, ZT + 4.3), (80.3, -9, ZT + 4.6), (76, -20, ZT + 4.2), (66, -21, ZT + 3.4), (60.4, -13, ZT + 2.4),
            (AX, -3, cable_z + 0.5), (AX, 2, cable_z + 0.05), (AX, Y1 + 1, cable_z), (AX, Y1 + 14, cable_z - 2.5), (AX + 5, Y1 + 32, 0.9),
            (AX + 22, Y1 + 50, 0.6), (AX + 46, Y1 + 52, 0.6), (AX + 62, Y1 + 40, 0.6)]
curve = bpy.data.curves.new('REF antenna coax', 'CURVE'); curve.dimensions = '3D'
curve.bevel_depth = ANT['diameter'] / 2; curve.bevel_resolution = 4; curve.resolution_u = 16
sp = curve.splines.new('NURBS'); sp.points.add(len(coax_pts) - 1)
for p, co in zip(sp.points, coax_pts):
    p.co = (*co, 1)
sp.use_endpoint_u = True; sp.order_u = 4
coax = bpy.data.objects.new('REF Molex 1461530300 coax — routing sketch', curve); ref_c.objects.link(coax)
coax.data.materials.append(coax_mat)
plug = mat(cube('REF MHF I plug', (78.8, -4.3, ZT + 3.0), (81.8, -0.9, ZT + 5.0), ref_c), gold)
flex = mat(cube('REF antenna flex element 34.9 x 9', (0, -4.5, 0), (34.9, 4.5, 0.25), ref_c), flex_mat)
flex.data.transform(Matrix.Translation((AX + 62, Y1 + 40, 0.35)) @ Matrix.Rotation(radians(-38), 4, 'Z'))
antenna = [coax, plug, flex]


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
printable = [tray, cover, inlay, coupon, gauge]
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
    for o in refs + hardware + nuts:
        # The board intentionally rests on the standoffs and under the cover posts.
        if any(s in o.name for s in ('_PCB', 'silkscreen', '_pad', 'soldermask')):
            continue
        if tree.overlap(bvh(o)):
            collisions.append({'case': part.name, 'reference': o.name})
assert not collisions, collisions


def top_of(fragment):
    return max(bounds(o)[2][1] for o in refs if fragment in o.name)


tallest = max(bounds(o)[2][1] for o in refs)
clearances = {
    'roof_above_tallest_part': ZR - tallest,
    'roof_above_db9_body': ZR - top_of('J1 insulating body'),
    'roof_above_c15': ZR - top_of('C15'),
    'roof_above_j3_header_pins': ZR - top_of('PinHeader'),
    'floor_below_db9_solder_side': (ZB - dsub_depth) - FLOOR,
    'tray_rim_below_dsub_shell': (AXIS_Z - 4.025) - ZS,
    'port_side_gap_to_screwlock_corners': PORT['width'] / 2 - (12.495 + 4.8 / (2 * cos(pi / 6))),
    'port_top_above_dsub_shell': PORT_TOP - (AXIS_Z + 4.025),
    'front_wall_inside_face_to_db9_flange': -102.12 - IY0,
    'db9_shell_beyond_front_face': Y0 - (-108.12),
    'front_face_to_nearest_possible_mating_flange': Y0 - (-102.12 - 4.8),
    'coax_notch_above_cable': ANT['notch_top_z'] - (ZS + ANT['diameter']),
    'vent_baffle_above_slot_top': V['baffle_top_z'] - V['slot_top_z'],
    'screw_tip_below_bore_end': {str(n): (ZR - P['post']['bore_stop_below_roof']) - (SCREW['head_recess'] + n) for n in SCREW['lengths_mm']},
    'thread_past_nut': {str(n): (SCREW['head_recess'] + n) - (NUT_Z + NUT['thickness_nominal']) for n in SCREW['lengths_mm']},
}
assert all(v > 0.5 for k, v in clearances.items() if not isinstance(v, dict)), clearances
assert all(v >= 0.9 for v in clearances['screw_tip_below_bore_end'].values()), clearances
assert all(v >= 0.9 for v in clearances['thread_past_nut'].values()), clearances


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
e, _ = export_stl(tray, 'leafy-g5-case-tray.stl', 'floor down, as modelled'); exports.append(e)
e, cover_shift = export_stl(cover, 'leafy-g5-case-cover.stl', 'top face down', flip=True); exports.append(e)
# The inlay shares the cover's origin so the slicer can load both files as one object.
e, _ = export_stl(inlay, 'leafy-g5-case-cover-text-inlay.stl', 'top face down, same origin as the cover', flip=True, shift=cover_shift); exports.append(e)
e, _ = export_stl(coupon, 'OPTIONAL-fastener-fit-test.stl', 'plate down'); exports.append(e)
e, _ = export_stl(gauge, 'OPTIONAL-port-gauge.stl', 'flat'); exports.append(e)

validation = {
    'revision': P['revision'], 'units': 'mm', 'pcb_sha256': PCB_SHA, 'reference_glb_sha256': P['reference_glb_sha256'],
    'mounts_from_native_pcb': MOUNTS, 'imported_pcb_bounds_mm': pcb_bounds, 'imported_radio_bounds_mm': radio_bounds,
    'external_dimensions_mm': [X1 - X0, Y1 - Y0, HT],
    'levels_mm': {'floor_top': FLOOR, 'pcb_underside': ZB, 'pcb_top': ZT, 'tray_rim': ZS, 'cover_edge': ZC,
                  'connector_axis': AXIS_Z, 'port_top': PORT_TOP, 'roof_underside': ZR, 'top': HT},
    'clearances_mm': clearances,
    'vents': {'sides': V['sides'], 'slot_length_mm': V['length'], 'visible_slot_height_mm': V['slot_top_z'] - ZS,
              'narrowest_passage_mm': round(min(V['slot_top_z'] - ZS, V['baffle_outer_inset'] - SKIRT, REBATE_TOP - V['baffle_top_z']), 3),
              'free_area_mm2': round(len(V['sides']) * V['length'] * min(V['slot_top_z'] - ZS, V['baffle_outer_inset'] - SKIRT, REBATE_TOP - V['baffle_top_z']), 1),
              'line_of_sight': 'blocked: the baffle stands %.1f mm above the slot and no straight line clears both the cover edge and the baffle' % (V['baffle_top_z'] - V['slot_top_z'])},
    'mesh_reports': reports,
    'tray_cover_intersection_mm3': case_overlap, 'cover_inlay_intersection_mm3': inlay_overlap,
    'reference_surface_collisions': collisions, 'boolean_steps_redone_with_manifold_solver': SOLVER_FALLBACKS, 'stl_exports': exports,
    'limitations': [
        'Digital checks only: no part of this enclosure has been printed or fitted.',
        'DB9 geometry is a drawing envelope; the 4-40 screwlock projection (5 mm) and the cable hood are assumptions to check with the port gauge and the real cable.',
        'The solder-side depth under J1 is taken from the generic KiCad model (3.83 mm); trim long hand-soldered leads to less than 4 mm.',
        'Nut pockets, screw bores and the tongue-and-skirt joint depend on printer tolerance; print the fastener coupon first.',
        'ANT1 mounts outside the case. The coax in the scene is a routing sketch, not a measured cable.',
        'No weatherproofing, automotive thermal, vibration or flammability qualification is claimed.'],
}
(H / 'validation.json').write_text(json.dumps(validation, indent=2) + '\n')


# --------------------------------------------------------------------- studio
def shade(o, angle=32):
    bm = bmesh.new(); bm.from_mesh(o.data)
    for f in bm.faces:
        f.smooth = True
    for e in bm.edges:
        e.smooth = len(e.link_faces) == 2 and e.calc_face_angle(0) < radians(angle)
    bm.to_mesh(o.data); bm.free()


for o in [tray, cover, inlay, coupon, gauge] + hardware + nuts:
    shade(o)
bpy.data.collections.remove(scratch_c)
test_c.hide_render = True

groups = {}
for key, members in (('tray', [tray]), ('board', refs + antenna), ('cover', [cover, inlay] + nuts), ('screws', hardware)):
    e = bpy.data.objects.new('GROUP ' + key, None); scene.collection.objects.link(e)
    e.empty_display_type = 'PLAIN_AXES'; e.empty_display_size = 6
    for o in members:
        o.parent = e
    groups[key] = e
assembly = bpy.data.objects.new('ASSEMBLY', None); scene.collection.objects.link(assembly)
for e in groups.values():
    e.parent = assembly

if RENDER:
    (H / 'previews').mkdir(exist_ok=True)
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 96
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 2000
    scene.render.resolution_y = 1500
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = 'AgX'
    try:
        scene.view_settings.look = 'AgX - Medium High Contrast'
    except TypeError:
        pass
    scene.render.image_settings.file_format = 'PNG'
    scene.render.film_transparent = False
    world = scene.world or bpy.data.worlds.new('World'); scene.world = world
    world.use_nodes = True
    world.node_tree.nodes['Background'].inputs['Color'].default_value = (0.62, 0.64, 0.66, 1)
    world.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.42
    mat(cube('STUDIO ground', (-900, -900, -1.5), (900, 900, -0.02), studio_c), ground_mat)
    CENTRE = Vector(((X0 + X1) / 2, (Y0 + Y1) / 2, HT / 2))

    def area(name, loc, power, size):
        d = bpy.data.lights.new(name, 'AREA'); d.energy = power; d.shape = 'DISK'; d.size = size
        o = bpy.data.objects.new(name, d); studio_c.objects.link(o); o.location = loc
        o.rotation_euler = (CENTRE - o.location).to_track_quat('-Z', 'Y').to_euler()
        return o

    key = area('Key softbox', (-210, -260, 330), 1500000, 260)
    fill = area('Fill softbox', (330, -120, 190), 450000, 240)
    rim = area('Rear rim', (60, 330, 240), 800000, 220)
    camdata = bpy.data.cameras.new('Camera'); cam = bpy.data.objects.new('Camera', camdata)
    studio_c.objects.link(cam); scene.camera = cam
    camdata.lens = 90; camdata.clip_start = 1; camdata.clip_end = 5000

    def shot(name, loc, target, lens=90):
        cam.location = loc; camdata.lens = lens
        cam.rotation_euler = (Vector(target) - cam.location).to_track_quat('-Z', 'Y').to_euler()
        scene.render.filepath = str(H / 'previews' / name)
        bpy.ops.render.render(write_still=True)

    def show(objects, visible):
        for o in objects:
            o.hide_render = not visible

    lid = [cover, inlay] + nuts
    show(antenna, False)
    shot('01-closed-front.png', (-250, -430, 215), (46, -52, 9))
    shot('12-side-vent.png', (-330, -175, 62), (X0, -49, 11), 135)
    shot('10-text-black-inlay.png', (-20, -330, 250), (50, -44, 22), 135)
    inlay.hide_render = True      # the same cover printed alone: the name is simply etched in
    shot('11-text-etched-one-colour.png', (-20, -330, 250), (50, -44, 22), 135)
    inlay.hide_render = False
    show(antenna, True)
    shot('02-closed-rear.png', (330, 400, 200), (62, -30, 6))
    show(lid + hardware, False)
    shot('03-open-with-board.png', (-225, -400, 300), (48, -50, 6))
    show(refs + antenna, False)
    shot('04-empty-tray.png', (-225, -400, 300), (48, -50, 2))
    show(refs + antenna + hardware + lid, True); show(antenna, False)
    groups['tray'].location.z = 26; groups['board'].location.z = 44; groups['cover'].location.z = 86; groups['screws'].location.z = 2
    shot('05-exploded.png', (-330, -560, 330), (48, -50, 58))
    for e in groups.values():
        e.location.z = 0
    # Upside down on the bench: the hidden screws and the label.
    assembly.rotation_euler.y = pi; assembly.location = (X0 + X1, 0, HT)
    shot('06-underside.png', (-250, -430, 260), (50, -50, 12))
    # The cover alone, as it lies on the print bed, with the four nuts in their pockets.
    show(refs + hardware + [tray], False)
    shot('07-cover-inside-as-printed.png', (-250, -430, 300), (50, -50, 5))
    assembly.rotation_euler.y = 0; assembly.location = (0, 0, 0)
    show(lid, False)
    test_c.hide_render = False
    shot('08-fit-test-pieces.png', (-150, -210, 190), (22, 22, 4))
    test_c.hide_render = True
    show(refs + hardware + lid + [tray], True)
    # Same scale, side by side with the previous enclosure (its printable STLs, unchanged).
    old = []
    for stl, colour, flipped in (('leaf-rev-g-case-base.stl', (0.045, 0.065, 0.075), False), ('leaf-rev-g-case-lid.stl', (0.68, 0.74, 0.73), True)):
        before_import = set(bpy.data.objects)
        bpy.ops.wm.stl_import(filepath=str((H / '../rev-g-v2/print' / stl).resolve()))
        o = next(x for x in bpy.data.objects if x not in before_import)
        if flipped:   # undo the lid's print orientation: exterior face back on top of the 37.2 mm base
            o.data.transform(Matrix.Translation((0, 129.4, 39.6)) @ Matrix.Rotation(pi, 4, 'X'))
        o.data.transform(Matrix.Translation((X0 - 30 - 124.8, Y0, 0)))
        o.name = 'COMPARISON v2 ' + stl; move(o, studio_c); shade(o); old.append(mat(o, material('v2 ' + stl, colour)))
    shot('09-size-next-to-v2.png', (-190, -610, 330), (-36, -48, 10), 75)
    for o in old:
        bpy.data.objects.remove(o, do_unlink=True)
    show(antenna, True)

# Saved scene: cover lifted so the board is visible; set GROUP cover Z to 0 to close it.
groups['cover'].location.z = 45
groups['cover'].name = 'GROUP cover — Z=0 closed, Z=45 lifted'
studio_c.hide_viewport = True
test_c.hide_viewport = True
scene['Assembly instructions'] = ('Millimetres. Select "GROUP cover" and set Location Z to 0 mm to close the case. '
                                  'Only the STL files in print/ are printable; the board, screws, nuts and antenna are references.')
bpy.context.preferences.filepaths.save_version = 0   # no .blend1 backup beside the scene
bpy.ops.wm.save_as_mainfile(filepath=str(H / 'leafy-g5-enclosure-v3.blend'))

manifest = {'revision': P['revision'], 'pcb_sha256': PCB_SHA, 'files': {}}
for rel in ['parameters.json', 'build_enclosure.py', 'make_wordmark.py', WM['file'], 'validation.json', 'leafy-g5-enclosure-v3.blend'] + \
        sorted(str(p.relative_to(H)) for d in ('print', 'previews') for p in (H / d).glob('*') if p.suffix in ('.stl', '.png')):
    manifest['files'][rel] = hashlib.sha256((H / rel).read_bytes()).hexdigest()
(H / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
print('SUCCESS: Leafy G.5 enclosure v3 built — %.1f x %.1f x %.1f mm; manifold solids, native mounting holes, '
      'reference clearances and mm-scale STL exports checked.' % (X1 - X0, Y1 - Y0, HT))
