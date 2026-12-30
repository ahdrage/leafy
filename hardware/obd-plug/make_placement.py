#!/usr/bin/env python3
"""Generate placement.json: component positions for the OBD-II plug-in board.

Millimetres, board coordinates as in the PCB editor (X right, Y negative
downwards). All parts are on the top side. Small parts are packed row by row
into functional zones; the connectors and the module are fixed. A 1 mm strip
along each long edge stays empty so the board can slide into a printed shell.

    python make_placement.py        # writes placement.json next to this file
"""
import json
import pathlib

BOARD = [0.0, -40.0, 52.0, 0.0]               # x0, y0, x1, y1 (52 x 40 mm)
RAIL = 1.0                                    # strips along the long edges kept free for the shell
GAP = 0.5

SIZE = {  # courtyard w, h at rotation 0
    "0402": (1.9, 1.0), "0603": (2.6, 1.3), "0805": (3.7, 1.8), "1206": (4.9, 2.1),
    "SOD323": (3.2, 1.5), "SMA": (7.0, 3.1), "SMB": (6.6, 4.0), "L": (6.2, 4.8),
    "SOT23": (3.3, 3.0), "SOT23-6H": (3.7, 3.0), "SOT23-6V": (3.0, 3.4), "SOT25": (3.0, 3.6),
    "SOIC8": (5.2, 6.9), "ESOP8": (5.2, 7.5), "SW": (7.6, 5.3), "HDR3": (8.0, 2.8),
    "HDR2X2": (5.6, 5.6), "TP": (3.0, 3.0), "SOT363": (2.8, 2.8),
}
KIND = {}
for refs, kind in [
    ("R1 R2 R3 R4 R5 R6 R7 R32 R9 R10 R11 R12 R13 R14 R15 R16 R17 R18 R19 R20 R21 R22 R23 R24 "
     "R25 R26 R27 R28 R29 R30 R33 R34 C3 C5 C11 C13 C14 C16 C17 C18 C19 C20 C21 C22", "0402"),
    ("R8 R31 C2 C4 C6 C10 D6 D8 RT1", "0603"),
    ("C7 C9 C12 C15", "0805"), ("C1 C8 F1", "1206"),
    ("D4 D5 D7 D10", "SOD323"), ("D1 D3", "SMA"), ("D2", "SMB"), ("L1", "L"),
    ("Q1 D9 D11", "SOT23"), ("U1 Q2", "SOT23-6H"), ("U6 U7 U8", "SOT23-6V"), ("U4", "SOT25"),
    ("U3 U9", "SOIC8"), ("U5", "ESOP8"), ("SW1 SW2", "SW"), ("J3", "HDR3"),
    ("JP1", "HDR2X2"), ("TP1 TP2 TP3 TP4 TP5 TP6", "TP"), ("U10", "SOT363"),
]:
    for ref in refs.split():
        KIND[ref] = kind

parts = {}


def pack(zone, refs):
    """Fill zone (x0, x1, y_top, y_bottom) row by row. 'REF/90' rotates a part."""
    x0, x1, yt, yb = zone
    x, y, row_h = x0, yt, 0.0
    for item in refs.split():
        ref, _, rot = item.partition("/")
        rot = int(rot or 0)
        w, h = SIZE[KIND[ref]]
        if rot in (90, 270):
            w, h = h, w
        if x + w > x1 + 1e-6:
            x, y, row_h = x0, y - row_h - GAP, 0.0
        if y - h < yb - 1e-6:
            raise SystemExit(f"zone {zone} overflows at {ref}")
        parts[ref] = [round(x + w / 2, 2), round(y - h / 2, 2), rot, "top"]
        x += w + GAP
        row_h = max(row_h, h)


# Fixed parts
parts["J1"] = [3.75, -20.13, 270, "top"]                  # OBD-II plug on the left edge
parts["U2"] = [45.03, -12.0, 270, "top"]                  # module, antenna beyond the right edge
parts["J2"] = [48.1, -29.8, 90, "top"]                    # USB-C, mouth on the right edge

# Low-battery monitor and supply divider, top left
pack((7.5, 16.0, -1.3, -13.6), "U6 R4 C4 R5 R6 R7 R32 R8 R31 C5 D10 R1 R2 R3 C3")
# EV-CAN transceiver next to the plug's pins 12/13, with its ESD diode
pack((7.5, 15.8, -14.2, -24.7), "U3 R25/90 C19/90 D9")
# Input protection next to the plug's +12 V pin (16), bottom left
pack((7.5, 15.6, -25.0, -38.8), "F1 C2 D1 D2 C1")
# 3.3 V regulator, 5 V OR-ing and supply test points, top middle
pack((16.6, 37.8, -1.3, -12.7), "U4 C12 C13 C14 C15 C16 D4 D5 C9 TP1 TP2 TP3")
# CAN polarity jumpers and CAN test points
pack((16.4, 23.0, -13.4, -24.6), "JP1/90 TP5 TP6")
# Car-CAN transceiver and its ESD diode
pack((23.4, 29.2, -13.4, -24.6), "U9 D11")
# Car-CAN pull-up, receive selector and their decoupling
pack((16.4, 22.2, -25.0, -38.8), "U10 C22 R34 R33 C21")
# Buttons, left of the module
pack((29.6, 38.0, -13.2, -24.6), "SW1 SW2")
# Buck converter, bottom middle
pack((22.6, 36.4, -25.0, -38.8), "C8 U1 C6 D3 L1 C7 R9 R10")
# Reset and strapping parts under the module
pack((38.6, 51.4, -22.0, -24.6), "R20 C18 R21 R22 R23 R24")
# USB protection, UART resistors, status LED and ground test point, left of the USB-C connector
pack((36.8, 43.2, -25.0, -38.8), "U7 R26 R27 C20 R28 R29 R30 D8 TP4")
# UART header in the bottom right corner
pack((43.6, 51.8, -35.6, -38.8), "J3")

design = {"project": "Leafy", "board": "Leafy", "outline": BOARD,
          "fixed": {k: parts[k] for k in ("J1",)}, "hollow": [], "parts": parts}
out = pathlib.Path(__file__).with_name("placement.json")
out.write_text(json.dumps(design, indent=1) + "\n", encoding="utf-8")
print(f"{out.name}: {len(parts)} parts")
