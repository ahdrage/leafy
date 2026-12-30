# Leafy OBD-II plug-in board

A Leafy that plugs straight into the car's OBD-II socket. There is no cable:
the plug sits on the circuit board, and the board gets both its power and its
connection to the car from that one socket.

![The board with its OBD-II plug on the left and the Wi-Fi module on the right](images/board-3d.png)

*The board pictures here are drawn from the 3D model. They are not photographs.*

> **Status: prototype.** Boards have been made. On one of them the
> power supply, USB, Wi-Fi, web page and firmware updates over Wi-Fi work.
> **Receiving works in a car, sending is untested.** The board has logged both
> CAN buses of a Nissan Leaf through a drive, but has never sent anything on a
> bus, so heating with it is not tested. It also lost its power twice in the
> car, for a reason not yet known. See
> [What has been tested](#what-has-been-tested) and [Known limits](#known-limits).

## The short version

| | |
| --- | --- |
| Size | 52 x 40 mm board, plus the plug at one end and the antenna at the other |
| Computer | ESP32-C3 with Wi-Fi. Same pin use as Leafy G.5, so it runs the same firmware |
| Power | The car's permanent 12 V (OBD pin 16), or USB-C on the desk |
| Car connection | EV-CAN (pins 12 and 13) for battery level and heating. Car-CAN (pins 6 and 14) is wired, but no firmware uses it |
| Protects the 12 V battery | Switches itself off below about 11.4 V, even if the software hangs |
| Assembly | All parts on the top side, chosen for JLCPCB assembly. The plug is soldered by hand |

## A tour of the board

![The board from above](images/board-3d-top.png)

With the plug on the left, as in the picture:

- **Left: OBD-II plug (J1).** Two rows of eight pins. Only seven are connected.
- **Bottom left: 12 V input.** Fuse (F1), a diode against reversed polarity
  (D1) and a clamp for voltage spikes (D2).
- **Top left: battery guard.** A comparator (U6) that decides whether the board
  may run at all.
- **Middle: CAN.** Two transceivers (U3 for EV-CAN, U9 for Car-CAN) and the
  four-pin jumper block JP1.
- **Bottom middle: 5 V converter** (U1 and the grey coil L1). The 3.3 V
  regulator (U4) is at the top.
- **Two buttons.** RESET (SW1, upper) and BOOT (SW2, lower).
- **Right: Wi-Fi module (U2).** Its antenna sticks out past the board edge on
  purpose, away from copper.
- **Bottom right: USB-C (J2)** for power, flashing and logs, a status LED (D8)
  and a three-pin serial header (J3).
- **Red loops: test points**, made for clipping a probe onto.

[images/placement.png](images/placement.png) shows where every part number is.

## How it works

```mermaid
flowchart LR
  OBD["OBD-II plug"] -- "pin 16, 12 V" --> PROT["Fuse, diode,<br/>spike clamp"]
  PROT --> BUCK["5 V converter"]
  PROT --> GUARD["Battery guard"]
  GUARD -- "on / off" --> BUCK
  BUCK --> OR["Two diodes"]
  USB["USB-C"] -- "5 V" --> OR
  OR --> LDO["3.3 V regulator"]
  LDO --> ESP["ESP32-C3"]
  OBD -- "pins 12, 13" --> JP1["Jumpers JP1"]
  JP1 <--> EV["EV-CAN transceiver"]
  OBD <-- "pins 6, 14" --> CAR["Car-CAN transceiver"]
  EV <--> ESP
  CAR <--> ESP
  USB <-- "data" --> ESP
```

**Power.** 12 V becomes 5 V in a switching converter, then 3.3 V in a small
regulator. USB feeds the same 5 V point through its own diode, so USB and 12 V
can be connected at the same time without one feeding the other.

**Battery guard.** OBD pin 16 is live when the car is parked, so the board must
never be what empties the battery. The guard keeps the 5 V converter off until
the input is above about 11.8 V, and turns it off again below about 11.4 V. It
is pure hardware. The start level is below a resting battery, so the board
wakes up when plugged into a parked car.

**CAN.** The transceivers translate between the car's two-wire bus and the
ESP32. They start in standby, where they do not drive the bus. The board has no
termination resistor, because the car's bus already has its own.

**Two buses, one at a time.** The ESP32-C3 has one CAN controller. A small
switch (U10) chooses which transceiver it listens to:

| Signal | GPIO | At start | Meaning |
| --- | --- | --- | --- |
| CAN_STB | 1 | high | high = EV-CAN transceiver in standby |
| CAN_SEL | 10 | low | low = receive EV-CAN, high = receive Car-CAN |
| CAR_STB | 6 | high | high = Car-CAN transceiver in standby |

With CAN_SEL and CAR_STB left alone it behaves as a plain EV-CAN board.

The full circuit is in the
[schematic (PDF)](exports/leafy-obd-plug-schematic.pdf):

[![Schematic](images/schematic.png)](exports/leafy-obd-plug-schematic.pdf)

## Before you solder the plug

OBD-II plugs look alike but are not all built alike. With the wrong one, 12 V
can end up on the wrong pad. **Check the plug with a multimeter first.**

![The plug end of the board](images/board-3d-plug-side.png)

This is the plug the board was drawn for, looking into its opening with the
wide side down, towards the board:

![Pin numbers seen from the front of the plug](images/plug-face.png)

And this is the board from below. The outer row, nearest the board edge, is 1
to 8. The inner row is 9 to 16. The text is printed **mirrored** by mistake;
the holes themselves are right.

![The board from below](images/board-3d-bottom.png)

1. Take the jumpers off JP1. Put the plug in from the top side **without
   soldering it**.
2. Measure continuity from each contact inside the plug to the board. Press the
   plug sideways so its pins touch the holes. Plug on the left:

   | Plug contact | Must reach |
   | --- | --- |
   | 16 | Fuse F1, the end nearest the plug |
   | 4 and 5 | TP4 (ground) |
   | 13 | JP1, upper left pin |
   | 12 | JP1, lower right pin |
   | 6 | U9, upper row, second leg from the left |
   | 14 | U9, upper row, third leg from the left |

3. Check that contact 16 does **not** reach TP4.
4. Check that the plug's body clears the edge of the board. There is 1.9 mm
   from the nearest pin row to the edge; similar plugs are drawn with 1.0 mm.

If the numbers come out reversed end to end, the plug may belong on the other
side of the board. If the wide row lands on 9 to 16, do not use that plug.

## CAN jumpers (JP1)

Fit two jumpers, both the same way. Seen with the plug on the left:

| Jumpers | Result |
| --- | --- |
| Both vertical | OBD 13 = CAN high, OBD 12 = CAN low. **This is the documented pinout. Use this** |
| Both horizontal | OBD 13 = CAN low, OBD 12 = CAN high |

The choice exists because one of the pin tables we found contradicts itself.
Never fit one of each. Without jumpers the board has no EV-CAN.

## Test points

| Point | Signal | Expected |
| --- | --- | --- |
| TP1 | 12 V after fuse and diode | A little below the input |
| TP2 | 5 V | About 4.7 V (one diode below the converter's 5.05 V) |
| TP3 | 3.3 V | 3.3 V |
| TP4 | Ground | |
| TP5 | EV-CAN high, transceiver side of JP1 | |
| TP6 | EV-CAN low, transceiver side of JP1 | |

## First start

1. Do this on the desk, not in the car.
2. Follow the [firmware README](../../firmware/leaf-heat/README.md) to make
   `settings.hpp`. Keep `LEAF_CAN_WRITE_ENABLED false`.
3. Connect USB-C and flash. A blank board restarts over and over until it has
   been flashed; that is normal. If it is not found: hold BOOT, press and
   release RESET, release BOOT.
4. Then try 12.5 V from a bench supply limited to 300 mA. A limit of 100 mA is
   too close to the Wi-Fi peaks.
5. Compare the voltage on the web page with a multimeter on TP1 and set
   `LEAF_ADC_CORRECTION`.

## What has been tested

One board, on the bench and in a Nissan Leaf, 30 December 2026.

| Test | Result |
| --- | --- |
| USB, flashing, Wi-Fi, web page | Works |
| 5 V and 3.3 V rails | 4.73 V and 3.26 V. 3.3 V stayed above 3.0 V through start-up and Wi-Fi |
| Battery guard | On at about 11.8 V, off at about 11.45 V |
| Current at 12.5 V, Wi-Fi connected | About 10 mA average, peaks of 55 to 90 mA |
| Supply from 12.5 to 14.4 V | Works |
| USB and 12 V together | Works, and keeps running when 12 V is removed |
| Voltage reading | Within 0.02 V from 12.2 to 14.4 V after calibration |
| Firmware update over Wi-Fi | Works, including going back after a bad version |
| Receive-only CAN, bench | Both buses, with a Raspberry Pi on each: right data on the right bus |
| Receive-only CAN, car | Both buses logged during a drive, with the car on, off and asleep |
| Supply in the car | About 14 V with the car on, 11.9 to 12.3 V with it off (on TP1, after the diode) |
| Wi-Fi in the car | Works with a phone in the car, and weakly (-78 to -88 dBm) with the house network outside |

Not tested: sending on CAN, heating, current drawn while the guard holds the
board off, voltage spikes and temperature.

## Known limits

- **It lost its power twice in the car.** Both times the chip reported an
  ordinary power-on, not a crash. The first time the car was on, with about 14 V,
  so the battery guard is an unlikely cause; a poor contact in the plug is
  possible. The second time the supply was about 11.9 V with the car off, near
  the guard's limit of about 11.45 V. Neither is confirmed.
- **Bottom text is mirrored.** Cosmetic; to be fixed in the next version.
- The CAN transceivers (SN65HVD230) tolerate -4 to 16 V on the bus pins, less
  than the one on G.5.
- Power tracks are only 0.2 to 0.25 mm wide, and the converter and USB tracks
  were autorouted. The rule check passed, but the routing has not been
  reviewed.
- The vehicle details are for the 2013 to 2015 Leaf, as for G.5. On cars with
  the Nissan telematics unit, OVMS says it must be unplugged.
- Other recordings name `0x68C` as the wake message on these cars, while the
  firmware sends `0x679`. Not resolved.
- This board has no enclosure that fits yet. [`enclosure/`](enclosure/cad/README.md)
  has a CAD model of a bought case and the outline of a new board for it. This
  board does not fit that case: it hits all four screw posts. A 1 mm strip along
  each long edge is free of parts, so it could slide into a printed shell instead.

## Compared with Leafy G.5

| | G.5 | This board |
| --- | --- | --- |
| Connection | DB9 and a Nissan OVMS cable | OBD-II plug on the board |
| Antenna | External | On the module |
| Programming | Serial header | USB-C, serial header kept |
| Power | 12 V straight to 3.3 V | 12 V to 5 V, shared with USB, then 3.3 V |
| Battery guard | TPS3760 | TPS3701 |
| CAN | One bus | Two buses, one at a time |
| Assembly | Mostly by hand | By machine, except the plug |

An early draft had a backup battery. It was dropped: flat batteries with OBD
dongles are mostly blamed on dongles that keep the car's computers awake, not
on the few milliamps they use themselves. So the firmware should stay silent on
CAN unless someone has asked for something.

## Files

| File | What it is |
| --- | --- |
| [exports/leafy-obd-plug-schematic.pdf](exports/leafy-obd-plug-schematic.pdf), `.svg` | Schematic |
| [exports/leafy-obd-plug-pcb.pdf](exports/leafy-obd-plug-pcb.pdf) | Board drawings: placement, copper, drill, parts list |
| `exports/leafy-obd-plug.epro2` | Editable project (schematic and board) for EasyEDA Pro |
| `exports/leafy-obd-plug-pads.asc` | Netlist, short text format (PADS) |
| `exports/leafy-obd-plug.enet` | Netlist with part details (EasyEDA) |
| `exports/leafy-obd-plug.ipc` | Netlist taken from the board itself (IPC-D-356A) |
| `exports/leafy-obd-plug-gerbers.zip` | Manufacturing files |
| `exports/leafy-obd-plug-bom.csv`, `-placement.csv` | Parts list with LCSC numbers, and part positions |
| `exports/leafy-obd-plug-step.zip` | 3D model (STEP), for designing an enclosure |
| `design.json`, `placement.json` | Every part, net and position in plain text |
| `make_schematic.py`, `make_placement.py` | Scripts that write those two files |

The exports were made from EasyEDA Pro on 30 December 2026, after the boards
were ordered. Schematic, board and `design.json` agree: 75 parts and 209
connected pins. The exports have not been compared with the files the
manufacturer received. Account details were removed from the `.epro2` file.
