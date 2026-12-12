#!/usr/bin/env python3
"""Create the project footprint library for Leafy Rev H (4G).

Run with any Python 3; it only writes KiCad footprint text files.

Sources for the geometry:
- SIM7670G: SIMCom "SIM7672X Series Hardware Design V1.02", figures 2, 4 and 5
  (24 x 24 mm, 80 LCC pads + 44 LGA pads). The LILYGO T-SIM7670G reference
  schematic uses the same pin numbering for the SIM7670G.
- ESP32-C3-MINI-1U: Espressif datasheet v2.2 figure 11-2. Pad pattern is
  identical to KiCad's ESP32-C6-MINI-1 footprint; only the outline differs.
- DE-9: CONNFLY DS1037-09M right-angle drawing, pad pattern identical to the
  Rev G NorComp footprint that was proven in the car.
"""
from pathlib import Path
import re, uuid

HERE = Path(__file__).resolve().parent
OUT = HERE / 'Leafy.pretty'
KLIB = Path('/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints')
REVG = HERE.parent / 'rev-g' / 'Leaf.pretty'


def uid(tag):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, 'leafy-rev-h/fp/' + tag))


def f(v):
    s = f'{v:.4f}'.rstrip('0').rstrip('.')
    return '0' if s in ('-0', '') else s


class FP:
    def __init__(self, name, descr, tags, attr='smd'):
        self.name, self.items, self.n = name, [], 0
        self.head = (f'(footprint "{name}"\n\t(version 20260206)\n\t(generator "leafy_make_footprints")\n'
                     f'\t(generator_version "10.0")\n\t(layer "F.Cu")\n\t(descr "{descr}")\n\t(tags "{tags}")\n')
        self.attr = attr
        self.ref_at, self.val_at = (0, 0), (0, 0)
        self.model = None

    def _u(self, kind):
        self.n += 1
        return uid(f'{self.name}/{kind}/{self.n}')

    def line(self, x1, y1, x2, y2, layer, w=None):
        w = w or {'F.SilkS': 0.12, 'F.Fab': 0.1, 'F.CrtYd': 0.05}.get(layer, 0.1)
        self.items.append(f'\t(fp_line (start {f(x1)} {f(y1)}) (end {f(x2)} {f(y2)}) '
                          f'(stroke (width {f(w)}) (type solid)) (layer "{layer}") (uuid "{self._u("l")}"))')

    def poly(self, pts, layer, w=None, fill=False):
        w = w or {'F.SilkS': 0.12, 'F.Fab': 0.1, 'F.CrtYd': 0.05}.get(layer, 0.1)
        p = ' '.join(f'(xy {f(x)} {f(y)})' for x, y in pts)
        self.items.append(f'\t(fp_poly (pts {p}) (stroke (width {f(w)}) (type solid)) '
                          f'(fill {"yes" if fill else "no"}) (layer "{layer}") (uuid "{self._u("p")}"))')

    def rect(self, x1, y1, x2, y2, layer, w=None):
        self.poly([(x1, y1), (x2, y1), (x2, y2), (x1, y2)], layer, w)

    def circle(self, x, y, r, layer, w=0.12, fill=False):
        self.items.append(f'\t(fp_circle (center {f(x)} {f(y)}) (end {f(x + r)} {f(y)}) '
                          f'(stroke (width {f(w)}) (type solid)) (fill {"yes" if fill else "no"}) '
                          f'(layer "{layer}") (uuid "{self._u("c")}"))')

    def text(self, txt, x, y, layer, size=1.0, rot=0):
        self.items.append(f'\t(fp_text user "{txt}" (at {f(x)} {f(y)} {rot}) (unlocked yes) (layer "{layer}") '
                          f'(uuid "{self._u("t")}") (effects (font (size {f(size)} {f(size)}) (thickness {f(size * 0.15)}))))')

    def pad(self, num, x, y, w, h, shape='roundrect', layers=('F.Cu', 'F.Mask', 'F.Paste'), rr=0.2,
            kind='smd', drill=None, extra=''):
        ls = ' '.join(f'"{l}"' for l in layers)
        sh = f'(roundrect_rratio {f(rr)})' if shape == 'roundrect' else ''
        dr = f'(drill {f(drill)})' if drill else ''
        self.items.append(f'\t(pad "{num}" {kind} {shape} (at {f(x)} {f(y)}) (size {f(w)} {f(h)}) {dr} '
                          f'(layers {ls}) {sh} {extra} (uuid "{self._u("pad")}"))')

    def keepout(self, name, pts, layers=('F.Cu',), tracks=True, vias=True, pour=True):
        ls = ' '.join(f'"{l}"' for l in layers)
        p = ' '.join(f'(xy {f(x)} {f(y)})' for x, y in pts)
        na = lambda b: 'not_allowed' if b else 'allowed'
        self.items.append(
            f'\t(zone (layers {ls}) (uuid "{self._u("z")}") (name "{name}") (hatch edge 0.3)\n'
            f'\t\t(connect_pads (clearance 0)) (min_thickness 0.2)\n'
            f'\t\t(keepout (tracks {na(tracks)}) (vias {na(vias)}) (pads allowed) (copperpour {na(pour)}) (footprints allowed))\n'
            f'\t\t(placement (enabled no) (sheetname ""))\n'
            f'\t\t(fill (thermal_gap 0.3) (thermal_bridge_width 0.3) (island_removal_mode 0))\n'
            f'\t\t(polygon (pts {p})))')

    def write(self):
        def prop(name, val, at, layer, hide=False, size=1.0):
            h = '(hide yes) ' if hide else ''
            return (f'\t(property "{name}" "{val}" (at {f(at[0])} {f(at[1])} 0) (unlocked yes) (layer "{layer}") {h}'
                    f'(uuid "{self._u("prop" + name)}") (effects (font (size {f(size)} {f(size)}) (thickness {f(size * 0.15)}))))\n')
        s = self.head
        s += prop('Reference', 'REF**', self.ref_at, 'F.SilkS')
        s += prop('Value', self.name, self.val_at, 'F.Fab')
        s += prop('Datasheet', '', (0, 0), 'F.Fab', True)
        s += prop('Description', '', (0, 0), 'F.Fab', True)
        s += f'\t(attr {self.attr})\n\t(duplicate_pad_numbers_are_jumpers no)\n'
        s += '\n'.join(self.items) + '\n\t(embedded_fonts no)\n'
        if self.model:
            path, off, rot = self.model
            s += (f'\t(model "{path}" (offset (xyz {f(off[0])} {f(off[1])} {f(off[2])})) (scale (xyz 1 1 1)) '
                  f'(rotate (xyz {f(rot[0])} {f(rot[1])} {f(rot[2])})))\n')
        s += ')\n'
        OUT.mkdir(exist_ok=True)
        (OUT / f'{self.name}.kicad_mod').write_text(s)
        return s


# ---------------------------------------------------------------- simple 3D bodies
MODELS = HERE / 'Leafy.3dshapes'


def wrl(name, boxes):
    """Write a VRML body made of boxes: (cx, cy, z0, sx, sy, sz, (r, g, b)), mm, footprint axes (y down)."""
    k = 1 / 2.54                      # KiCad reads VRML in 0.1 inch units
    out = ['#VRML V2.0 utf8', f'# {name}: simplified body for renders and clearance checks only']
    for cx, cy, z0, sx, sy, sz, (r, g, bl) in boxes:
        out.append('Transform { translation %.4f %.4f %.4f children [ Shape { appearance Appearance { material Material '
                   '{ diffuseColor %.2f %.2f %.2f specularColor 0.3 0.3 0.3 shininess 0.4 } } geometry Box { size %.4f %.4f %.4f } } ] }'
                   % (cx * k, -cy * k, (z0 + sz / 2) * k, r, g, bl, sx * k, sy * k, sz * k))
    MODELS.mkdir(exist_ok=True)
    (MODELS / f'{name}.wrl').write_text('\n'.join(out) + '\n')
    return ('${KIPRJMOD}/Leafy.3dshapes/' + name + '.wrl', (0, 0, 0), (0, 0, 0))


SILVER, GREEN, BLACK, WHITE = (0.75, 0.76, 0.78), (0.05, 0.3, 0.12), (0.1, 0.1, 0.1), (0.9, 0.9, 0.88)


# ---------------------------------------------------------------- SIM7670G
# Outer LCC ring, top view, origin at module centre, y down (KiCad).
LCC_LEFT = list(range(1, 18))                                  # top -> bottom, x = -12
LCC_BOTTOM = [89, 90, 91] + list(range(18, 35)) + [92, 93, 94]  # left -> right, y = +12
LCC_RIGHT = list(range(35, 52))                                # bottom -> top, x = +12
LCC_TOP = [95, 96, 97] + list(range(52, 69)) + [98, 99, 100]    # right -> left, y = -12
BIG = {  # 2.1 x 2.1 ground lands on a 3.8 mm grid
    69: (-7.6, -7.6), 84: (-3.8, -7.6), 83: (0, -7.6), 82: (3.8, -7.6), 81: (7.6, -7.6),
    70: (-7.6, -3.8), 88: (0, -3.8), 80: (7.6, -3.8),
    71: (-7.6, 0), 85: (-3.8, 0), 87: (3.8, 0), 79: (7.6, 0),
    72: (-7.6, 3.8), 86: (0, 3.8), 78: (7.6, 3.8),
    73: (-7.6, 7.6), 74: (-3.8, 7.6), 75: (0, 7.6), 76: (3.8, 7.6), 77: (7.6, 7.6)}
SMALL_TOP = [124, 123, 122, 121, 120, 119]      # left -> right, y = -9.8
SMALL_LEFT = [101, 102, 103, 104, 105, 106]     # top -> bottom, x = -9.8
SMALL_BOTTOM = [107, 108, 109, 110, 111, 112]   # left -> right, y = +9.8
SMALL_RIGHT = [118, 117, 116, 115, 114, 113]    # top -> bottom, x = +9.8


def sim7670g_pads():
    """Return {number: (x, y, w, h, kind)} for all 124 pads."""
    pads = {}
    for i, n in enumerate(LCC_LEFT):
        pads[n] = (-12.0, -8.0 + i, 2.0, 0.6, 'lcc')
    for i, n in enumerate(LCC_BOTTOM):
        pads[n] = (-11.0 + i, 12.0, 0.6, 2.0, 'lcc')
    for i, n in enumerate(LCC_RIGHT):
        pads[n] = (12.0, 8.0 - i, 2.0, 0.6, 'lcc')
    for i, n in enumerate(LCC_TOP):
        pads[n] = (11.0 - i, -12.0, 0.6, 2.0, 'lcc')
    for n, (x, y) in BIG.items():
        pads[n] = (x, y, 2.1, 2.1, 'big')
    for i, n in enumerate(SMALL_TOP):
        pads[n] = (-3.5 + 1.4 * i, -9.8, 0.9, 1.1, 'small')
    for i, n in enumerate(SMALL_BOTTOM):
        pads[n] = (-3.5 + 1.4 * i, 9.8, 0.9, 1.1, 'small')
    for i, n in enumerate(SMALL_LEFT):
        pads[n] = (-9.8, -3.5 + 1.4 * i, 1.1, 0.9, 'small')
    for i, n in enumerate(SMALL_RIGHT):
        pads[n] = (9.8, -3.5 + 1.4 * i, 1.1, 0.9, 'small')
    assert len(pads) == 124 and sorted(pads) == list(range(1, 125))
    return pads


SIM7670G_LAND_SIZE_PASTE = {'4'}       # M_RI


def make_sim7670g():
    fp = FP('SIMCom_SIM7670G_LCC-80_LGA-44_24x24mm',
            'SIMCom SIM7670G / SIM7672X LTE Cat 1 bis module, 24x24x2.4 mm, 80 LCC + 44 LGA pads. '
            'Land pattern and stencil per SIM7672X Series Hardware Design V1.02 figures 4 and 5.',
            'SIMCom SIM7670G SIM7672 LTE Cat1bis LCC LGA')
    fp.ref_at, fp.val_at = (0, -15.2), (0, 15.2)
    for n, (x, y, w, h, kind) in sorted(sim7670g_pads().items()):
        if kind == 'lcc':
            # Copper per figure 4; paste per figure 5: 0.6 x 2.5 aperture reaching 1.5 mm outside the body.
            fp.pad(n, x, y, w, h, shape='oval', layers=('F.Cu', 'F.Mask'))
            if str(n) in SIM7670G_LAND_SIZE_PASTE:
                # Rev H.4: this land's via has no other place than the 0.5 mm in front of the land (the level
                # shifter sits 1.1 mm from the modem), so its opening ends with the land: no paste over the hole.
                fp.pad('', x, y, w, h, shape='oval', layers=('F.Paste',))
            elif w > h:   # left / right
                sx = -0.25 if x < 0 else 0.25
                fp.pad('', x + sx, y, 2.5, 0.6, shape='oval', layers=('F.Paste',))
            else:
                sy = -0.25 if y < 0 else 0.25
                fp.pad('', x, y + sy, 0.6, 2.5, shape='oval', layers=('F.Paste',))
        elif kind == 'big':
            fp.pad(n, x, y, w, h, shape='rect', layers=('F.Cu', 'F.Mask'))
            for dx in (-0.5, 0.5):       # four 0.8 mm window panes, 0.2 mm apart
                for dy in (-0.5, 0.5):
                    fp.pad('', x + dx, y + dy, 0.8, 0.8, shape='rect', layers=('F.Paste',))
        else:
            fp.pad(n, x, y, w, h, shape='rect', layers=('F.Cu', 'F.Mask'))
            fp.pad('', x, y, w - 0.1, h - 0.15, shape='rect', layers=('F.Paste',))
    # Via-and-trace keepouts on the mounting side (cross-hatched in figure 4).
    fp.keepout('SIM7670G via/trace keepout A', [(-10.9, -9.2), (-8.85, -9.2), (-8.85, -6.8), (-10.9, -6.8)])
    fp.keepout('SIM7670G via/trace keepout B', [(1.475, 2.075), (3.525, 2.075), (3.525, 4.125), (1.475, 4.125)])
    # Body, courtyard (pad tips + 0.5 mm) and pin-1 marks.
    fp.rect(-12, -12, 12, 12, 'F.Fab')
    fp.poly([(-12, -11), (-11, -12), (12, -12), (12, 12), (-12, 12)], 'F.Fab')
    # Courtyard: body + 0.25 mm, with arms covering the pad tips (13.0 mm) + 0.25 mm.
    b, t, ax, ay = 12.25, 13.25, 11.55, 8.55
    cy = [(-ax, -t), (ax, -t), (ax, -b), (b, -b), (b, -ay), (t, -ay), (t, ay), (b, ay), (b, b), (ax, b), (ax, t),
          (-ax, t), (-ax, b), (-b, b), (-b, ay), (-t, ay), (-t, -ay), (-b, -ay), (-b, -b), (-ax, -b)]
    fp.poly(cy, 'F.CrtYd')
    for sx in (-1, 1):
        for sy in (-1, 1):
            fp.line(sx * 12.15, sy * 12.15, sx * 12.15, sy * 8.6, 'F.SilkS')
            fp.line(sx * 12.15, sy * 12.15, sx * 11.6, sy * 12.15, 'F.SilkS')
    fp.poly([(-13.4, -8.0), (-14.0, -8.4), (-14.0, -7.6)], 'F.SilkS', fill=True)   # pin 1 arrow
    fp.text('${REFERENCE}', 0, -1.9, 'F.Fab', 1.2)
    fp.text('SIM7670G', 0, 1.9, 'F.Fab', 1.2)
    fp.model = wrl('SIM7670G', [(0, 0, 0, 24, 24, 0.8, GREEN), (0, 0, 0.8, 22.2, 22.2, 1.6, SILVER)])
    fp.write()


# ---------------------------------------------------------------- ESP32-C3-MINI-1U
def make_esp32_c3_mini_1u():
    src = (KLIB / 'RF_Module.pretty' / 'ESP32-C6-MINI-1.kicad_mod').read_text()
    pads = re.findall(r'\(pad "(\d+)" smd (\w+)\s*\(at ([-\d.]+) ([-\d.]+)(?: ([-\d.]+))?\)\s*\(size ([-\d.]+) ([-\d.]+)\)', src)
    assert len(pads) == 61, len(pads)
    fp = FP('ESP32-C3-MINI-1U',
            'Espressif ESP32-C3-MINI-1U, 13.2x12.5x2.4 mm, U.FL antenna connector, no PCB antenna and no keepout. '
            'Land pattern per datasheet v2.2 figure 11-2 (same pads as KiCad ESP32-C6-MINI-1).',
            'ESP32-C3 MINI-1U Espressif WiFi BLE module')
    fp.ref_at, fp.val_at = (0, -7.9), (0, 6.9)
    for num, shape, x, y, ang, w, h in pads:
        x, y, w, h = map(float, (x, y, w, h))
        if ang and round(float(ang)) % 180 == 90:      # top and bottom rows are rotated in the library footprint
            w, h = h, w
        if num == '49':
            # Nine ground lands; reduced paste so the module does not float.
            fp.pad(num, x, y, w, h, shape='rect', layers=('F.Cu', 'F.Mask'))
            fp.pad('', x, y, 1.0, 1.0, shape='rect', layers=('F.Paste',))
        else:
            fp.pad(num, x, y, w, h, shape='rect')
    top, bot, hw = -6.9, 5.6, 6.6      # body: 12.5 mm tall, pad block centre 5.6 mm above bottom edge
    fp.poly([(-hw, top), (hw, top), (hw, bot), (-hw + 1, bot), (-hw, bot - 1)], 'F.Fab')
    fp.rect(-hw - 0.25, top - 0.25, hw + 0.25, bot + 0.25, 'F.CrtYd')
    s = 0.15
    for sx in (-1, 1):
        fp.line(sx * (hw + s), top - s, sx * (hw + s), top + 1.2, 'F.SilkS')
        fp.line(sx * (hw + s), top - s, sx * (hw - 1.0), top - s, 'F.SilkS')
        fp.line(sx * (hw + s), bot + s, sx * (hw + s), bot - 0.2, 'F.SilkS')
    fp.line(-hw - s, top - s, hw + s, top - s, 'F.SilkS')
    fp.circle(-7.05, -5.35, 0.12, 'F.SilkS', w=0.24, fill=True)                    # pin 1 dot, clear of neighbours
    fp.text('${REFERENCE}', 0, -5.9, 'F.Fab', 0.8)
    fp.model = wrl('ESP32-C3-MINI-1U', [(0, -0.65, 0, 13.2, 12.5, 0.8, GREEN), (0, 0.2, 0.8, 11.4, 10.2, 1.6, SILVER),
                                         (-4.6, -5.6, 0.8, 2.6, 2.6, 1.2, SILVER)])
    fp.write()


# ---------------------------------------------------------------- DE-9 male, right angle
def make_de9():
    fp = FP('DSUB-9_Male_RightAngle_CONNFLY_DS1037-09M',
            'D-Sub 9 male, right angle, 2.77 x 2.84 mm pin grid, 24.99 mm boardlocks, fitted 4-40 jack screws. '
            'CONNFLY DS1037-09MNAKT74. Same pad pattern as the Rev G NorComp 182-009-113R561 footprint.',
            'DE-9 DB9 D-Sub male right angle CONNFLY DS1037', attr='through_hole')
    fp.ref_at, fp.val_at = (5.54, -3.2), (5.54, 13.0)
    for i in range(5):
        fp.pad(i + 1, 2.77 * i, 0, 1.6, 1.6, shape='rect' if i == 0 else 'circle', layers=('*.Cu', '*.Mask'),
               kind='thru_hole', drill=1.0)
    for i in range(4):
        fp.pad(i + 6, 1.385 + 2.77 * i, 2.84, 1.6, 1.6, shape='circle', layers=('*.Cu', '*.Mask'),
               kind='thru_hole', drill=1.0)
    for x in (-6.955, 18.035):
        fp.pad('SH', x, 1.42, 4.4, 4.4, shape='circle', layers=('*.Cu', '*.Mask'), kind='thru_hole', drill=3.2)
    # Drawing: flange plane 8.10 mm in front of the front row (10.94 from the rear row),
    # insulator 12.4 mm deep behind it, shell 6.1 mm and jack screws about 5 mm in front.
    x1, x2, flange, rear = 5.54 - 15.4, 5.54 + 15.4, 10.94, 10.94 - 12.4
    fp.rect(x1, rear, x2, flange, 'F.Fab')
    fp.rect(5.54 - 8.15, flange, 5.54 + 8.15, flange + 6.1, 'F.Fab')
    for x in (-6.955, 18.035):
        fp.rect(x - 2.4, flange, x + 2.4, flange + 5.0, 'F.Fab')
    fp.rect(x1 - 0.5, rear - 0.5, x2 + 0.5, flange + 6.6, 'F.CrtYd')
    fp.line(x1 - 0.12, rear - 0.12, x2 + 0.12, rear - 0.12, 'F.SilkS')
    fp.line(x1 - 0.12, rear - 0.12, x1 - 0.12, 5.4, 'F.SilkS')
    fp.line(x2 + 0.12, rear - 0.12, x2 + 0.12, 5.4, 'F.SilkS')
    fp.poly([(0, -2.1), (-0.5, -2.8), (0.5, -2.8)], 'F.SilkS', fill=True)           # pin 1
    fp.text('${REFERENCE}', 5.54, 6.5, 'F.Fab', 1.0)
    fp.model = ('${KICAD10_3DMODEL_DIR}/Connector_Dsub.3dshapes/'
                'DSUB-9_Pins_Horizontal_P2.77x2.84mm_EdgePinOffset7.70mm_Housed_MountingHolesOffset9.12mm.step',
                (0, 0, 0), (0, 0, 0))
    fp.write()


# ---------------------------------------------------------------- small helpers
def make_dfn1610():
    fp = FP('D_DFN1610-2L',
            'Two-terminal DFN1610-2L TVS (WILLSEMI ESD56301D05). Pad 1 = cathode.',
            'DFN1610 TVS ESD56301D05')
    fp.ref_at, fp.val_at = (0, -1.35), (0, 1.35)
    fp.pad(1, -0.55, 0, 0.6, 0.9, shape='roundrect', rr=0.15)
    fp.pad(2, 0.55, 0, 0.6, 0.9, shape='roundrect', rr=0.15)
    fp.rect(-0.8, -0.5, 0.8, 0.5, 'F.Fab')
    fp.rect(-1.15, -0.75, 1.15, 0.75, 'F.CrtYd')
    fp.line(-1.2, -0.72, 0.6, -0.72, 'F.SilkS')
    fp.line(-1.2, 0.72, 0.6, 0.72, 'F.SilkS')
    fp.line(-1.2, -0.72, -1.2, 0.72, 'F.SilkS')
    fp.write()


def make_texas_ddA_no_vias():
    """LMR36520 DDA (HSOIC-8): TI land pattern without any via in the thermal land.

    Rev G needed epoxy-filled, capped vias under this pad. Rev H keeps the pad solid and puts
    ordinary tented ground vias beside it, so the standard JLC process is enough.
    """
    fp = FP('Texas_HSOIC-8-1EP_3.9x4.9mm_P1.27mm_EP2.4x3.1mm_NoVias',
            'TI DDA (HSOIC-8 PowerPAD), 3.9x4.9 mm body, 1.27 mm pitch, 2.4 x 3.1 mm exposed pad, no thermal vias in pad.',
            'TI DDA HSOIC-8 PowerPAD LMR36520')
    fp.ref_at, fp.val_at = (0, -3.4), (0, 3.4)
    for i in range(4):
        fp.pad(i + 1, -2.7, -1.905 + 1.27 * i, 1.55, 0.6, shape='roundrect', rr=0.25)
        fp.pad(8 - i, 2.7, -1.905 + 1.27 * i, 1.55, 0.6, shape='roundrect', rr=0.25)
    fp.pad(9, 0, 0, 2.4, 3.1, shape='rect', layers=('F.Cu', 'F.Mask'))
    for dy in (-0.8, 0.8):
        fp.pad('', 0, dy, 1.9, 1.2, shape='roundrect', layers=('F.Paste',), rr=0.15)
    fp.rect(-1.95, -2.45, 1.95, 2.45, 'F.Fab')
    fp.rect(-3.75, -2.75, 3.75, 2.75, 'F.CrtYd')
    fp.line(-1.95, -2.56, 1.95, -2.56, 'F.SilkS')
    fp.line(-1.95, 2.56, 1.95, 2.56, 'F.SilkS')
    fp.poly([(-3.5, -2.6), (-3.9, -3.0), (-3.1, -3.0)], 'F.SilkS', fill=True)
    fp.model = ('${KICAD10_3DMODEL_DIR}/Package_SO.3dshapes/HSOP-8-1EP_3.9x4.9mm_P1.27mm_EP2.41x3.1mm.step',
                (0, 0, 0), (0, 0, 0))
    fp.write()


def silk_to_fab(text):
    """Move a footprint's silkscreen graphics to the fabrication layer (reference text is untouched)."""
    out, i, depth, start = [], 0, 0, None
    for i, ch in enumerate(text):
        if ch == '(':
            depth += 1
            if depth == 2:
                start = i
        elif ch == ')':
            if depth == 2 and start is not None:
                item = text[start:i + 1]
                if item.startswith(('(fp_line', '(fp_poly', '(fp_rect', '(fp_circle', '(fp_arc')) and '(layer "F.SilkS")' in item:
                    out.append((start, i + 1, item.replace('(layer "F.SilkS")', '(layer "F.Fab")')))
                start = None
            depth -= 1
    for a, b, item in reversed(out):
        text = text[:a] + item + text[b:]
    return text, len(out)


def copy_stock():
    """Copy unmodified library footprints so the project opens without the global libraries."""
    stock = {
        'Capacitor_SMD': ['C_0402_1005Metric', 'C_0603_1608Metric', 'C_0805_2012Metric', 'C_1206_3216Metric',
                          'C_1210_3225Metric', 'CP_Elec_6.3x7.7'],
        'Capacitor_Tantalum_SMD': ['CP_EIA-3528-21_Kemet-B'],
        'Resistor_SMD': ['R_0402_1005Metric', 'R_0603_1608Metric', 'R_2512_6332Metric'],
        'Inductor_SMD': ['L_Bourns_SRN6045TA'],
        'Diode_SMD': ['D_SMA', 'D_SMB', 'D_SOD-323', 'D_SOD-123F'],
        'LED_SMD': ['LED_0603_1608Metric'],
        'Fuse': ['Fuse_Littelfuse-NANO2-451_453'],
        'Package_TO_SOT_SMD': ['SOT-23', 'SOT-23-5', 'SOT-23-6', 'SOT-363_SC-70-6', 'SOT-583-8'],
        'Package_SO': ['SOIC-8_3.9x4.9mm_P1.27mm', 'TSSOP-14_4.4x5mm_P0.65mm'],
        'Package_DFN_QFN': ['QFN-16-1EP_3x3mm_P0.5mm_EP1.75x1.75mm'],
        'Package_SON': ['WSON-6-1EP_2x2mm_P0.65mm_EP1x1.6mm'],
        'Connector_USB': ['USB_C_Receptacle_HRO_TYPE-C-31-M-12'],
        'Connector_Coaxial': ['U.FL_Hirose_U.FL-R-SMT-1_Vertical'],
        'Connector_Card': ['nanoSIM_GCT_SIM8060-6-1-14-00'],
        'Button_Switch_SMD': ['SW_SPST_B3U-1000P'],
        'MountingHole': ['MountingHole_2.7mm_M2.5'],
        'TestPoint': ['TestPoint_Pad_D1.0mm', 'TestPoint_Pad_D1.5mm', 'TestPoint_THTPad_D2.0mm_Drill1.0mm'],
        'Fiducial': ['Fiducial_1mm_Mask2mm'],
    }
    own = {'nanoSIM_GCT_SIM8060-6-1-14-00': wrl('nanoSIM_GCT_SIM8060', [(0, -0.2, 0, 12.3, 14.0, 1.45, SILVER)]),
           # KiCad ships no body for this socket: shell 8.94 x 7.3 x 3.2 mm with a dark mouth on the +y side.
           'USB_C_Receptacle_HRO_TYPE-C-31-M-12': wrl('USB_C_HRO_TYPE-C-31-M-12', [
               (0, 0, 0, 8.94, 7.3, 3.2, SILVER), (0, 3.5, 0.5, 8.3, 0.35, 2.2, BLACK)])}
    # Stock models that exist under a slightly different name.
    remodel = {'QFN-16-1EP_3x3mm_P0.5mm_EP1.75x1.75mm': 'QFN-16-1EP_3x3mm_P0.5mm_EP1.7x1.7mm'}
    for lib, names in stock.items():
        for name in names:
            src = KLIB / f'{lib}.pretty' / f'{name}.kicad_mod'
            text = src.read_text()
            if name in own:
                text = re.sub(r'\(model "[^"]+"', '(model "%s"' % own[name][0], text)
                assert own[name][0] in text, name
            if name in remodel:
                text = text.replace(f'.3dshapes/{name}.step', f'.3dshapes/{remodel[name]}.step')
                assert remodel[name] in text, name
            if name in ('R_0402_1005Metric', 'D_SOD-323'):
                # Their silk marks touch the pin-1 markers of neighbouring ICs at this density, and neither
                # part gets a printed reference: keep the outline on the assembly drawing only.
                text, n = silk_to_fab(text)
                assert n, name
            if name.startswith('USB_C_Receptacle_HRO'):
                # The socket overhangs the board edge by 0.8 mm (placed with its origin 2.85 mm inside).
                # Its front silk outline would be printed off the board: keep those three lines as drawing only.
                text, n = re.subn(r'(\(fp_line\s*\(start [-\d.]+ [-\d.]+\)\s*\(end [-\d.]+ 3\.9\)(?:(?!\(layer).)*?\(layer ")F\.SilkS(")',
                                  r'\1F.Fab\2', text, flags=re.S)
                assert n == 3, n
            (OUT / src.name).write_text(text)
            if name == 'C_0402_1005Metric':
                # Rev H.4: the same pads without solder paste, for positions that are left empty (C40, C41 on the
                # antenna line). Paste on an empty pad reflows into a solder bump on the 50 ohm trace.
                nop, n = re.subn(r'\(layers "F\.Cu" "F\.Mask" "F\.Paste"\)', '(layers "F.Cu" "F.Mask")', text)
                assert n == 2 and 'F.Paste' not in nop, n
                nop = nop.replace(f'(footprint "{name}"', f'(footprint "{name}_NoPaste"', 1)
                assert f'"{name}_NoPaste"' in nop
                (OUT / f'{name}_NoPaste.kicad_mod').write_text(nop)
    # TPS3760 DYY footprint already used (and factory-assembled) on Rev G.
    s = (REVG / 'TI_DYY0014A__Factory.kicad_mod').read_text().replace('TI_DYY0014A__Factory', 'TI_DYY0014A')
    (OUT / 'TI_DYY0014A.kicad_mod').write_text(s)


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    make_sim7670g()
    make_esp32_c3_mini_1u()
    make_de9()
    make_dfn1610()
    make_texas_ddA_no_vias()
    copy_stock()
    (HERE / 'fp-lib-table').write_text(
        '(fp_lib_table (version 7) (lib (name "Leafy") (type "KiCad") (uri "${KIPRJMOD}/Leafy.pretty") '
        '(options "") (descr "Leafy Rev H project footprints")))\n')
    print('Wrote', len(list(OUT.glob('*.kicad_mod'))), 'footprints to', OUT)
