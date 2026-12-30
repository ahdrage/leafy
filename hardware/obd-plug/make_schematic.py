#!/usr/bin/env python3
"""Generate design.json: the Leafy OBD-II plug-in board schematic as data.

Each part is listed with its LCSC number, designator, sheet position and the
net of every connected pin. design.json is the reviewable source of truth for
the EasyEDA Pro schematic; a schematic-as-code tool places the parts and joins
pins by net name.

    python make_schematic.py        # writes design.json next to this file

Design values and the reasons for them are in README.md. Coordinates are
schematic units (0.01 inch), Y up, on an A3 sheet.
"""
import json
import pathlib

# LCSC numbers. "basic" parts carry no JLCPCB feeder fee.
R = {  # 0402 1 % unless noted
    "100R": "C25076", "1k": "C11702", "3.3k": "C25890", "5.1k": "C25905", "10k": "C25744",
    "22k": "C25768", "33k": "C25779", "47k": "C25792", "56k": "C25796",
    "100k": "C25741", "1M": "C26083", "10M": "C7250",  # 10M is 0603
}
C = {
    "100n": "C1525",        # 0402 16 V X7R
    "100n50": "C14663",     # 0603 50 V X7R
    "1u": "C52923",         # 0402 25 V X5R
    "10u10": "C19702",      # 0603 10 V X5R
    "10u25": "C15850",      # 0805 25 V X5R
    "10u50": "C13585",      # 1206 50 V X5R
    "22u25": "C45783",      # 0805 25 V X5R
}

parts = []


def add(ref, lcsc, at, nets, rot=0):
    parts.append({"ref": ref, "lcsc": lcsc, "at": list(at), "rot": rot, "nets": nets})


def two(ref, lcsc, at, a, b):
    """Two-pin part: pin 1 on net a, pin 2 on net b."""
    add(ref, lcsc, at, {"1": a, "2": b})


def grid(x0, y0, cols=4, dx=170, dy=50):
    """Positions left to right, then downwards."""
    i = 0
    while True:
        yield (x0 + (i % cols) * dx, y0 - (i // cols) * dy)
        i += 1


# --- OBD-II plug and input protection --------------------------------------
# J1 is already on the sheet. EV-CAN is on pins 12 and 13; which is high and
# which is low is selected with jumpers on JP1 (see the CAN section).
parts.append({"ref": "J1", "existing": True,
              "nets": {"16": "CAR_12V", "4": "GND", "5": "GND", "13": "OBD_13", "12": "OBD_12",
                       "6": "CAR_CAN_H", "14": "CAR_CAN_L"}})
g = grid(80, 1100, cols=5)
two("F1", "C182974", next(g), "CAR_12V", "CAR_FUSED")           # 1 A 125 V fast, 1206
add("D1", "C908233", next(g), {"A": "CAR_FUSED", "C": "VPWR"})   # SS16 reverse blocking
two("D2", "C19077579", next(g), "VPWR", "GND")                   # SMBJ24CA
two("C1", C["10u50"], next(g), "VPWR", "GND")
two("C2", C["100n50"], next(g), "VPWR", "GND")
# VPWR measurement for the firmware, same ratio as G.5: 1M / (47k || 100k)
two("R1", R["1M"], next(g), "VPWR", "VPWR_SENSE")
two("R2", R["47k"], next(g), "VPWR_SENSE", "GND")
two("R3", R["100k"], next(g), "VPWR_SENSE", "GND")
two("C3", C["100n"], next(g), "VPWR_SENSE", "GND")

# --- Low-battery cut-off: run only while the car's 12 V battery is healthy ---
add("U6", "C132788", (130, 930), {"VDD": "MON_VDD", "GND": "GND", "INA": "MON_SENSE",
                                  "INB": "GND", "OUTA": "BUCK_EN"})
g = grid(300, 960, cols=3)
two("R4", R["1k"], next(g), "VPWR", "MON_VDD")
two("C4", C["100n50"], next(g), "MON_VDD", "GND")
two("R5", R["1M"], next(g), "VPWR", "MON_T")
two("R6", R["22k"], next(g), "MON_T", "MON_SENSE")
two("R7", R["33k"], next(g), "MON_SENSE", "MON_B")
two("R8", R["10M"], next(g), "V5_BUCK", "MON_HYS")              # hysteresis: 2 x 10M
two("R31", R["10M"], (470, 810), "MON_HYS", "MON_SENSE")
two("C5", C["100n"], next(g), "MON_SENSE", "GND")
two("R32", R["3.3k"], next(g), "MON_B", "GND")                   # 33k + 3.3k = 36.3k
# The monitor's open-drain output is rated 25 V; the buck's SHDN pin has an
# internal pull-up of unspecified compliance, so clamp the node.
add("D10", "C19077455", (470, 760), {"K": "BUCK_EN", "A": "GND"})   # MM3Z5V1

# --- 12 V to 5 V buck (LMR16006X), runs only while BUCK_EN is released ------
add("U1", "C87080", (880, 1060), {"VIN": "VPWR", "GND": "GND", "SHDN": "BUCK_EN",
                                  "CB": "BUCK_CB", "SW": "BUCK_SW", "FB": "BUCK_FB"})
g = grid(1050, 1100, cols=3)
two("C8", C["10u50"], next(g), "VPWR", "GND")
two("C6", C["100n50"], next(g), "BUCK_CB", "BUCK_SW")
add("D3", "C908233", next(g), {"A": "GND", "C": "BUCK_SW"})      # catch diode
two("L1", "C408340", next(g), "BUCK_SW", "V5_BUCK")              # 22 uH
two("C7", C["22u25"], next(g), "V5_BUCK", "GND")
two("R9", R["56k"], next(g), "V5_BUCK", "BUCK_FB")               # 0.765 V x (1 + 56k/10k) = 5.05 V
two("R10", R["10k"], next(g), "BUCK_FB", "GND")

# --- 5 V OR-ing: buck output or USB-C VBUS -------------------------------------
g = grid(480, 940, cols=2)
add("D4", "C916992", next(g), {"A": "V5_BUCK", "K": "VIN_5V"})
add("D5", "C916992", next(g), {"A": "VBUS", "K": "VIN_5V"})
two("C9", C["10u25"], (900, 880), "VIN_5V", "GND")

# --- 3.3 V ---------------------------------------------------------------------
add("U4", "C51118", (1420, 760), {"VIN": "VIN_5V", "EN": "VIN_5V", "GND": "GND", "VOUT": "3V3"})
two("C12", C["10u25"], (1420, 690), "VIN_5V", "GND")
two("C13", C["1u"], (1590, 690), "VIN_5V", "GND")
two("C14", C["1u"], (1250, 640), "3V3", "GND")
two("C15", C["22u25"], (1420, 640), "3V3", "GND")
two("C16", C["100n"], (1590, 640), "3V3", "GND")

# --- ESP32-C3-WROOM-02, same GPIO map as G.5 ---------------------------------
add("U2", "C2934560", (1180, 440), {
    "1": "3V3", "2": "ESP_EN", "3": "CAN_TX", "4": "CAN_RX", "5": "CAR_STB", "6": "STATUS_LED",
    "7": "BOOT_IO8", "8": "BOOT_IO9", "9": "GND", "10": "CAN_SEL", "11": "UART_RX", "12": "UART_TX",
    "13": "USB_DN", "14": "USB_DP", "16": "BOOT_IO2",
    "17": "CAN_STB", "18": "VPWR_SENSE", "19": "GND"})
g = grid(1380, 520, cols=2)
two("R20", R["10k"], next(g), "3V3", "ESP_EN")
two("C18", C["1u"], next(g), "ESP_EN", "GND")
two("R21", R["10k"], next(g), "3V3", "BOOT_IO2")
two("R22", R["10k"], next(g), "3V3", "BOOT_IO8")
two("R23", R["10k"], next(g), "3V3", "BOOT_IO9")
two("R24", R["1k"], next(g), "STATUS_LED", "LED_A")
add("D8", "C2286", next(g), {"A": "LED_A", "K": "GND"})         # status
add("SW1", "C318884", (1380, 330), {"A": "ESP_EN", "D": "GND"})     # RESET
add("SW2", "C318884", (1520, 330), {"A": "BOOT_IO9", "D": "GND"})   # BOOT

# --- CAN ---------------------------------------------------------------------
add("U3", "C12084", (150, 620), {"D": "CAN_TX", "GND": "GND", "VCC": "3V3", "R": "CAN_RX_EV",
                                 "CANL": "CAN_L", "CANH": "CAN_H", "RS": "CAN_STB"})
g = grid(320, 640, cols=1)
two("R25", R["10k"], next(g), "3V3", "CAN_STB")                  # standby during reset
two("C19", C["100n"], next(g), "3V3", "GND")
add("D9", "C343993", (150, 520), {"1": "OBD_13", "2": "OBD_12", "3": "GND"})
# CAN polarity jumpers. Pins 1-2 are one row, 3-4 the other.
#   jumpers on 1-3 and 2-4: OBD 12 = CAN low, OBD 13 = CAN high (the documented pinout)
#   jumpers on 1-2 and 3-4: OBD 12 = CAN high, OBD 13 = CAN low
add("JP1", "C2894963", (520, 620), {"1": "OBD_12", "2": "CAN_H", "3": "CAN_L", "4": "OBD_13"})

# --- Second CAN channel: Car-CAN on OBD 6 (high) / 14 (low) --------------------
# The ESP32-C3 has one CAN controller. Both transceivers share CAN_TX; the one
# in standby does not drive its bus. A 2:1 selector picks which receiver feeds
# CAN_RX. Defaults (pull-down on CAN_SEL, pull-up on CAR_STB) select EV-CAN and
# keep the Car-CAN transceiver listen-only, so firmware that knows nothing of
# this channel behaves as on a single-bus board.
add("U9", "C12084", (700, 560), {"D": "CAN_TX", "GND": "GND", "VCC": "3V3", "R": "CAN_RX_CAR",
                                 "CANL": "CAR_CAN_L", "CANH": "CAR_CAN_H", "RS": "CAR_STB"})
two("R33", R["10k"], (870, 580), "3V3", "CAR_STB")                 # GPIO6: high = standby
two("C21", C["100n"], (870, 530), "3V3", "GND")
add("D11", "C343993", (780, 400), {"1": "CAR_CAN_H", "2": "CAR_CAN_L", "3": "GND"})
add("U10", "C135822", (1000, 560), {"I0": "CAN_RX_EV", "I1": "CAN_RX_CAR", "S": "CAN_SEL",
                                    "Y": "CAN_RX", "VCC": "3V3", "GND": "GND"})   # 74LVC1G157
two("R34", R["10k"], (1000, 480), "CAN_SEL", "GND")                # GPIO10: low = EV-CAN
two("C22", C["100n"], (1000, 440), "3V3", "GND")

# --- Test points (2.5 mm rings) ---------------------------------------------------
g = grid(480, 540, cols=2, dy=40)
for ref, net in (("TP1", "VPWR"), ("TP2", "VIN_5V"), ("TP3", "3V3"), ("TP4", "GND"),
                 ("TP5", "CAN_H"), ("TP6", "CAN_L")):
    add(ref, "C5277086", next(g), {"1": net})

# --- USB-C (native USB of the ESP32-C3) --------------------------------------
add("J2", "C165948", (150, 360), {
    "A4B9": "VBUS", "B4A9": "VBUS", "A1B12": "GND", "B1A12": "GND",
    "A5": "USB_CC1", "B5": "USB_CC2", "A6": "USB_DP", "B6": "USB_DP",
    "A7": "USB_DN", "B7": "USB_DN", "1": "GND", "2": "GND", "3": "GND", "4": "GND"})
add("U7", "C7519", (420, 300), {"1": "USB_DN", "6": "USB_DN", "3": "USB_DP", "4": "USB_DP",
                                "2": "GND", "5": "VBUS"})
g = grid(320, 420, cols=2)
two("R26", R["5.1k"], next(g), "USB_CC1", "GND")
two("R27", R["5.1k"], next(g), "USB_CC2", "GND")
two("C20", C["100n"], next(g), "VBUS", "GND")

# --- UART header, as on G.5 ---------------------------------------------------
add("J3", "C49257", (760, 300), {"1": "GND", "2": "PROG_RX", "3": "PROG_TX"})
g = grid(880, 320, cols=1)
two("R28", R["1k"], next(g), "PROG_RX", "UART_RX")
two("R29", R["1k"], next(g), "UART_TX", "PROG_TX")
two("R30", R["10k"], next(g), "3V3", "UART_RX")

design = {"project": "Leafy", "board": "Leafy", "page": "P1", "parts": parts}
out = pathlib.Path(__file__).with_name("design.json")
out.write_text(json.dumps(design, indent=1) + "\n", encoding="utf-8")
print(f"{out.name}: {len(parts)} parts, "
      f"{len({n for p in parts for n in p['nets'].values()})} nets")
