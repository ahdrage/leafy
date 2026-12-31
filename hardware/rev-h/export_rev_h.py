#!/usr/bin/env python3
"""Manufacturing and review outputs for Leafy Rev H.

    tools/KiCAD-MCP-Server/venv/bin/python3 hardware/rev-h/export_rev_h.py [--release]

Everything is first written to a new, empty staging folder: ERC + DRC reports, Gerbers + drill (zipped for
JLCPCB), JLC BOM and CPL, pin-1 reference, schematic PDF, layer images and a 3D render. The finished CPL is then
compared with JLCPCB's own footprints (verify_jlc_placement.py; needs the internet). Only when every check
passes are the files copied to exports/. A failed check or a failed program stops the run with a non-zero
exit code, and exports/ is left as it was.

The three files that go to JLCPCB carry the revision in their name (leafy-4g-rev-h6-gerbers.zip,
leafy-4g-rev-h6-BOM-JLCPCB.csv, leafy-4g-rev-h6-CPL-JLCPCB.csv) so that two revisions cannot be mixed in one order.

--release also writes a folder under releases/ named after the revision, with those three files, the manifest
and SHA256SUMS. It needs the sources to be committed (the manifest names the commit) and refuses to overwrite
a release that exists.
"""
from pathlib import Path
from collections import OrderedDict, Counter
import csv, hashlib, json, math, os, shutil, subprocess, sys, tempfile, zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import design as D
import pcbnew as pcb
import build_rev_h as B
import route_rev_h as R

CLI = '/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli'
os.environ['FONTCONFIG_FILE'] = str(HERE.parent / 'fontconfig.xml')
E = HERE / 'exports'
FAB = E / 'fabrication'
PCB, SCH = HERE / f'{D.NAME}.kicad_pcb', HERE / f'{D.NAME}.kicad_sch'
STEM = f'leafy-4g-rev-{D.REV.lower().replace(".", "")}'
ORDER_FILES = (f'{STEM}-gerbers.zip', f'{STEM}-BOM-JLCPCB.csv', f'{STEM}-CPL-JLCPCB.csv')
# Names used up to H.3, without a revision in them. Removed from exports/ when a newer set is published.
OLD_GENERIC = ('BOM-JLCPCB.csv', 'CPL-JLCPCB.csv')
# DRC warnings that have been looked at and accepted: type -> reason. Any other warning stops the export.
REVIEWED_WARNINGS = {}

# KiCad footprint angle -> JLCPCB library angle. The +270 values for the DDA, SOT-23-6, DYY and
# TSSOP-14 packages were confirmed in JLCPCB's placement preview on the Rev G order (same footprints).
# SOT-23, SOT-23-5, SC-70-6 and SOIC-8 follow the same library convention; polarised capacitors and
# diodes use JLC's usual 0 degree = KiCad 0 degree. The QFN-16 (U12) and the USB-C socket (J5, exported at its
# KiCad angle) were confirmed in the H.2 preview. Some parts need a per-part correction: see JLC_ROT_PART,
# and JLC_ORIGIN_PART for parts whose JLCPCB footprint has another origin than KiCad's.
# Every angle must still be checked in the preview.
JLC_ROT = OrderedDict([
    ('Texas_HSOIC-8', 270), ('SOT-23-6', 270), ('SOT-23-5', 270), ('SOT-23', 270), ('SOT-363', 270),
    ('TI_DYY0014A', 270), ('TSSOP-14', 270), ('SOIC-8', 270), ('QFN-16', 270), ('WSON-6', 270),
    ('SOT-583', 270),   # U15 TPS2116DRLR, new in H.4. NOT confirmed: the rule of the other small SOT packages.
])

# Per-part corrections on top of JLC_ROT, by LCSC number, because JLCPCB draws some catalogue parts at a
# different zero angle than others in the same package. Found in JLCPCB's placement preview for the H.2 order
# on 19 November 2026: with the package value alone these parts sat 90 degrees off their pads (pin-1 marker on
# the wrong corner, body across the pads). JLC angles are counter-clockwise, so -90 is a quarter turn clockwise.
# U4 (USBLC6-2SC6, SOT-23-6) and U7 (TLV75733P, SOT-23-5) were correct without a correction.
# Rev H.3 changed catalogue parts (U11 C1973965, C25 C7196, C46 C19702) and Rev H.4 added U15 (C3235557) and
# changed C1/C21 (C86052). These went through the preview on 12 December 2026 with the H.5 files: U15, C25 and
# the others were right. U11 (TPD4E001DCKR, SC-70-6) was a quarter turn off with the -90 it had been given by
# analogy with Q3: this catalogue part needs no correction, so its entry is gone (Rev H.6).
# verify_jlc_placement.py compares every line of the CPL with JLCPCB's own footprint of the part: run it
# after changing a part or a footprint.
JLC_ROT_PART = {
    'C75176': -90,    # D4 PESD2CAN, SOT-23
    'C86932': -90,    # Q1, Q2 MMUN2233L, SOT-23
    'C62892': -90,    # Q3 UMH3N, SOT-363
    'C88374': -90,    # J2 U.FL: JLCPCB's footprint has the signal pad below the body at 0 degrees, KiCad's to the
                      # left. Found on 12 December 2026 (Rev H.6): up to H.5 the connector was a quarter turn off.
    'C131941': -90,   # U10 TPS22918, SOT-23-6
    'C544759': 90,    # U14 TLV75901P, WSON-6
}

# Where JLCPCB's library footprint has its origin, when that is not where KiCad's footprint has it. JLCPCB puts
# the origin of its own footprint on the CPL coordinate, so without this the part lands beside its pads.
# By LCSC number: (dx, dy) in mm from the KiCad footprint's origin to JLCPCB's, in the KiCad footprint's own
# frame at 0 degrees with x to the right and y up. Values from verify_jlc_placement.py on 12 December 2026
# (Rev H.6); up to H.5 these three parts were placed at KiCad's origin.
JLC_ORIGIN_PART = {
    'C165948': (0.0, 1.571),    # J5 USB-C socket: JLCPCB's origin is the middle of the pads, KiCad's the socket body
    'C2943124': (0.0, 0.350),   # J4 nano-SIM holder
    'C88374': (-0.762, 0.0),    # J2 U.FL: JLCPCB's origin is halfway between the body centre and the signal pad
}


def run(args, check=True, makes=None):
    r = subprocess.run([CLI] + args, capture_output=True, text=True)
    if check and (r.returncode or (makes is not None and not makes.exists())):
        print(r.stdout[-800:], r.stderr[-800:])
        raise SystemExit(f'STOP: kicad-cli {" ".join(args[:3])} failed (exit code {r.returncode}); nothing was published')
    return r


def checks(out):
    """All checks, on reports written just now into the empty staging folder. Returns (summary, failures)."""
    erc_f, drc_f, net_f = out / 'erc.json', out / 'drc-final.json', out / 'check.net.xml'
    run(['sch', 'erc', '--format', 'json', '--severity-all', '-o', str(erc_f), str(SCH)], makes=erc_f)
    run(['sch', 'export', 'netlist', '--format', 'kicadxml', '-o', str(net_f), str(SCH)], makes=net_f)
    run(['pcb', 'drc', '--format', 'json', '--severity-all', '--schematic-parity', '--all-track-errors', '--refill-zones',
         '-o', str(drc_f), str(PCB)], makes=drc_f)
    erc, drc = json.loads(erc_f.read_text()), json.loads(drc_f.read_text())
    ev = [x for s in erc.get('sheets', []) for x in s.get('violations', [])]
    dv = Counter((v['severity'], v['type']) for v in drc.get('violations', []))
    netlist = B.check_netlist(net_f)
    net_f.unlink()
    board = pcb.LoadBoard(str(PCB))
    stencil = R.stencil_findings(board)
    try:
        stack = B.check_stackup(PCB)
    except AssertionError as e:
        stack = str(e)
    # The board must be the one built from this design.py: same parts, same places, same revision printed on it.
    fps = {f.GetReference(): f for f in board.GetFootprints()}
    placed = [r for r, (x, y, rot) in D.POS.items() if r in fps and (
        abs(pcb.ToMM(fps[r].GetPosition().x) - x) > 0.001 or abs(pcb.ToMM(fps[r].GetPosition().y) - y) > 0.001
        or abs((fps[r].GetOrientationDegrees() - rot + 180) % 360 - 180) > 0.01)]
    placed += sorted(set(part['ref'] for part in D.PARTS) ^ set(fps))
    rev_printed = any(D.REV in d.GetText() for d in board.GetDrawings() if isinstance(d, pcb.PCB_TEXT))
    summary = dict(erc_violations=len(ev), netlist_mismatches=netlist,
                   drc_errors=sum(n for (s, _), n in dv.items() if s == 'error'),
                   drc_warnings=sum(n for (s, _), n in dv.items() if s == 'warning'),
                   drc_by_type={f'{s}:{t}': n for (s, t), n in sorted(dv.items())},
                   unconnected=len(drc.get('unconnected_items', [])), schematic_parity=len(drc.get('schematic_parity', [])),
                   stencil_findings=len(stencil), placement_mismatches=len(placed),
                   stackup_mm=stack if isinstance(stack, float) else None, revision_on_board=rev_printed)
    fail = []
    if ev:
        fail.append(f'{len(ev)} ERC violation(s)')
    if netlist:
        fail.append(f'{netlist} pin(s) where the schematic netlist and design.py disagree')
    if summary['drc_errors']:
        fail.append(f"{summary['drc_errors']} DRC error(s): {summary['drc_by_type']}")
    new = sorted(t for (s, t) in dv if s == 'warning' and t not in REVIEWED_WARNINGS)
    if new:
        fail.append(f'DRC warning(s) nobody has reviewed: {new}')
    if summary['unconnected']:
        fail.append(f"{summary['unconnected']} unconnected item(s)")
    if summary['schematic_parity']:
        fail.append(f"{summary['schematic_parity']} difference(s) between board and schematic")
    fail += stencil
    if not isinstance(stack, float):
        fail.append(stack)
    if placed:
        fail.append(f'board and design.py disagree on parts or their places: {placed[:12]}')
    if not rev_printed:
        fail.append(f'revision {D.REV} is not printed on the board (run silk_rev_h.py)')
    print('checks:', json.dumps(summary))
    return summary, fail


def fabrication(out):
    fab = out / 'fabrication'
    fab.mkdir()
    layers = 'F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts'
    run(['pcb', 'export', 'gerbers', '--layers', layers, '--subtract-soldermask', '--use-drill-file-origin', '--check-zones',
         '-o', str(fab) + '/', str(PCB)])
    run(['pcb', 'export', 'drill', '--format', 'excellon', '--excellon-units', 'mm', '--excellon-separate-th',
         '--drill-origin', 'plot', '--generate-map', '--map-format', 'gerberx2', '-o', str(fab) + '/', str(PCB)])
    made = sorted(fab.iterdir())
    assert len(made) == 16 and all(f.stat().st_size for f in made), [f.name for f in made]
    z = out / ORDER_FILES[0]
    with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as zf:
        for f in made:
            # Fixed timestamp: the same Gerbers give the same archive, so its hash identifies the release.
            zf.writestr(zipfile.ZipInfo(f.name, (2026, 1, 1, 0, 0, 0)), f.read_bytes(), zipfile.ZIP_DEFLATED)
    print('gerbers:', z.name, len(made), 'files')


def assembly(E):
    board = pcb.LoadBoard(str(PCB))
    fps = {f.GetReference(): f for f in board.GetFootprints()}
    H = D.BOARD_H
    # BOM grouped by LCSC number.
    groups = OrderedDict()
    for part in D.PARTS:
        if part['bom']:
            g = groups.setdefault(part['lcsc'], dict(value=part['value'], fp=part['footprint'].split(':')[1],
                                                    mfr=part['manufacturer'], mpn=part['mpn'], refs=[]))
            g['refs'].append(part['ref'])
    with open(E / ORDER_FILES[1], 'w', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(['Comment', 'Designator', 'Footprint', 'LCSC Part #', 'Manufacturer', 'Manufacturer Part Number', 'Quantity'])
        for code, g in groups.items():
            w.writerow([g['value'], ','.join(g['refs']), g['fp'], code, g['mfr'], g['mpn'], len(g['refs'])])
    # Placement: origin bottom-left, y up (matches the Gerber origin).
    rows, pin1 = [], []
    for part in D.PARTS:
        if not part['bom']:
            continue
        f = fps[part['ref']]
        x, y = pcb.ToMM(f.GetPosition().x), H - pcb.ToMM(f.GetPosition().y)
        # Through-hole and module footprints whose origin is not the body centre.
        bb = f.GetBoundingBox(False)
        if part['ref'] in ('J1',):
            pads = [q for q in f.Pads() if q.GetNumber() not in ('SH',)]
            x = sum(pcb.ToMM(q.GetPosition().x) for q in pads) / len(pads)
            y = H - sum(pcb.ToMM(q.GetPosition().y) for q in pads) / len(pads)
        rot = f.GetOrientationDegrees() % 360
        name = part['footprint'].split(':')[1]
        off = next((v for k, v in JLC_ROT.items() if name.startswith(k)), 0) + JLC_ROT_PART.get(part['lcsc'], 0)
        ox, oy = JLC_ORIGIN_PART.get(part['lcsc'], (0.0, 0.0))
        a = math.radians(rot)
        jx, jy = x + ox * math.cos(a) - oy * math.sin(a), y + ox * math.sin(a) + oy * math.cos(a)
        rows.append((part['ref'], x, y, 'Bottom' if f.IsFlipped() else 'Top', rot, (rot + off) % 360, part['mpn'], part['lcsc'], jx, jy))
        p1 = next((q for q in f.Pads() if q.GetNumber() in ('1', 'A1')), None)
        if p1 is not None:
            pin1.append((part['ref'], part['mpn'], pcb.ToMM(p1.GetPosition().x), H - pcb.ToMM(p1.GetPosition().y)))
    with open(E / ORDER_FILES[2], 'w', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(['Designator', 'Mid X', 'Mid Y', 'Layer', 'Rotation'])
        for r in rows:
            w.writerow([r[0], f'{r[8]:.4f}mm', f'{r[9]:.4f}mm', r[3], f'{r[5]:.1f}'])
    with open(E / 'CPL-NATIVE-REFERENCE-ONLY.csv', 'w', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(['Designator', 'Mid X mm', 'Mid Y mm', 'Layer', 'KiCad rotation', 'JLC rotation', 'MPN', 'LCSC'])
        for r in rows:
            w.writerow([r[0], f'{r[1]:.4f}', f'{r[2]:.4f}', r[3], f'{r[4]:.1f}', f'{r[5]:.1f}', r[6], r[7]])
    with open(E / 'PIN1-REFERENCE.csv', 'w', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(['Designator', 'MPN', 'Pin 1 X mm', 'Pin 1 Y mm', 'Note: origin bottom-left of the board, X right, Y up'])
        for r in pin1:
            w.writerow([r[0], r[1], f'{r[2]:.3f}', f'{r[3]:.3f}', ''])
    print('assembly:', len(groups), 'BOM lines,', len(rows), 'placements')
    return len(groups), len(rows)


def jlc_placement(stage):
    """The finished CPL against JLCPCB's own footprints. checks() sees KiCad's positions only, before the
    corrections in JLC_ROT_PART and JLC_ORIGIN_PART. Returns the result for the manifest; stops on any finding."""
    out = stage / 'jlc-placement.json'
    r = subprocess.run([sys.executable, str(HERE / 'verify_jlc_placement.py'), f'--json={out}', str(stage / ORDER_FILES[2])],
                       capture_output=True, text=True)
    print(r.stdout.strip())
    if r.returncode or not out.exists():
        print(r.stderr.strip()[-800:])
        sys.exit(f'STOP: the CPL does not match JLCPCB\'s footprints, or could not be checked. Nothing was published; the files are in {stage}')
    result = json.loads(out.read_text())
    assert result['cpl_sha256'] == sha(stage / ORDER_FILES[2]) and result['compared'] == result['placements']
    return dict(compared=result['compared'], flagged=len(result['flagged']), report=out.name)


def images(E):
    import cairosvg
    views = [('top', 'F.Cu,F.SilkS,F.Mask,Edge.Cuts', False), ('bottom', 'B.Cu,B.SilkS,B.Mask,Edge.Cuts', True),
             ('ground-plane', 'In1.Cu,Edge.Cuts', False), ('power-plane', 'In2.Cu,Edge.Cuts', False),
             ('assembly', 'F.Fab,F.SilkS,Edge.Cuts', False), ('copper-top', 'F.Cu,Edge.Cuts', False),
             ('copper-bottom', 'B.Cu,Edge.Cuts', True)]
    for name, layers, mirror in views:
        svg = E / f'{name}.svg'
        args = ['pcb', 'export', 'svg', '--layers', layers, '--mode-single', '--page-size-mode', '2',
                '--exclude-drawing-sheet', '-o', str(svg), str(PCB)]
        if mirror:
            args.insert(3, '--mirror')
        run(args)
        cairosvg.svg2png(url=str(svg), write_to=str(E / f'{name}.png'), output_width=2400, background_color='white')
    run(['sch', 'export', 'pdf', '-o', str(E / 'schematic.pdf'), str(SCH)])
    run(['sch', 'export', 'svg', '-o', str(E / 'schematic-svg'), str(SCH)], check=False)
    import fitz
    pg = fitz.open(E / 'schematic.pdf')[0]
    pg.get_pixmap(dpi=140).save(str(E / 'schematic.png'))
    for side in ('top', 'bottom'):
        r = run(['pcb', 'render', '--side', side, '--width', '2400', '--height', '1400', '--quality', 'high',
                 '--background', 'opaque', '-o', str(E / f'leafy-4g-3d-{side}.png'), str(PCB)], check=False)
        if r.returncode:
            print('3D render failed:', (r.stderr or r.stdout)[-300:])
    r = run(['pcb', 'render', '--side', 'top', '--rotate', '-35,0,-20', '--zoom', '0.9', '--width', '2400', '--height', '1500',
             '--quality', 'high', '--background', 'opaque', '-o', str(E / 'leafy-4g-3d.png'), str(PCB)], check=False)
    print('images written')


def sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


def git(*args):
    """Output of a git command in this folder, or None when this is not a git checkout (a copy of the files)."""
    try:
        return subprocess.run(['git', '-C', str(HERE)] + list(args), capture_output=True, text=True, check=True).stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None


def main(release):
    dirty = git('status', '--porcelain', '--', '.', ':!exports', ':!releases')
    rel = HERE / 'releases' / STEM
    if release and dirty is None:
        sys.exit('STOP: --release needs a git checkout, so that the release names the commit it was made from.')
    if release and dirty:
        sys.exit('STOP: --release needs the sources committed first. Changed:\n' + dirty)
    if release and rel.exists():
        sys.exit(f'STOP: {rel.relative_to(HERE)} exists. A release is never overwritten: give the board a new revision.')
    stage = Path(tempfile.mkdtemp(prefix=f'{STEM}-export-'))
    summary, fail = checks(stage)
    if fail:
        print('NOT CLEAN:')
        for x in fail:
            print('  -', x)
        sys.exit(f'STOP: {len(fail)} check(s) failed. Nothing was published; the reports are in {stage}')
    fabrication(stage)
    lines, placements = assembly(stage)
    summary['jlc_placement'] = jlc_placement(stage)
    images(stage)
    order = {n: sha(stage / n) for n in ORDER_FILES}
    other = sorted(f for f in stage.iterdir() if f.is_file() and f.suffix in ('.csv', '.json', '.pdf') and f.name not in ORDER_FILES)
    manifest = dict(revision=D.REV, board_mm=[D.BOARD_W, D.BOARD_H], layers=4, stackup='JLC04161H-7628',
                    source_commit=git('rev-parse', 'HEAD'), source_uncommitted_changes=None if dirty is None else bool(dirty),
                    checks=summary, bom_lines=lines, placements=placements,
                    native={f.name: sha(f) for f in (PCB, SCH)}, order_files=order,
                    exports={f.name: sha(f) for f in other})
    (stage / 'manifest.json').write_text(json.dumps(manifest, indent=1) + '\n')
    # ---- publish: only reached with every check passed and every file written
    for name in OLD_GENERIC:
        (E / name).unlink(missing_ok=True)
    if FAB.exists():
        shutil.rmtree(FAB)
    for f in sorted(stage.iterdir()):
        if f.is_dir():
            shutil.copytree(f, E / f.name, dirs_exist_ok=True)
        else:
            shutil.copy2(f, E / f.name)
    print(f'published to exports/: {", ".join(ORDER_FILES)} and {len(other) + 1} other files')
    if release:
        rel.mkdir(parents=True)
        for n in ORDER_FILES + ('manifest.json', 'PIN1-REFERENCE.csv'):
            shutil.copy2(stage / n, rel / n)
        (rel / 'SHA256SUMS').write_text(''.join(f'{sha(f)}  {f.name}\n' for f in sorted(rel.iterdir())))
        print(f'release written to {rel.relative_to(HERE)}/ from commit {manifest["source_commit"][:10]}')
    shutil.rmtree(stage)
    print('RESULT: clean')


if __name__ == '__main__':
    E.mkdir(exist_ok=True)
    main('--release' in sys.argv[1:])
