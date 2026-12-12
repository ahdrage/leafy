"""Bake the "Leafy" wordmark outline used on the enclosure cover.

The outline is taken from Inter (Copyright 2016 The Inter Project Authors, SIL Open
Font License 1.1), the variable font that ships with Blender. This script picks one
weight, flattens the five glyphs to polylines and writes wordmark-leafy.json, so the
enclosure build needs neither the font file nor fontTools.

It needs Python with fontTools and brotli (to read .woff2). On this Apple-silicon Mac
the installed brotli wheel is Intel-only, hence:

    arch -x86_64 /usr/bin/python3 enclosure/rev-g-v3/make_wordmark.py

Re-run it only to change the text, weight or optical size; then rebuild the enclosure.
"""
import argparse
import json
from pathlib import Path

from fontTools.pens.basePen import BasePen
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

FONT = '/Applications/Blender.app/Contents/Resources/5.2/datafiles/fonts/Inter.woff2'


class Flatten(BasePen):
    """Collect closed contours as polylines, sampling each quadratic segment."""

    def __init__(self, glyph_set, steps):
        super().__init__(glyph_set)
        self.steps, self.contours, self.current = steps, [], None

    def _moveTo(self, pt):
        self.current = [pt]

    def _lineTo(self, pt):
        self.current.append(pt)

    def _qCurveToOne(self, c, p1):
        p0 = self._getCurrentPoint()
        for i in range(1, self.steps + 1):
            t = i / self.steps
            self.current.append(tuple((1 - t) ** 2 * a + 2 * t * (1 - t) * b + t * t * d for a, b, d in zip(p0, c, p1)))

    def _curveToOne(self, c1, c2, p1):
        p0 = self._getCurrentPoint()
        for i in range(1, self.steps + 1):
            t = i / self.steps
            self.current.append(tuple((1 - t) ** 3 * a + 3 * t * (1 - t) ** 2 * b + 3 * t * t * (1 - t) * c + t ** 3 * d
                                      for a, b, c, d in zip(p0, c1, c2, p1)))

    def _closePath(self):
        pts = self.current
        if len(pts) > 1 and max(abs(a - b) for a, b in zip(pts[0], pts[-1])) < 1e-6:
            pts = pts[:-1]
        cleaned = [p for i, p in enumerate(pts) if max(abs(a - b) for a, b in zip(p, pts[i - 1])) > 1e-6]
        if len(cleaned) >= 3:
            self.contours.append(cleaned)
        self.current = None

    _endPath = _closePath


def signed_area(pts):
    return sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1])) / 2


def crossing(a, b, c, d):
    """Point where segments ab and cd properly cross, else None."""
    rx, ry, sx, sy = b[0] - a[0], b[1] - a[1], d[0] - c[0], d[1] - c[1]
    den = rx * sy - ry * sx
    if abs(den) < 1e-12:
        return None
    t = ((c[0] - a[0]) * sy - (c[1] - a[1]) * sx) / den
    u = ((c[0] - a[0]) * ry - (c[1] - a[1]) * rx) / den
    eps = 1e-9
    if eps < t < 1 - eps and eps < u < 1 - eps:
        return (a[0] + t * rx, a[1] + t * ry)
    return None


def simple_loops(poly):
    """Split a self-overlapping contour into simple loops at its crossings.

    Variable fonts draw strokes that overlap themselves (the bar of "e" runs into its
    bowl). Each loop keeps its own direction, so overlaps become extra filled loops and
    enclosed counters become holes, matching the font's non-zero winding fill.
    """
    n = len(poly)
    for i in range(n):
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            x = crossing(poly[i], poly[i + 1], poly[j], poly[(j + 1) % n])
            if x:
                return simple_loops([x] + poly[i + 1:j + 1]) + simple_loops([x] + poly[j + 1:] + poly[:i + 1])
    return [poly]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--text', default='Leafy')
    ap.add_argument('--wght', type=float, default=600)
    ap.add_argument('--opsz', type=float, default=24)
    ap.add_argument('--steps', type=int, default=10)
    ap.add_argument('--out', default=str(Path(__file__).resolve().parent / 'wordmark-leafy.json'))
    args = ap.parse_args()

    font = instancer.instantiateVariableFont(TTFont(FONT), {'wght': args.wght, 'opsz': args.opsz})
    cap = font['OS/2'].sCapHeight
    cmap, glyph_set, hmtx = font.getBestCmap(), font.getGlyphSet(), font['hmtx']
    glyphs, x = [], 0.0
    for ch in args.text:
        name = cmap[ord(ch)]
        pen = Flatten(glyph_set, args.steps)
        glyph_set[name].draw(pen)
        # TrueType: clockwise contours (negative area, Y up) are filled, the others are holes.
        loops = [loop for c in pen.contours for loop in simple_loops(c) if abs(signed_area(loop)) > 1.0]
        glyphs.append({'char': ch, 'x': round(x / cap, 5), 'contours': [
            {'hole': signed_area(c) > 0, 'points': [[round(px / cap, 5), round(py / cap, 5)] for px, py in c]} for c in loops]})
        x += hmtx[name][0]
    name = font['name']
    out = {
        'text': args.text,
        'units': 'cap heights: multiply by the wanted capital-letter height in mm',
        'advance_width': round(x / cap, 5),
        'font': {'family': name.getDebugName(1), 'version': name.getDebugName(5), 'wght': args.wght, 'opsz': args.opsz,
                 'copyright': name.getDebugName(0), 'license': 'SIL Open Font License 1.1', 'license_url': name.getDebugName(14)},
        'layout': 'advance widths only, no kerning; self-overlapping contours split into simple loops',
        'glyphs': glyphs,
    }
    Path(args.out).write_text(json.dumps(out, separators=(',', ':')) + '\n')
    print(args.out, 'glyphs', len(glyphs), 'contours', sum(len(g['contours']) for g in glyphs),
          'holes', sum(c['hole'] for g in glyphs for c in g['contours']), 'advance', out['advance_width'])


if __name__ == '__main__':
    main()
