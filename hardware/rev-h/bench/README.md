# Bench test of the 4G board (Rev H.6)

What was measured on the first board, and the steps to repeat it on the next one. It takes a multimeter, a bench supply with a current limit, a USB-C cable, a SIM and the LTE antenna. No oscilloscope was used, so nothing here says anything about dips, ripple or start-up edges.

**Result, 31 December 2026: the first board passes on 12 V, on USB and on both, with LTE online. It has not been in a car.** The longer plan, with the oscilloscope steps, is in the [design notes](../DESIGN-NOTES.md#bench-plan-for-the-first-board).

The labels in the pictures are Norwegian: *merket* = marked, *umerket* = not marked, *jord* = ground, *inn* = in.

## Results

Firmware of 28 December 2026 with `LEAF_BENCH_MODE true`, `LEAF_LTE_ON_USB true` and CAN writes locked. The board reported to a separate test server over LTE. Voltages are the owner's multimeter readings against TP1 unless the table says otherwise.

| Test | Expected | Measured |
| --- | --- | --- |
| USB alone, 28 December | TP5 3.78–3.99 V, TP4 3.3 V, TP3 0 V | 3.90 V, 3.31 V, 0 V |
| 13.5 V alone | TP3 about 13.2 V, TP5 3.8 V, TP4 3.3 V | 13.2 V, 3.82–3.84 V, 3.31 V |
| Low-voltage cutoff, supply turned down | About 12.0 V on the supply (11.67 V at TP3) | Off at 12.1 V |
| Restart, supply turned up | 12.5–13.0 V on the supply (up to 12.68 V at TP3) | On at 13.0 V, TP5 3.83 V |
| LTE on 12 V alone | Online | Online; NET LED lit |
| The board's own 12 V reading | Same as the meter at TP3 | 13.25–13.37 V against 13.2 V, about 1 % high with `LEAF_ADC_CORRECTION 1.0` |
| USB plugged in with 13.5 V on | TP5 3.8 V | 3.84 V, online |
| USB pulled out, 13.5 V stays | TP5 unchanged | 3.84 V, the same after a minute |
| 13.5 V switched off, USB stays | TP5 3.8–4.0 V, TP3 to 0 V | 3.90 V, TP3 falling towards 0 V (the board read 0.27–0.29 V), online |
| Input current at 13.5 V, online over LTE | 1–2 mA estimated | **6 mA most of the time, up to 9 mA, spikes to 15 mA** |
| CAN pads, no power, five pairs | Over 5 kΩ | All open (OL) |

Notes:

- The cutoff and restart voltages were read on the bench supply. TP3 lies about 0.3 V lower (the input diode), which puts them near 11.8 V and 12.7 V. TP3 itself was not measured at those two moments, and the delays were not timed.
- The current was read on the supply's own display. It cannot show short transmit peaks or a true average. It is higher than the estimate and about the same as the 4–9 mA seen on the Wi-Fi board. 6 mA is about 1 Ah a week from the car's 12 V battery.
- The board restarted when the computer opened the serial port, and was online again after 22 s. Whether plugging in USB restarts it by itself was therefore not seen.
- The CAN check rules out a short. It does not show that the transceiver works.

## Repeating it

Keep the board on something that does not conduct, with the antenna on and no car connected. **Stop if anything smells, gets too hot to touch, or draws the full current limit from the start.**

### 1. USB alone

![Measuring points on USB](points-usb.png)

Measure TP4, TP5 and TP3 against TP1. Then flash the board: see the [firmware instructions](../../../firmware/leaf-heat/README.md).

### 2. 12 V alone

![Measuring points on 12 V](points-12v.png)

1. USB out. Check with the meter that TP1 has no short to TP2, TP3, TP4 or TP5.
2. Set the supply to 13.5 V and 0.3 A with the output off. Plus goes to TP2 and minus to TP1; both are 1 mm holes. J1 pin 9 and pin 3 are the same two points.
3. Switch on. Nothing happens for about 13 s. Then measure TP3, TP5 and TP4.
4. Turn the supply down in steps of 0.05 V with 3 s between them until TP5 drops. If TP3 gets below 11.4 V with the board still on, the battery protection does not work.
5. Turn it up in steps of 0.1 V with 15 s between them until TP5 is back.
6. Set 13.5 V and 0.8 A, wait for the NET LED, and check that the server hears from the board. Read the current after two minutes.

### 3. Both supplies

With 13.5 V on, plug in USB, pull it out again, plug it in, and switch the 13.5 V off. TP5 must stay between 3.8 and 4.0 V when you measure it each time.

### 4. CAN pads, everything unplugged

![Measuring points for CAN](points-can.png)

Meter on ohms. All five pairs must read over 5 kΩ or OL. **A reading near 0 Ω means the board must not go in the car.**

## Not tested

CAN traffic, the car, heat on and off, the change-over between the two supplies seen on an oscilloscope, temperature under load, and current with short peaks included. The first test in the car is with it parked, CAN locked and someone standing by.
