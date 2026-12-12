#!/usr/bin/env python3
"""Silkscreen for Leafy Rev H: functional labels plus collision-free reference designators.

The board is dense (0402 parts), so only parts a person may need to find get a printed reference:
ICs, connectors, switches, LEDs, transistors, diodes, test pads and the large passives. Every
reference stays on the F.Fab layer for the assembly drawing (exports/assembly.png).
"""
from pathlib import Path
import math, sys
import pcbnew as p
from shapely.geometry import box, Point
from shapely.strtree import STRtree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import design as D
from route_rev_h import check_project

B = HERE / f'{D.NAME}.kicad_pcb'
W, H = D.BOARD_W, D.BOARD_H
mm, to = p.FromMM, p.ToMM
SHOW = ('U', 'J', 'SW', 'Q', 'D', 'L', 'F', 'TP')
ALSO = ('C15', 'C25', 'R21')

# text, x, y, size, rotation, layer
MX = D.MODEM_DX
LABELS_TOP = [
    ('Leafy 4G', 51.8, 27.6, 0.9, 0), (f'{D.REV}', 51.8, 29.4, 0.9, 0),
    ('LTE ANT', 66.3 + MX, 3.0, 0.7, 0),
    ('STAT', 49.1, 2.6, 0.7, 90), ('NET', 80.6 + MX, 23.2, 0.7, 90),
    ('USB', 65.35, 2.4, 0.7, 90),
]
# Test pads, buttons and the USB socket are labelled with what they do instead of their reference.
TP_TOP = {'TP1': 'GND', 'TP2': '+12V', 'TP3': 'VPWR', 'TP4': '3V3', 'TP5': '3V8', 'TP6': 'VBAT', 'TP7': 'CANH', 'TP8': 'CANL',
          'SW1': 'RESET', 'SW2': 'BOOT'}
TP_SMALL = ('TP7', 'TP8')
NO_REF = ('J5',)        # labelled by a fixed text instead
LABELS_BOTTOM = [
    (f'Leafy 4G  Rev {D.REV}', 26.0, 4.0, 2.0, 0),
    ('LTE climate controller for Nissan Leaf', 26.0, 7.4, 1.0, 0),
    ('DE-9:  9 = +12V   3 = GND   7 = CAN-H   2 = CAN-L', 26.0, 12.0, 1.0, 0),
    ('USB-C:  power, serial 115200, automatic reset', 26.0, 14.2, 1.0, 0),
    ('Prototype - not vehicle qualified', 26.0, 17.4, 1.0, 0),
    ('JLCJLCJLCJLC', 26.0, 22.6, 1.0, 0),
    ('MODEM SERVICE PADS', 66.0 + MX, 16.6, 0.9, 0),
    ('UART', 49.4, 1.8, 0.7, 0),
]
TP_BOTTOM = {'TP9': 'VBUS', 'TP10': 'D+', 'TP11': 'D-', 'TP12': 'BOOT', 'TP13': 'RST', 'TP14': 'DBG',
             'TP15': 'STAT', 'TP16': 'GND', 'TP17': 'RX', 'TP18': 'TX'}


def text_box(cx, cy, txt, size, rot):
    w, h = len(txt) * size * 0.92 + 0.1, size * 1.25
    if rot in (90, 270):
        w, h = h, w
    return box(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)


def main():
    b = p.LoadBoard(str(B))
    for d in list(b.GetDrawings()):
        if isinstance(d, p.PCB_TEXT) and d.GetLayer() in (p.F_SilkS, p.B_SilkS):
            b.RemoveNative(d)
    fps = {f.GetReference(): f for f in b.GetFootprints()}
    obst = []                                    # top-side things silk must not touch
    for f in b.GetFootprints():
        for q in f.Pads():
            if f.IsFlipped() and q.GetAttribute() == p.PAD_ATTRIB_SMD:
                continue
            bb = q.GetBoundingBox()
            obst.append(box(to(bb.GetLeft()), to(bb.GetTop()), to(bb.GetRight()), to(bb.GetBottom())).buffer(0.18))
    bodies = {}
    for ref, f in fps.items():
        if f.IsFlipped():
            continue
        xs, ys = [], []
        for g in f.GraphicalItems():
            if g.GetLayer() == p.F_Fab and isinstance(g, p.PCB_SHAPE):
                bb = g.GetBoundingBox()
                xs += [to(bb.GetLeft()), to(bb.GetRight())]; ys += [to(bb.GetTop()), to(bb.GetBottom())]
        if xs:
            bodies[ref] = box(min(xs), min(ys), max(xs), max(ys))
    for f in b.GetFootprints():                 # footprint outlines already printed on silk
        if f.IsFlipped():
            continue
        for g in f.GraphicalItems():
            if g.GetLayer() == p.F_SilkS and isinstance(g, p.PCB_SHAPE):
                bb = g.GetBoundingBox()
                obst.append(box(to(bb.GetLeft()), to(bb.GetTop()), to(bb.GetRight()), to(bb.GetBottom())).buffer(0.12))
    for ref in ('H1', 'H2'):
        obst.append(Point(D.POS[ref][0], D.POS[ref][1]).buffer(2.6))
    for ref in ('FID1', 'FID2', 'FID3'):
        obst.append(Point(D.POS[ref][0], D.POS[ref][1]).buffer(1.2))
    placed = []
    inside = box(0.5, 0.5, W - 0.5, H - 0.5)

    def free(g, own=None):
        if not inside.contains(g):
            return False
        if any(g.intersects(o) for o in obst) or any(g.intersects(t) for t in placed):
            return False
        return not any(g.intersects(bd) for r, bd in bodies.items() if r != own)

    def add_text(txt, x, y, size, rot, layer):
        t = p.PCB_TEXT(b)
        t.SetText(txt); t.SetPosition(p.VECTOR2I(mm(x), mm(y))); t.SetLayer(layer)
        t.SetTextSize(p.VECTOR2I(mm(size), mm(size))); t.SetTextThickness(mm(0.15 if size >= 0.8 else 0.12))
        t.SetTextAngleDegrees(rot)
        if layer == p.B_SilkS:
            t.SetMirrored(True)
        b.Add(t)

    skipped = []
    for txt, x, y, size, rot in LABELS_TOP:
        g = text_box(x, y, txt, size, rot)
        if free(g):
            add_text(txt, x, y, size, rot, p.F_SilkS); placed.append(g)
        else:
            why = 'edge' if not inside.contains(g) else [r for r, bd in bodies.items() if g.intersects(bd)] or \
                [tuple(round(v, 2) for v in o.bounds) for o in obst if g.intersects(o)][:2]
            skipped.append((txt, why))
    for txt, x, y, size, rot in LABELS_BOTTOM:
        add_text(txt, x, y, size, rot, p.B_SilkS)
    for ref, txt in TP_BOTTOM.items():
        x, y = D.BOTTOM[ref]
        add_text(txt, x, y + 1.35, 0.7, 0, p.B_SilkS)

    def find_spot(f, txt, sizes=(0.8, 0.7)):
        cy_ = f.GetCourtyard(p.F_CrtYd).BBox()
        l, t_, rr, bt = to(cy_.GetLeft()), to(cy_.GetTop()), to(cy_.GetRight()), to(cy_.GetBottom())
        cx, cy = (l + rr) / 2, (t_ + bt) / 2
        for size in sizes:
            tw, th = len(txt) * size * 0.92 + 0.1, size * 1.25
            cands = []
            for gap in (0.05, 0.5, 1.0, 0.0, -0.1):      # last resorts: touching, then just inside the courtyard
                cands += [(cx, t_ - th / 2 - gap, 0), (cx, bt + th / 2 + gap, 0), (l - tw / 2 - gap, cy, 0), (rr + tw / 2 + gap, cy, 0),
                          (l - th / 2 - gap, cy, 90), (rr + th / 2 + gap, cy, 90),
                          (l + tw / 2, t_ - th / 2 - gap, 0), (rr - tw / 2, t_ - th / 2 - gap, 0),
                          (l + tw / 2, bt + th / 2 + gap, 0), (rr - tw / 2, bt + th / 2 + gap, 0),
                          (l - tw / 2 - gap, t_ + th / 2, 0), (rr + tw / 2 + gap, t_ + th / 2, 0),
                          (l - tw / 2 - gap, bt - th / 2, 0), (rr + tw / 2 + gap, bt - th / 2, 0)]
            for x, y, rot in cands:
                g = text_box(x, y, txt, size, rot)
                if free(g):
                    placed.append(g)
                    return x, y, rot, size
        return None

    hidden, shown = [], []
    order = sorted(fps, key=lambda r: (not r.startswith(('U', 'J')), r))
    for ref in order:
        f = fps[ref]
        r = f.Reference()
        r.SetLayer(p.B_SilkS if f.IsFlipped() else p.F_SilkS)
        if ref in TP_TOP:
            r.SetVisible(False)
            # Neighbouring pads on the 2.8 mm test-point row: 0.8 mm text for one would cover the spot for the next
            # (Rev H.2 lost the CANL label that way), so those labels go straight to 0.7 mm.
            spot = find_spot(f, TP_TOP[ref], (0.7,) if ref in TP_SMALL else (0.8, 0.7))
            if spot:
                add_text(TP_TOP[ref], spot[0], spot[1], spot[3], spot[2], p.F_SilkS); shown.append(ref)
            else:
                hidden.append(ref)
            continue
        if f.IsFlipped() or ref.startswith(('H', 'FID')) or ref in NO_REF or not (ref.startswith(SHOW) or ref in ALSO):
            r.SetVisible(False)
            if not f.IsFlipped() and not ref.startswith(('H', 'FID')) and ref not in NO_REF:
                hidden.append(ref)
            continue
        spot = find_spot(f, ref)
        if spot:
            x, y, rot, size = spot
            r.SetVisible(True); r.SetPosition(p.VECTOR2I(mm(x), mm(y))); r.SetTextAngleDegrees(rot)
            r.SetTextSize(p.VECTOR2I(mm(size), mm(size))); r.SetTextThickness(mm(0.15 if size >= 0.8 else 0.12))
            r.SetKeepUpright(True)
            shown.append(ref)
        else:
            r.SetVisible(False); hidden.append(ref)
    # No stray footprint texts on silk (value fields etc.).
    for f in b.GetFootprints():
        f.Value().SetVisible(False)
    p.SaveBoard(str(B), b)
    check_project()
    print(f'silk: {len(shown)} references printed, {len(hidden)} only on the assembly drawing; labels skipped: {skipped}')
    print('  no room for:', [r for r in hidden if r.startswith(SHOW) or r in ALSO])


if __name__ == '__main__':
    main()
