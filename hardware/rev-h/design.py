"""Leafy Rev H (4G) — single source of truth for parts, nets and placement.

Imported by build_rev_h.py (schematic + board), route_rev_h.py and export_rev_h.py.
Nothing here touches KiCad; it is plain data so it can be read and reviewed.

Electrical heritage (see README.md):
- Input protection, battery supervisor, battery divider + ADC isolation, CAN and the
  UART service port keep the Rev G circuit and component values that were proven in
  the car, so thresholds, ADC scale and firmware pin use stay the same.
- New for Rev H: 3.8 V modem rail (LMR36520), 3.3 V LDO, switched modem supply,
  SIM7670G LTE Cat 1 bis modem with nano-SIM and U.FL antenna, 1.8 V level shifter.
- Rev H.1: USB-C programming port (CH343P bridge on UART0 with automatic reset/boot) replaces
  the 3-pin UART header; smaller buttons; solid pad-to-pour connections except on small chip
  parts and through-hole pins; board 3 mm longer.
- Rev H.2: the USB-C port can also power the whole board (4.1 V regulator and a Schottky into the
  3.8 V rail) for setup and flashing without 12 V; board 4 mm longer.
- Rev H.3: fixes from the design review of H.2, no change in function. Low-capacitance SIM protection
  (U11), larger USB OR-ing diode (D9), 10 V modem bulk capacitor (C25), 10 uF regulator output capacitor
  (C46), clamp diode from the 3.8 V rail back to VPWR (D10), pull-down on the modem 1.8 V output (R48),
  wider copper on the 12 V input and on USB power, more ground vias at the USB regulator.
- Rev H.4: fixes from the design review of H.3 (hardware/reviews/2026-12-12).
  * The two supply diodes (D9, D10) are gone. A TPS2116 power multiplexer (U15) beside the buck selects the
    3.8 V rail's source: the buck whenever its output is above about 3.1 V, the USB regulator otherwise.
    The channel that is not selected blocks in both directions, so the buck's output can no longer be held
    above its input and USB is never fed from the car.
  * The multiplexer's status output is mixed into the GPIO3 sense node, so firmware can tell USB power from a
    failing battery (four voltage levels on one ADC pin; no GPIO was free).
  * Buck input capacitors 2 x 4.7 uF, as in TI's 400 kHz examples (was 2 x 2.2 uF).
  * SIM: the protection array U11 sits directly above the socket contacts with the 100 nF capacitor at its
    supply pin. No vias between socket and U11.
  * Board stack-up JLC04161H-7628 written into the board file; no paste on the unfitted antenna parts;
    C29-C31 and D7 moved away from the modem's paste openings.
- Rev H.5: the H.4 board with three catalogue parts exchanged, because JLCPCB did not have enough of them
  for five assembled boards (12 December 2026). No change to the circuit, the copper or the placement:
  * U5 TPS3760A012DYYRQ1, the automotive-qualified version of the same supervisor (same pinout, the same
    electrical and timing tables in TI's two data sheets).
  * D3 SMBJ24CA-E3/52 from Vishay (24 V stand-off, 38.9 V clamp at 15.4 A, 600 W, SMB: as before).
  * C18, C19 KEMET C1206C106K3RACTU, the 25 V part of the same series (was the 16 V part).
- Rev H.6: the H.5 board with four lines of the placement file corrected (12 December 2026). The board itself
  changes only in the revision text. Found in JLCPCB's placement preview of the H.5 files and by comparing
  every line with JLCPCB's own footprints (verify_jlc_placement.py):
  * U11 and J2 were a quarter turn off.
  * J5, J4 and J2 are now placed by the origin of JLCPCB's footprint, which is not KiCad's: J5 sat 1.57 mm,
    J2 0.76 mm and J4 0.35 mm beside its pads.
"""

BOARD_W, BOARD_H = 89.0, 42.0
NAME = 'leafy-4g'
REV = 'H.6'
TITLE = 'Leafy 4G - LTE Leaf climate controller'

FP = 'Leafy:'
R0402, R0603 = FP + 'R_0402_1005Metric', FP + 'R_0603_1608Metric'
C0402, C0603, C0805 = FP + 'C_0402_1005Metric', FP + 'C_0603_1608Metric', FP + 'C_0805_2012Metric'
C1206, C1210 = FP + 'C_1206_3216Metric', FP + 'C_1210_3225Metric'
SOT23 = FP + 'SOT-23'
TP_SMD, TP_THT = FP + 'TestPoint_Pad_D1.5mm', FP + 'TestPoint_THTPad_D2.0mm_Drill1.0mm'
TP_SMALL = FP + 'TestPoint_Pad_D1.0mm'

PARTS = []


def add(ref, sym, value, fp, nets, mpn='', mfr='', lcsc='', dnp=False, bom=True, notes='', kind='basic'):
    PARTS.append(dict(ref=ref, symbol=sym, value=value, footprint=fp,
                      nets={str(k): v for k, v in nets.items()}, mpn=mpn, manufacturer=mfr, lcsc=lcsc,
                      dnp=dnp, bom=bom and not dnp, notes=notes))


def R(ref, value, a, b, fp=R0402, mpn='', mfr='UNI-ROYAL', lcsc='', **kw):
    add(ref, 'Device:R', value, fp, {1: a, 2: b}, mpn, mfr, lcsc, **kw)


def C(ref, value, a, b='GND', fp=C0402, mpn='', mfr='Samsung', lcsc='', **kw):
    add(ref, 'Device:C', value, fp, {1: a, 2: b}, mpn, mfr, lcsc, **kw)


# JLCPCB / LCSC part numbers verified in stock on 2026-11-17 (see exports/jlc-stock-check.json).
P = dict(
    r10k=('0402WGF1002TCE', 'C25744'), r1k=('0402WGF1001TCE', 'C11702'), r100k=('0402WGF1003TCE', 'C25741'),
    r22=('0402WGF220JTCE', 'C25092'), r2k2=('0402WGF2201TCE', 'C25879'), r0=('0402WGF0000TCE', 'C17168'),
    c100n=('CL05B104KO5NNNC', 'C1525'), c1u=('CL05A105KA5NQNC', 'C52923'), c10n=('CL05B103KB5NNNC', 'C15195'),
    c22p=('0402CG220J500NT', 'C1555'), c33p=('0402CG330J500NT', 'C1562'), c10p=('CL05C100JB5NNNC', 'C32949'),
    c10u=('CL10A106KP8NNNC', 'C19702'), c22u=('CL21A226MAQNNNE', 'C45783'),
    r47k=('0402WGF4702TCE', 'C25792'), r470k=('0402WGF4703TCE', 'C25790'),
)

# ----------------------------------------------------------------- 1. vehicle input
add('J1', 'Leafy:DE9_Leaf_Cable', 'NISSAN LEAF CABLE', FP + 'DSUB-9_Male_RightAngle_CONNFLY_DS1037-09M',
    {1: None, 2: 'CAN_L', 3: 'GND', 4: None, 5: None, 6: None, 7: 'CAN_H', 8: None, 9: 'CAR_12V', 'SH': 'GND'},
    'DS1037-09MNAKT74-0CC', 'CONNFLY', 'C75750',
    notes='Male DE-9, right angle, fitted 4-40 jack screws. Same Nissan OVMS cable pinout as Rev G: '
          '9 = +12 V, 3 = GND, 7 = EV-CAN H, 2 = EV-CAN L.')
add('F1', 'Device:Fuse', '1A / 125V', FP + 'Fuse_Littelfuse-NANO2-451_453', {1: 'CAR_12V', 2: 'CAR_FUSED'},
    '0451001.MRL', 'Littelfuse', 'C3099', notes='Same fuse as Rev G.')
add('D1', 'Device:D_Schottky', 'SS210 / 100V 2A', FP + 'D_SMA', {1: 'VPWR', 2: 'CAR_FUSED'},
    'SS210', 'MDD', 'C14996', notes='Reverse-polarity blocking. Thresholds are defined after this diode, as in Rev G.')
add('D3', 'Device:D_TVS', 'SMBJ24CA', FP + 'D_SMB', {1: 'VPWR', 2: 'GND'}, 'SMBJ24CA-E3/52', 'Vishay', 'C425875',
    notes='Rev H.5: Vishay instead of Littelfuse (C83268, out of stock). Same ratings: 24 V stand-off, '
          '26.7-29.5 V breakdown, 38.9 V clamp at 15.4 A, 600 W.')
add('C15', 'Device:C_Polarized', '47uF / 63V', FP + 'CP_Elec_6.3x7.7', {1: 'BULK_DAMPED', 2: 'GND'},
    'RVT63V47M6X8', 'jieerrui', 'C47023121', notes='Damped bulk capacitor, SMD replacement for the Rev G radial part.')
R('R21', '1R / 1.5W', 'VPWR', 'BULK_DAMPED', FP + 'R_2512_6332Metric', 'CRCW25121R00FKEGHP', 'Vishay', 'C844448',
  notes='Pulse-rated damping resistor in the bulk-capacitor branch only (same part as Rev G).')

# ----------------------------------------------------------------- 2. battery supervisor (unchanged values)
add('U5', 'Leafy:TPS3760A012DYYR', 'TPS3760A012DYYRQ1', FP + 'TI_DYY0014A',
    {1: 'VPWR', 2: None, 3: 'UV_SENSE', 4: None, 5: None, 6: 'BUCK_EN', 7: None, 8: 'GND', 9: 'UV_CTR',
     10: 'UV_CTS', 11: None, 12: None, 13: 'GND', 14: None},
    'TPS3760A012DYYRQ1', 'Texas Instruments', 'C5218886',
    notes='Independent low-battery cutoff. Nominal 11.67 V off / 12.68 V on at VPWR, 1.27 s / 12.7 s delays. '
          'Rev H.5: the automotive-qualified version (was TPS3760A012DYYR, C5218894, out of stock); same pinout '
          'and the same electrical and timing tables in TI data sheets SBVS420 and SBVS419.')
R('R22', '680k / 0.1%', 'VPWR', 'UV_SENSE', R0603, 'RT0603BRD07680KL', 'YAGEO', 'C326722')
R('R23', '47k / 0.1%', 'UV_SENSE', 'GND', R0603, 'RT0603BRD0747KL', 'YAGEO', 'C326725')
R('R24', '10M / 1%', 'BUCK_EN', 'UV_SENSE', R0603, '0603WAF1005T5E', lcsc='C7250')
R('R25', '470k / 1%', 'VPWR', 'BUCK_EN', R0603, '0603WAF4703T5E', lcsc='C23178')
C('C16', '220nF / 100V', 'VPWR', fp=C0805, mpn='CC0805KKX7R0BB224', mfr='YAGEO', lcsc='C513710')
C('C17', '100nF', 'UV_SENSE', mpn=P['c100n'][0], lcsc=P['c100n'][1])
C('C18', '10uF / 25V X7R', 'UV_CTS', fp=C1206, mpn='C1206C106K3RACTU', mfr='KEMET', lcsc='C2168111',
  notes='Sense delay capacitor. Rev H.5: the 25 V part of the KEMET series used since Rev G (the 16 V part, '
        'C2174822, was short). KEMET gives both the same insulation resistance limit: 10 megohm at 10 uF.')
C('C19', '10uF / 25V X7R', 'UV_CTR', fp=C1206, mpn='C1206C106K3RACTU', mfr='KEMET', lcsc='C2168111',
  notes='Recovery delay capacitor. Rev H.5: the 25 V part of the KEMET series used since Rev G (the 16 V part, '
        'C2174822, was short). KEMET gives both the same insulation resistance limit: 10 megohm at 10 uF.')

# ----------------------------------------------------------------- 3. 3.8 V buck
add('U1', 'Leafy:LMR36520ADDAR', 'LMR36520ADDAR', FP + 'Texas_HSOIC-8-1EP_3.9x4.9mm_P1.27mm_EP2.4x3.1mm_NoVias',
    {1: 'GND', 2: 'VPWR', 3: 'BUCK_EN', 4: None, 5: 'BUCK_FB', 6: 'BUCK_VCC', 7: 'BUCK_BOOT', 8: 'BUCK_SW', 9: 'GND'},
    'LMR36520ADDAR', 'Texas Instruments', 'C2879422',
    notes='65 V, 2 A, 400 kHz buck; pin-compatible big brother of the Rev G LMR36510. Output 3.80 V.')
# Rev H.4: 2 x 4.7 uF / 50 V X7R, the input capacitance of TI's 400 kHz design examples (data sheet table 8-1:
# 2 x 4.7 uF + 220 nF). H.3 had 2 x 2.2 uF / 100 V, about 3.4 uF effective at 14 V. These keep about 3.5 uF
# each at 14 V. 50 V is enough: the TVS D3 clamps VPWR below 39 V. The damper C15/R21 still holds more than
# four times the ceramic capacitance, which is what damps the cable ringing.
C('C1', '4.7uF / 50V', 'VPWR', fp=C1210, mpn='GRM32ER71H475KA88L', mfr='Murata', lcsc='C86052')
C('C21', '4.7uF / 50V', 'VPWR', fp=C1210, mpn='GRM32ER71H475KA88L', mfr='Murata', lcsc='C86052')
C('C2', '220nF / 100V', 'VPWR', fp=C0805, mpn='CC0805KKX7R0BB224', mfr='YAGEO', lcsc='C513710')
C('C3', '1uF', 'BUCK_VCC', mpn=P['c1u'][0], lcsc=P['c1u'][1])
C('C4', '100nF', 'BUCK_BOOT', 'BUCK_SW', mpn=P['c100n'][0], lcsc=P['c100n'][1])
add('L1', 'Device:L', '10uH / 4.6A sat', FP + 'L_Bourns_SRN6045TA', {1: 'BUCK_SW', 2: 'BUCK_OUT'},
    'SRN6045TA-100M', 'Bourns', 'C2046332')
for ref in ('C5', 'C6', 'C7'):
    C(ref, '22uF / 25V', 'BUCK_OUT', fp=C0805, mpn=P['c22u'][0], lcsc=P['c22u'][1])
R('R1', '100k / 1%', 'BUCK_OUT', 'BUCK_FB', mpn=P['r100k'][0], lcsc=P['r100k'][1])
R('R2', '35.7k / 1%', 'BUCK_FB', 'GND', R0603, '0603WAF3572T5E', lcsc='C23027',
  notes='Sets 1.0 V x (1 + 100k / 35.7k) = 3.80 V.')

# ----------------------------------------------------------------- 3b. supply multiplexer (Rev H.4)
# BUCK_OUT is the regulator's own output: inductor, output capacitors and the feedback divider stay on it.
# U15 connects either BUCK_OUT or the USB regulator (USB_REG) to the 3.8 V rail that feeds the 3.3 V
# regulator and the modem switch. Priority mode (TPS2116 data sheet 8.3.1): MODE tied to VIN1, PR1 on a
# divider from VIN1. While PR1 is above its 1.0 V reference (BUCK_OUT above 3.13 V nominal, 2.84-3.42 V with
# tolerances) VIN1 is used, otherwise VIN2. The channel that is off blocks in both directions (0.15 uA at
# 105 C), so:
# - on USB alone nothing flows back into the buck's output (H.3 clamped that with D10; TI: the output of the
#   LMR36520 must not exceed its input), and
# - with the car connected nothing flows into the USB regulator or out of the USB socket (was D9).
# ST is an open-drain output: off (pulled high by R51) while the car supplies the rail, low on USB.
add('U15', 'Leafy:TPS2116DRLR', 'TPS2116DRLR', FP + 'SOT-583-8',
    {1: 'GND', 2: '3V8', 3: 'BUCK_OUT', 4: 'MUX_PR1', 5: 'BUCK_OUT', 6: 'USB_REG', 7: '3V8', 8: 'MUX_ST'},
    'TPS2116DRLR', 'Texas Instruments', 'C3235557',
    notes='1.6-5.5 V, 2.5 A power multiplexer, 40 mOhm, 1.3 uA. Car supply first, USB only without it.')
R('R49', '100k', 'BUCK_OUT', 'MUX_PR1', mpn=P['r100k'][0], lcsc=P['r100k'][1])
R('R50', '47k', 'MUX_PR1', 'GND', mpn=P['r47k'][0], lcsc=P['r47k'][1],
  notes='With R49: the buck is used while its output is above 1.0 V x (1 + 100k / 47k) = 3.13 V.')
C('C48', '1uF', 'USB_REG', mpn=P['c1u'][0], lcsc=P['c1u'][1], notes='Input capacitor at VIN2: USB_REG arrives on a 45 mm track.')
C('C49', '10uF / 10V', '3V8', fp=C0603, mpn=P['c10u'][0], lcsc=P['c10u'][1],
  notes='Holds the rail through the 8 us break-before-make switchover while the modem switch is off.')
R('R51', '10k', '3V3', 'MUX_ST', mpn=P['r10k'][0], lcsc=P['r10k'][1], notes='Pull-up for the open-drain status output.')

# ----------------------------------------------------------------- 4. 3.3 V LDO and modem supply switch
add('U7', 'Leafy:TLV75733PDBVR', 'TLV75733PDBVR', FP + 'SOT-23-5',
    {1: '3V8', 2: 'GND', 3: '3V8', 4: None, 5: '3V3'}, 'TLV75733PDBVR', 'Texas Instruments', 'C485517',
    notes='1 A LDO, about 25 uA quiescent. Keeps the MCU rail clean while the modem transmits.')
C('C22', '1uF', '3V8', mpn=P['c1u'][0], lcsc=P['c1u'][1])
C('C23', '10uF / 10V', '3V3', fp=C0603, mpn=P['c10u'][0], lcsc=P['c10u'][1])
add('U10', 'Leafy:TPS22918DBVR', 'TPS22918DBVR', FP + 'SOT-23-6',
    {1: '3V8', 2: 'GND', 3: 'MODEM_PWR_EN', 4: 'SW_CT', 5: 'VBAT_MODEM', 6: 'VBAT_MODEM'},
    'TPS22918DBVR', 'Texas Instruments', 'C131941',
    notes='Hard power cycle for the modem. 4.7 nF on CT gives about 10 ms rise (inrush about 60 mA); '
          'QOD tied to the output discharges the rail when off.')
C('C24', '4.7nF', 'SW_CT', mpn='0402B472K500NT', mfr='FH', lcsc='C1538')
C('C42', '1uF', '3V8', mpn=P['c1u'][0], lcsc=P['c1u'][1], notes='Local input capacitor for U10.')
R('R27', '100k', '3V3', 'MODEM_PWR_EN', mpn=P['r100k'][0], lcsc=P['r100k'][1],
  notes='Default on: an MCU reset does not cut modem power.')

# ----------------------------------------------------------------- 5. MCU
add('U2', 'Leafy:ESP32-C3-MINI-1U', 'ESP32-C3-MINI-1U-H4', FP + 'ESP32-C3-MINI-1U',
    {**{n: 'GND' for n in [1, 2, 11, 14] + list(range(36, 54))}, 3: '3V3',
     **{n: None for n in (4, 7, 9, 10, 15, 17, 24, 25, 28, 29, 32, 33, 34, 35)},
     5: 'MODEM_DTR_3V3', 6: 'MODEM_ON_SENSE', 8: 'ESP_EN', 12: 'BAT_SENSE', 13: 'CAN_STB', 16: 'MODEM_RX_3V3',
     18: 'CAN_TX', 19: 'CAN_RX', 20: 'MODEM_TX_3V3', 21: 'STATUS_LED', 22: 'MODEM_RI_3V3', 23: 'BOOT_IO9',
     26: 'MODEM_PWRKEY', 27: 'MODEM_PWR_EN', 30: 'UART_RX', 31: 'UART_TX'},
    'ESP32-C3-MINI-1U-H4', 'Espressif', 'C3013922',
    notes='Same ESP32-C3 as Rev G in the smaller MINI-1U module (105 C grade). CAN, ADC, LED, BOOT and UART0 '
          'keep their Rev G GPIO numbers. Wi-Fi/BLE stay available through the module U.FL if ever wanted.')
R('R3', '10k', '3V3', 'ESP_EN', mpn=P['r10k'][0], lcsc=P['r10k'][1])
C('C8', '1uF', 'ESP_EN', mpn=P['c1u'][0], lcsc=P['c1u'][1])
C('C9', '10uF / 10V', '3V3', fp=C0603, mpn=P['c10u'][0], lcsc=P['c10u'][1])
C('C10', '100nF', '3V3', mpn=P['c100n'][0], lcsc=P['c100n'][1])
R('R4', '10k', '3V3', 'MODEM_DTR_3V3', mpn=P['r10k'][0], lcsc=P['r10k'][1], notes='GPIO2 strap pull-up.')
R('R5', '10k', '3V3', 'MODEM_RI_3V3', mpn=P['r10k'][0], lcsc=P['r10k'][1], notes='GPIO8 strap pull-up.')
R('R6', '10k', '3V3', 'BOOT_IO9', mpn=P['r10k'][0], lcsc=P['r10k'][1], notes='GPIO9 strap pull-up.')
add('SW1', 'Switch:SW_Push', 'RESET', FP + 'SW_SPST_B3U-1000P', {1: 'ESP_EN', 2: 'GND'},
    'B3U-1000P', 'Omron', 'C231329', notes='Small 3 x 2.5 mm button. Rarely needed: USB-C resets the MCU by itself.')
add('SW2', 'Switch:SW_Push', 'BOOT', FP + 'SW_SPST_B3U-1000P', {1: 'BOOT_IO9', 2: 'GND'},
    'B3U-1000P', 'Omron', 'C231329')
R('R9', '1k', 'STATUS_LED', 'LED_A', mpn=P['r1k'][0], lcsc=P['r1k'][1])
add('D6', 'Device:LED', 'RED / status', FP + 'LED_0603_1608Metric', {1: 'GND', 2: 'LED_A'},
    'KT-0603R', 'KENTO', 'C2286', notes='GPIO7 high lights the LED, as in Rev G.')

# ----------------------------------------------------------------- 6. USB-C programming port (Rev H.1)
# A USB-to-UART bridge on UART0 replaces the 3-pin header and the FTDI cable. The bridge core is powered
# from the USB cable; only its I/O ring sits on the board's 3.3 V (about 2 uA when unplugged).
# DTR/RTS reset the MCU and select download mode, so no button presses.
# Rev H.2: USB also powers the board. See "6b. USB power" below.
add('J5', 'Leafy:USB_C', 'USB-C / PROGRAM', FP + 'USB_C_Receptacle_HRO_TYPE-C-31-M-12',
    {**{n: 'GND' for n in ('A1', 'A12', 'B1', 'B12', 'SH')}, **{n: 'USB_VBUS' for n in ('A4', 'A9', 'B4', 'B9')},
     'A5': 'USB_CC1', 'B5': 'USB_CC2', 'A6': 'USB_DP', 'B6': 'USB_DP', 'A7': 'USB_DM', 'B7': 'USB_DM',
     'A8': None, 'B8': None},
    'TYPE-C-31-M-12', 'Korean Hroparts', 'C165948',
    notes='USB 2.0 Type-C receptacle: serial port and bench power.')
R('R40', '5.1k', 'USB_CC1', 'GND', mpn='0402WGF5101TCE', lcsc='C25905')
R('R41', '5.1k', 'USB_CC2', 'GND', mpn='0402WGF5101TCE', lcsc='C25905')
add('U4', 'Leafy:USB_ESD', 'USBLC6-2SC6', FP + 'SOT-23-6',
    {1: None, 2: 'GND', 3: None, 4: 'USB_DM', 5: 'USB_VBUS', 6: 'USB_DP'},
    'USBLC6-2SC6', 'STMicroelectronics', 'C7519',
    notes='Pins 1/6 and 3/4 are the same line inside the part; only 6 and 4 are wired, which leaves room '
          'for the VBUS track under the body.')
add('U12', 'Leafy:CH343P', 'CH343P', FP + 'QFN-16-1EP_3x3mm_P0.5mm_EP1.75x1.75mm',
    {1: '3V3', 2: 'GND', 3: 'USB_VBUS', 4: 'PROG_TXD', 5: 'UART_TX', 6: 'USB_V3', 7: 'USB_DP', 8: 'USB_DM',
     9: 'USB_VBUS', 10: None, 11: None, 12: 'PROG_DTR', 13: 'PROG_RTS', 14: None, 15: None, 16: None, 17: 'GND'},
    'CH343P', 'WCH', 'C2846043',
    notes='USB to UART, -40 to 85 C. Core from VBUS, I/O from the board 3.3 V with back-feed protection: '
          'no load on the car battery beyond about 2 uA when the cable is unplugged.')
C('C14', '1uF', 'USB_VBUS', mpn=P['c1u'][0], lcsc=P['c1u'][1])
C('C43', '100nF', 'USB_V3', mpn=P['c100n'][0], lcsc=P['c100n'][1])
C('C44', '100nF', '3V3', mpn=P['c100n'][0], lcsc=P['c100n'][1])
R('R19', '1k', 'PROG_TXD', 'UART_RX', mpn=P['r1k'][0], lcsc=P['r1k'][1],
  notes='Lets an external adapter on the TP17/TP18 pads override the bridge.')
R('R20', '10k', '3V3', 'UART_RX', mpn=P['r10k'][0], lcsc=P['r10k'][1])
add('Q3', 'Leafy:UMH3N', 'UMH3N', FP + 'SOT-363_SC-70-6',
    {1: 'PROG_RTS', 2: 'PROG_DTR', 3: 'BOOT_IO9', 4: 'PROG_DTR', 5: 'PROG_RTS', 6: 'ESP_EN'},
    'UMH3N', 'Changjing', 'C62892',
    notes='Standard ESP auto-program pair: DTR and RTS pull EN and GPIO9 low only when they differ.')
R('R42', '100k', '3V3', 'PROG_DTR', mpn=P['r100k'][0], lcsc=P['r100k'][1], notes='Keeps Q3 off while the bridge is unpowered.')
R('R43', '100k', '3V3', 'PROG_RTS', mpn=P['r100k'][0], lcsc=P['r100k'][1], notes='Keeps Q3 off while the bridge is unpowered.')

# ----------------------------------------------------------------- 6b. USB power (Rev H.2, changed in H.4)
# VBUS -> 3.88 V regulator U14 -> multiplexer U15 (section 3b) -> the 3.8 V rail, so MCU and modem can run
# from USB alone. The multiplexer uses USB only while the buck is off.
# - U14 was set to 4.11 V to make up for the diode D9. Without the diode that would put up to 4.22 V on the
#   modem (limit 4.2 V), so it is 3.88 V now: 3.78-3.99 V over tolerance. At a 1 A modem peak about 0.2 V is
#   lost in the track, the multiplexer and the modem switch, which leaves at least 3.6 V (modem: 3.4-4.2 V).
# - A USB 2.0 port only has to deliver 0.5 A. The modem can draw more in a transmit burst, so firmware starts
#   LTE on USB power only when told to (bench option); see firmware/leaf-heat/README.md.
# - R46/C47 damp the ringing when a live cable is plugged in.
add('U14', 'Leafy:TLV75901', 'TLV75901PDRVR', FP + 'WSON-6-1EP_2x2mm_P0.65mm_EP1x1.6mm',
    {1: 'USB_REG', 2: 'USB_FB', 3: 'GND', 4: 'USB_VBUS', 5: None, 6: 'USB_VBUS', 7: 'GND'},
    'TLV75901PDRVR', 'Texas Instruments', 'C544759',
    notes='1 A adjustable LDO, 0.55 V reference: 0.55 x (1 + 30.9k/5.1k) = 3.88 V.')
R('R44', '30.9k', 'USB_REG', 'USB_FB', mpn='0402WGF3092TCE', lcsc='C270615')
R('R45', '5.1k', 'USB_FB', 'GND', mpn='0402WGF5101TCE', lcsc='C25905')
C('C45', '1uF', 'USB_VBUS', mpn=P['c1u'][0], lcsc=P['c1u'][1], notes='Input capacitor for U14.')
C('C46', '10uF / 10V', 'USB_REG', fp=C0603, mpn=P['c10u'][0], lcsc=P['c10u'][1],
  notes='Output capacitor for U14. 10 uF so that at least 0.47 uF is left with bias, tolerance and cold.')
R('R46', '1R', 'USB_VBUS', 'USB_DAMP', mpn='0402WGF100KTCE', lcsc='C25086')
C('C47', '10uF', 'USB_DAMP', fp=C0603, mpn=P['c10u'][0], lcsc=P['c10u'][1], notes='With R46: hot-plug damper on VBUS.')
R('R47', '1k', 'USB_VBUS', 'GND', mpn=P['r1k'][0], lcsc=P['r1k'][1],
  notes='Bleed: holds VBUS at 0 V when no cable is plugged in, so the bridge chip is never half powered.')

# ----------------------------------------------------------------- 7. battery sense (unchanged values)
R('R7', '1M / 1%', 'VPWR', 'BAT_DIV', R0603, '0603WAF1004T5E', lcsc='C22935')
R('R8', '47k / 1%', 'BAT_DIV', 'GND', R0603, '0603WAF4702T5E', lcsc='C25819')
C('C11', '100nF', 'BAT_DIV', mpn=P['c100n'][0], lcsc=P['c100n'][1])
add('U6', 'Leafy:TMUX1511PWR', 'TMUX1511PWR', FP + 'TSSOP-14_4.4x5mm_P0.65mm',
    {1: '3V3', 2: 'BAT_DIV', 3: 'BAT_SENSE', **{n: 'GND' for n in range(4, 14)}, 14: '3V3'},
    'TMUX1511PWR', 'Texas Instruments', 'C2866750',
    notes='Disconnects the live divider from the unpowered ADC pin. ADC scale stays 32.2766.')
R('R26', '100k / 1%', 'BAT_SENSE', 'GND', R0603, '0603WAF1003T5E', lcsc='C25803')
C('C20', '100nF', '3V3', mpn=P['c100n'][0], lcsc=P['c100n'][1])

# ----------------------------------------------------------------- 8. CAN
add('U3', 'Leafy:TCAN3414DR', 'TCAN3414DR', FP + 'SOIC-8_3.9x4.9mm_P1.27mm',
    {1: 'CAN_TX', 2: 'GND', 3: '3V3', 4: 'CAN_RX', 5: 'GND', 6: 'CAN_L', 7: 'CAN_H', 8: 'CAN_STB'},
    'TCAN3414DR', 'Texas Instruments', 'C22396693',
    notes='Catalog version of the Rev G TCAN3404-Q1: same pinout, SHDN (pin 5) grounded, STB high = standby. '
          'TCAN3404DRQ1 (C34021147) drops in when it is in stock.')
R('R10', '10k', '3V3', 'CAN_STB', mpn=P['r10k'][0], lcsc=P['r10k'][1], notes='Holds the transceiver in standby during reset.')
C('C12', '100nF', '3V3', mpn=P['c100n'][0], lcsc=P['c100n'][1])
C('C13', '1uF', '3V3', mpn=P['c1u'][0], lcsc=P['c1u'][1])
add('D4', 'Leafy:PESD2CAN', 'PESD2CAN', SOT23, {1: 'CAN_L', 2: 'CAN_H', 3: 'GND'},
    'PESD2CAN,215', 'Nexperia', 'C75176')

# ----------------------------------------------------------------- 9. LTE modem
MODEM_GND = [2, 17, 18, 29, 39, 45, 46, 54, 58, 59, 61, 62, 63, 64, 65] + list(range(69, 90)) + [91, 92, 94]
MODEM_USED = {1: 'M_PWRKEY', 3: 'M_DTR', 4: 'M_RI', 6: 'M_USB_BOOT', 9: 'M_TXD', 10: 'M_RXD', 15: 'MODEM_1V8',
              16: 'M_RESET', 23: 'M_DBG_TX', 24: 'M_VBUS', 27: 'M_USB_DP', 28: 'M_USB_DN', 30: 'SIM_VDD',
              31: 'SIM_DATA', 32: 'SIM_CLK', 33: 'SIM_RST', 52: 'M_NETLIGHT', 55: 'VBAT_MODEM',
              56: 'VBAT_MODEM', 57: 'VBAT_MODEM', 60: 'ANT_A', 66: 'M_STATUS'}
MODEM_NC = [n for n in range(1, 125) if n not in MODEM_GND and n not in MODEM_USED]
add('U8', 'Leafy:SIM7670G', 'SIM7670G-LNGV', FP + 'SIMCom_SIM7670G_LCC-80_LGA-44_24x24mm',
    {**{n: 'GND' for n in MODEM_GND}, **MODEM_USED, **{n: None for n in MODEM_NC}},
    'SIM7670G-LNGV', 'SIMCom', 'C45935408',
    notes='LTE Cat 1 bis, LTE only, global bands including B1/B3/B7/B8/B20/B28 used in Norway. '
          '0.48 mA typical sleep at 1.28 s DRX, 746 mA peak. Footprint is shared with the A7670 family.')
add('C25', 'Device:C_Polarized', '100uF / 10V', FP + 'CP_EIA-3528-21_Kemet-B', {1: 'VBAT_MODEM', 2: 'GND'},
    'TAJB107M010RNJ', 'Kyocera AVX', 'C7196',
    notes='10 V part on a 3.8 V rail (maker asks for 50 % derating on low-impedance rails). Same case B as before.')
C('C26', '22uF / 25V', 'VBAT_MODEM', fp=C0805, mpn=P['c22u'][0], lcsc=P['c22u'][1])
C('C27', '22uF / 25V', 'VBAT_MODEM', fp=C0805, mpn=P['c22u'][0], lcsc=P['c22u'][1])
C('C28', '1uF', 'VBAT_MODEM', mpn=P['c1u'][0], lcsc=P['c1u'][1])
C('C29', '100nF', 'VBAT_MODEM', mpn=P['c100n'][0], lcsc=P['c100n'][1])
C('C30', '33pF', 'VBAT_MODEM', mpn=P['c33p'][0], mfr='FH', lcsc=P['c33p'][1])
C('C31', '10pF', 'VBAT_MODEM', mpn=P['c10p'][0], lcsc=P['c10p'][1])
add('D7', 'Device:D_Zener', 'ESD56301D05 / 5V TVS', FP + 'D_DFN1610-2L', {1: 'VBAT_MODEM', 2: 'GND'},
    'ESD56301D05-2/TR', 'WILLSEMI', 'C2939837', notes='VBAT surge clamp recommended by SIMCom; 1 uA leakage.')
C('C32', '1uF', 'MODEM_1V8', mpn=P['c1u'][0], lcsc=P['c1u'][1])
add('Q1', 'Transistor_BJT:DTC143Z', 'MMUN2233L / 4.7k+47k', SOT23, {1: 'MODEM_PWRKEY', 2: 'GND', 3: 'M_PWRKEY_Q'},
    'MMUN2233LT1G', 'onsemi', 'C86932',
    notes='Pre-biased NPN: GPIO18 high pulls PWRKEY low. Its internal 4.7k + 47k keep it off while GPIO18 floats in reset.')
R('R30', '1k', 'M_PWRKEY_Q', 'M_PWRKEY', mpn=P['r1k'][0], lcsc=P['r1k'][1])
add('Q2', 'Transistor_BJT:DTC143Z', 'MMUN2233L / 4.7k+47k', SOT23, {1: 'M_NETLIGHT', 2: 'GND', 3: 'NET_LED_K'},
    'MMUN2233LT1G', 'onsemi', 'C86932')
R('R33', '1k', 'VBAT_MODEM', 'NET_LED_A', mpn=P['r1k'][0], lcsc=P['r1k'][1])
add('D8', 'Device:LED', 'WHITE / network', FP + 'LED_0603_1608Metric', {1: 'NET_LED_K', 2: 'NET_LED_A'},
    'KT-0603W', 'KENTO', 'C2290', notes='On = searching, 200 ms blink = registered, off = sleep or off.')
R('R34', '100k', 'MODEM_1V8', 'MODEM_ON_SENSE', mpn=P['r100k'][0], lcsc=P['r100k'][1],
  notes='Modem part of the GPIO3 / ADC1_CH3 sense node.')
C('C33', '10nF', 'MODEM_ON_SENSE', mpn=P['c10n'][0], lcsc=P['c10n'][1])
# Rev H.4: the supply source is mixed into the same ADC node (no GPIO was free). Nominal levels at GPIO3:
#   0.00 V  USB supply, modem off        0.62 V  car supply, modem off
#   1.48 V  USB supply, modem on         2.06 V  car supply, modem on
# (R51 10k to 3.3 V and R52 470k from the status output; R34 100k from the modem's 1.8 V; R48 10k to ground.)
R('R52', '470k', 'MUX_ST', 'MODEM_ON_SENSE', mpn=P['r470k'][0], lcsc=P['r470k'][1],
  notes='Supply-source part of the GPIO3 sense node: adds about 0.6 V while the car supplies the board.')

# ----------------------------------------------------------------- 10. 1.8 V <-> 3.3 V level shifter
add('U9', 'Leafy:TXS0104EPWR', 'TXS0104EPWR', FP + 'TSSOP-14_4.4x5mm_P0.65mm',
    {1: 'MODEM_1V8', 2: 'M_RXD', 3: 'M_TXD', 4: 'M_DTR', 5: 'M_RI', 6: None, 7: 'GND', 8: 'MODEM_1V8', 9: None,
     10: 'MODEM_RI_3V3', 11: 'MODEM_DTR_3V3', 12: 'MODEM_RX_3V3', 13: 'MODEM_TX_3V3', 14: '3V3'},
    'TXS0104EPWR', 'Texas Instruments', 'C44955',
    notes='Powered from the modem 1.8 V output, so every line is high-impedance while the modem is off.')
C('C34', '100nF', 'MODEM_1V8', mpn=P['c100n'][0], lcsc=P['c100n'][1])
R('R48', '10k', 'MODEM_1V8', 'GND', mpn=P['r10k'][0], lcsc=P['r10k'][1],
  notes='Holds the modem 1.8 V output (U9 supply and enable, GPIO3 sense) at 0 V while the modem is off. '
        '10k since H.4: the 6 uA that R52 feeds into the sense node lifts it by 0.06 V only. Costs 0.18 mA while the modem is on.')
C('C35', '100nF', '3V3', mpn=P['c100n'][0], lcsc=P['c100n'][1])

# ----------------------------------------------------------------- 11. SIM
add('J4', 'Leafy:NanoSIM', 'NANO SIM', FP + 'nanoSIM_GCT_SIM8060-6-1-14-00',
    {1: 'SIM_VDD', 2: 'SIM_RST_C', 3: 'SIM_CLK_C', 5: 'GND', 6: None, 7: 'SIM_DATA_C', 'SW': None, 'SH': 'GND'},
    'SIM8060-6-1-14-00-A', 'GCT', 'C2943124', notes='Hinged nano-SIM holder. Card detect is not used.')
R('R35', '22R', 'SIM_RST', 'SIM_RST_C', mpn=P['r22'][0], lcsc=P['r22'][1])
R('R36', '22R', 'SIM_CLK', 'SIM_CLK_C', mpn=P['r22'][0], lcsc=P['r22'][1])
R('R37', '22R', 'SIM_DATA', 'SIM_DATA_C', mpn=P['r22'][0], lcsc=P['r22'][1])
C('C36', '100nF', 'SIM_VDD', mpn=P['c100n'][0], lcsc=P['c100n'][1])
C('C37', '22pF', 'SIM_RST_C', mpn=P['c22p'][0], mfr='FH', lcsc=P['c22p'][1])
C('C38', '22pF', 'SIM_CLK_C', mpn=P['c22p'][0], mfr='FH', lcsc=P['c22p'][1])
C('C39', '22pF', 'SIM_DATA_C', mpn=P['c22p'][0], mfr='FH', lcsc=P['c22p'][1])
add('U11', 'Leafy:TPD4E001', 'TPD4E001DCKR', FP + 'SOT-363_SC-70-6',
    {1: 'SIM_CLK_C', 2: 'GND', 3: 'SIM_DATA_C', 4: None, 5: 'SIM_VDD', 6: 'SIM_RST_C'},
    'TPD4E001DCKR', 'Texas Instruments', 'C1973965',
    notes='1.5 pF per line (SIMCom allows at most 15 pF). Rev H.4: turned 180 degrees and placed straight above '
          'the socket contacts, so each line reaches its clamp before anything else: clock on pin 1, data on 3, '
          'reset on 6, ground on 2, SIM supply on the VCC pin 5 with C36 beside it.')

# ----------------------------------------------------------------- 12. LTE antenna
R('R38', '0R', 'ANT_A', 'ANT_B', mpn=P['r0'][0], lcsc=P['r0'][1], notes='Series position of the antenna pi network.')
# Not fitted, and since H.4 without solder paste (footprint C_0402_1005Metric_NoPaste). C41 sits on the
# connector side of the series part R38: the place for a low-capacitance ESD part (0.2 pF class, 0402) if
# the antenna socket ever needs one, or for a shunt matching part after tuning.
C('C40', 'DNP', 'ANT_A', fp=FP + 'C_0402_1005Metric_NoPaste', dnp=True, notes='Antenna matching position, not fitted, no paste.')
C('C41', 'DNP', 'ANT_B', fp=FP + 'C_0402_1005Metric_NoPaste', dnp=True, notes='Antenna matching or ESD position, not fitted, no paste.')
add('J2', 'Connector:Conn_Coaxial', 'LTE ANT / U.FL', FP + 'U.FL_Hirose_U.FL-R-SMT-1_Vertical', {1: 'ANT_B', 2: 'GND'},
    'U.FL-R-SMT-1(80)', 'Hirose', 'C88374')

# ----------------------------------------------------------------- 13. test points, holes, fiducials (no parts)
for ref, net, fp in [('TP1', 'GND', TP_THT), ('TP2', 'CAR_12V', TP_THT), ('TP3', 'VPWR', TP_SMD),
                     ('TP4', '3V3', TP_SMD), ('TP5', '3V8', TP_SMD), ('TP6', 'VBAT_MODEM', TP_SMD),
                     ('TP7', 'CAN_H', TP_SMD), ('TP8', 'CAN_L', TP_SMD), ('TP9', 'M_VBUS', TP_SMALL),
                     ('TP10', 'M_USB_DP', TP_SMALL), ('TP11', 'M_USB_DN', TP_SMALL), ('TP12', 'M_USB_BOOT', TP_SMALL),
                     ('TP13', 'M_RESET', TP_SMALL), ('TP14', 'M_DBG_TX', TP_SMALL), ('TP15', 'M_STATUS', TP_SMALL),
                     ('TP16', 'GND', TP_SMALL), ('TP17', 'UART_RX', TP_SMALL), ('TP18', 'UART_TX', TP_SMALL)]:
    add(ref, 'Connector:TestPoint', net, fp, {1: net}, bom=False)
for ref in ('H1', 'H2'):
    add(ref, 'Mechanical:MountingHole', 'M2.5', FP + 'MountingHole_2.7mm_M2.5', {}, bom=False)
for ref in ('FID1', 'FID2', 'FID3'):
    add(ref, 'Mechanical:Fiducial', 'Fiducial', FP + 'Fiducial_1mm_Mask2mm', {}, bom=False)

BY_REF = {p['ref']: p for p in PARTS}

# ================================================================= custom schematic symbols
# (number or tuple of stacked numbers, name, electrical type)
SYMBOLS = {
    'DE9_Leaf_Cable': dict(ref='J', left=[], right=[
        (9, '+12V', 'passive'), (7, 'CAN_H', 'passive'), (2, 'CAN_L', 'passive'), (3, 'GND', 'passive'),
        ('SH', 'SHELL', 'passive'), ((1, 4, 5, 6, 8), 'NC', 'no_connect')]),
    'TPS3760A012DYYR': dict(ref='U', left=[(1, 'VDD', 'power_in'), (3, 'SENSE', 'input'), (10, 'CTS', 'passive'),
                                           (9, 'CTR', 'passive')],
                            right=[(6, '~{RESET}', 'open_collector'), ((8, 13), 'GND', 'power_in'),
                                   ((2, 4, 5, 7, 11, 12, 14), 'NC', 'no_connect')]),
    'LMR36520ADDAR': dict(ref='U', left=[(2, 'VIN', 'power_in'), (3, 'EN', 'input'), (4, 'PG', 'no_connect'),
                                         ((1, 9), 'PGND', 'power_in')],
                          right=[(7, 'BOOT', 'passive'), (8, 'SW', 'power_out'), (5, 'FB', 'input'),
                                 (6, 'VCC', 'power_out')]),
    'TLV75733PDBVR': dict(ref='U', left=[(1, 'IN', 'power_in'), (3, 'EN', 'input'), (2, 'GND', 'power_in')],
                          right=[(5, 'OUT', 'power_out'), (4, 'NC', 'no_connect')]),
    'TPS22918DBVR': dict(ref='U', left=[(1, 'VIN', 'power_in'), (3, 'ON', 'input'), (4, 'CT', 'passive'),
                                        (2, 'GND', 'power_in')],
                         right=[(6, 'VOUT', 'power_out'), (5, 'QOD', 'passive')]),
    'ESP32-C3-MINI-1U': dict(ref='U', left=[
        (3, '3V3', 'power_in'), (8, 'EN', 'input'), (23, 'IO9 / BOOT', 'bidirectional'),
        (22, 'IO8 / strap', 'bidirectional'), (5, 'IO2 / strap', 'bidirectional'),
        (30, 'RXD0 / IO20', 'bidirectional'), (31, 'TXD0 / IO21', 'bidirectional'),
        ((1, 2, 11, 14) + tuple(range(36, 54)), 'GND', 'power_in'),
        ((4, 7, 9, 10, 15, 17, 24, 25, 28, 29, 32, 33, 34, 35), 'NC', 'no_connect')],
        right=[(12, 'IO0 / ADC1_CH0', 'bidirectional'), (13, 'IO1', 'bidirectional'),
               (6, 'IO3 / ADC1_CH3', 'bidirectional'), (18, 'IO4', 'bidirectional'), (19, 'IO5', 'bidirectional'),
               (20, 'IO6', 'bidirectional'), (21, 'IO7', 'bidirectional'), (16, 'IO10', 'bidirectional'),
               (26, 'IO18', 'bidirectional'), (27, 'IO19', 'bidirectional')]),
    'USB_C': dict(ref='J', left=[], right=[
        (('A4', 'A9', 'B4', 'B9'), 'VBUS', 'passive'), ('A5', 'CC1', 'passive'), ('B5', 'CC2', 'passive'),
        (('A6', 'B6'), 'D+', 'passive'), (('A7', 'B7'), 'D-', 'passive'),
        (('A1', 'A12', 'B1', 'B12'), 'GND', 'passive'), ('SH', 'SHELL', 'passive'),
        (('A8', 'B8'), 'SBU', 'no_connect')]),
    'USB_ESD': dict(ref='U', left=[(1, 'IO1', 'passive'), (3, 'IO2', 'passive'), (2, 'GND', 'passive')],
                    right=[(6, 'IO1', 'passive'), (4, 'IO2', 'passive'), (5, 'VBUS', 'passive')]),
    'CH343P': dict(ref='U', left=[(3, 'VDD5', 'power_in'), (9, 'VBUS', 'input'), (7, 'UD+', 'bidirectional'),
                                  (8, 'UD-', 'bidirectional'), (6, 'V3', 'power_out'), ((2, 17), 'GND', 'power_in')],
                   right=[(1, 'VIO', 'power_in'), (4, 'TXD', 'output'), (5, 'RXD', 'input'), (12, 'DTR', 'output'),
                          (13, 'RTS', 'output'), ((10, 11, 14, 15, 16), 'ACT DCD DSR CTS RI', 'no_connect')]),
    'TLV75901': dict(ref='U', left=[(6, 'IN', 'power_in'), (4, 'EN', 'input'), ((3, 7), 'GND', 'power_in')],
                     right=[(1, 'OUT', 'power_out'), (2, 'FB', 'input'), (5, 'DNC', 'no_connect')]),
    'UMH3N': dict(ref='Q', left=[(2, 'B1', 'input'), (5, 'B2', 'input')],
                  right=[(6, 'C1', 'passive'), (1, 'E1', 'passive'), (3, 'C2', 'passive'), (4, 'E2', 'passive')]),
    'TMUX1511PWR': dict(ref='U', left=[(14, 'VDD', 'power_in'), (1, 'SEL1', 'input'), (2, 'S1', 'passive'),
                                       ((7,), 'GND', 'power_in')],
                        right=[(3, 'D1', 'passive'),
                               ((4, 5, 6, 8, 9, 10, 11, 12, 13), 'SEL2-4 / S2-4 / D2-4', 'passive')]),
    'TCAN3414DR': dict(ref='U', left=[(3, 'VCC', 'power_in'), (1, 'TXD', 'input'), (4, 'RXD', 'output'),
                                      (8, 'STB', 'input'), (5, 'SHDN', 'input'), (2, 'GND', 'power_in')],
                       right=[(7, 'CANH', 'bidirectional'), (6, 'CANL', 'bidirectional')]),
    'PESD2CAN': dict(ref='D', left=[(1, 'IO1', 'passive'), (2, 'IO2', 'passive')], right=[(3, 'GND', 'passive')]),
    'SIM7670G': dict(ref='U', left=[
        (1, 'PWRKEY', 'input'), (16, 'RESET', 'input'), (10, 'MAIN_UART_RXD', 'input'),
        (9, 'MAIN_UART_TXD', 'output'), (3, 'MAIN_UART_DTR', 'input'), (4, 'MAIN_UART_RI', 'output'),
        (15, 'VDD_EXT 1V8', 'power_out'), (66, 'STATUS', 'output'), (52, 'NETLIGHT', 'output'),
        (6, 'USB_BOOT', 'input'), (24, 'VBUS', 'passive'), (27, 'USB_DP', 'bidirectional'),
        (28, 'USB_DN', 'bidirectional'), (23, 'DEBUG_UART_TX', 'output')],
        right=[((55, 56, 57), 'VBAT', 'power_in'), (60, 'RF_ANT', 'passive'), (30, 'SIM_VDD', 'power_out'),
               (33, 'SIM_RST', 'output'), (32, 'SIM_CLK', 'output'), (31, 'SIM_DATA', 'bidirectional'),
               (tuple(MODEM_GND), 'GND', 'power_in'), (tuple(MODEM_NC), 'NC / unused', 'no_connect')]),
    'TXS0104EPWR': dict(ref='U', left=[(1, 'VCCA', 'power_in'), (8, 'OE', 'input'), (2, 'A1', 'bidirectional'),
                                       (3, 'A2', 'bidirectional'), (4, 'A3', 'bidirectional'),
                                       (5, 'A4', 'bidirectional'), (7, 'GND', 'power_in')],
                        right=[(14, 'VCCB', 'power_in'), (13, 'B1', 'bidirectional'), (12, 'B2', 'bidirectional'),
                               (11, 'B3', 'bidirectional'), (10, 'B4', 'bidirectional'),
                               ((6, 9), 'NC', 'no_connect')]),
    'NanoSIM': dict(ref='J', left=[(1, 'VCC', 'passive'), (2, 'RST', 'passive'), (3, 'CLK', 'passive'),
                                   (7, 'I/O', 'passive')],
                    right=[(5, 'GND', 'passive'), ('SH', 'SHELL', 'passive'), ((6, 'SW'), 'VPP / DET', 'no_connect')]),
    'TPD4E001': dict(ref='U', left=[(1, 'IO1', 'passive'), (3, 'IO2', 'passive'), (6, 'IO4', 'passive'),
                                    (5, 'VCC', 'passive')],
                     right=[(2, 'GND', 'passive'), (4, 'IO3', 'no_connect')]),
    'TPS2116DRLR': dict(ref='U', left=[(3, 'VIN1', 'power_in'), (6, 'VIN2', 'power_in'), (5, 'MODE', 'input'),
                                       (4, 'PR1', 'input'), (1, 'GND', 'power_in')],
                        right=[((2, 7), 'VOUT', 'power_out'), (8, 'ST', 'open_collector')]),
}

# ================================================================= schematic layout (A2 sheet, mm)
# block: title, (x, y, w, h), items: ref -> (dx, dy, angle)
G = 2.54


def row(refs, x, y, pitch=17.78, angle=0):
    return {r: (x + i * pitch, y, angle) for i, r in enumerate(refs)}


BLOCKS = [
    ('1  VEHICLE INPUT - fuse, reverse blocking, TVS, damped bulk', (15, 30, 175, 95), {
        'J1': (22, 40, 0), 'F1': (56, 22, 90), 'D1': (102, 22, 180), 'D3': (122, 40, 0), 'R21': (142, 40, 0),
        'C15': (142, 66, 0), 'TP1': (22, 76, 0), 'TP2': (62, 40, 0), 'TP3': (160, 40, 0)}),
    ('2  BATTERY SUPERVISOR - cuts the regulator below about 11.7 V, restarts above about 12.7 V', (15, 135, 175, 95), {
        'U5': (88, 42, 0), **row(['R22', 'R23', 'C17'], 22, 40), **row(['C16'], 22, 72),
        **row(['R25', 'R24'], 130, 40, 20.32), **row(['C18', 'C19'], 60, 72)}),
    ('3  3.8 V BUCK AND SUPPLY MULTIPLEXER - car supply first, USB only without it', (15, 240, 175, 95), {
        'U1': (36, 36, 0), **row(['C1', 'C21', 'C2'], 8, 68, 14), 'C4': (64, 20, 0), 'L1': (80, 30, 90),
        'C3': (51, 68, 0), **row(['C5', 'C6', 'C7'], 63, 68, 13), 'R1': (104, 42, 0), 'R2': (104, 66, 0),
        'U15': (140, 34, 0), 'TP5': (166, 22, 0),
        **row(['R49', 'R50', 'C48', 'C49', 'R51'], 120, 68, 11.5)}),
    ('4  3.3 V LDO AND SWITCHED MODEM SUPPLY', (15, 345, 175, 60), {
        'U7': (36, 26, 0), 'C22': (12, 40, 0), 'C23': (62, 40, 0), 'TP4': (76, 26, 0),
        'U10': (116, 28, 0), 'C24': (86, 46, 0), 'R27': (86, 18, 0), 'TP6': (160, 24, 0), 'C42': (142, 44, 0)}),
    ('5  MCU - ESP32-C3-MINI-1U (same GPIO map as Rev G for CAN, ADC, LED, BOOT, UART0)', (200, 30, 190, 116), {
        'U2': (96, 48, 0), **row(['C9', 'C10', 'R3', 'C8'], 14, 30, 15.24), 'SW1': (20, 58, 0),
        **row(['R6', 'R5', 'R4'], 14, 82, 17.78), 'SW2': (20, 100, 0), 'R9': (150, 80, 90), 'D6': (172, 80, 180),
        'H1': (150, 96, 0), 'H2': (160, 96, 0), 'FID1': (170, 96, 0), 'FID2': (176, 96, 0), 'FID3': (182, 96, 0)}),
    ('6  USB-C PORT - CH343P bridge on UART0 with automatic reset; USB can also power the board', (200, 152, 190, 119), {
        'J5': (22, 34, 0), 'U4': (64, 24, 0), 'U12': (118, 30, 0), 'Q3': (168, 26, 0),
        **row(['R40', 'R41', 'C14', 'C43', 'C44', 'R42', 'R43', 'R20'], 44, 62, 17.78), 'R19': (168, 46, 90),
        'TP17': (14, 70, 0), 'TP18': (26, 70, 0),
        'U14': (60, 86, 0),
        **row(['R47', 'R46', 'C47', 'C45', 'C46', 'R44', 'R45'], 44, 103, 17.78)}),
    ('7  12 V SENSE - divider isolated from the unpowered ADC', (200, 277, 190, 56), {
        'R7': (16, 20, 0), 'R8': (16, 42, 0), 'C11': (36, 42, 0), 'U6': (88, 28, 0), 'C20': (58, 42, 0),
        'R26': (150, 38, 0)}),
    ('8  VEHICLE CAN - EV-CAN, 500 kbit/s, no termination', (200, 339, 190, 66), {
        'U3': (70, 36, 0), **row(['C12', 'C13', 'R10'], 14, 28, 15.24), 'D4': (136, 40, 0),
        'TP7': (150, 20, 0), 'TP8': (168, 20, 0)}),
    ('9  LTE MODEM - SIM7670G, PWRKEY, status sense, network LED, service pads', (400, 30, 180, 178), {
        'U8': (104, 50, 0), 'Q1': (22, 36, 0), 'R30': (56, 22, 90),
        'C32': (18, 78, 0), 'R34': (40, 70, 90), 'C33': (62, 78, 0), 'R52': (40, 91, 90),
        **row(['C25', 'C26', 'C27', 'C28', 'C29', 'C30', 'C31'], 14, 112, 15.24), 'D7': (124, 112, 270),
        'Q2': (148, 100, 0), 'R33': (166, 80, 0), 'D8': (166, 100, 270),
        **row(['TP13', 'TP15', 'TP12', 'TP9', 'TP10', 'TP11', 'TP14', 'TP16'], 14, 148, 17.78)}),
    ('10  LEVEL SHIFTER 1.8 V <-> 3.3 V', (400, 214, 180, 52), {
        'U9': (88, 28, 0), 'C34': (30, 30, 0), 'R48': (48, 30, 0), 'C35': (146, 30, 0)}),
    ('11  SIM CARD', (400, 272, 112, 100), {
        'J4': (78, 28, 0), 'R35': (16, 20, 90), 'R36': (16, 32, 90), 'R37': (16, 44, 90), 'U11': (78, 72, 0),
        **row(['C36', 'C37', 'C38', 'C39'], 10, 70, 12.7)}),
    ('12  LTE ANTENNA', (517, 272, 63, 100), {
        'R38': (24, 28, 90), 'C40': (10, 50, 0), 'C41': (38, 50, 0), 'J2': (50, 28, 0)}),
]
# Sub-rows that would overlap get explicit positions.

NOTES = [
    (20, 118, 'J1 pin 9: +12 V  |  pin 3: ground  |  pin 7: EV-CAN high  |  pin 2: EV-CAN low. '
               'Use only the Nissan ZE0 / e-NV200 OVMS cable.\nVPWR is the protected supply after F1 and D1. '
               'All battery thresholds are defined at VPWR, exactly as on Rev G.'),
    (20, 222, 'Circuit and values copied from Rev G (measured there: off at 11.66 V, on at 12.25 V at TP3). '
               'R24/R25 add hysteresis; C18/C19 set 1.27 s / 12.7 s delays.'),
    (20, 327, 'VOUT = 1.0 V x (1 + R1/R2) = 3.80 V. 400 kHz. Modem peak 0.75 A; MCU and CAN add under 0.1 A.\n'
               'Thermal pad of U1 has no vias in the pad. U15 uses BUCK_OUT while it is above 3.13 V (R49/R50), else USB_REG;\n'
               'the unused input is blocked both ways. ST is high on car supply, low on USB (read through R52 at GPIO3).'),
    (20, 398, 'U10 soft-starts the modem rail (about 10 ms) and discharges it when off. '
               'MODEM_PWR_EN is high by default (R27 and the GPIO19 reset state).'),
    (205, 140, 'GPIO map: 0 BAT_SENSE | 1 CAN_STB | 2 MODEM_DTR | 3 MODEM_ON_SENSE | 4 CAN_TX | 5 CAN_RX | 6 MODEM_TX | '
                '7 STATUS_LED\n8 MODEM_RI | 9 BOOT | 10 MODEM_RX | 18 MODEM_PWRKEY | 19 MODEM_PWR_EN | 20 UART_RX | 21 UART_TX. '
                'Only the modem pins are new compared with Rev G.'),
    (205, 266.5, 'USB power: VBUS -> U14 (3.88 V) -> USB_REG -> multiplexer U15 (block 3) -> 3V8. Used only while the buck is off.\n'
                'A USB 2.0 port gives 0.5 A: firmware keeps LTE off on USB power unless told otherwise. '
                'esptool resets through DTR/RTS (Q3).'),
    (205, 329, 'Nominal ADC multiplier unchanged: 32.2766 (R7, R8 in parallel with R26). Calibrate per board.'),
    (205, 398, 'STB is pulled high (standby) during reset. SHDN is tied low. J1 pins 4/5 (second CAN) stay unconnected.'),
    (405, 203, 'PWRKEY: 50 ms low = on, 2.5 s low = off. RESET, USB and debug pins go to bottom-side test pads only.'),
    (405, 261, 'A1 -> modem RXD, A2 <- modem TXD, A3 -> DTR (sleep control), A4 <- RI (wake / URC). '
                'R48 keeps the 1.8 V supply and enable at 0 V when the modem is off.'),
    (405, 196, 'GPIO3 (ADC): 0.00 V USB, modem off | 0.62 V car, modem off | 1.48 V USB, modem on | 2.06 V car, modem on.'),
    (405, 367, 'SIM lines: socket -> U11 (1.5 pF ESD array, C36 at its supply pin) -> 22 pF -> 22R -> modem.'),
    (520, 360, 'C40/C41 not fitted (matching, or a\nlow-capacitance ESD part at C41).\n50 ohm: 0.36 mm on JLC04161H-7628.'),
]

# ================================================================= PCB placement (mm, top-left origin, y down)
# ref -> (x, y, rotation in degrees). All parts are on the top side except bottom-side test pads.
MODEM_DX = 7.0      # the modem block sits this much further right than in H.0: 3 mm for the USB-C port (H.1),
                    # 4 mm more for the USB power parts (H.2)


def _shift(d):
    return {k: (v[0] + MODEM_DX, *v[1:]) for k, v in d.items()}


POS = {
    # connector edge (bottom): cable socket and SIM
    'J1': (10.5, 32.66, 0), 'J4': (41.2, 34.0, 0),
    # LTE modem, antenna, modem supply and modem control: coordinates as in H.0, shifted as one block
    **_shift({
        'U8': (66.0, 27.0, 0),
        'J2': (66.0, 6.25, 90), 'R38': (66.0, 11.6, 90), 'C40': (66.48, 13.1, 0), 'C41': (65.52, 10.1, 180),
        # Rev H.4: these four sit 0.25 mm higher, which leaves 0.29 mm of stencil between C31 and the modem's
        # paste openings (0.04 mm before); C26-C28 and C44 follow by 0.08 mm for the same reason
        'C31': (68.5, 12.9, 180), 'C30': (68.5, 11.85, 180), 'C29': (68.5, 10.8, 180), 'D7': (69.3, 9.45, 180),
        'C28': (72.2, 12.52, 270), 'C27': (74.6, 11.82, 270), 'C26': (76.75, 11.82, 270), 'C25': (79.6, 11.1, 270),
        'U10': (72.6, 6.9, 270), 'C24': (70.2, 7.6, 90), 'TP6': (75.7, 7.9, 0), 'C42': (73.6, 3.9, 180),
        'Q2': (80.1, 16.1, 90), 'R33': (79.6, 7.5, 0), 'D8': (80.6, 20.2, 90),
        'H2': (78.8, 3.2, 0), 'FID1': (80.3, 38.6, 0), 'FID2': (69.7, 2.0, 0),
        'U9': (48.3, 20.6, 180), 'C34': (50.6, 24.6, 0), 'C35': (46.4, 24.6, 0),
        'Q1': (50.6, 15.9, 0), 'R30': (53.2, 16.6, 90),
        'C32': (52.0, 32.9, 90), 'R34': (50.7, 32.9, 90), 'R48': (48.6, 32.9, 90),
        'R35': (49.4, 36.0, 90), 'R36': (50.7, 36.0, 90), 'R37': (52.0, 36.0, 90),
    }),
    # USB-C programming port on the top edge, bridge and auto-reset below it
    'J5': (59.2, 2.85, 180), 'U4': (57.5, 11.0, 0), 'U12': (62.2, 11.2, 180), 'Q3': (53.0, 10.3, 0),
    'R40': (52.4, 12.6, 0), 'R41': (54.5, 12.6, 0), 'C43': (65.5, 8.95, 0), 'C14': (65.4, 10.75, 90), 'C44': (65.4, 12.57, 90),
    'R42': (52.7, 5.8, 90), 'R43': (52.7, 7.9, 90),
    # USB power: regulator and hot-plug damper between the socket and the antenna feed
    'C46': (68.3, 1.6, 0), 'U14': (68.3, 6.4, 0),
    'R44': (65.5, 5.4, 180), 'R45': (65.5, 6.8, 0),
    'R46': (67.6, 9.2, 270), 'C45': (69.2, 9.2, 270), 'C47': (68.0, 10.9, 0), 'R47': (56.4, 8.7, 180),
    'R19': (48.6, 10.0, 90), 'R20': (50.5, 10.0, 90), 'R27': (50.5, 7.9, 90),
    'R5': (48.6, 12.1, 90), 'R6': (50.5, 12.1, 90), 'D6': (50.5, 2.3, 90), 'R9': (50.5, 5.0, 90),
    # reset / boot buttons next to the cable socket
    'SW1': (24.9, 28.95, 0), 'SW2': (29.9, 28.95, 0),
    # MCU
    'U2': (41.0, 9.2, 0), 'C9': (33.2, 4.9, 90), 'C10': (33.5, 7.45, 270), 'R4': (33.5, 9.45, 90), 'R3': (33.5, 11.5, 90),
    'C8': (33.5, 13.55, 270), 'C33': (33.03, 16.1, 0),
    # SIM passives and ESD
    # Rev H.4: U11 straight above the socket contacts (VDD 38.03, RST 40.57, CLK 43.11, DATA 44.38 at y 27.2)
    'U11': (41.84, 24.75, 180), 'C36': (39.25, 24.35, 180), 'C37': (39.25, 25.45, 180),
    'C38': (44.3, 25.5, 0), 'C39': (45.98, 24.1, 0),
    # 12 V sense
    'U6': (39.9, 20.6, 0), 'C20': (43.6, 16.6, 0), 'R26': (37.6, 16.5, 0), 'C11': (35.0, 16.2, 0),
    'R8': (41.0, 16.5, 0), 'R7': (30.5, 15.9, 0),
    # buck and LDO (top left)
    'H1': (3.2, 3.2, 0), 'C1': (8.6, 3.2, 90), 'C21': (8.6, 8.3, 270), 'C2': (11.4, 3.33, 90), 'U1': (16.5, 4.6, 0),
    'C4': (20.9, 3.6, 90), 'C3': (20.9, 5.9, 270), 'L1': (25.1, 4.2, 0), 'R1': (21.3, 8.4, 180), 'R2': (18.0, 8.4, 180),
    'C5': (30.4, 1.9, 0), 'C6': (30.4, 4.1, 0), 'C7': (30.4, 6.3, 0), 'TP5': (28.3, 9.4, 0),
    'U7': (27.5, 13.0, 0), 'C22': (24.4, 12.5, 270), 'C23': (31.2, 12.6, 270), 'TP4': (31.0, 9.3, 0),
    # supply multiplexer under the inductor (Rev H.4): VIN1 up towards the buck output, VOUT down to the LDO
    'U15': (25.65, 9.45, 270), 'R49': (23.3, 8.85, 0), 'R50': (23.3, 9.9, 180), 'C48': (23.3, 10.95, 180),
    'C49': (21.2, 12.3, 270), 'R51': (23.05, 14.1, 0), 'R52': (28.1, 16.05, 270),
    # supervisor
    'U5': (11.5, 13.2, 0), 'R22': (7.4, 13.0, 270), 'R23': (5.6, 13.0, 90), 'C17': (4.0, 13.0, 90), 'C16': (4.6, 8.6, 0),
    'R25': (15.6, 10.4, 0), 'R24': (15.6, 12.2, 0), 'C18': (12.4, 17.0, 0), 'C19': (7.2, 17.0, 0),
    # input protection
    'F1': (22.6, 25.1, 0), 'D1': (22.6, 21.3, 0), 'D3': (16.2, 22.6, 270), 'R21': (22.6, 17.4, 0), 'C15': (31.25, 20.6, 0),
    'TP2': (20.2, 29.0, 0), 'TP1': (16.2, 28.6, 0), 'TP3': (16.9, 14.9, 0),
    # CAN
    'U3': (3.6, 25.2, 270), 'C12': (2.3, 20.3, 0), 'C13': (4.5, 20.3, 0), 'R10': (6.8, 20.3, 0),
    'D4': (9.6, 27.6, 0), 'TP7': (8.6, 23.6, 0), 'TP8': (11.4, 23.6, 0),
    # fiducial
    'FID3': (1.8, 16.4, 0),
}
# Modem service pads live on the bottom side inside the module shadow.
BOTTOM = {k: (v[0] + MODEM_DX, v[1]) for k, v in {
    'TP9': (63.0, 33.2), 'TP10': (66.0, 31.0), 'TP11': (68.6, 33.2), 'TP12': (58.6, 24.4), 'TP13': (58.6, 31.0),
    'TP14': (60.2, 33.2), 'TP15': (60.4, 21.6), 'TP16': (66.0, 35.6)}.items()}
# UART fallback pads (RX, TX) on the bottom, under the service corner
BOTTOM.update({'TP17': (49.4, 3.4), 'TP18': (49.4, 6.0)})
