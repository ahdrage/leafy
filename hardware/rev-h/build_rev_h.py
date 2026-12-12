#!/usr/bin/env python3
"""Build the Leafy Rev H (4G) KiCad project from design.py.

    tools/KiCAD-MCP-Server/venv/bin/python3 hardware/rev-h/build_rev_h.py [sch] [board]

sch    writes the symbol library, schematic, netlist, ERC report and PDF
board  writes a placed, unrouted board from the exported netlist (run route_rev_h.py next)

The native KiCad files are the deliverable. This generator records how they were made;
re-running `board` discards routing.
"""
from pathlib import Path
from copy import deepcopy
import json, math, os, subprocess, sys, uuid
import xml.etree.ElementTree as ET
import sexpdata as sx

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import design as D

KICAD = Path('/Applications/KiCad/KiCad.app/Contents')
LIB = KICAD / 'SharedSupport'
CLI = str(KICAD / 'MacOS' / 'kicad-cli')
NAME = D.NAME
EXPORTS = HERE / 'exports'
os.environ['FONTCONFIG_FILE'] = str(HERE.parent / 'fontconfig.xml')

S = sx.Symbol
YES, NO = S('yes'), S('no')


def node(name, *args):
    return [S(name), *args]


def key(x, k):
    return isinstance(x, list) and len(x) > 0 and str(x[0]) == k


def child(x, k):
    return next((t for t in x if key(t, k)), None)


def children(x, k):
    return [t for t in x if key(t, k)]


def uid(tag):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, 'leafy-rev-h/' + tag))


ROOT = uid('schematic')


def snap(v, g=1.27):
    return round(round(v / g) * g, 4)


def effects(size=1.27, hide=False, justify=None, bold=False):
    font = node('font', node('size', size, size))
    if bold:
        font.append(node('bold', YES))
    t = node('effects', font)
    if justify:
        t.append(node('justify', *[S(j) for j in justify.split()]))
    if hide:
        t.append(node('hide', YES))
    return t


def prop(name, value, x, y, hide=False, size=1.27, angle=0, justify=None):
    return node('property', name, str(value), node('at', x, y, angle), effects(size, hide, justify))


# ------------------------------------------------------------------ symbols
_cache = {}


def stock_symbol(lib, name):
    if lib not in _cache:
        data = sx.load(open(LIB / 'symbols' / f'{lib}.kicad_sym'))
        _cache[lib] = {t[1]: t for t in data if key(t, 'symbol')}
    obj = deepcopy(_cache[lib][name])
    ext = child(obj, 'extends')
    if ext:
        parent = stock_symbol(lib, ext[1])
        pname = parent[1]
        units = children(parent, 'symbol')
        for u in units:
            u[1] = u[1].replace(pname + '_', name + '_', 1)
        obj.remove(ext)
        obj.extend(units)
    return obj


def box_symbol(name, spec):
    left, right = spec['left'], spec['right']
    rows = max(len(left), len(right), 1)
    half_h = snap((rows + 1) * 1.27)
    longest = lambda pins: max([len(p[1]) for p in pins] + [0])
    width = max(15.24, math.ceil(((longest(left) + longest(right)) * 1.0 + 6) / 5.08) * 5.08)
    half_w = width / 2
    stroke = node('stroke', node('width', 0.254), node('type', S('default')))
    sym = node('symbol', name, node('pin_names', node('offset', 0.762)), node('exclude_from_sim', NO),
               node('in_bom', YES), node('on_board', YES),
               prop('Reference', spec['ref'], -half_w, half_h + 3.6, justify='left'),
               prop('Value', name, -half_w, half_h + 1.5, justify='left'),
               prop('Footprint', '', 0, 0, True), prop('Datasheet', '', 0, 0, True))
    body = node('symbol', name + '_0_1', node('rectangle', node('start', -half_w, half_h), node('end', half_w, -half_h),
                                              stroke, node('fill', node('type', S('background')))))
    unit = node('symbol', name + '_1_1')

    def pins(side, plist):
        for i, (nums, label, typ) in enumerate(plist):
            nums = nums if isinstance(nums, tuple) else (nums,)
            y = snap(half_h - 2.54 * (i + 1))
            x, ang = (-half_w - 2.54, 0) if side == 'L' else (half_w + 2.54, 180)
            for j, n in enumerate(nums):
                t = typ if (j == 0 or typ == 'no_connect') else 'passive'
                p = node('pin', S(t), S('line'), node('at', x, y, ang), node('length', 2.54))
                if j > 0:
                    p.append(node('hide', YES))
                p.append(node('name', label if j == 0 else f'{label}_{n}', effects(1.016)))
                p.append(node('number', str(n), effects(1.016 if len(nums) == 1 else 0.6)))
                unit.append(p)
    pins('L', left)
    pins('R', right)
    sym.extend([body, unit])
    return sym


def load_symbol(libsym):
    lib, name = libsym.split(':', 1)
    if lib == 'Leafy':
        return box_symbol(name, D.SYMBOLS[name])
    return stock_symbol(lib, name)


def pin_list(sym):
    out = []
    for u in children(sym, 'symbol'):
        for p in children(u, 'pin'):
            at = child(p, 'at')
            out.append((str(child(p, 'number')[1]), at[1], at[2], at[3], str(p[1])))
    return out


# ------------------------------------------------------------------ schematic
def build_schematic():
    syms, placed, wires, labels, texts, rects = {}, [], [], [], [], []
    pwr = [0]

    def lib_symbol(libsym):
        if libsym not in syms:
            s = load_symbol(libsym)
            s[1] = libsym
            syms[libsym] = s
        return syms[libsym]

    def place_power(libsym, x, y, angle, value):
        lib_symbol(libsym)
        pwr[0] += 1
        ref = ('#FLG%03d' if 'FLAG' in libsym else '#PWR%03d') % pwr[0]
        placed.append(node('symbol', node('lib_id', libsym), node('at', x, y, angle), node('unit', 1),
                           node('exclude_from_sim', NO), node('in_bom', NO), node('on_board', YES), node('dnp', NO),
                           node('uuid', uid('pwr' + ref)),
                           prop('Reference', ref, x, y, True), prop('Value', value, x, y, True),
                           prop('Footprint', '', x, y, True), prop('Datasheet', '', x, y, True),
                           node('instances', node('project', NAME, node('path', '/' + ROOT, node('reference', ref),
                                                                        node('unit', 1))))))

    pos = {}
    for title, (bx, by, bw, bh), items in D.BLOCKS:
        rects.append(node('rectangle', node('start', bx, by), node('end', bx + bw, by + bh),
                          node('stroke', node('width', 0.15), node('type', S('dash'))),
                          node('fill', node('type', S('none'))), node('uuid', uid('rect' + title))))
        texts.append(node('text', title, node('at', bx + 2.5, by + 5, 0), effects(2.0, justify='left', bold=True),
                          node('uuid', uid('title' + title))))
        for ref, (dx, dy, ang) in items.items():
            assert ref not in pos, ref
            pos[ref] = (snap(bx + dx), snap(by + dy), ang)
    missing = [p['ref'] for p in D.PARTS if p['ref'] not in pos]
    assert not missing, f'no schematic position for {missing}'
    for x, y, txt in D.NOTES:
        texts.append(node('text', txt, node('at', x, y, 0), effects(1.3, justify='left'), node('uuid', uid('note' + txt))))

    for part in D.PARTS:
        ref, libsym = part['ref'], part['symbol']
        sym = lib_symbol(libsym)
        x, y, angle = pos[ref]
        ar = math.radians(angle)

        def tr(px, py):
            return (round(x + px * math.cos(ar) - py * math.sin(ar), 4), round(y - px * math.sin(ar) - py * math.cos(ar), 4))
        big = libsym.startswith('Leafy:')
        inst = node('symbol', node('lib_id', libsym), node('at', x, y, angle), node('unit', 1),
                    node('exclude_from_sim', NO), node('in_bom', YES if part['bom'] else NO), node('on_board', YES),
                    node('dnp', YES if part['dnp'] else NO), node('uuid', uid('sym' + ref)))
        if big:
            spec = D.SYMBOLS[libsym.split(':')[1]]
            hh = snap((max(len(spec['left']), len(spec['right']), 1) + 1) * 1.27)
            rx, ry, vx, vy, just = x, y - hh - 4.2, x, y - hh - 1.8, None
        elif libsym in ('Connector:TestPoint',):
            rx, ry, vx, vy, just = x + 2.0, y - 3.4, x + 2.0, y - 1.2, 'left'
        elif libsym.startswith('Mechanical:'):
            rx, ry, vx, vy, just = x, y + 4.2, x, y + 6.4, None
        elif libsym.startswith('Transistor') or libsym.startswith('Switch') or libsym == 'Connector:Conn_Coaxial':
            rx, ry, vx, vy, just = x + 5.2, y - 3.4, x + 5.2, y - 1.2, 'left'
        elif angle in (90, 270) or libsym in ('Device:D_Schottky', 'Device:D_TVS', 'Device:D_Zener', 'Device:LED'):
            horizontal = (angle in (90, 270)) != (libsym in ('Device:D_Schottky', 'Device:D_TVS', 'Device:D_Zener', 'Device:LED'))
            if horizontal:
                rx, ry, vx, vy, just = x, y - 4.6, x, y - 2.6, None
            else:
                rx, ry, vx, vy, just = x + 2.6, y - 1.0, x + 2.6, y + 1.3, 'left'
        else:
            rx, ry, vx, vy, just = x + 2.4, y - 1.0, x + 2.4, y + 1.3, 'left'
        fa = 90 if angle in (90, 270) else 0      # KiCad adds the symbol rotation to field text
        inst.extend([prop('Reference', ref, rx, ry, justify=just, angle=fa),
                     prop('Value', part['value'], vx, vy, size=1.0, justify=just, angle=fa),
                     prop('Footprint', part['footprint'], x, y, True), prop('Datasheet', '', x, y, True),
                     prop('MPN', part['mpn'], x, y, True), prop('Manufacturer', part['manufacturer'], x, y, True),
                     prop('LCSC', part['lcsc'], x, y, True)])
        inst.append(node('instances', node('project', NAME, node('path', '/' + ROOT, node('reference', ref), node('unit', 1)))))
        placed.append(inst)

        seen = set()
        for num, px, py, pang, ptype in pin_list(sym):
            sx_, sy_ = tr(px, py)
            if num not in part['nets']:
                raise KeyError(f'{ref}: symbol pin {num} has no net entry')
            net = part['nets'][num]
            if net is None:
                if ptype != 'no_connect' and (sx_, sy_, None) not in seen:
                    labels.append(node('no_connect', node('at', sx_, sy_), node('uuid', uid(f'nc{ref}-{num}'))))
                seen.add((sx_, sy_, None))
                continue
            if (sx_, sy_, net) in seen:
                continue
            assert not any(q[:2] == (sx_, sy_) and q[2] != net for q in seen), f'{ref}: stacked pins on different nets'
            seen.add((sx_, sy_, net))
            out = (pang + angle + 180) % 360
            length = 2.54
            ex = round(sx_ + length * math.cos(math.radians(out)), 4)
            ey = round(sy_ - length * math.sin(math.radians(out)), 4)
            wires.append(node('wire', node('pts', node('xy', sx_, sy_), node('xy', ex, ey)),
                              node('stroke', node('width', 0), node('type', S('default'))),
                              node('uuid', uid(f'w{ref}-{num}'))))
            if net == 'GND':
                place_power('power:GND', ex, ey, {270: 0, 90: 180, 0: 90, 180: 270}[out], 'GND')
            else:
                if out in (90, 270):
                    la, lj = 0, 'left bottom'
                elif out == 0:
                    la, lj = 0, 'left bottom'
                else:
                    la, lj = 180, 'right bottom'
                labels.append(node('label', net, node('at', ex, ey, la), effects(1.1, justify=lj),
                                   node('uuid', uid(f'l{ref}-{num}'))))
        extra = set(part['nets']) - {p[0] for p in pin_list(sym)}
        assert not extra, f'{ref}: nets given for pins missing from symbol: {extra}'

    # Power flags: one per supply net that only passives or connectors drive.
    # (The 3.8 V rail is driven by the multiplexer's output pin since H.4; the buck's own output only sees
    # the inductor, so the flag moved there.)
    for i, net in enumerate(['GND', 'VPWR', 'BUCK_OUT', 'USB_VBUS']):
        x, y = snap(410 + i * 15), snap(392)
        place_power('power:PWR_FLAG', x, y, 0, 'PWR_FLAG')
        wires.append(node('wire', node('pts', node('xy', x, y), node('xy', x, snap(y + 2.54))),
                          node('stroke', node('width', 0), node('type', S('default'))), node('uuid', uid('wflag' + net))))
        if net == 'GND':
            place_power('power:GND', x, snap(y + 2.54), 0, 'GND')
        else:
            labels.append(node('label', net, node('at', x, snap(y + 2.54), 0), effects(1.1, justify='left bottom'),
                               node('uuid', uid('lflag' + net))))
    texts.append(node('text', 'Power flags', node('at', 402, 384, 0), effects(1.3, justify='left'), node('uuid', uid('pf'))))
    texts.append(node('text', f'{D.TITLE}  -  Rev {D.REV}', node('at', 15, 14, 0), effects(4.0, justify='left', bold=True),
                      node('uuid', uid('big-title'))))
    texts.append(node('text', 'Everything on this sheet is fitted by JLCPCB except C40/C41 (antenna matching positions, not fitted). '
                              'Prototype design: bench and vehicle validation required before unattended use.',
                      node('at', 15, 22, 0), effects(1.6, justify='left'), node('uuid', uid('sub-title'))))

    data = node('kicad_sch', node('version', 20260101), node('generator', 'eeschema'), node('generator_version', '10.0'),
                node('uuid', ROOT), node('paper', 'A2'),
                node('title_block', node('title', D.TITLE), node('date', '2026-11-17'), node('rev', D.REV),
                     node('company', 'DIY Leaf project'),
                     node('comment', 1, f'LTE Cat 1 bis, fully factory-assembled, {D.BOARD_W:g} x {D.BOARD_H:g} mm'),
                     node('comment', 2, 'Prototype: bench and vehicle tests required before release')),
                node('lib_symbols', *syms.values()), *rects, *wires, *labels, *texts, *placed,
                node('sheet_instances', node('path', '/', node('page', '1'))), node('embedded_fonts', NO))
    (HERE / f'{NAME}.kicad_sch').write_text(sx.dumps(data))
    custom = [box_symbol(n, s) for n, s in D.SYMBOLS.items()]
    (HERE / 'Leafy.kicad_sym').write_text(sx.dumps(node('kicad_symbol_lib', node('version', 20241209),
                                                        node('generator', 'kicad_symbol_editor'), *custom)))
    (HERE / 'sym-lib-table').write_text('(sym_lib_table (version 7) (lib (name "Leafy") (type "KiCad") '
                                        '(uri "${KIPRJMOD}/Leafy.kicad_sym") (options "") (descr "Leafy Rev H symbols")))\n')
    EXPORTS.mkdir(exist_ok=True)
    project_file()
    sch = str(HERE / f'{NAME}.kicad_sch')
    subprocess.run([CLI, 'sch', 'export', 'netlist', '--format', 'kicadxml', '-o', str(EXPORTS / f'{NAME}.net.xml'), sch], check=True)
    # A stale report must never be read as this run's result: remove it, then require the tool to succeed.
    (EXPORTS / 'erc.json').unlink(missing_ok=True)
    subprocess.run([CLI, 'sch', 'erc', '--format', 'json', '--severity-all', '-o', str(EXPORTS / 'erc.json'), sch], check=True)
    subprocess.run([CLI, 'sch', 'export', 'pdf', '-o', str(EXPORTS / 'schematic.pdf'), sch], check=True)
    erc = json.loads((EXPORTS / 'erc.json').read_text())
    v = [x for s in erc.get('sheets', []) for x in s.get('violations', [])]
    print(f'Schematic: {len(D.PARTS)} symbols, ERC violations: {len(v)}')
    for x in v[:40]:
        print('  ', x.get('severity'), x.get('type'), '-', x.get('description'), [i.get('description') for i in x.get('items', [])][:2])
    bad = check_netlist()
    if v or bad:
        sys.exit(f'STOP: schematic has {len(v)} ERC violation(s) and {bad} netlist mismatch(es); nothing further is built')


def check_netlist(path=None):
    """The exported netlist must agree with design.py pin for pin. Returns the number of mismatches."""
    root = ET.parse(path or EXPORTS / f'{NAME}.net.xml').getroot()
    got = {}
    for n in root.findall('./nets/net'):
        for nd in n.findall('node'):
            got[(nd.get('ref'), nd.get('pin'))] = n.get('name').lstrip('/')
    bad = 0
    for part in D.PARTS:
        for pin, net in part['nets'].items():
            g = got.get((part['ref'], pin))
            if net is None:
                if g and not g.startswith('unconnected-'):
                    print('  netlist: expected unconnected', part['ref'], pin, g); bad += 1
            elif g != net:
                print('  netlist mismatch', part['ref'], pin, 'want', net, 'got', g); bad += 1
    print('Netlist check:', 'OK' if not bad else f'{bad} mismatches')
    return bad


# ------------------------------------------------------------------ project file
def project_file():
    base = json.loads((HERE.parent / 'rev-g' / 'leaf-heat-v7.kicad_pro').read_text())
    base['meta']['filename'] = f'{NAME}.kicad_pro'
    base['sheets'] = [[ROOT, 'Root']]
    ds = base['board']['design_settings']
    ds['rules'].update({'min_clearance': 0.127, 'min_track_width': 0.15, 'min_via_diameter': 0.5,
                        'min_through_hole_diameter': 0.3, 'min_copper_edge_clearance': 0.3, 'min_hole_clearance': 0.25,
                        'min_hole_to_hole': 0.25, 'min_via_annular_width': 0.13, 'min_silk_clearance': 0.12,
                        'min_text_height': 0.7, 'min_text_thickness': 0.1, 'solder_mask_to_copper_clearance': 0.0})
    ds['drc_exclusions'] = []
    ds['track_widths'] = [0.0, 0.2, 0.3, 0.35, 0.5, 0.8]
    ds['via_dimensions'] = [{'diameter': 0.0, 'drill': 0.0}, {'diameter': 0.6, 'drill': 0.3}]
    cl = deepcopy(base['net_settings']['classes'][0])
    cl.update(name='Default', clearance=0.15, track_width=0.2, via_diameter=0.6, via_drill=0.3)
    classes, patterns = [cl], []
    for cname, width, clr, names in [
            ('Power', 0.3, 0.2, ['VPWR', 'CAR_12V', 'CAR_FUSED', 'BULK_DAMPED', '3V8', '3V3', 'VBAT_MODEM', 'BUCK_SW', 'BUCK_OUT',
                                 'GND', 'USB_REG', 'USB_VBUS']),
            ('RF', 0.36, 0.3, ['ANT_A', 'ANT_B'])]:
        c = deepcopy(cl)
        c.update(name=cname, track_width=width, clearance=clr)
        classes.append(c)
        patterns += [{'netclass': cname, 'pattern': n} for n in names] + [{'netclass': cname, 'pattern': '/' + n} for n in names]
    base['net_settings']['classes'] = classes
    base['net_settings']['netclass_patterns'] = patterns
    base['net_settings']['netclass_assignments'] = None
    base['text_variables'] = {}
    (HERE / f'{NAME}.kicad_pro').write_text(json.dumps(base, indent=2))
    (HERE / f'{NAME}.kicad_dru').write_text(
        '(version 1)\n'
        '(rule "In1 is the ground plane: no tracks" (layer In1.Cu) (constraint disallow track))\n'
        '(rule "In2 is the power plane: no tracks" (layer In2.Cu) (constraint disallow track))\n')


# ------------------------------------------------------------------ board
SPOKED = ('R_0402_1005Metric', 'C_0402_1005Metric', 'C_0402_1005Metric_NoPaste')
# JLCPCB's standard 4-layer, 1.6 mm, controlled-impedance construction JLC04161H-7628 (Rev H.4: written into
# the board file, so the job file and KiCad's own calculators carry the real numbers; H.3 exported KiCad's
# default stack, 0.48 mm prepreg and 35 um inner copper). The antenna line (0.36 mm over 0.21 mm of 7628)
# is drawn for this stack. (name, kind, thickness mm, relative permittivity, loss tangent, material)
STACK = [('F.Cu', 'copper', 0.035, None, None, None),
         ('prepreg 1', 'prepreg', 0.2104, 4.4, 0.02, '7628'),
         ('In1.Cu', 'copper', 0.0152, None, None, None),
         ('core', 'core', 1.065, 4.6, 0.02, 'FR4'),
         ('In2.Cu', 'copper', 0.0152, None, None, None),
         ('prepreg 2', 'prepreg', 0.2104, 4.4, 0.02, '7628'),
         ('B.Cu', 'copper', 0.035, None, None, None)]


def stackup_text():
    """The (stackup ...) block of the board file. pcbnew's Python interface cannot write a stack-up, so
    build_board() inserts this text; KiCad keeps it through every later load and save."""
    rows = ['(layer "F.SilkS" (type "Top Silk Screen"))', '(layer "F.Paste" (type "Top Solder Paste"))',
            '(layer "F.Mask" (type "Top Solder Mask") (thickness 0.01))']
    n = 0
    for name, kind, thick, er, tand, material in STACK:
        if kind == 'copper':
            rows.append(f'(layer "{name}" (type "copper") (thickness {thick}))')
        else:
            n += 1
            rows.append(f'(layer "dielectric {n}" (type "{kind}") (thickness {thick}) (material "{material}") '
                        f'(epsilon_r {er}) (loss_tangent {tand}))')
    rows += ['(layer "B.Mask" (type "Bottom Solder Mask") (thickness 0.01))', '(layer "B.Paste" (type "Bottom Solder Paste"))',
             '(layer "B.SilkS" (type "Bottom Silk Screen"))', '(copper_finish "ENIG")', '(dielectric_constraints yes)']
    return '(stackup\n\t\t\t' + '\n\t\t\t'.join(rows) + '\n\t\t)'


def write_stackup(path):
    text = path.read_text()
    assert text.count('(stackup') == 0 and text.count('\n\t(setup') == 1, 'unexpected board file layout'
    path.write_text(text.replace('\n\t(setup', '\n\t(setup\n\t\t' + stackup_text(), 1))


def check_stackup(path):
    """The stack-up must still be in the board file (called again before every export)."""
    text = path.read_text()
    want = [f'(thickness {t})' for _, _, t, _, _, _ in STACK]
    block = text[text.index('(stackup'):text.index('(copper_finish')] if '(stackup' in text else ''
    got = [w for w in want if w in block]
    assert block and len(got) == len(want) and '"7628"' in block, 'board file has lost the JLC04161H-7628 stack-up'
    return round(sum(x[2] for x in STACK) + 0.02, 4)


def build_board():
    import pcbnew as pcb
    mm = pcb.FromMM

    def v(x, y):
        return pcb.VECTOR2I(mm(x), mm(y))
    netroot = ET.parse(EXPORTS / f'{NAME}.net.xml').getroot()
    board = pcb.BOARD()
    board.SetFileName(str(HERE / f'{NAME}.kicad_pcb'))
    board.SetCopperLayerCount(4)
    ds = board.GetDesignSettings()
    ds.SetBoardThickness(mm(1.6))
    nets, pinmap, comp = {}, {}, {}
    for n in netroot.findall('./nets/net'):
        name = n.get('name')
        ni = pcb.NETINFO_ITEM(board, name)
        board.Add(ni)
        nets[name] = ni
        for nd in n.findall('node'):
            pinmap[(nd.get('ref'), nd.get('pin'))] = name
    for c in netroot.findall('./components/comp'):
        sp = c.find('sheetpath')
        comp[c.get('ref')] = (sp.get('tstamps') if sp is not None else '/') + c.find('tstamps').text
    libdir = str(HERE / 'Leafy.pretty')
    for part in D.PARTS:
        ref = part['ref']
        name = part['footprint'].split(':', 1)[1]
        fp = pcb.FootprintLoad(libdir, name)
        assert fp is not None, part['footprint']
        fp.SetReference(ref)
        fp.SetValue(part['value'])
        fp.SetFPID(pcb.LIB_ID('Leafy', name))
        fp.SetPath(pcb.KIID_PATH(comp[ref]))
        board.Add(fp)
        if ref in D.BOTTOM:
            x, y = D.BOTTOM[ref]
            fp.SetPosition(v(x, y))
            fp.Flip(v(x, y), pcb.FLIP_DIRECTION_LEFT_RIGHT)
        else:
            x, y, rot = D.POS[ref]
            fp.SetPosition(v(x, y))
            fp.SetOrientationDegrees(rot)
        for f_name, val in (('MPN', part['mpn']), ('Manufacturer', part['manufacturer']), ('LCSC', part['lcsc'])):
            if True:
                fld = pcb.PCB_FIELD(fp, pcb.FIELD_T_USER, f_name)
                fld.SetText(val)
                fld.SetVisible(False)
                fld.SetLayer(pcb.F_Fab)
                fp.Add(fld)
        if part['dnp']:
            fp.SetDNP(True)
            fp.SetExcludedFromBOM(True)
            fp.SetExcludedFromPosFiles(True)
            # Rev H.4: no solder paste where no part is fitted (the library has paste-free footprints for that)
            assert not any(pad.IsOnLayer(pcb.F_Paste) for pad in fp.Pads()), f'{part["ref"]} is not fitted but has paste'
        if not part['bom']:
            fp.SetExcludedFromBOM(True)
            fp.SetExcludedFromPosFiles(True)
        fp.Value().SetVisible(False)
        small = ref[0] in 'RCDQ' or ref.startswith('TP') or ref.startswith('FID')
        size = 0.6 if small else 0.8
        fp.Reference().SetTextSize(v(size, size))
        fp.Reference().SetTextThickness(mm(0.1 if small else 0.12))
        if ref.startswith(('FID', 'H')) or ref in D.BOTTOM:
            fp.Reference().SetVisible(False)
        for pad in fp.Pads():
            num = pad.GetNumber()
            if not num:
                continue
            net = pinmap.get((ref, num))
            if net:
                pad.SetNet(nets[net])
                # Pad-to-pour policy (Rev H.1): copper pours connect solidly to surface-mount pads. Only the
                # smallest two-pad chip parts keep thermal spokes, so one pad on a pour and one on a thin track
                # heat evenly in reflow (tombstoning). Through-hole pins keep spokes through the zone setting.
                # The hand-drawn supply copper (VPWR, 3V8, VBAT_MODEM) stays solid for every pad, so the
                # spokes apply to ground pads only. The USB-C shell pegs are short stakes that are reflowed
                # with the rest of the board: solid, for strength.
                if name in SPOKED and net == 'GND':
                    pad.SetLocalZoneConnection(pcb.ZONE_CONNECTION_THERMAL)
                elif ref == 'J5' and num == 'SH':
                    pad.SetLocalZoneConnection(pcb.ZONE_CONNECTION_FULL)
            elif num not in part['nets'] and part['nets']:
                print('  unmapped pad', ref, num)
    # Rounded outline.
    W, H, r = D.BOARD_W, D.BOARD_H, 1.5
    def seg(a, b):
        e = pcb.PCB_SHAPE(board); e.SetShape(pcb.SHAPE_T_SEGMENT); e.SetStart(v(*a)); e.SetEnd(v(*b))
        e.SetLayer(pcb.Edge_Cuts); e.SetWidth(mm(0.1)); board.Add(e)
    def arc(c, start, mid, end):
        e = pcb.PCB_SHAPE(board); e.SetShape(pcb.SHAPE_T_ARC); e.SetArcGeometry(v(*start), v(*mid), v(*end))
        e.SetLayer(pcb.Edge_Cuts); e.SetWidth(mm(0.1)); board.Add(e)
    k = r * (1 - math.sqrt(0.5))
    seg((r, 0), (W - r, 0)); seg((W, r), (W, H - r)); seg((W - r, H), (r, H)); seg((0, H - r), (0, r))
    arc((r, r), (0, r), (k, k), (r, 0)); arc((W - r, r), (W - r, 0), (W - k, k), (W, r))
    arc((W - r, H - r), (W, H - r), (W - k, H - k), (W - r, H)); arc((r, H - r), (r, H), (k, H - k), (0, H - r))
    board.GetDesignSettings().SetAuxOrigin(v(0, H))
    pcb.SaveBoard(str(HERE / f'{NAME}.kicad_pcb'), board)
    write_stackup(HERE / f'{NAME}.kicad_pcb')
    again = pcb.LoadBoard(str(HERE / f'{NAME}.kicad_pcb'))          # KiCad must accept and keep the stack-up
    pcb.SaveBoard(str(HERE / f'{NAME}.kicad_pcb'), again)
    total = check_stackup(HERE / f'{NAME}.kicad_pcb')
    project_file()      # SaveBoard on a new board writes default rules into the project; restore ours
    print('Board written with', len(D.PARTS), 'footprints; stack-up JLC04161H-7628,', total, 'mm')


if __name__ == '__main__':
    todo = sys.argv[1:] or ['sch', 'board']
    if 'sch' in todo:
        build_schematic()
    if 'board' in todo:
        build_board()
