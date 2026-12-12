#!/usr/bin/env python3
"""Render the board to PNG and summarise DRC. Usage: render.py [tag] [layers]"""
import json, os, subprocess, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
CLI = '/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli'
os.environ['FONTCONFIG_FILE'] = str(HERE.parent / 'fontconfig.xml')
tag = sys.argv[1] if len(sys.argv) > 1 else 'view'
layers = sys.argv[2] if len(sys.argv) > 2 else 'F.Cu,F.SilkS,F.Fab,F.CrtYd,Edge.Cuts'
width = int(sys.argv[3]) if len(sys.argv) > 3 else 2400
out = Path(os.environ.get('LEAFY_SCRATCH', HERE / 'exports'))
out.mkdir(exist_ok=True)
pcb = HERE / 'leafy-4g.kicad_pcb'
svg = out / f'{tag}.svg'
subprocess.run([CLI, 'pcb', 'export', 'svg', '--layers', layers, '--mode-single', '--page-size-mode', '2',
                '--exclude-drawing-sheet', '-o', str(svg), str(pcb)], check=True, capture_output=True)
import cairosvg
cairosvg.svg2png(url=str(svg), write_to=str(out / f'{tag}.png'), output_width=width, background_color='white')
print('rendered', out / f'{tag}.png')
if '--drc' in sys.argv:
    rep = out / f'{tag}-drc.json'
    subprocess.run([CLI, 'pcb', 'drc', '--format', 'json', '--severity-all', '--schematic-parity', '-o', str(rep), str(pcb)],
                   capture_output=True)
    d = json.loads(rep.read_text())
    from collections import Counter
    c = Counter(v['type'] for v in d.get('violations', []))
    print('violations', dict(c), '| unconnected', len(d.get('unconnected_items', [])), '| parity', len(d.get('schematic_parity', [])))
    want = [a for a in sys.argv if a.startswith('--show=')]
    show = want[0][7:].split(',') if want else ['courtyards_overlap', 'pth_inside_courtyard', 'npth_inside_courtyard', 'copper_edge_clearance', 'malformed_courtyard']
    for v in d.get('violations', []):
        if v['type'] in show:
            print(' ', v['type'], '|', ' <> '.join(i.get('description', '') for i in v.get('items', []))[:170], '@', [(round(i['pos']['x'],2), round(i['pos']['y'],2)) for i in v.get('items', [])][:1])
    for v in d.get('schematic_parity', [])[:12]:
        print('  parity', v.get('type'), v.get('description'), [i.get('description') for i in v.get('items', [])][:2])
