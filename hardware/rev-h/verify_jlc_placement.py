#!/usr/bin/env python3
"""Check every placement in the CPL against the footprint JLCPCB itself holds for the part.

JLCPCB places a part by the origin and zero angle of its own library footprint (the EasyEDA footprint of the
LCSC number), not by KiCad's. For each placed part this script fetches that footprint, puts it on the board
at the position and angle the CPL gives, and compares its pads with the pads of the KiCad board. It also
works out the angle and position at which the library pads fit best, so a wrong line comes with its fix
(the fix goes into JLC_ROT_PART or JLC_ORIGIN_PART in export_rev_h.py).

    $PY verify_jlc_placement.py [-v] [--json=out.json] [cpl.csv]
                                                   the CPL of the current revision in exports/ when left out;
                                                   -v lists every part, not only the flagged ones; --json
                                                   also writes the result to a file

export_rev_h.py runs this on the CPL it is about to publish, and publishes nothing when a part is flagged. A part
that is missing from the CPL, listed twice, or not in design.py is flagged as well.

Run it with the Python that has pcbnew (see README). Only LCSC part numbers are sent, nothing about the
project. Answers are kept for a day in tmp/jlc-footprints/ at the top of the repository (not in git), and
requests are spaced out, because the service refuses a client that asks too fast (a part then shows as
NO LIBRARY FOOTPRINT: run again a few minutes later, only the missing ones are asked for). JLCPCB redraws
library footprints now and then: re-run before ordering, and still look at the placement preview. This
compares pads; it cannot see a part whose drawing in the preview is wrong.

How pads are matched: by pad number, except that diodes and LEDs are matched by anode and cathode (JLCPCB
numbers some of them the other way round than KiCad), two-pad parts without polarity may sit either way, and
a part whose pads are numbered differently in the two libraries is matched by the pattern of its pads when
that pattern fits at one angle only.

Exit code 1 when a part is flagged. JLC angles are counter-clockwise, origin bottom-left, y up.
"""
import csv, hashlib, json, math, subprocess, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import design as D
import pcbnew as pcb

URL = 'https://easyeda.com/api/products/{}/components?version=6.5.47'
CACHE = HERE.parent.parent / 'tmp' / 'jlc-footprints'
UNIT = 0.254            # EasyEDA footprint units are 10 mil
POS_TOL = 0.20          # mm between the CPL position and the best-fit position before a part is flagged
FIT_TOL = 0.45          # mm a library pad may sit from its KiCad pad after the best fit (footprints differ a little)
BIDIRECTIONAL = ('D3',)  # two-pad diodes that may sit either way round
ARGS = [a for a in sys.argv[1:] if a != '-v' and not a.startswith('--json=')]
JSON_OUT = next((Path(a.split('=', 1)[1]) for a in sys.argv[1:] if a.startswith('--json=')), None)
VERBOSE = '-v' in sys.argv[1:]
STEM = f'leafy-4g-rev-{D.REV.lower().replace(".", "")}'
CPL = Path(ARGS[0]) if ARGS else HERE / 'exports' / f'{STEM}-CPL-JLCPCB.csv'


def library_part(code):
    """JLCPCB's footprint for an LCSC number: (name, [(pad number, x, y)] in mm from its origin with y up,
    {pin number: pin name} from its symbol)."""
    f = CACHE / f'{code}.json'
    if f.exists() and time.time() - f.stat().st_mtime < 86400:
        d = json.loads(f.read_text())
    else:
        # curl, because the Python that ships pcbnew has no usable certificate store on this machine.
        for attempt in (1, 2):
            got = subprocess.run(['curl', '-sS', '--fail', '-m', '30', URL.format(code)], capture_output=True, text=True)
            if got.returncode == 0:
                break
            if attempt == 2:
                raise RuntimeError(got.stderr.strip())
            time.sleep(60)                       # refused: wait, then ask once more
        d = json.loads(got.stdout)
        CACHE.mkdir(parents=True, exist_ok=True)
        f.write_text(got.stdout)
        time.sleep(1.5)
    res = d.get('result') or {}
    pk = res.get('packageDetail') or {}
    ds = pk.get('dataStr') or {}
    ox, oy = float(ds['head']['x']), float(ds['head']['y'])
    pads = []
    for s in ds.get('shape', []):
        t = s.split('~')
        if t[0] == 'PAD' and t[8] != '':
            pads.append((t[8], (float(t[2]) - ox) * UNIT, -(float(t[3]) - oy) * UNIT))
    names = {}
    for s in (res.get('dataStr') or {}).get('shape', []):
        seg = s.split('^^')
        if s.startswith('P~') and len(seg) > 4:
            names[seg[4].split('~')[4]] = seg[3].split('~')[4].upper()
    return pk.get('title', '?'), pads, names


def turn(x, y, deg):
    a = math.radians(deg)
    return x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)


def by_label(pads):
    """Mean position per pad label (a label can sit on several pads, such as shield lugs)."""
    acc = {}
    for n, x, y in pads:
        acc.setdefault(n, []).append((x, y))
    return {n: (sum(p[0] for p in v) / len(v), sum(p[1] for p in v) / len(v)) for n, v in acc.items()}


def fits(lib, kic, labelled):
    """For each of the four angles: (worst pad distance, angle, origin x, origin y) of the library pads laid on
    the KiCad pads, best first. With labelled, pads are paired by the labels both footprints carry (None when
    they share fewer than two); without, the two pad patterns are centred on each other."""
    out = []
    for deg in (0, 90, 180, 270):
        rot = [(n,) + turn(x, y, deg) for n, x, y in lib]
        if labelled:
            a, b = by_label(rot), by_label(kic)
            common = sorted(set(a) & set(b))
            if len(common) < 2:
                return None
            ox = sum(b[n][0] - a[n][0] for n in common) / len(common)
            oy = sum(b[n][1] - a[n][1] for n in common) / len(common)
            worst = max(math.hypot(a[n][0] + ox - b[n][0], a[n][1] + oy - b[n][1]) for n in common)
        else:
            mid = lambda pts, i: (min(p[i] for p in pts) + max(p[i] for p in pts)) / 2
            ox, oy = mid(kic, 1) - mid(rot, 1), mid(kic, 2) - mid(rot, 2)
            worst = max(min(math.hypot(x + ox - kx, y + oy - ky) for _, kx, ky in kic) for _, x, y in rot)
        out.append((worst, deg, ox, oy))
    return sorted(out)


board = pcb.LoadBoard(str(HERE / f'{D.NAME}.kicad_pcb'))
fps = {f.GetReference(): f for f in board.GetFootprints()}
H = D.BOARD_H
parts = {p['ref']: p for p in D.PARTS if p['bom']}
rows = list(csv.DictReader(open(CPL)))
cache, flagged, checked = {}, [], 0
print(f'{CPL.name}: {len(rows)} placements')
listed = [r['Designator'] for r in rows]
for refs, what in ((sorted(set(parts) - set(listed)), 'MISSING from the CPL'),
                   (sorted({x for x in listed if listed.count(x) > 1}), 'listed MORE THAN ONCE'),
                   (sorted(set(listed) - set(parts)), 'NOT A PLACED PART in design.py')):
    if refs:
        flagged += refs
        print(f'  {", ".join(refs)}: {what}')
rows = [r for r in rows if r['Designator'] in parts]
for r in rows:
    ref = r['Designator']
    part = parts[ref]
    x, y, ang = float(r['Mid X'].rstrip('m')), float(r['Mid Y'].rstrip('m')), float(r['Rotation']) % 360
    if part['lcsc'] not in cache:
        try:
            cache[part['lcsc']] = library_part(part['lcsc'])
        except Exception as e:                                   # no footprint in the library, or no network
            cache[part['lcsc']] = (f'not fetched: {e}', [], {})
    title, lib, names = cache[part['lcsc']]
    kic = [(q.GetNumber(), pcb.ToMM(q.GetPosition().x), H - pcb.ToMM(q.GetPosition().y))
           for q in fps[ref].Pads() if q.GetNumber() != '']
    if not lib:
        flagged.append(ref)
        print(f'  {ref:5} {part["lcsc"]:10} NO LIBRARY FOOTPRINT ({title[:60]}): check this part in the preview')
        continue
    checked += 1
    fp_name = part['footprint'].split(':')[1]
    two_way = len(kic) == 2 and (ref[0] in 'RLF' or (ref[0] == 'C' and not fp_name.startswith('CP_')) or ref in BIDIRECTIONAL)
    how, note = 'by pad number', ''
    if ref[0] == 'D' and len(kic) == 2 and not two_way and sorted(names.values()) == ['A', 'K']:
        # KiCad's diode and LED symbols have the cathode on pad 1; JLCPCB's say which is which by pin name.
        lib = [(names[n], px, py) for n, px, py in lib]
        kic = [({'1': 'K', '2': 'A'}[n], px, py) for n, px, py in kic]
        how = 'by anode/cathode'
    res = None if two_way else fits(lib, kic, labelled=True)
    if res is None or res[0][0] > FIT_TOL:
        shape = fits(lib, kic, labelled=False)
        if two_way:
            res, how = shape, 'either way round'
        elif shape[0][0] <= FIT_TOL and shape[1][0] > FIT_TOL:
            res, how = shape, 'by pad pattern, pads numbered differently'
        else:
            res = res or shape
            note = ' pads do not fit: compare the footprints'
    worst, deg, bx, by = res[0]
    d_ang = (ang - deg) % (180 if two_way else 360)
    d_pos = math.hypot(x - bx, y - by)
    bad = d_ang != 0 or d_pos > POS_TOL or worst > FIT_TOL or bool(note)
    if bad:
        flagged.append(ref)
    if bad or VERBOSE:
        print(f'  {ref:5} {part["lcsc"]:10} {title[:34]:34} CPL {x:7.3f} {y:7.3f} {ang:4.0f}   best fit {bx:7.3f} {by:7.3f} '
              f'{deg:4.0f} ({how}, worst pad {worst:.2f} mm){note}' + ('   <-- CHECK' if bad else ''))
print(f'{checked} placements compared with JLCPCB library footprints, {len(flagged)} flagged'
      + (': ' + ', '.join(flagged) if flagged else ''))
if JSON_OUT:
    JSON_OUT.write_text(json.dumps(dict(
        cpl=CPL.name, cpl_sha256=hashlib.sha256(CPL.read_bytes()).hexdigest(), placements=len(listed), compared=checked,
        flagged=flagged, library_footprints={code: title for code, (title, _, _) in sorted(cache.items())}), indent=1) + '\n')
sys.exit(1 if flagged else 0)
