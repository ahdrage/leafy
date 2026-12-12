#!/usr/bin/env python3
"""Finish the few connections the autorouter leaves open.

    patch_route.py            route every item in KiCad's unconnected list, then refill zones

A plain grid search (0.1 mm cells, 45 degree moves, two outer layers, through vias) over an obstacle
map built from the real board with rule clearances. It is not clever; it exists so that a handful of
leftover nets do not depend on autorouter luck. Native DRC still judges the result.

Since Rev H.4 it first draws the connections listed in route_rev_h.PLANNED: runs whose two ends, width and
forbidden area are fixed by the design (the USB regulator's output to the multiplexer, the SIM lines from
the protection array to the modem). The script exits with an error when a connection cannot be drawn or
when anything is still unconnected at the end.
"""
from pathlib import Path
import heapq, json, math, os, subprocess, sys
import numpy as np
import pcbnew as p
import shapely
from shapely.geometry import Point, LineString, Polygon, box

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import design as D
from route_rev_h import Board, check_project, RF_CORRIDOR, PLANNED, PASTE_KEEP

B = HERE / f'{D.NAME}.kicad_pcb'
CLI = '/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli'
os.environ['FONTCONFIG_FILE'] = str(HERE.parent / 'fontconfig.xml')
W, H = D.BOARD_W, D.BOARD_H
RES = 0.1
NX, NY = int(round(W / RES)) + 1, int(round(H / RES)) + 1
to = p.ToMM
TRACK, CLR, VIA_R = 0.2, 0.2, 0.3


def shapes(b, net):
    """(geometry, layers, kind, same_net) for everything that carries copper or forbids it."""
    out = []
    for f in b.GetFootprints():
        for q in f.Pads():
            bb = q.GetBoundingBox()
            g = box(to(bb.GetLeft()), to(bb.GetTop()), to(bb.GetRight()), to(bb.GetBottom()))
            if not (q.IsOnLayer(p.F_Cu) or q.IsOnLayer(p.B_Cu)):
                if q.IsOnLayer(p.F_Paste):          # paste-only opening: tracks may pass, vias may not sit under it
                    out.append((g, (0, 1), 'paste', False))
                continue
            th = q.GetAttribute() in (p.PAD_ATTRIB_PTH, p.PAD_ATTRIB_NPTH)
            layers = (0, 1) if th else ((1,) if f.IsFlipped() else (0,))
            out.append((g, layers, 'hole' if th else 'pad', q.GetNetname().lstrip('/') == net))
        for z in f.Zones():
            o = z.Outline().Outline(0)
            out.append((Polygon([(to(o.CPoint(i).x), to(o.CPoint(i).y)) for i in range(o.PointCount())]), (0,), 'keepout', False))
    for t in b.GetTracks():
        same = t.GetNetname().lstrip('/') == net
        if isinstance(t, p.PCB_VIA):
            out.append((Point(to(t.GetPosition().x), to(t.GetPosition().y)).buffer(to(t.GetWidth(p.F_Cu)) / 2), (0, 1), 'hole', same))
        elif t.GetLayer() in (p.F_Cu, p.B_Cu):
            g = LineString([(to(t.GetStart().x), to(t.GetStart().y)), (to(t.GetEnd().x), to(t.GetEnd().y))]).buffer(to(t.GetWidth()) / 2)
            out.append((g, (0,) if t.GetLayer() == p.F_Cu else (1,), 'track', same))
    for z in b.Zones():
        o = z.Outline().Outline(0)
        g = Polygon([(to(o.CPoint(i).x), to(o.CPoint(i).y)) for i in range(o.PointCount())])
        if z.GetIsRuleArea():
            out.append((g, (0, 1), 'keepout' if z.GetDoNotAllowTracks() else 'novia', False))
        elif z.GetLayer() in (p.F_Cu, p.B_Cu) and g.area < 0.9 * W * H:
            out.append((g, (0,) if z.GetLayer() == p.F_Cu else (1,), 'zone', z.GetNetname().lstrip('/') == net))
    out.append((Polygon(RF_CORRIDOR), (0, 1), 'keepout', False))
    return out


def raster(grid, geom, grow):
    g = geom.buffer(grow) if grow > 0 else geom
    x0, y0, x1, y1 = g.bounds
    i0, i1 = max(0, int(math.floor(x0 / RES))), min(NX - 1, int(math.ceil(x1 / RES)))
    j0, j1 = max(0, int(math.floor(y0 / RES))), min(NY - 1, int(math.ceil(y1 / RES)))
    if i1 < i0 or j1 < j0:
        return
    xs, ys = np.meshgrid(np.arange(i0, i1 + 1) * RES, np.arange(j0, j1 + 1) * RES, indexing='ij')
    grid[i0:i1 + 1, j0:j1 + 1] |= shapely.contains_xy(g, xs, ys)


def build(b, net, TRACK=TRACK):
    blocked = np.zeros((2, NX, NY), bool)      # a track centre may not sit here
    noVia = np.zeros((NX, NY), bool)           # a via centre may not sit here
    edge = int(round((0.3 + TRACK / 2 + 0.05) / RES))
    for l in (0, 1):
        blocked[l, :edge, :] = blocked[l, -edge:, :] = blocked[l, :, :edge] = blocked[l, :, -edge:] = True
    ve = int(round((0.3 + VIA_R + 0.1) / RES))
    noVia[:ve, :] = noVia[-ve:, :] = noVia[:, :ve] = noVia[:, -ve:] = True
    for g, layers, kind, same in shapes(b, net):
        if kind == 'paste':
            raster(noVia, g, PASTE_KEEP + 0.03)
        elif not same:
            for l in layers:
                if kind != 'novia':
                    raster(blocked[l], g, CLR + TRACK / 2 + 0.03)
            raster(noVia, g, (0.27 if kind == 'hole' else CLR) + VIA_R + 0.03)
        elif kind in ('pad',):
            raster(noVia, g, VIA_R + 0.1)       # no via in or against a pad of its own net either
        elif kind == 'hole':
            raster(noVia, g, VIA_R + 0.27)      # drilled holes stay apart
    return blocked, noVia


def astar(blocked, noVia, starts, goals):
    """starts / goals: sets of (layer, i, j). Returns list of (layer, i, j)."""
    goals = set(goals)
    gi = np.array([[g[1], g[2]] for g in goals])
    def h(i, j):
        d = np.abs(gi - (i, j))
        return float(np.min(np.maximum(d[:, 0], d[:, 1]) + 0.414 * np.minimum(d[:, 0], d[:, 1])))
    dist, prev, heap = {}, {}, []
    for s in starts:
        dist[s] = 0.0
        heapq.heappush(heap, (h(s[1], s[2]), 0.0, s))
    moves = [(1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0), (1, 1, 1.414), (1, -1, 1.414), (-1, 1, 1.414), (-1, -1, 1.414)]
    while heap:
        f, d, s = heapq.heappop(heap)
        if d > dist.get(s, 1e18):
            continue
        if s in goals:
            path = [s]
            while s in prev:
                s = prev[s]; path.append(s)
            return path[::-1]
        l, i, j = s
        for di, dj, c in moves:
            ni, nj = i + di, j + dj
            if 0 <= ni < NX and 0 <= nj < NY and (not blocked[l, ni, nj] or (l, ni, nj) in goals):
                n = (l, ni, nj)
                # small bias against bottom-layer routing and direction changes keeps paths tidy
                nd = d + c * (1.0 if l == 0 else 1.15)
                if nd < dist.get(n, 1e18):
                    dist[n] = nd; prev[n] = s
                    heapq.heappush(heap, (nd + h(ni, nj), nd, n))
        if not noVia[i, j]:
            n = (1 - l, i, j)
            if not blocked[1 - l, i, j]:
                nd = d + 25.0
                if nd < dist.get(n, 1e18):
                    dist[n] = nd; prev[n] = s
                    heapq.heappush(heap, (nd + h(i, j), nd, n))
    return None


def item_cells(desc, pos, blocked, bd, net):
    """Grid cells that count as 'on' an unconnected item, from the DRC description."""
    x, y = pos
    i, j = int(round(x / RES)), int(round(y / RES))
    if ' of ' in desc and desc.startswith('Pad'):
        ref = desc.split(' of ')[1].split(' ')[0]
        num = desc.split(' ')[1]
        layer = 1 if bd.fps[ref].IsFlipped() else 0
        cells = set()
        for q in bd.pads(ref, num):
            bb = q.GetBoundingBox()
            if abs(to(q.GetPosition().x) - x) > 0.01 or abs(to(q.GetPosition().y) - y) > 0.01:
                continue
            th = q.GetAttribute() == p.PAD_ATTRIB_PTH
            # Cells well inside the pad's copper: a track that ends on the outline is not connected for KiCad,
            # and the corner of a rounded pad's bounding box is not copper at all.
            ps = p.SHAPE_POLY_SET()
            q.TransformShapeToPolygon(ps, p.B_Cu if layer else p.F_Cu, 0, 5000, p.ERROR_INSIDE)
            o = ps.Outline(0)
            copper = Polygon([(to(o.CPoint(k).x), to(o.CPoint(k).y)) for k in range(o.PointCount())])
            inner = copper.buffer(-0.08)
            if inner.is_empty:
                inner = copper.buffer(-0.04)
            for ii in range(int(math.ceil((to(bb.GetLeft()) + 0.05) / RES)), int(math.floor((to(bb.GetRight()) - 0.05) / RES)) + 1):
                for jj in range(int(math.ceil((to(bb.GetTop()) + 0.05) / RES)), int(math.floor((to(bb.GetBottom()) - 0.05) / RES)) + 1):
                    if inner.contains(Point(ii * RES, jj * RES)):
                        for l in ((0, 1) if th else (layer,)):
                            cells.add((l, ii, jj))
        return cells or {(layer, i, j)}
    if desc.startswith('Via'):
        return {(0, i, j), (1, i, j)}
    layer = 1 if 'B.Cu' in desc else 0
    # A track: every cell along it is a valid attachment point.
    # Where a via of the net sits on the reported point, the tracks that meet there on both layers are one piece
    # of copper, and KiCad names the top one in some runs and the bottom one in others. Both count, so that the
    # route drawn does not depend on which one was named.
    layers = {layer}
    for t in bd.b.GetTracks():
        if (isinstance(t, p.PCB_VIA) and t.GetNetname().lstrip('/') == net
                and math.dist((to(t.GetPosition().x), to(t.GetPosition().y)), (x, y)) < 0.02):
            layers = {0, 1}
    cells = set()
    for t in bd.b.GetTracks():
        if isinstance(t, p.PCB_VIA) or t.GetNetname().lstrip('/') != net or t.GetLayer() not in (p.F_Cu, p.B_Cu):
            continue
        tl = 1 if t.GetLayer() == p.B_Cu else 0
        if tl not in layers:
            continue
        a, c = (to(t.GetStart().x), to(t.GetStart().y)), (to(t.GetEnd().x), to(t.GetEnd().y))
        if min(math.dist(a, (x, y)), math.dist(c, (x, y))) > 0.02 and LineString([a, c]).distance(Point(x, y)) > 0.02:
            continue
        n = max(1, int(math.dist(a, c) / RES))
        for k in range(n + 1):
            cells.add((tl, int(round((a[0] + (c[0] - a[0]) * k / n) / RES)), int(round((a[1] + (c[1] - a[1]) * k / n) / RES))))
    return cells or {(layer, i, j)}


def unconnected():
    rep = HERE / 'exports' / 'drc-patch.json'
    rep.unlink(missing_ok=True)                # never read an older run's report
    subprocess.run([CLI, 'pcb', 'drc', '--format', 'json', '--severity-all', '-o', str(rep), str(B)], capture_output=True, check=True)
    d = json.loads(rep.read_text())
    out = []
    for u in d.get('unconnected_items', []):
        a, c = u['items'][0], u['items'][1]
        net = a['description'].split('[')[1].split(']')[0].lstrip('/') if '[' in a['description'] else ''
        out.append((net, a['description'], (a['pos']['x'], a['pos']['y']), c['description'], (c['pos']['x'], c['pos']['y'])))
    return out, d


def stitch_islands():
    """A ground-pour island that holds pads but no via or through-hole pin gets a via beside one of its pads."""
    from route_rev_h import Obstacles, drop
    bd = Board()
    b = bd.b
    ob = Obstacles(bd)
    anchors = [Point(to(t.GetPosition().x), to(t.GetPosition().y)) for t in b.GetTracks()
               if isinstance(t, p.PCB_VIA) and t.GetNetname() == 'GND']
    anchors += [Point(to(q.GetPosition().x), to(q.GetPosition().y)) for f in b.GetFootprints() for q in f.Pads()
                if q.GetNetname() == 'GND' and q.GetAttribute() == p.PAD_ATTRIB_PTH]
    tracked = set()                 # ground pads that already have a track on them
    for t in b.GetTracks():
        if not isinstance(t, p.PCB_VIA) and t.GetNetname() == 'GND':
            tracked.update([(round(to(t.GetStart().x), 2), round(to(t.GetStart().y), 2)),
                            (round(to(t.GetEnd().x), 2), round(to(t.GetEnd().y), 2))])
    added = 0
    for z in b.Zones():
        if not z.GetZoneName().startswith('GND pour'):
            continue
        layer = z.GetLayer()
        ps = z.GetFilledPolysList(layer)
        for i in range(ps.OutlineCount()):
            o = ps.Outline(i)
            pg = Polygon([(to(o.CPoint(k).x), to(o.CPoint(k).y)) for k in range(o.PointCount())]).buffer(0.05)
            if any(pg.contains(a) for a in anchors):
                continue
            pads = [(f.GetReference(), q.GetNumber(), q) for f in b.GetFootprints() for q in f.Pads()
                    if q.GetNetname() == 'GND' and q.IsOnLayer(layer)
                    and pg.intersects(Point(to(q.GetPosition().x), to(q.GetPosition().y)))]
            if any((round(to(q.GetPosition().x), 2), round(to(q.GetPosition().y), 2)) in tracked for _, _, q in pads):
                continue            # tied in by a track already
            for ref, num, q in pads:
                at = (to(q.GetPosition().x), to(q.GetPosition().y))
                if drop(bd, ob, ref, num, 'GND', None, dists=(0.75, 0.95, 1.2, 1.6, 2.1), near=at) is not None:
                    print(f'  ground island at {ref}.{num}: via added')
                    added += 1
                    break
            else:
                if not pads:
                    continue
                # No room straight off a pad: look for any spot where a via touches the island.
                alll = {p.F_Cu, p.B_Cu, p.In1_Cu, p.In2_Cu}
                x0, y0, x1, y1 = pg.bounds
                cx, cy = pg.centroid.x, pg.centroid.y
                cands = [(x0 + i * 0.05, y0 + j * 0.05) for i in range(int((x1 - x0) / 0.05) + 1)
                         for j in range(int((y1 - y0) / 0.05) + 1)]
                cands.sort(key=lambda c: math.dist(c, (cx, cy)))
                for c in cands:
                    g = Point(c).buffer(0.3)
                    if pg.contains(Point(c)) and ob.inside.contains(g) and ob.clear(g, 'GND', alll, same_net_pad_gap=0.1):
                        bd.via('GND', (round(c[0], 2), round(c[1], 2)), lock=False)
                        print(f'  ground island at {pads[0][0]}.{pads[0][1]}: via added at {c[0]:.2f}, {c[1]:.2f}')
                        added += 1
                        break
                else:
                    print('  ground island without room for a via:', [(r, n) for r, n, _ in pads])
    if added:
        for t in b.GetTracks():
            t.SetLocked(t.IsLocked())
        p.ZONE_FILLER(b).Fill(b.Zones())
        bd.save()


def trim_dangling():
    """Shorten or remove router tracks that end in the air (left over where a via was taken out or where a new
    run joins a track before its end). KiCad's own check names the tracks; a track is cut back to the last
    point where something of its net is attached."""
    total = 0
    for _ in range(12):
        _, d = unconnected()
        dang = [v for v in d.get('violations', []) if v['type'] == 'track_dangling']
        if not dang:
            break
        bd = Board()
        b = bd.b
        done = 0
        for v in dang:
            it = v['items'][0]
            net = it['description'].split('[')[1].split(']')[0]
            layer = p.B_Cu if 'B.Cu' in it['description'] else p.F_Cu
            same = [t for t in b.GetTracks() if t.GetNetname() == net]
            cand = [t for t in same if not isinstance(t, p.PCB_VIA) and not t.IsLocked() and t.GetLayer() == layer
                    and t.m_Uuid.AsString() == it['uuid']]
            if len(cand) != 1:
                continue                                # hand-drawn (locked) copper is never touched
            t = cand[0]
            a, c = (to(t.GetStart().x), to(t.GetStart().y)), (to(t.GetEnd().x), to(t.GetEnd().y))
            seg = LineString([a, c])
            # points of this segment where other copper of the net is attached, as distance from a
            marks = []
            for o in same:
                if o is t:
                    continue
                if isinstance(o, p.PCB_VIA):
                    q = Point(to(o.GetPosition().x), to(o.GetPosition().y))
                    if seg.distance(q) < to(o.GetWidth(p.F_Cu)) / 2:
                        marks.append(seg.project(q))
                elif o.GetLayer() == layer:
                    for e in (o.GetStart(), o.GetEnd()):
                        q = Point(to(e.x), to(e.y))
                        if seg.distance(q) < to(t.GetWidth()) / 2:
                            marks.append(seg.project(q))
                    og = LineString([(to(o.GetStart().x), to(o.GetStart().y)), (to(o.GetEnd().x), to(o.GetEnd().y))])
                    for q in (Point(a), Point(c)):
                        if og.distance(q) < to(o.GetWidth()) / 2:
                            marks.append(seg.project(q))
            for fp in b.GetFootprints():
                for q in fp.Pads():
                    if q.GetNetname() == net and q.IsOnLayer(layer):
                        bb = q.GetBoundingBox()
                        g = box(to(bb.GetLeft()), to(bb.GetTop()), to(bb.GetRight()), to(bb.GetBottom())).intersection(seg)
                        if not g.is_empty:
                            marks += [seg.project(Point(xy)) for xy in g.coords]
            L = seg.length
            lo, hi = (min(marks), max(marks)) if marks else (0.0, 0.0)
            if not marks or hi - lo < 0.01:
                b.RemoveNative(t)                       # attached at one point only, or not at all
            elif lo > 0.01 or hi < L - 0.01:
                pa, pc = seg.interpolate(lo), seg.interpolate(hi)
                t.SetStart(p.VECTOR2I(p.FromMM(round(pa.x, 4)), p.FromMM(round(pa.y, 4))))
                t.SetEnd(p.VECTOR2I(p.FromMM(round(pc.x, 4)), p.FromMM(round(pc.y, 4))))
            else:
                continue                                # KiCad calls it dangling, this test does not: leave it
            done += 1
        if not done:
            break
        total += done
        p.ZONE_FILLER(b).Fill(b.Zones())
        bd.save()
    if total:
        print(f'  {total} dangling track end(s) trimmed')


def cell(xy):
    return int(round(xy[0] / RES)), int(round(xy[1] / RES))


def draw(bd, net, path, width, exact=()):
    """Write a grid path to the board as unlocked tracks and vias. exact: real coordinates for path ends that
    are off the 0.1 mm grid. Returns (length in mm, number of vias)."""
    pts = [path[0]]
    for a, c, n in zip(path, path[1:], path[2:]):       # compress to straight runs
        if a[0] != c[0] or c[0] != n[0] or (c[1] - a[1], c[2] - a[2]) != (n[1] - c[1], n[2] - c[2]):
            pts.append(c)
    pts.append(path[-1])
    snap = {cell(q): q for q in exact}
    xy = lambda c: snap.get((c[1], c[2]), (round(c[1] * RES, 4), round(c[2] * RES, 4)))
    length, vias = 0.0, 0
    for a, c in zip(pts, pts[1:]):
        if a[0] != c[0]:
            bd.via(net, xy(a), lock=False); vias += 1
        else:
            bd.track(net, [xy(a), xy(c)], width, p.F_Cu if a[0] == 0 else p.B_Cu, lock=False)
            length += math.dist(xy(a), xy(c))
    p.ZONE_FILLER(bd.b).Fill(bd.b.Zones())
    bd.save()
    return length, vias


def planned():
    """Draw the connections of route_rev_h.PLANNED that are still open. Returns the number that failed."""
    open_nets = {net for net, *_ in unconnected()[0]}
    failed = 0
    for net, width, start, layers, goal, avoid, allow in PLANNED:
        if net not in open_nets:
            print(f'  planned {net}: already connected')
            continue
        bd = Board()
        blocked, noVia = build(bd.b, net, width)
        free = blocked.copy()
        for ls, (x0, y0, x1, y1) in avoid:
            for l in ls:
                blocked[l, int(x0 / RES):int(x1 / RES) + 1, int(math.ceil(y0 / RES)):int(y1 / RES) + 1] = True
        for x0, y0, x1, y1 in allow:
            w = (slice(None), slice(int(math.ceil(x0 / RES)), int(x1 / RES) + 1), slice(int(math.ceil(y0 / RES)), int(y1 / RES) + 1))
            blocked[w] = free[w]
        starts = {(l, *cell(start)) for l in layers}
        if isinstance(goal[0], str):
            q = bd.pads(*goal)[0]
            gxy = (to(q.GetPosition().x), to(q.GetPosition().y))
            goals = item_cells(f'Pad {goal[1]} [{net}] of {goal[0]} on F.Cu', gxy, blocked, bd, net)
            exact = (start,)
        else:
            goals = {(l, *cell(goal)) for l in (0, 1)}
            exact = (start, goal)
        path = astar(blocked, noVia, starts, goals)
        if not path:
            print(f'  NO PATH for planned {net}: {start} -> {goal}')
            failed += 1
            continue
        length, vias = draw(bd, net, path, width, exact)
        print(f'  planned {net}: {length:.1f} mm, {width} mm wide, {vias} via(s) besides its ends')
    return failed


def main():
    failed = planned()
    todo, _ = unconnected()
    print(len(todo), 'unconnected item(s)')
    islands = False
    for net, da, pa, dc, pc in todo:
        if 'Zone' in da or 'Zone' in dc:
            islands = True
            continue
        if any(net == q[0] for q in PLANNED):
            print(f'  {net}: still open after its planned run:', da, '->', dc)
            failed += 1
            continue
        bd = Board()
        blocked, noVia = build(bd.b, net)
        starts = item_cells(da, pa, blocked, bd, net)
        goals = item_cells(dc, pc, blocked, bd, net)
        path = astar(blocked, noVia, starts, goals)
        if not path:
            print('  NO PATH for', net, da, '->', dc)
            failed += 1
            continue
        length, vias = draw(bd, net, path, TRACK)
        print(f'  routed {net}: {length:.1f} mm, {vias} via(s)')
    if islands:
        stitch_islands()
    trim_dangling()
    left, d = unconnected()
    print('after patching:', len(left), 'unconnected')
    for x in left:
        print('  ', x[1], '<>', x[3])
    if failed or left:
        sys.exit(f'STOP: {failed} connection(s) could not be drawn, {len(left)} item(s) still unconnected')


if __name__ == '__main__':
    main()
