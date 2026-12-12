#!/usr/bin/env python3
"""Copper for Leafy Rev H: planes, hand-defined critical routes, plane vias, autorouting, pours.

    route_rev_h.py pre      zones on the inner layers, power-stage / RF / modem-supply copper, plane vias
    route_rev_h.py auto     export Specctra DSN, run the local Freerouting jar, import the session
    route_rev_h.py import   replay the saved session (exports/leafy-4g.ses) on top of the hand routes
    route_rev_h.py finish   ground pours on both outer layers, stitching vias

Run `build_rev_h.py board` first. Native KiCad DRC is the authority afterwards.
"""
from pathlib import Path
import math, re, subprocess, sys, os
import pcbnew as p
from shapely.geometry import Point, LineString, Polygon, box
from shapely.strtree import STRtree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import design as D
B = HERE / f'{D.NAME}.kicad_pcb'
EXPORTS = HERE / 'exports'
REPO = HERE.parent.parent
W, H = D.BOARD_W, D.BOARD_H
mm, to = p.FromMM, p.ToMM

MX = D.MODEM_DX          # the modem block (and its hand-made copper) moved right by this much in H.1


def m(x, y):
    return (round(x + MX, 3), y)


# In2 (power plane) partition, mm. Everything not listed stays ground.
# The 3.8 V feed to the modem switch passes under the USB-C socket between its front and rear shell pegs
# (through-hole, grounded), so it narrows to a 1.5 mm band there. NO_VIA keeps that band unbroken.
# The plane also extends under the USB power parts (x 66.4-70.4); up to H.3 the OR-ing diode fed it there.
# Since H.4 the plane is the multiplexer's output: it is fed at TP5 and no longer touches the buck directly.
IN2 = {
    'VPWR': [(0.5, 0.5), (20.0, 0.5), (20.0, 22.0), (13.6, 22.0), (13.6, 19.0), (0.5, 19.0)],
    '3V8': [(20.4, 0.5), (53.9, 0.5), (53.9, 3.3), (64.5, 3.3), (64.5, 0.5), (75.3 + MX, 0.5), (75.3 + MX, 6.4),
            (73.0 + MX, 6.4), (73.0 + MX, 3.0), (70.4, 3.0), (70.4, 13.3), (66.4, 13.3), (66.4, 3.0), (65.8, 3.0), (65.8, 4.8),
            (52.6, 4.8), (52.6, 3.0), (30.6, 3.0),
            (30.6, 10.6), (27.2, 10.6), (27.2, 12.6), (20.4, 12.6)],
    '3V3': [(31.0, 3.4), (52.2, 3.4), (52.2, 5.2), (66.2, 5.2), (66.2, 13.4), (53.0 + MX, 13.4), (53.0 + MX, 41.5),
            (0.5, 41.5), (0.5, 19.4), (13.2, 19.4), (13.2, 22.4), (20.4, 22.4), (20.4, 13.0), (27.6, 13.0), (27.6, 11.0),
            (31.0, 11.0)],
}
NO_VIA = [(52.4, 0.3), (54.1, 0.3), (54.1, 3.1), (64.3, 3.1), (64.3, 0.3), (66.0, 0.3), (66.0, 5.0), (52.4, 5.0)]
# Outer-layer copper shapes for the power stage and the modem supply (F.Cu).
TOP_ZONES = [
    ('VPWR', [(7.1, 4.0), (10.55, 4.0), (10.55, 3.65), (12.6, 3.65), (12.6, 3.5), (14.6, 3.5), (14.6, 4.42), (12.6, 4.42),
              (12.6, 7.5), (7.1, 7.5)]),
    ('BUCK_SW', [(18.43, 2.39), (22.2, 2.39), (22.2, 3.42), (18.43, 3.42)]),
    ('BUCK_OUT', [(26.0, 1.1), (30.0, 1.1), (30.0, 7.1), (26.0, 7.1)]),       # inductor and output capacitors only
    ('VBAT_MODEM', [m(*q) for q in [(69.45, 9.1), (72.25, 9.1), (72.25, 7.4), (73.9, 7.4), (73.9, 9.1), (81.0, 9.1),
                                    (81.0, 10.4), (77.6, 10.4), (77.6, 11.5), (72.65, 11.5), (72.65, 12.45),
                                    (71.75, 12.45), (71.75, 11.5), (71.32, 11.5), (71.32, 14.6), (68.68, 14.6),
                                    (68.68, 10.7), (69.45, 10.7)]]),
]
RF_CORRIDOR = [m(*q) for q in [(64.95, 8.4), (67.05, 8.4), (67.05, 14.1), (64.95, 14.1)]]
# The two ends of the USB regulator's output run: the via below C48 at the multiplexer, and the via beside
# the regulator. patch_route.py joins them, 0.5 mm wide.
USB_REG_ENDS = ((23.5, 11.8), (67.1, 2.9))
# Where each SIM line leaves U11 for the bottom layer (see the SIM socket section of pre()).
SIM_VIAS = {'SIM_RST_C': (41.3, 26.1), 'SIM_CLK_C': (42.3, 26.1), 'SIM_DATA_C': (42.68, 23.4), 'SIM_VDD': (41.84, 23.3)}
# Below the modem's bottom row only 1.5 mm is left to the board edge, and the paste openings take 0.5 mm of
# it. Lands 29-31 (ground, SIM supply, SIM data) each get a via in one row there, outside the paste; nothing
# runs along the strip. patch_route.py draws the bottom-layer runs from these vias.
MODEM_VIAS = {'GND': (76.0, 40.95), 'SIM_VDD': (77.0, 40.95), 'SIM_DATA': (78.0, 40.95)}
# The strip itself, on both layers: closed to the planned runs except straight above their own via.
MODEM_STRIP = (62.0, 40.55, 86.5, 42.0)
# The top layer around the socket contacts and U11: the runs towards the modem may not come back up here,
# so nothing can join a SIM line between its contact and its clamp.
SIM_CLUSTER = (37.0, 22.9, 47.2, 28.2)
def _lane(xy):
    return (xy[0] - 0.12, MODEM_STRIP[1] - 0.1, xy[0] + 0.12, xy[1] + 0.02)


# Connections that patch_route.py draws first, with fixed ends: (net, width, start point, layers it may
# start on, goal as a point or (ref, pad), areas it must stay out of as (layers, box), boxes inside those
# areas that stay open to it).
_TOP, _BOTH = (0,), (0, 1)
PLANNED = [('USB_REG', 0.5, USB_REG_ENDS[0], _BOTH, USB_REG_ENDS[1], [(_BOTH, MODEM_STRIP)], []),
           ('SIM_VDD', 0.2, SIM_VIAS['SIM_VDD'], (1,), MODEM_VIAS['SIM_VDD'], [(_TOP, SIM_CLUSTER), (_BOTH, MODEM_STRIP)],
            [_lane(MODEM_VIAS['SIM_VDD'])]),
           ('SIM_DATA', 0.2, MODEM_VIAS['SIM_DATA'], (1,), ('R37', '1'), [(_BOTH, MODEM_STRIP)], [_lane(MODEM_VIAS['SIM_DATA'])]),
           ('SIM_RST_C', 0.2, SIM_VIAS['SIM_RST_C'], (1,), ('R35', '2'), [(_TOP, SIM_CLUSTER), (_BOTH, MODEM_STRIP)], []),
           ('SIM_CLK_C', 0.2, SIM_VIAS['SIM_CLK_C'], (1,), ('R36', '2'), [(_TOP, SIM_CLUSTER), (_BOTH, MODEM_STRIP)], []),
           ('SIM_DATA_C', 0.2, SIM_VIAS['SIM_DATA_C'], (1,), ('R37', '2'), [(_TOP, SIM_CLUSTER), (_BOTH, MODEM_STRIP)], [])]
# Router copper from the saved session that has lost its purpose: the 0.1 mm bridge to the ground via that
# C22 had up to H.3 (the multiplexer's USB input track runs there now).
STALE = [(24.4, 10.95)]
# Nets the autorouter handled up to H.2 and that are drawn by hand since H.3. Its copper for them is dropped
# when the saved session is replayed.
# Rev H.4 adds the SIM socket nets: the protection array moved to the socket, so their start is drawn by
# hand and patch_route.py completes them.
HAND_NETS = ('CAR_12V', 'CAR_FUSED', 'BULK_DAMPED', 'USB_VBUS', 'SIM_VDD', 'SIM_RST_C', 'SIM_CLK_C', 'SIM_DATA_C', 'SIM_DATA')
# Session tracks that have to duck under hand-made copper: net, from, to (both on the track, top layer).
# CAN_TX crosses between the reverse-blocking diode and the fuse, where the wide CAR_FUSED link now sits.
HOPS = [('CAN_TX', (22.6, 22.6), (26.6, 22.6))]
_U, _D, _L, _R = (0, -1), (0, 1), (-1, 0), (1, 0)
# No via hole under or beside a solder-paste opening that reaches beyond its land (the modem's do, by 0.5 mm):
# a via's centre stays this far from such an opening, which leaves 0.1 mm between the 0.3 mm hole and the
# paste. The ring around the hole lies under solder mask and may reach under the opening.
PASTE_KEEP = 0.15 + 0.1
# Narrowest strip of stencil steel accepted between the openings of two different parts.
STENCIL_WEB = 0.2
# Ground vias right at module ground lands (outside the lands), most importantly beside the RF pad.
MODULE_GND = ([('U2', '51', [_R, _D]), ('U2', '50', [_R, _U]), ('U2', '52', [_L, _D]), ('U2', '53', [_L, _U]),
               ('U2', '1', [_L]), ('U2', '11', [_L]), ('U2', '14', [_D]), ('U2', '36', [_U]), ('U2', '42', [_U]),
               ('U2', '48', [_U])]
              + [('U8', n, [_U]) for n in (61, 63, 65, 54)] + [('U8', n, [_L]) for n in (2, 17)]
              )


def v(x, y):
    return p.VECTOR2I(mm(x), mm(y))


def check_project():
    """Saving must never leave default rules in the project file."""
    import json
    pro = json.loads((HERE / f'{D.NAME}.kicad_pro').read_text())
    names = [c['name'] for c in pro['net_settings']['classes']]
    if names != ['Default', 'Power', 'RF'] or pro['board']['design_settings']['rules']['min_copper_edge_clearance'] != 0.3:
        import build_rev_h
        build_rev_h.project_file()
        print('  project rules restored')


class Board:
    def __init__(self):
        self.b = p.LoadBoard(str(B))
        self.fps = {f.GetReference(): f for f in self.b.GetFootprints()}
        self.new = []        # geometry added in this run: (shape, net, layers)

    def net(self, name):
        n = self.b.FindNet(name) or self.b.FindNet('/' + name)
        assert n is not None, name
        return n

    def pads(self, ref, num):
        return [q for q in self.fps[ref].Pads() if q.GetNumber() == str(num)]

    def pt(self, ref, num, near=None):
        qs = self.pads(ref, num)
        assert qs, (ref, num)
        if near and len(qs) > 1:
            qs.sort(key=lambda q: math.dist((to(q.GetPosition().x), to(q.GetPosition().y)), near))
        return to(qs[0].GetPosition().x), to(qs[0].GetPosition().y)

    def track(self, net, pts, w=0.25, layer=p.F_Cu, lock=True):
        for a, c in zip(pts, pts[1:]):
            if math.dist(a, c) < 1e-6:
                continue
            t = p.PCB_TRACK(self.b)
            t.SetStart(v(*a)); t.SetEnd(v(*c)); t.SetWidth(mm(w)); t.SetLayer(layer); t.SetNet(self.net(net))
            t.SetLocked(lock)
            self.b.Add(t)
            self.new.append((LineString([a, c]).buffer(w / 2), net, {layer}))

    def via(self, net, at, size=0.6, drill=0.3, lock=True):
        t = p.PCB_VIA(self.b)
        t.SetPosition(v(*at)); t.SetWidth(p.F_Cu, mm(size)) if hasattr(t, 'SetFrontWidth') is False else None
        try:
            t.SetWidth(mm(size))
        except TypeError:
            t.SetWidth(p.F_Cu, mm(size))
        t.SetDrill(mm(drill)); t.SetViaType(p.VIATYPE_THROUGH); t.SetLayerPair(p.F_Cu, p.B_Cu)
        t.SetNet(self.net(net)); t.SetLocked(lock)
        t.SetFrontTentingMode(p.TENTING_MODE_TENTED); t.SetBackTentingMode(p.TENTING_MODE_TENTED)
        self.b.Add(t)
        self.new.append((Point(at).buffer(size / 2), net, {p.F_Cu, p.B_Cu, p.In1_Cu, p.In2_Cu}))

    def zone(self, net, layer, pts, prio=0, clearance=0.2, minw=0.2, solid=False, name=''):
        z = p.ZONE(self.b)
        z.SetLayer(layer)
        z.SetNetCode(self.net(net).GetNetCode())
        o = z.Outline(); o.NewOutline()
        for x, y in pts:
            o.Append(mm(x), mm(y))
        z.SetAssignedPriority(prio); z.SetLocalClearance(mm(clearance)); z.SetMinThickness(mm(minw))
        # Rev H.1: surface-mount pads join pours solidly. Through-hole pins keep four spokes so they can be
        # soldered against four copper layers; 0402 chip parts keep spokes through a per-pad setting.
        z.SetPadConnection(p.ZONE_CONNECTION_FULL if solid else p.ZONE_CONNECTION_THT_THERMAL)
        z.SetThermalReliefGap(mm(0.25)); z.SetThermalReliefSpokeWidth(mm(0.3))
        z.SetIslandRemovalMode(p.ISLAND_REMOVAL_MODE_ALWAYS)
        if name:
            z.SetZoneName(name)
        self.b.Add(z)
        return z

    def save(self):
        self.b.BuildConnectivity()
        p.SaveBoard(str(B), self.b)
        check_project()


def _bbox(q):
    bb = q.GetBoundingBox()
    return box(to(bb.GetLeft()), to(bb.GetTop()), to(bb.GetRight()), to(bb.GetBottom()))


def paste_only_openings(b):
    """Solder-paste openings without a copper pad of their own: the ones that reach beyond their land."""
    return [_bbox(q) for f in b.GetFootprints() for q in f.Pads()
            if q.IsOnLayer(p.F_Paste) and not (q.IsOnLayer(p.F_Cu) or q.IsOnLayer(p.B_Cu))]


def paste_shapes(b):
    """Every solder-paste opening of the top side in its real shape: (reference, pad number, polygon)."""
    out = []
    for f in b.GetFootprints():
        for q in f.Pads():
            if q.IsOnLayer(p.F_Paste):
                ps = p.SHAPE_POLY_SET()
                q.TransformShapeToPolygon(ps, p.F_Paste, 0, 5000, p.ERROR_INSIDE)
                if ps.OutlineCount():
                    o = ps.Outline(0)
                    out.append((f.GetReference(), q.GetNumber(),
                                Polygon([(to(o.CPoint(i).x), to(o.CPoint(i).y)) for i in range(o.PointCount())])))
    return out


def stencil_findings(b):
    """The Rev H.4 stencil rules as a list of findings (empty when the board keeps them). Run by the exporter.

    1. No via hole closer than 0.1 mm to a paste opening.
    2. No paste on a position that is not fitted.
    3. At least STENCIL_WEB of steel between the openings of two different parts."""
    out = []
    openings = paste_shapes(b)
    for t in b.GetTracks():
        if isinstance(t, p.PCB_VIA):
            at = Point(to(t.GetPosition().x), to(t.GetPosition().y))
            d = min((g.distance(at) for _, _, g in openings), default=9)
            if d < PASTE_KEEP - 1e-6:
                out.append(f'via {t.GetNetname().lstrip("/")} at ({at.x:.3f}, {at.y:.3f}): hole {d - 0.15:+.3f} mm from a paste opening')
    dnp = {f.GetReference() for f in b.GetFootprints() if f.IsDNP()}
    out += [f'{r} is not fitted but pad {n} has solder paste' for r, n, _ in openings if r in dnp]
    for i, (ra, na, ga) in enumerate(openings):
        for rb, nb, gb in openings[i + 1:]:
            if ra != rb and abs(ga.centroid.x - gb.centroid.x) < 4 and abs(ga.centroid.y - gb.centroid.y) < 4:
                d = ga.distance(gb)
                if d < STENCIL_WEB - 1e-6:
                    out.append(f'stencil web {d:.3f} mm between {ra}.{na or "paste"} and {rb}.{nb or "paste"}')
    return out


# ---------------------------------------------------------------- obstacle model for via placement
class Obstacles:
    def __init__(self, bd):
        self.bd = bd
        self.items = []     # (geom, netname, layers, kind)
        b = bd.b
        for f in b.GetFootprints():
            for q in f.Pads():
                bb = q.GetBoundingBox()
                g = box(to(bb.GetLeft()), to(bb.GetTop()), to(bb.GetRight()), to(bb.GetBottom()))
                if q.GetAttribute() in (p.PAD_ATTRIB_PTH, p.PAD_ATTRIB_NPTH):
                    layers = {p.F_Cu, p.B_Cu, p.In1_Cu, p.In2_Cu}
                else:
                    layers = {p.B_Cu} if f.IsFlipped() else {p.F_Cu}
                    if not (q.IsOnLayer(p.F_Cu) or q.IsOnLayer(p.B_Cu)):
                        # Paste-only aperture (the modem's openings reach 0.5 mm beyond its lands). Rev H.4: no
                        # via may sit under one. In1 is a layer only vias are tested on, so tracks are unaffected.
                        if q.IsOnLayer(p.F_Paste):
                            self.items.append((g, '*paste*', {p.In1_Cu}, 'paste'))
                        continue
                self.items.append((g, q.GetNetname().lstrip('/'), layers, 'pad'))
            for z in f.Zones():         # footprint keepouts
                o = z.Outline().Outline(0)
                pts = [(to(o.CPoint(i).x), to(o.CPoint(i).y)) for i in range(o.PointCount())]
                self.items.append((Polygon(pts), '*keepout*', {p.F_Cu}, 'keepout'))
        for t in b.GetTracks():
            net = t.GetNetname().lstrip('/')
            if isinstance(t, p.PCB_VIA):
                g = Point(to(t.GetPosition().x), to(t.GetPosition().y)).buffer(to(t.GetWidth(p.F_Cu)) / 2)
                self.items.append((g, net, {p.F_Cu, p.B_Cu, p.In1_Cu, p.In2_Cu}, 'via'))
            else:
                g = LineString([(to(t.GetStart().x), to(t.GetStart().y)), (to(t.GetEnd().x), to(t.GetEnd().y))]).buffer(to(t.GetWidth()) / 2)
                self.items.append((g, net, {t.GetLayer()}, 'track'))
        for z in b.Zones():
            if z.GetIsRuleArea() or z.GetLayer() not in (p.F_Cu, p.B_Cu):
                continue
            o = z.Outline().Outline(0)
            pts = [(to(o.CPoint(i).x), to(o.CPoint(i).y)) for i in range(o.PointCount())]
            if Polygon(pts).area > 0.9 * W * H:
                continue                # full-board ground pour is not an obstacle
            self.items.append((Polygon(pts), z.GetNetname().lstrip('/'), {z.GetLayer()}, 'zone'))
        self.items.append((Polygon(RF_CORRIDOR), '*rf*', {p.F_Cu, p.B_Cu, p.In1_Cu, p.In2_Cu}, 'keepout'))
        self.items.append((Polygon(NO_VIA), '*novia*', {p.In2_Cu}, 'keepout'))     # blocks vias, not surface tracks
        self.tree = STRtree([i[0] for i in self.items])
        self.inside = box(0.6, 0.6, W - 0.6, H - 0.6)

    def add(self, geom, net, layers, kind):
        self.items.append((geom, net, layers, kind))
        self.tree = STRtree([i[0] for i in self.items])

    def clear(self, geom, net, layers, clearance=0.2, same_net_pad_gap=0.12, ignore=()):
        """True when geom keeps `clearance` from other nets and does not sit on a pad."""
        probe = geom.buffer(clearance)
        for i in self.tree.query(probe):
            g, n, ls, kind = self.items[i]
            if not (ls & layers) or any(g is x for x in ignore):
                continue
            if kind == 'paste':
                if g.distance(geom.centroid) < PASTE_KEEP:     # geom is a via here: its centre is what counts
                    return False
                continue
            if n == net and kind in ('track', 'zone'):
                continue
            if n == net and kind == 'via':
                if g.distance(geom) < 0.25 and g.distance(geom) > -1 and geom.geom_type == 'Polygon' and geom.area < 0.5:
                    return False            # keep drilled holes apart
                continue
            if n == net and kind == 'pad':
                if g.distance(geom) < same_net_pad_gap:
                    return False
                continue
            if g.distance(geom) < clearance - 1e-6:
                return False
        return True


def drop(bd, ob, ref, num, net, prefer=None, dists=(0.95, 1.2, 1.5, 1.9, 2.4), w=0.3, region=None, near=None, size=0.6):
    """Short stub from a pad to a plane via. Returns the via position or None."""
    qs = bd.pads(ref, num)
    if near:
        qs.sort(key=lambda q: math.dist((to(q.GetPosition().x), to(q.GetPosition().y)), near))
    q = qs[0]
    x, y = to(q.GetPosition().x), to(q.GetPosition().y)
    layer = p.B_Cu if bd.fps[ref].IsFlipped() else p.F_Cu
    bb = q.GetBoundingBox()
    padgeom = box(to(bb.GetLeft()), to(bb.GetTop()), to(bb.GetRight()), to(bb.GetBottom()))
    dirs = prefer or [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, 1), (1, -1), (-1, -1)]
    all_dirs = dirs + [d for d in [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, 1), (1, -1), (-1, -1)] if d not in dirs]
    for d in dists:
        for dx, dy in all_dirs:
            n = math.hypot(dx, dy)
            # leave the pad through its edge, then travel d beyond it
            ex = x + dx / n * (to(bb.GetWidth()) / 2 if dx else 0)
            ey = y + dy / n * (to(bb.GetHeight()) / 2 if dy else 0)
            vx, vy = round(ex + dx / n * (d - 0.4), 3), round(ey + dy / n * (d - 0.4), 3)
            vg = Point(vx, vy).buffer(size / 2)
            if not ob.inside.contains(vg):
                continue
            if region is not None and not region.contains(vg):
                continue
            if not ob.clear(vg, net, {p.F_Cu, p.B_Cu, p.In1_Cu, p.In2_Cu}, ignore=()):
                continue
            seg = LineString([(x, y), (vx, vy)]).buffer(w / 2)
            if not ob.clear(seg.difference(padgeom.buffer(0.01)), net, {layer}, same_net_pad_gap=-1):
                continue
            bd.track(net, [(x, y), (vx, vy)], w, layer)
            bd.via(net, (vx, vy), size)
            ob.add(vg, net, {p.F_Cu, p.B_Cu, p.In1_Cu, p.In2_Cu}, 'via')
            ob.add(seg, net, {layer}, 'track')
            return vx, vy
    return None


def pre():
    bd = Board()
    b = bd.b
    for t in list(b.GetTracks()):
        b.RemoveNative(t)
    for z in list(b.Zones()):
        b.RemoveNative(z)
    full = [(0.2, 0.2), (W - 0.2, 0.2), (W - 0.2, H - 0.2), (0.2, H - 0.2)]
    bd.zone('GND', p.In1_Cu, full, 0, name='GND plane')
    bd.zone('GND', p.In2_Cu, full, 0, name='GND fill on power layer')
    for net, pts in IN2.items():
        bd.zone(net, p.In2_Cu, pts, 2, name=f'{net} plane')
    for net, pts in TOP_ZONES:
        bd.zone(net, p.F_Cu, pts, 5, name=f'{net} copper', solid=True, clearance=0.25)
    for ref in ('FID1', 'FID2', 'FID3'):
        fx, fy = D.POS[ref][0], D.POS[ref][1]
        z = p.ZONE(b)
        z.SetIsRuleArea(True); z.SetZoneName(f'{ref} clear area')
        ls = p.LSET(); ls.AddLayer(p.F_Cu); z.SetLayerSet(ls)
        z.SetDoNotAllowTracks(True); z.SetDoNotAllowVias(True); z.SetDoNotAllowZoneFills(True)
        z.SetDoNotAllowPads(False); z.SetDoNotAllowFootprints(False)
        o = z.Outline(); o.NewOutline()
        for k in range(16):
            o.Append(mm(fx + 1.15 * math.cos(k * math.pi / 8)), mm(fy + 1.15 * math.sin(k * math.pi / 8)))
        b.Add(z)
    z = p.ZONE(b)
    z.SetIsRuleArea(True); z.SetZoneName('3V8 plane neck: no vias')
    ls = p.LSET()
    for l in (p.F_Cu, p.In1_Cu, p.In2_Cu, p.B_Cu):
        ls.AddLayer(l)
    z.SetLayerSet(ls)
    z.SetDoNotAllowTracks(False); z.SetDoNotAllowVias(True); z.SetDoNotAllowZoneFills(False)
    z.SetDoNotAllowPads(False); z.SetDoNotAllowFootprints(False)
    o = z.Outline(); o.NewOutline()
    for x, y in NO_VIA:
        o.Append(mm(x), mm(y))
    b.Add(z)
    ob = Obstacles(bd)
    for ref in ('FID1', 'FID2', 'FID3'):
        ob.add(Point(D.POS[ref][0], D.POS[ref][1]).buffer(1.3), '*keepout*', {p.F_Cu, p.B_Cu, p.In1_Cu, p.In2_Cu}, 'keepout')
    regions = {n: Polygon(pts).buffer(-0.45) for n, pts in IN2.items()}
    T, V, pt = bd.track, bd.via, bd.pt

    def tv(net, pts, at, w=0.3, layer=p.F_Cu):
        """Track then via, and register both with the obstacle model."""
        T(net, pts, w, layer)
        V(net, at)
        for g, n, ls in bd.new[-len(pts):]:
            ob.add(g, n, ls, 'via' if len(ls) > 1 else 'track')

    def reg():
        for g, n, ls in bd.new:
            ob.add(g, n, ls, 'via' if len(ls) > 1 else 'track')
        bd.new.clear()

    # ---- LTE antenna feed: 50 ohm coplanar line, straight, with a ground via fence -------------------
    T('ANT_A', [pt('U8', 60), pt('C40', 1), pt('R38', 1)], 0.36)
    T('ANT_B', [pt('R38', 2), pt('C41', 1), pt('J2', 1)], 0.36)
    T('GND', [pt('C40', 2), m(67.0, 14.25)], 0.3)
    for at in [m(64.6, 12.1), m(67.4, 11.5), m(64.3, 9.2), m(67.6, 9.6)]:
        V('GND', at)
    T('GND', [pt('C41', 2), m(64.3, 9.2)], 0.3)
    for sx in (-1, 1):
        gx = 66.0 + MX + sx * 1.47
        T('GND', [(gx, 6.25), (gx, 4.55)], 0.5)
        V('GND', (gx, 4.45))
        V('GND', (66.0 + MX + sx * 2.45, 6.25))
        T('GND', [(gx, 6.25), (66.0 + MX + sx * 2.45, 6.25)], 0.5)
    reg()

    # ---- buck power stage ------------------------------------------------------------------------------
    for at in [(10.7, 5.9), (11.7, 5.9), (10.7, 6.9), (11.7, 6.9)]:
        V('VPWR', at)                                  # input copper to the VPWR plane
    T('GND', [pt('U1', 1), (13.8, 1.5)], 0.5); V('GND', (13.8, 1.35))
    T('GND', [pt('C2', 2), (11.4, 1.3)], 0.6); V('GND', (11.4, 1.2))
    T('GND', [pt('C1', 2), (10.4, 1.73)], 0.8); V('GND', (10.45, 1.2))
    T('GND', [pt('C1', 2), (6.9, 1.73)], 0.8); V('GND', (6.85, 1.3))
    T('GND', [pt('C21', 2), (10.45, 9.78)], 0.8); V('GND', (10.6, 9.78)); V('GND', (6.6, 9.78))
    T('GND', [pt('C21', 2), (6.6, 9.78)], 0.8)
    for at in [(15.7, 2.3), (16.5, 2.3), (17.3, 2.3), (15.7, 6.9), (16.5, 6.9), (17.3, 6.9)]:
        V('GND', at)                                   # beside the thermal land, never in it
    T('GND', [(16.5, 2.3), (16.5, 6.9)], 1.2)
    T('GND', [(15.7, 2.3), (17.3, 2.3)], 0.6)
    T('GND', [(15.7, 6.9), (17.3, 6.9)], 0.6)
    T('BUCK_BOOT', [pt('U1', 7), pt('C4', 1)], 0.3)
    T('BUCK_VCC', [pt('U1', 6), pt('C3', 1)], 0.3)
    T('GND', [pt('C3', 2), (21.45, 7.4)], 0.3); V('GND', (21.45, 7.4))
    T('BUCK_FB', [pt('U1', 5), (19.2, 8.4)], 0.2)
    T('BUCK_FB', [pt('R2', 1), (19.2, 8.4), pt('R1', 2)], 0.2)
    T('GND', [pt('R2', 2), (16.2, 8.4)], 0.3); V('GND', (16.1, 8.4))
    # ---- supply multiplexer (Rev H.4) ---------------------------------------------------------------------
    # U15 lies on its side under the inductor: top row PR1, VIN1, VOUT, GND; bottom row MODE, VIN2, VOUT, ST.
    pr1, vin1, vo_t, g15 = pt('U15', 4), pt('U15', 3), pt('U15', 2), pt('U15', 1)
    mode, vin2, vo_b, st = pt('U15', 5), pt('U15', 6), pt('U15', 7), pt('U15', 8)
    assert pr1[0] < vin1[0] < vo_t[0] < g15[0] and abs(vin1[1] - g15[1]) < 0.01 and vin2[1] > vin1[1] + 1.4 \
        and abs(vin2[0] - vin1[0]) < 0.01 and abs(vo_b[0] - vo_t[0]) < 0.01 and mode[0] < vin2[0] < st[0], 'U15 turned'
    my = (vin1[1] + vin2[1]) / 2                                   # middle of the package, between the pad rows
    # Buck output to VIN1: 0.5 mm from the output copper, 0.3 mm between the neighbouring pads.
    T('BUCK_OUT', [(vin1[0] + 1.05, 6.9), (vin1[0], 7.95)], 0.5)
    T('BUCK_OUT', [(vin1[0], 7.95), vin1], 0.3)
    # Feedback sense: its own track from the output copper side of that feed to the divider (no load current).
    T('BUCK_OUT', [pt('R1', 1), (22.6, 8.4), (23.2, 7.95), (vin1[0], 7.95)], 0.25)
    # MODE = VIN1 (priority mode), linked under the package.
    T('BUCK_OUT', [vin1, (vin1[0], my), (mode[0], my), mode], 0.2)
    # Priority divider R49/R50 to the left: PR1 sees 0.32 x the buck output.
    r49a, r49b, r50a = pt('R49', 1), pt('R49', 2), pt('R50', 1)
    assert r49a[0] < r49b[0] and abs(r50a[0] - r49b[0]) < 0.01, 'R49/R50 turned'
    T('BUCK_OUT', [r49a, (r49a[0], 8.4 - (r49a[0] - 22.6) * 0.75)], 0.2)        # up onto the sense track
    T('MUX_PR1', [r50a, r49b, (pr1[0], r49b[1])], 0.2)
    # Output: both VOUT pins joined under the package, out to the right to TP5 and from there into the
    # 3.8 V plane through two vias (up to 1.15 A); down to the 3.3 V regulator.
    tp5 = pt('TP5', 1)
    T('3V8', [vo_t, vo_b], 0.3)
    T('3V8', [(vo_t[0], my), (tp5[0], my)], 0.35)
    T('3V8', [tp5, (tp5[0], 7.75)], 0.6)
    T('3V8', [(tp5[0] - 0.5, 7.75), (tp5[0] + 0.5, 7.75)], 0.6)
    V('3V8', (tp5[0] - 0.5, 7.75)); V('3V8', (tp5[0] + 0.5, 7.75))
    T('GND', [g15, (g15[0], 8.2), (g15[0] + 0.4, 7.8)], 0.3); V('GND', (g15[0] + 0.4, 7.8))
    # USB regulator output arrives on the bottom layer (patch_route.py draws that run, 0.5 mm wide) at a via
    # below its input capacitor C48.
    c48 = pt('C48', 1)
    assert c48[0] > pt('C48', 2)[0], 'C48 turned'
    T('USB_REG', [vin2, (vin2[0], c48[1]), c48], 0.3)
    T('USB_REG', [c48, USB_REG_ENDS[0]], 0.5); V('USB_REG', USB_REG_ENDS[0])
    T('GND', [(31.35, 1.9), (32.35, 1.9)], 0.6)
    V('GND', (32.45, 1.9)); V('GND', (32.35, 3.0)); V('GND', (31.35, 7.85))
    T('GND', [(31.35, 1.9), (31.35, 7.85)], 0.6)
    T('GND', [(32.35, 1.9), (32.35, 3.0)], 0.5)
    reg()

    # ---- 3.3 V LDO --------------------------------------------------------------------------------------
    u71, c22a, c22g = pt('U7', 1), pt('C22', 1), pt('C22', 2)
    assert c22a[1] < c22g[1], 'C22: rail pad up, ground pad down'
    T('3V8', [pt('U15', 7), (pt('U15', 7)[0], u71[1])], 0.3)       # multiplexer output straight down into pin 1
    T('3V8', [(25.3, u71[1]), (25.3, 13.95), pt('U7', 3)], 0.3)
    T('3V8', [(25.3, u71[1]), u71], 0.4)
    T('3V8', [(25.3, u71[1]), (c22a[0], u71[1])], 0.3)
    T('GND', [c22g, (c22g[0], 13.9)], 0.3); V('GND', (c22g[0], 13.9))
    T('GND', [pt('U7', 2), (27.5, 13.0)], 0.3); V('GND', (27.5, 13.0))
    T('3V3', [pt('U7', 5), (29.9, 12.05), (29.9, 13.0)], 0.4); V('3V3', (29.9, 13.1))
    T('3V3', [(29.9, 12.05), (30.6, 12.05), pt('C23', 1)], 0.4)
    T('3V3', [pt('TP4', 1), pt('C23', 1)], 0.4)
    T('GND', [pt('C23', 2), (32.2, 13.5)], 0.3); V('GND', (32.3, 13.5))
    reg()

    # ---- 12 V input (Rev H.3): wide copper from the cable pin to the plane -----------------------------
    # H.2 left these nets to the autorouter: 0.3 mm tracks and one via per pad. The whole board current
    # and whatever the TVS clamps pass here, so they are drawn by hand now. Cable pin -> test pad -> fuse ->
    # diode on the top layer; the diode cathode is tied to the TVS and to the damper resistor in copper and
    # reaches the VPWR plane through four vias.
    j9, tp2, f1a, f1b = pt('J1', 9), pt('TP2', 1), pt('F1', 1), pt('F1', 2)
    d1k, d1a, d3k, d3g = pt('D1', 1), pt('D1', 2), pt('D3', 1), pt('D3', 2)
    r21a, r21b, c15 = pt('R21', 1), pt('R21', 2), pt('C15', 1)
    assert d3k[1] < d3g[1] and d1k[0] < d1a[0] and r21a[0] < r21b[0], 'input parts turned'
    for layer in (p.F_Cu, p.B_Cu):                     # between two unused cable pins: 0.7 mm, both layers
        T('CAR_12V', [j9, tp2], 0.7, layer)
    T('CAR_12V', [tp2, (f1a[0], f1a[1] + 0.8)], 1.2)
    fx = (max(d1a[0] - 1.25, f1b[0] - 0.985) + min(d1a[0] + 1.25, f1b[0] + 0.985)) / 2    # middle of the pads' overlap
    T('CAR_FUSED', [(fx, d1a[1] + 0.3), (fx, f1b[1] - 0.5)], 1.5)
    T('VPWR', [(d3k[0] + 0.6, d1k[1] - 0.3), (d1k[0] - 0.6, d1k[1] - 0.3)], 1.2)          # TVS straight onto the cathode
    for at in [(18.0, 20.6), (18.7, 20.6), (18.0, 21.3), (18.7, 21.3)]:
        V('VPWR', at)
    T('VPWR', [(r21a[0] + 0.11, r21a[1] + 1.2), (r21a[0] + 0.11, d1k[1] - 0.4)], 0.9)     # damper branch, same point
    # Damped bulk capacitor: 0.8 mm, between the diode's anode pad and the ESP_EN via the router placed.
    T('BULK_DAMPED', [r21b, (r21b[0], r21b[1] + 1.31), (r21b[0] + 1.84, r21b[1] + 3.15), c15], 0.8)
    for dy in (-0.45, 0.45):                           # TVS return: two vias beside its ground pad
        T('GND', [(d3g[0] + 0.8, d3g[1] + dy), (d3g[0] + 1.75, d3g[1] + dy)], 0.6)
        V('GND', (d3g[0] + 1.75, d3g[1] + dy))
    reg()

    # ---- switched modem supply ------------------------------------------------------------------------
    T('3V8', [pt('U10', 1), m(73.55, 5.05), m(74.08, 4.5), pt('C42', 1)], 0.4)
    T('3V8', [m(74.08, 4.5), m(74.75, 4.95)], 0.4); V('3V8', m(74.75, 4.95))
    T('GND', [pt('U10', 2), m(72.6, 5.0), m(72.0, 4.4)], 0.3); V('GND', m(72.0, 4.4))
    T('GND', [pt('C42', 2), m(72.5, 3.9), m(72.0, 4.4)], 0.3)
    T('VBAT_MODEM', [pt('TP6', 1), m(75.7, 9.3)], 0.6)
    T('VBAT_MODEM', [pt('R33', 1), m(79.09, 9.3)], 0.3)
    T('GND', [pt('C28', 2), m(72.0, 14.2)], 0.3)
    T('GND', [pt('C31', 2), m(68.0, 14.25)], 0.3)
    T('GND', [pt('C29', 2), pt('C31', 2)], 0.3)
    T('GND', [pt('D7', 2), m(68.02, 10.35), pt('C29', 2)], 0.3)
    T('GND', [pt('C30', 2), m(67.4, 11.5)], 0.3)
    T('GND', [pt('C27', 2), m(73.35, 12.85)], 0.5); V('GND', m(73.3, 12.85))
    T('GND', [pt('C27', 2), pt('C26', 2), m(77.95, 12.85), pt('C25', 2), m(81.2, 12.64)], 0.5)
    V('GND', m(77.95, 12.85)); V('GND', m(81.25, 12.64))
    reg()

    # ---- USB-C socket and bridge grounds ----------------------------------------------------------------
    pegs = [(to(q.GetPosition().x), to(q.GetPosition().y)) for q in bd.pads('J5', 'SH')]
    for outer, inner_ in (('A1', 'B12'), ('A12', 'B1')):
        a = pt('J5', outer)
        peg = min((q for q in pegs if q[1] > 4.0), key=lambda q: math.dist(q, a))     # rear pegs
        T('GND', [pt('J5', inner_), a, peg], 0.3)
    a, c = pt('U12', 2), pt('U12', 17)
    T('GND', [a, (c[0] + (0.6 if a[0] > c[0] else -0.6), a[1])], 0.25)   # exposed pad through pin 2
    T('GND', [a, (a[0] + 0.54, a[1]), (a[0] + 0.89, a[1] + 0.27)], 0.2); V('GND', (a[0] + 0.89, a[1] + 0.27))
    vd, c14 = pt('U12', 3), pt('C14', 1)
    T('USB_VBUS', [vd, (c14[0] - 0.55, vd[1]), (c14[0] - 0.25, c14[1]), c14], 0.2)      # bridge supply pin
    reg()

    # ---- USB power -------------------------------------------------------------------------------------
    # VBUS: socket pads -> regulator input, 0.5 mm on the top layer all the way (Rev H.3; H.2 had a 0.2 mm
    # neck at the socket and two vias in this path). The lane passes between the socket and the bridge chip,
    # drops onto the pads of the damper and the input capacitor, and reaches the regulator from its right.
    a4, en, i_ = pt('J5', 'A4'), pt('U14', 4), pt('U14', 6)
    r46, c45 = pt('R46', 1), pt('C45', 1)
    assert r46[1] < pt('R46', 2)[1] and c45[1] < pt('C45', 2)[1], 'damper and input capacitor hang under the lane'
    ly, ly2, ex = 8.1, 8.6, en[0] + 0.65
    T('USB_VBUS', [(a4[0], a4[1] + 0.3), (a4[0], ly), (r46[0] - 0.7, ly), (r46[0] - 0.2, ly2), (c45[0] + 0.1, ly2)], 0.5)
    # The 0.4 mm track ends 0.06 mm short of the pad centre: its round end would otherwise reach past the pad
    # towards the exposed pad (0.2 mm away in the footprint itself).
    T('USB_VBUS', [(c45[0] + 0.1, ly2), (ex, ly2 - (ex - c45[0] - 0.1)), (ex, i_[1]), (i_[0] + 0.06, i_[1])], 0.4)
    T('USB_VBUS', [(ex, en[1]), en], 0.25)             # enable = input, around the DNC pin
    for q in (r46, c45):
        T('USB_VBUS', [(q[0], ly2), q], 0.3)
    # VBUS to the ESD array, under its body.
    e5 = pt('U4', 5)
    T('USB_VBUS', [pt('R47', 1), (e5[0] - 1.14, 9.32), (e5[0] - 1.14, e5[1]), e5], 0.2)
    # ... and on to the bridge chip's VBUS sense pin. The diagonal keeps 0.2 mm from the unused pin below it.
    v9 = pt('U12', 9)
    assert abs(v9[1] - (e5[1] - 0.55)) < 0.02 and v9[0] > e5[0] + 1.8, 'bridge chip or ESD array moved'
    T('USB_VBUS', [e5, (v9[0] - 1.09, e5[1]), (v9[0] - 0.54, v9[1]), v9], 0.2)
    # Bridge supply pin and its capacitor: a few milliamps, up to the lane on the bottom layer.
    c14 = pt('C14', 1)
    bx = c14[0] + 0.38
    T('USB_VBUS', [c14, (c14[0] + 0.8, c14[1])], 0.25); V('USB_VBUS', (c14[0] + 0.8, c14[1]))
    T('USB_VBUS', [(c14[0] + 0.8, c14[1]), (bx, c14[1] - 0.42), (bx, ly)], 0.25, p.B_Cu); V('USB_VBUS', (bx, ly))
    # Modem power enable: MCU side to the load switch on the bottom layer, between the socket's stakes.
    w, sw3 = pt('R27', 2), pt('U10', 3)
    wv, ev = (w[0] + 0.8, w[1]), (sw3[0] - 0.85, sw3[1])
    T('MODEM_PWR_EN', [w, wv], 0.2); V('MODEM_PWR_EN', wv)
    T('MODEM_PWR_EN', [wv, (wv[0], 4.55), (wv[0] + 0.6, 3.95), (70.0, 3.95), (70.5, 3.7), (ev[0] - 1.5, 3.7),
                       (ev[0], 5.2), ev], 0.2, p.B_Cu)
    V('MODEM_PWR_EN', ev); T('MODEM_PWR_EN', [ev, sw3], 0.2)
    T('USB_DAMP', [pt('R46', 2), pt('C47', 1)], 0.25)
    a9 = pt('J5', 'A9')
    T('USB_VBUS', [(a9[0], a9[1] + 0.3), pt('R47', 1)], 0.25)     # bleed resistor straight under the socket pads
    # The socket has two VBUS pad pairs (A4/B9 and A9/B4). The cable feeds both, so the link between them shares
    # the load current: 0.3 mm, drawn by hand above the pad row between the two locating holes, over the D- loop
    # and the CC1 via that the session puts there. (H.2 left this link to the patch router: 13.6 mm at 0.2 mm.)
    assert abs(a9[0] - 56.75) < 0.01 and abs(a4[0] - 61.65) < 0.01 and abs(a9[1] - 6.895) < 0.01, 'USB socket moved'
    T('USB_VBUS', [(a9[0] + 0.15, a9[1] - 0.4), (a9[0] + 0.15, 6.0), (a9[0] + 0.4, 5.75), (58.4, 5.75), (59.15, 5.0),
                   (60.58, 5.0), (a4[0] - 0.07, 6.0), (a4[0] - 0.07, a4[1] - 0.4)], 0.3)
    T('GND', [pt('R47', 2), (pt('J5', 'A12')[0], pt('J5', 'A12')[1] + 0.3)], 0.25)
    # Regulator output with its capacitor above it. Rev H.4: no diode here any more. The output goes down a
    # via to the bottom layer and runs to the multiplexer beside the buck (patch_route.py, 0.5 mm wide).
    o, c46 = pt('U14', 1), pt('C46', 1)
    a = USB_REG_ENDS[1]                                # where the OR-ing diode's anode pad was
    assert c46[0] < pt('C46', 2)[0] and abs(a[0] - (o[0] - 0.312)) < 0.01, 'output pad of C46 faces left; via left of pin 1'
    T('USB_REG', [o, (o[0], o[1] - 0.55)], 0.3)        # 0.3 mm beside the exposed pad, wider after it
    T('USB_REG', [(o[0], o[1] - 0.55), (a[0], a[1] + 1.85), a], 0.5)
    T('USB_REG', [a, (c46[0] - 0.08, c46[1] + 1.0), c46], 0.6)
    V('USB_REG', a)
    # Feedback divider.
    r44a, r44b, r45a, r45b, fb = pt('R44', 1), pt('R44', 2), pt('R45', 1), pt('R45', 2), pt('U14', 2)
    T('USB_REG', [r44a, (o[0] - 0.71, r44a[1]), (o[0] - 0.36, o[1]), o], 0.2)
    T('USB_FB', [r44b, r45a], 0.2)
    T('USB_FB', [(r44b[0], 6.1), (fb[0] - 0.66, 6.1), (fb[0] - 0.36, fb[1]), fb], 0.15)
    # Grounds: regulator pin 3 with its exposed pad and the divider.
    g, e = pt('U14', 3), pt('U14', 7)
    T('GND', [g, (e[0] - 0.3, g[1])], 0.35)
    T('GND', [r45b, (g[0] - 0.81, g[1]), g], 0.25)
    T('GND', [(g[0] - 0.81, g[1]), (g[0] - 0.71, g[1] + 0.25)], 0.25); V('GND', (g[0] - 0.71, g[1] + 0.25))
    # Heat path for the regulator (Rev H.3): ground vias right beside the exposed pad, never in it (TI: a via
    # under the pad wicks solder). A 0.7 mm bar runs up beside the output track to two vias, and a third
    # via sits at the pad's lower left corner. H.2 had one via, at the divider.
    T('GND', [(e[0], e[1] - 0.5), (e[0], 3.15)], 0.7)
    V('GND', (e[0], e[1] - 1.5)); V('GND', (e[0], 3.15))
    T('GND', [(e[0] - 0.3, e[1] + 0.6), (e[0] - 0.6, e[1] + 1.32)], 0.5); V('GND', (e[0] - 0.6, e[1] + 1.32))
    # C43 and C14 share one via.
    c43g = pt('C43', 2)
    gw = (c43g[0] + 0.49, c43g[1] + 0.75)
    T('GND', [c43g, gw], 0.25); V('GND', gw)
    T('GND', [pt('C14', 2), gw], 0.25)
    # Pull-down on the modem's 1.8 V output (Rev H.3) joins the supply pad of the sense resistor.
    r48, r34 = pt('R48', 1), pt('R34', 1)
    assert abs(r48[1] - r34[1]) < 0.01, 'R48 and R34 in one row, 1.8 V pads on the same side'
    T('MODEM_1V8', [r48, r34], 0.2)
    reg()

    # ---- modem lands 29-31: one via each in the strip below the paste openings (Rev H.4) -------------------
    for land, net in ((29, 'GND'), (30, 'SIM_VDD'), (31, 'SIM_DATA')):
        q = pt('U8', land)
        assert abs(q[0] - MODEM_VIAS[net][0]) < 0.01 and MODEM_VIAS[net][1] > q[1] + 1.8, f'U8.{land} moved'
        T(net, [q, MODEM_VIAS[net]], 0.3 if net == 'GND' else 0.2); V(net, MODEM_VIAS[net])
    reg()

    # ---- SIM socket (Rev H.4): each contact goes to the protection array first, without a via ----------------
    # U11 sits above the contact row. Every line runs contact -> U11 pin on the top layer; the via towards the
    # modem leaves from the far side of that pin's pad (SIM_VIAS; patch_route.py draws the runs from there on
    # the bottom layer). Supply: contact -> C36 -> pin 5. Reset and clock are 1.9 mm long up to U11, data is
    # 5.9 mm (it has to go around the clock capacitor) and passes through the pad of its 22 pF capacitor.
    jv, jg, jr, jc, jd = pt('J4', 1), pt('J4', 5), pt('J4', 2), pt('J4', 3), pt('J4', 7)
    u = {n: pt('U11', n) for n in range(1, 7)}
    assert u[6][0] < u[1][0] and u[5][1] < u[6][1] and abs(u[6][1] - u[1][1]) < 0.01 and u[3][1] < u[2][1] \
        and abs(u[6][0] - jr[0]) < 0.6 and abs(u[1][0] - jc[0]) < 0.6, 'U11 turned or moved off the contacts'
    c36a, c36g, c37a, c37g = pt('C36', 1), pt('C36', 2), pt('C37', 1), pt('C37', 2)
    c38a, c38g, c39a = pt('C38', 1), pt('C38', 2), pt('C39', 1)
    assert c36a[0] > c36g[0] and c37a[0] > c37g[0] and c38a[0] < c38g[0] and c39a[0] < pt('C39', 2)[0], 'SIM capacitors turned'
    mid = (u[5][0] + u[2][0]) / 2                    # the 0.65 mm gap between U11's two pad columns
    # reset: contact -> left end of pin 6; 22 pF to the left; via below the right end of the pad
    T('SIM_RST_C', [jr, (jr[0], u[6][1] + 0.3), (jr[0] + 0.2, u[6][1] + 0.1), (u[6][0] - 0.2, u[6][1])], 0.2)
    T('SIM_RST_C', [(u[6][0] - 0.2, u[6][1]), c37a], 0.2)
    T('SIM_RST_C', [(u[6][0] - 0.2, u[6][1]), u[6], SIM_VIAS['SIM_RST_C']], 0.2); V('SIM_RST_C', SIM_VIAS['SIM_RST_C'])
    # clock: contact -> right end of pin 1; 22 pF to the right; via below the left end of the pad
    T('SIM_CLK_C', [jc, (jc[0], u[1][1] + 0.3), (jc[0] - 0.2, u[1][1] + 0.1), (u[1][0] + 0.2, u[1][1])], 0.2)
    T('SIM_CLK_C', [(u[1][0] + 0.2, u[1][1]), (c38a[0] - 0.3, u[1][1]), c38a], 0.2)
    T('SIM_CLK_C', [(u[1][0] + 0.2, u[1][1]), u[1], SIM_VIAS['SIM_CLK_C']], 0.2); V('SIM_CLK_C', SIM_VIAS['SIM_CLK_C'])
    # data: out of the contact's right corner, up past the clock capacitor, through the pad of C39, then
    # left into the right end of pin 3; via above the pad
    dx, dy = c39a[0], u[3][1] - 0.05
    T('SIM_DATA_C', [jd, (jd[0] + 0.45, jd[1] - 0.5), (dx, jd[1] - 0.5 - (dx - jd[0] - 0.45)), c39a], 0.2)
    T('SIM_DATA_C', [c39a, (dx - 0.3, dy), (u[3][0] + 0.2, dy)], 0.2)
    T('SIM_DATA_C', [(u[3][0] + 0.2, dy), u[3], SIM_VIAS['SIM_DATA_C']], 0.2); V('SIM_DATA_C', SIM_VIAS['SIM_DATA_C'])
    # supply: out of the contact's left corner, up and over the two capacitors, down into C36, on to pin 5,
    # through the gap under U11 to a via above it
    vx, vy = jv[0] - 0.58, c36a[1] - 0.85
    T('SIM_VDD', [jv, (vx, jv[1] - 0.58), (vx, vy + 0.4), (vx + 0.4, vy), (c36a[0], vy), c36a], 0.2)
    T('SIM_VDD', [c36a, (c36a[0] + 0.37, c36a[1]), (u[5][0] - 0.5, u[5][1]), u[5]], 0.2)
    T('SIM_VDD', [u[5], (mid, u[5][1]), SIM_VIAS['SIM_VDD']], 0.2); V('SIM_VDD', SIM_VIAS['SIM_VDD'])
    # ground: U11 through a via 1 mm from pin 2, shared with the clock capacitor; the two left capacitors
    # through a via between them and on to the socket's ground contact
    gv = (u[2][0] + 1.07, u[2][1] - 0.1)
    T('GND', [u[2], gv], 0.3); V('GND', gv)
    T('GND', [gv, (c38g[0] - 0.3, gv[1]), (c38g[0], gv[1] + 0.3), c38g], 0.25)
    gl = (c36g[0] - 0.72, (c36g[1] + c37g[1]) / 2)
    T('GND', [c36g, c37g, (c37g[0], 25.95), (jg[0], 25.95 + (jg[0] - c37g[0])), jg], 0.25)
    T('GND', [(c36g[0], gl[1]), gl], 0.25); V('GND', gl)
    reg()

    # ---- generic plane vias --------------------------------------------------------------------------
    todo, failed = [], []
    done = set()
    up, dn, lf, rt = (0, -1), (0, 1), (-1, 0), (1, 0)
    # Module ground lands first, so signal routing has to leave them their vias.
    for ref, num, pref in MODULE_GND:
        if drop(bd, ob, ref, str(num), 'GND', pref, dists=(0.75, 0.95, 1.2, 1.6, 2.1), w=0.3) is None:
            failed.append((ref, str(num), 'GND'))
    hints = {  # ref -> preferred directions
        'C9': [lf, up], 'C10': [lf], 'R3': [lf], 'C8': [lf], 'R4': [lf], 'C12': [up], 'C13': [up], 'R10': [up],
        'C14': [lf, rt], 'C20': [up], 'C35': [dn, rt], 'C34': [dn], 'C17': [up], 'R23': [up], 'R22': [up],
        'C16': [lf, dn], 'R25': [up], 'C18': [rt, dn], 'C19': [rt, dn], 'D3': [lf, rt], 'C15': [rt, dn],
        'R26': [up, dn], 'R8': [up, dn], 'C11': [up], 'C33': [dn], 'D6': [up, rt], 'SW1': [up, dn], 'SW2': [up, dn],
        'Q1': [dn, lf], 'Q2': [rt, dn], 'U4': [lf, dn], 'D4': [dn, rt], 'U12': [rt], 'R40': [dn, lf], 'R41': [dn, rt],
        'C43': [lf, rt], 'C44': [lf], 'R42': [lf, rt], 'R43': [lf, rt],
        'C45': [rt, dn], 'C46': [rt, up], 'C47': [rt, dn], 'R48': [up, lf],
        'C39': [rt, up, dn], 'R50': [lf], 'C48': [lf], 'C49': [up, lf], 'R51': [lf, dn], 'C32': [lf, dn], 'R20': [rt], 'R5': [lf], 'R6': [rt], 'R27': [rt, dn], 'C24': [lf],
    }
    for part in D.PARTS:
        ref = part['ref']
        if ref.startswith(('TP', 'H', 'FID')) and ref not in ('TP3',):
            continue
        for num, net in part['nets'].items():
            if net in ('GND', '3V3', '3V8', 'VPWR') and ref not in ('U8', 'U2', 'J1', 'J5'):
                todo.append((ref, num, net))
    # connected already through the hand-made copper above
    skip = {('U1', '1'), ('U1', '9'), ('U1', '2'), ('C1', '1'), ('C1', '2'), ('C2', '1'), ('C2', '2'), ('C21', '1'),
            ('C21', '2'), ('C3', '2'), ('R2', '2'), ('R1', '1'), ('L1', '2'), ('C5', '1'), ('C6', '1'), ('C7', '1'),
            ('C5', '2'), ('C6', '2'), ('C7', '2'), ('U7', '1'), ('U7', '2'), ('U7', '3'), ('U7', '5'), ('C22', '1'),
            ('C22', '2'), ('C23', '1'), ('C23', '2'), ('U10', '1'), ('U10', '2'), ('C42', '1'), ('C42', '2'), ('C28', '2'), ('C29', '2'),
            ('C30', '2'), ('C31', '2'), ('D7', '2'), ('C27', '2'), ('C26', '2'), ('C25', '2'), ('C40', '2'),
            ('C41', '2'), ('J2', '2'), ('U6', '5'), ('U6', '6'), ('U6', '9'), ('U6', '10'), ('U6', '11'), ('U6', '12'), ('U12', '17'), ('U12', '2'),
            ('U14', '7'), ('U14', '3'), ('R45', '2'), ('C43', '2'), ('C14', '2'), ('R47', '2'),
            ('D1', '1'), ('U15', '1'), ('U15', '2'), ('U15', '7'), ('U11', '2'), ('C36', '2'), ('C37', '2'), ('C38', '2')}
    for ref, num, net in todo:
        if (ref, num) in skip:
            continue
        for q in bd.pads(ref, num):
            at = (to(q.GetPosition().x), to(q.GetPosition().y))
            if (ref, num, at) in done:
                continue
            done.add((ref, num, at))
            if drop(bd, ob, ref, num, net, hints.get(ref), region=regions.get(net), near=at) is None:
                failed.append((ref, num, net))
    bd.new.clear()
    # TMUX: unused channel pins are grounded as two short bars.
    T('GND', [bd.pt('U6', i) for i in (4, 5, 6, 7)], 0.25)
    T('GND', [bd.pt('U6', i) for i in (8, 9, 10, 11, 12, 13)], 0.25)

    # ---- modem and MCU module ground vias (beside lands, tented) ------------------------------------
    mx, my = D.POS['U8'][0], D.POS['U8'][1]
    reg()
    for dx, dy in [(-5.7, -5.7), (-1.9, -5.7), (1.9, -5.7), (5.7, -5.7), (-5.7, -1.9), (5.7, -1.9), (-5.7, 1.9),
                   (5.7, 1.9), (-5.7, 5.7), (-1.9, 5.7), (5.7, 5.7), (-1.9, -1.9), (1.9, -1.9), (-1.9, 1.9)]:
        at = (mx + dx, my + dy)
        if ob.clear(Point(at).buffer(0.3), 'GND', {p.F_Cu, p.B_Cu}):
            V('GND', at)
    ex, ey = D.POS['U2'][0], D.POS['U2'][1]
    for dx, dy in [(-3.75, -1.2), (-3.75, 1.2), (3.75, -1.2), (3.75, 1.2), (-1.2, -3.55), (1.2, -3.55), (-1.2, 3.55), (1.2, 3.55)]:
        V('GND', (ex + dx, ey + dy))
    reg()
    bd.save()
    print('pre-routes written; plane vias that found no room:', failed)


# ---------------------------------------------------------------- autorouter round trip
def auto():
    b = p.LoadBoard(str(B))
    dsn, ses = EXPORTS / f'{D.NAME}.dsn', EXPORTS / f'{D.NAME}.ses'
    EXPORTS.mkdir(exist_ok=True)
    assert p.ExportSpecctraDSN(b, str(dsn))
    s = dsn.read_text()
    # Inner layers carry planes only; the router may reach them with vias but never route on them.
    s = re.sub(r'\(layer (In[12]\.Cu)\s*\(type signal\)', r'(layer \1 (type power)', s)
    # KiCad resolves the ground fill on In2 by zone priority; Specctra has no priorities, so the router
    # only gets the three supply islands there (ground is fully described by In1).
    s, n = re.subn(r'\(plane\s+"?GND"?\s+\(polygon\s+In2\.Cu[^()]*\)\)', '', s)
    print('  DSN: removed', n, 'overlapping ground plane on In2')
    dsn.write_text(s)
    java = next((REPO / 'tools/freerouting/java').glob('*/Contents/Home/bin/java'))
    cmd = [str(java), '-jar', str(REPO / 'tools/freerouting/freerouting.jar'), '-de', str(dsn), '-do', str(ses),
           '-mp', sys.argv[2] if len(sys.argv) > 2 else '40', '-da', '--gui.enabled=false', '--api_server.enabled=false',
           '--usage_and_diagnostic_data.disable_analytics=true']
    log = EXPORTS / 'router.log'
    with open(log, 'w') as fh:
        subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT, cwd=str(EXPORTS), timeout=1500)
    tail = [l for l in log.read_text().splitlines() if 'unrouted' in l or 'could not be routed' in l or 'Net ' in l or '->' in l]
    print('\n'.join(tail[-25:]))
    import_session()


def replay_copy(ses):
    """A copy of the saved session whose placement agrees with design.py.

    KiCad applies the placement stored in a session when it imports it, so a part that was moved since
    the session was saved would jump back to its old position. Returns the copy and the parts updated.
    """
    moved = []

    def fix(mo):
        ref, side = mo.group(1), mo.group(4)
        if side != 'front' or ref not in D.POS:
            return mo.group(0)
        x, y, rot = D.POS[ref]
        want = (round(x * 10000), -round(y * 10000), int(rot) % 360)
        if (int(mo.group(2)), int(mo.group(3)), int(mo.group(5)) % 360) == want:
            return mo.group(0)
        moved.append(ref)
        return f'(place {ref} {want[0]} {want[1]} front {want[2]})'
    text = re.sub(r'\(place (\S+) (-?\d+) (-?\d+) (front|back) (-?\d+)\)', fix, ses.read_text())
    out = ses.with_name(ses.stem + '.replay.ses')
    out.write_text(text)
    return out, moved


def hop(bd, net, a, c):
    """Put the stretch a-c of a straight top-layer router track on the bottom layer, with a via at each end."""
    for t in list(bd.b.GetTracks()):
        if isinstance(t, p.PCB_VIA) or t.IsLocked() or t.GetLayer() != p.F_Cu or t.GetNetname().lstrip('/') != net:
            continue
        s, e = (to(t.GetStart().x), to(t.GetStart().y)), (to(t.GetEnd().x), to(t.GetEnd().y))
        seg = LineString([s, e])
        if seg.distance(Point(a)) > 0.01 or seg.distance(Point(c)) > 0.01:
            continue
        if math.dist(s, a) > math.dist(s, c):
            s, e = e, s
        w = to(t.GetWidth())
        bd.b.RemoveNative(t)
        bd.track(net, [s, a], w, p.F_Cu, lock=False)
        bd.track(net, [a, c], w, p.B_Cu, lock=False)
        bd.track(net, [c, e], w, p.F_Cu, lock=False)
        bd.via(net, a, lock=False); bd.via(net, c, lock=False)
        return True
    return False


def import_session():
    ses = EXPORTS / f'{D.NAME}.ses'
    if ses.exists():
        b = p.LoadBoard(str(B))
        replay, moved = replay_copy(ses)
        assert p.ImportSpecctraSES(b, str(replay))
        replay.unlink()
        if moved:
            print('session placement brought in line with design.py for', sorted(moved))
        # The router does not know the fiducial clear areas or the rounded corners.
        inner = box(0.32, 0.32, W - 0.32, H - 0.32).buffer(-1.2).buffer(1.2)
        fids = [Point(D.POS[r][0], D.POS[r][1]).buffer(1.45) for r in ('FID1', 'FID2', 'FID3')]
        removed = dropped = stale = 0
        # Rev H.4: the router does not know the paste openings either. A router via under one is taken out
        # together with the track ends on it; patch_route.py reconnects the two sides with a via outside.
        paste = paste_only_openings(b)
        under = [t for t in b.GetTracks() if isinstance(t, p.PCB_VIA) and not t.IsLocked()
                 and any(g.distance(Point(to(t.GetPosition().x), to(t.GetPosition().y))) < PASTE_KEEP for g in paste)]
        for via in under:
            at, net = via.GetPosition(), via.GetNetname()
            for t in list(b.GetTracks()):
                if not isinstance(t, p.PCB_VIA) and not t.IsLocked() and t.GetNetname() == net and \
                        (t.GetStart() == at or t.GetEnd() == at):
                    b.RemoveNative(t)
            b.RemoveNative(via)
        if under:
            print(len(under), 'router via(s) under solder-paste openings removed:',
                  sorted({t.GetNetname().lstrip('/') for t in under}))
        for t in list(b.GetTracks()):
            if t.IsLocked():
                continue
            if t.GetNetname().lstrip('/') in HAND_NETS:
                b.RemoveNative(t); dropped += 1
                continue
            if isinstance(t, p.PCB_VIA):
                g = Point(to(t.GetPosition().x), to(t.GetPosition().y)).buffer(0.3)
            else:
                g = LineString([(to(t.GetStart().x), to(t.GetStart().y)), (to(t.GetEnd().x), to(t.GetEnd().y))]).buffer(to(t.GetWidth()) / 2)
            if any(g.contains(Point(q)) for q in STALE):
                b.RemoveNative(t); stale += 1
                continue
            if not inner.contains(g) or any(f.intersects(g) for f in fids):
                b.RemoveNative(t); removed += 1
        assert stale == len(STALE), f'{stale} stale router item(s) found, {len(STALE)} expected: update STALE'
        print('removed', removed, 'router items at the board edge or on fiducials,', dropped, 'on nets now drawn by hand,',
              stale, 'that lost their purpose')
        b.BuildConnectivity()
        p.SaveBoard(str(B), b)
        bd = Board()
        for net, a, c in HOPS:
            assert hop(bd, net, a, c), f'no router track of {net} through {a} and {c}'
            print(f'  {net}: bottom-layer hop {a} - {c}')
        bd.save()
        print('session imported')


# ---------------------------------------------------------------- pours and stitching
def finish():
    bd = Board()
    b = bd.b
    for z in list(b.Zones()):
        if z.GetZoneName().startswith('GND pour'):
            b.RemoveNative(z)
    full = [(0.2, 0.2), (W - 0.2, 0.2), (W - 0.2, H - 0.2), (0.2, H - 0.2)]
    bd.zone('GND', p.F_Cu, full, 0, name='GND pour top', clearance=0.25, minw=0.25)
    bd.zone('GND', p.B_Cu, full, 0, name='GND pour bottom', clearance=0.25, minw=0.25)
    ob = Obstacles(bd)
    alll = {p.F_Cu, p.B_Cu, p.In1_Cu, p.In2_Cu}
    for ref in ('FID1', 'FID2', 'FID3'):
        ob.add(Point(D.POS[ref][0], D.POS[ref][1]).buffer(1.3), '*keepout*', alll, 'keepout')
    # Second chance for module ground lands that found no room before routing.
    missed = []
    for ref, num, pref in MODULE_GND:
        q = bd.pads(ref, str(num))[0]
        x, y = to(q.GetPosition().x), to(q.GetPosition().y)
        has = any(isinstance(t, p.PCB_VIA) and t.GetNetname() == 'GND' and
                  math.dist((to(t.GetPosition().x), to(t.GetPosition().y)), (x, y)) < 2.6 for t in b.GetTracks())
        if not has and drop(bd, ob, ref, str(num), 'GND', pref, dists=(0.75, 0.95, 1.2, 1.6, 2.1), w=0.3) is None:
            missed.append(f'{ref}.{num}')
    print('module ground lands that rely on the pour only:', missed)
    planes = [Polygon(pts).buffer(0.6) for pts in IN2.values()]
    n = 0
    step = 2.5
    y = 1.6
    while y < H - 1.0:
        x = 1.6
        while x < W - 1.0:
            g = Point(x, y).buffer(0.3)
            in_plane = any(pl.contains(g) for pl in planes)
            # sparse where another plane lives on In2, dense elsewhere
            if (not in_plane or (round(x / step) % 2 == 0 and round(y / step) % 2 == 0)) and ob.inside.contains(g) \
                    and ob.clear(g, '*stitch*', alll, clearance=0.35):
                bd.via('GND', (round(x, 2), round(y, 2)), lock=False)
                ob.add(g, 'GND', alll, 'via')
                n += 1
            x += step
        y += step
    p.ZONE_FILLER(b).Fill(b.Zones())
    bd.save()
    print('pours added,', n, 'stitching vias')


def refill():
    b = p.LoadBoard(str(B))
    p.ZONE_FILLER(b).Fill(b.Zones())
    b.BuildConnectivity()
    p.SaveBoard(str(B), b)
    check_project()
    print('zones refilled')


if __name__ == '__main__':
    {'pre': pre, 'auto': auto, 'import': import_session, 'finish': finish, 'refill': refill}[sys.argv[1]]()
