#!/usr/bin/env python3
"""Crop a board render: crop.py in.svg out.png x0 y0 x1 y1 (board mm) [px_per_mm]."""
import sys, cairosvg, re
src, out, x0, y0, x1, y1 = sys.argv[1], sys.argv[2], *map(float, sys.argv[3:7])
ppm = float(sys.argv[7]) if len(sys.argv) > 7 else 40
s = open(src).read()
m = re.search(r'viewBox="([-\d.]+) ([-\d.]+) ([-\d.]+) ([-\d.]+)"', s)
vx, vy, vw, vh = map(float, m.groups())
# board origin is the viewBox origin when exported with page-size-mode 2 (board area only)
s = re.sub(r'viewBox="[^"]+"', f'viewBox="{vx + x0} {vy + y0} {x1 - x0} {y1 - y0}"', s, count=1)
s = re.sub(r'width="[^"]+"', f'width="{(x1 - x0)}mm"', s, count=1)
s = re.sub(r'height="[^"]+"', f'height="{(y1 - y0)}mm"', s, count=1)
cairosvg.svg2png(bytestring=s.encode(), write_to=out, output_width=int((x1 - x0) * ppm), background_color='white')
print(out)
