#!/usr/bin/env python3
"""
Generate self-contained KiCad 7 symbol library `hardware/lib/cheapBCI.kicad_sym`
with 100% datasheet-verified pinouts for every component on cheapBCI-AFE8 and cheapBCI-Base.
"""
import os
from pathlib import Path

LIB_PATH = Path(__file__).resolve().parent.parent / "lib" / "cheapBCI.kicad_sym"


def _prop(name, value, pid, x=0, y=0, hide=True, size=1.27):
    h = " hide" if hide else ""
    return (
        f'    (property "{name}" "{value}" (id {pid}) (at {x:.2f} {y:.2f} 0)\n'
        f'      (effects (font (size {size:.2f} {size:.2f})){h})\n'
        f'    )'
    )


def _pin(num, name, ptype, x, y, angle, length=2.54):
    return (
        f'      (pin {ptype} line (at {x:.2f} {y:.2f} {angle}) (length {length:.2f})\n'
        f'        (name "{name}" (effects (font (size 1.016 1.016))))\n'
        f'        (number "{num}" (effects (font (size 1.016 1.016))))\n'
        f'      )'
    )


def _box_symbol(name, ref_prefix, footprint, lcsc, desc, left_pins, right_pins,
                top_pins=None, bot_pins=None, width=20.32, pitch=2.54,
                min_half_h=5.08):
    top_pins = top_pins or []
    bot_pins = bot_pins or []
    n_side = max(len(left_pins), len(right_pins), 1)
    half_h = max(min_half_h, ((n_side + 1) * pitch) / 2.0)
    # Snap half_h to 2.54mm grid
    half_h = round(half_h / 2.54) * 2.54
    half_w = round((width / 2.0) / 2.54) * 2.54

    lines = [f'  (symbol "{name}" (in_bom yes) (on_board yes)']
    lines.append(_prop("Reference", ref_prefix, 0, -half_w, half_h + 2.54, hide=False))
    lines.append(_prop("Value", name, 1, half_w, half_h + 2.54, hide=False))
    lines.append(_prop("Footprint", footprint, 2, 0, -half_h - 2.54, hide=True))
    lines.append(_prop("Datasheet", "~", 3, 0, -half_h - 5.08, hide=True))
    lines.append(_prop("LCSC", lcsc, 4, 0, -half_h - 7.62, hide=True))
    lines.append(_prop("ki_description", desc, 5, 0, 0, hide=True))

    # Body rectangle
    lines.append(f'    (symbol "{name}_0_1"')
    lines.append(
        f'      (rectangle (start {-half_w:.2f} {half_h:.2f}) (end {half_w:.2f} {-half_h:.2f})\n'
        f'        (stroke (width 0.254) (type default))\n'
        f'        (fill (type background))\n'
        f'      )'
    )
    lines.append('    )')

    # Pins
    lines.append(f'    (symbol "{name}_1_1"')
    # Left pins (top to bottom)
    if left_pins:
        y0 = round(((len(left_pins) - 1) * pitch / 2.0) / 2.54) * 2.54
        for i, (num, pname, ptype) in enumerate(left_pins):
            y = y0 - i * pitch
            lines.append(_pin(num, pname, ptype, -half_w - 2.54, y, 0))
    # Right pins (top to bottom)
    if right_pins:
        y0 = round(((len(right_pins) - 1) * pitch / 2.0) / 2.54) * 2.54
        for i, (num, pname, ptype) in enumerate(right_pins):
            y = y0 - i * pitch
            lines.append(_pin(num, pname, ptype, half_w + 2.54, y, 180))
    # Top pins (left to right)
    if top_pins:
        x0 = -round(((len(top_pins) - 1) * pitch / 2.0) / 2.54) * 2.54
        for i, (num, pname, ptype) in enumerate(top_pins):
            x = x0 + i * pitch
            lines.append(_pin(num, pname, ptype, x, half_h + 2.54, 270))
    # Bottom pins (left to right)
    if bot_pins:
        x0 = -round(((len(bot_pins) - 1) * pitch / 2.0) / 2.54) * 2.54
        for i, (num, pname, ptype) in enumerate(bot_pins):
            x = x0 + i * pitch
            lines.append(_pin(num, pname, ptype, x, -half_h - 2.54, 90))
    lines.append('    )')
    lines.append('  )')
    return "\n".join(lines)


def _power_symbol(name, is_gnd=False):
    lines = [f'  (symbol "{name}" (power) (pin_names (offset 0)) (in_bom yes) (on_board yes)']
    lines.append(_prop("Reference", "#PWR", 0, 0, -3.81 if is_gnd else 3.81, hide=True))
    lines.append(_prop("Value", name, 1, 0, -3.81 if is_gnd else 3.81, hide=False))
    lines.append(_prop("Footprint", "", 2, 0, 0, hide=True))
    lines.append(_prop("Datasheet", "", 3, 0, 0, hide=True))
    lines.append(f'    (symbol "{name}_0_1"')
    if is_gnd:
        lines.append(
            '      (polyline (pts (xy 0 0) (xy 0 -1.27) (xy 1.27 -1.27) (xy 0 -2.54) (xy -1.27 -1.27) (xy 0 -1.27))\n'
            '        (stroke (width 0) (type default)) (fill (type none))\n'
            '      )'
        )
    else:
        lines.append(
            '      (polyline (pts (xy -0.762 1.27) (xy 0 2.54) (xy 0.762 1.27))\n'
            '        (stroke (width 0) (type default)) (fill (type none))\n'
            '      )\n'
            '      (polyline (pts (xy 0 0) (xy 0 2.54))\n'
            '        (stroke (width 0) (type default)) (fill (type none))\n'
            '      )'
        )
    lines.append('    )')
    lines.append(f'    (symbol "{name}_1_1"')
    lines.append(
        f'      (pin power_in line (at 0 0 {"270" if is_gnd else "90"}) (length 0) hide\n'
        f'        (name "{name}" (effects (font (size 1.27 1.27))))\n'
        f'        (number "1" (effects (font (size 1.27 1.27))))\n'
        f'      )'
    )
    lines.append('    )')
    lines.append('  )')
    return "\n".join(lines)


def _pwr_flag():
    return """  (symbol "PWR_FLAG" (power) (pin_numbers hide) (pin_names (offset 0) hide) (in_bom yes) (on_board yes)
    (property "Reference" "#FLG" (id 0) (at 0 1.905 0) (effects (font (size 1.27 1.27)) hide))
    (property "Value" "PWR_FLAG" (id 1) (at 0 3.81 0) (effects (font (size 1.27 1.27))))
    (property "Footprint" "" (id 2) (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
    (property "Datasheet" "" (id 3) (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
    (symbol "PWR_FLAG_0_0"
      (polyline (pts (xy 0 0) (xy 0 1.27) (xy -1.016 1.905) (xy 0 2.54) (xy 1.016 1.905) (xy 0 1.27))
        (stroke (width 0) (type default)) (fill (type none))
      )
    )
    (symbol "PWR_FLAG_0_1"
      (pin power_out line (at 0 0 90) (length 0)
        (name "pwr" (effects (font (size 1.27 1.27))))
        (number "1" (effects (font (size 1.27 1.27))))
      )
    )
  )"""


def _two_pin_passive(name, ref, footprint, lcsc, desc, pin1_name="1", pin2_name="2", polarized=False):
    # Vertical 2-pin symbol: Pin 1 at (0, +2.54) pointing down (270), Pin 2 at (0, -2.54) pointing up (90)
    lines = [f'  (symbol "{name}" (pin_numbers hide) (pin_names (offset 0.254) hide) (in_bom yes) (on_board yes)']
    lines.append(_prop("Reference", ref, 0, 2.032, 0.762, hide=False))
    lines.append(_prop("Value", name, 1, 2.032, -1.016, hide=False))
    lines.append(_prop("Footprint", footprint, 2, 0, 0, hide=True))
    lines.append(_prop("Datasheet", "~", 3, 0, 0, hide=True))
    lines.append(_prop("LCSC", lcsc, 4, 0, 0, hide=True))
    lines.append(_prop("ki_description", desc, 5, 0, 0, hide=True))
    lines.append(f'    (symbol "{name}_0_1"')
    if ref == "R":
        lines.append(
            '      (rectangle (start -0.762 1.524) (end 0.762 -1.524)\n'
            '        (stroke (width 0.254) (type default)) (fill (type none))\n'
            '      )'
        )
    elif ref in ("C", "CP"):
        lines.append(
            '      (polyline (pts (xy -1.524 0.508) (xy 1.524 0.508)) (stroke (width 0.305) (type default)) (fill (type none)))\n'
            '      (polyline (pts (xy -1.524 -0.508) (xy 1.524 -0.508)) (stroke (width 0.305) (type default)) (fill (type none)))'
        )
        if polarized:
            lines.append(
                '      (polyline (pts (xy -1.27 1.27) (xy -0.508 1.27)) (stroke (width 0.203) (type default)) (fill (type none)))\n'
                '      (polyline (pts (xy -0.889 1.651) (xy -0.889 0.889)) (stroke (width 0.203) (type default)) (fill (type none)))'
            )
    elif ref in ("L", "FB"):
        lines.append(
            '      (rectangle (start -0.762 1.524) (end 0.762 -1.524)\n'
            '        (stroke (width 0.254) (type default)) (fill (type outline))\n'
            '      )'
        )
    elif ref == "D":
        # Pin 1 = K (top, +2.54), Pin 2 = A (bottom, -2.54) — matches KiCad D_SMA & LED_0603!
        lines.append(
            '      (polyline (pts (xy -1.27 0.762) (xy 1.27 0.762)) (stroke (width 0.254) (type default)) (fill (type none)))\n'
            '      (polyline (pts (xy -1.27 -0.762) (xy 1.27 -0.762) (xy 0 0.762) (xy -1.27 -0.762)) (stroke (width 0.254) (type default)) (fill (type none)))'
        )
    elif ref == "SW":
        lines.append(
            '      (circle (center 0 1.27) (radius 0.254) (stroke (width 0.254) (type default)) (fill (type none)))\n'
            '      (circle (center 0 -1.27) (radius 0.254) (stroke (width 0.254) (type default)) (fill (type none)))\n'
            '      (polyline (pts (xy 0 -1.016) (xy 1.016 1.016)) (stroke (width 0.254) (type default)) (fill (type none)))'
        )
    lines.append('    )')
    lines.append(f'    (symbol "{name}_1_1"')
    lines.append(_pin("1", pin1_name, "passive", 0, 2.54, 270, length=1.27))
    lines.append(_pin("2", pin2_name, "passive", 0, -2.54, 90, length=1.27))
    lines.append('    )')
    lines.append('  )')
    return "\n".join(lines)


def build_library():
    syms = []

    # Power symbols
    for pwr in ["AVDD_5V", "3V3_DIG", "VBUS_5V", "VBAT", "V_SYS", "V_BOOST_5V5"]:
        syms.append(_power_symbol(pwr, is_gnd=False))
    for gnd in ["AGND", "DGND"]:
        syms.append(_power_symbol(gnd, is_gnd=True))
    syms.append(_pwr_flag())

    # Passives & 2-pin components
    syms.append(_two_pin_passive("R", "R", "Resistor_SMD:R_0402_1005Metric", "", "Resistor"))
    syms.append(_two_pin_passive("C", "C", "Capacitor_SMD:C_0402_1005Metric", "", "Capacitor"))
    syms.append(_two_pin_passive("C_Polarized", "C", "Capacitor_Tantalum_SMD:CP_EIA-3528-21_Kemet-B", "C16133", "Polarized Tantalum Capacitor (+=1, -=2)", "+", "-", polarized=True))
    syms.append(_two_pin_passive("L", "L", "Inductor_SMD:L_Sunlord_MWSA0503S", "C408412", "Shielded Power Inductor"))
    syms.append(_two_pin_passive("FerriteBead", "FB", "Inductor_SMD:L_0603_1608Metric", "C1002", "Ferrite Bead"))
    syms.append(_two_pin_passive("D_Schottky", "D", "Diode_SMD:D_SMA", "C8678", "Schottky Diode (1=K, 2=A)", "K", "A"))
    syms.append(_two_pin_passive("LED", "D", "LED_SMD:LED_0603_1608Metric", "", "LED (1=K, 2=A)", "K", "A"))
    syms.append(_two_pin_passive("SW_Push", "SW", "Button_Switch_SMD:SW_SPST_B3U-1000P", "C231329", "Omron B3U-1000P Tactile Switch"))

    # SPDT Slide Switch JS102011SAQN
    syms.append(_box_symbol(
        "SW_SPDT", "SW", "Button_Switch_SMD:SW_SPDT_CK_JS102011SAQN", "C221660",
        "C&K JS102011SAQN Right-Angle SMD SPDT Slide Switch",
        left_pins=[("2", "COM", "passive")],
        right_pins=[("1", "A", "passive"), ("3", "B", "passive")],
        width=10.16, min_half_h=5.08
    ))

    # AO3401A P-Channel MOSFET (SOT-23: 1=G, 2=S, 3=D)
    syms.append(_box_symbol(
        "AO3401A", "Q", "Package_TO_SOT_SMD:SOT-23", "C15127",
        "AO3401A -30V -4A P-Channel MOSFET (1=G, 2=S, 3=D)",
        left_pins=[("1", "G", "input")],
        right_pins=[("2", "S", "passive"), ("3", "D", "passive")],
        width=10.16, min_half_h=5.08
    ))

    # Mounting Hole (0-pin mechanical symbol)
    syms.append("""  (symbol "MountingHole" (in_bom no) (on_board yes)
    (property "Reference" "H" (id 0) (at 0 2.54 0) (effects (font (size 1.27 1.27))))
    (property "Value" "MountingHole_M2.5" (id 1) (at 0 -2.54 0) (effects (font (size 1.27 1.27))))
    (property "Footprint" "MountingHole:MountingHole_2.7mm_M2.5" (id 2) (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
    (property "Datasheet" "~" (id 3) (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
    (symbol "MountingHole_0_1"
      (circle (center 0 0) (radius 1.27) (stroke (width 0.254) (type default)) (fill (type none)))
    )
  )""")

    # ADS1299IPAG (64-pin TQFP, 100% verified against TI SBAS499C & reference schematic)
    ads_left = [
        ("16", "IN1P", "input"), ("15", "IN1N", "input"),
        ("14", "IN2P", "input"), ("13", "IN2N", "input"),
        ("12", "IN3P", "input"), ("11", "IN3N", "input"),
        ("10", "IN4P", "input"), ("9",  "IN4N", "input"),
        ("8",  "IN5P", "input"), ("7",  "IN5N", "input"),
        ("6",  "IN6P", "input"), ("5",  "IN6N", "input"),
        ("4",  "IN7P", "input"), ("3",  "IN7N", "input"),
        ("2",  "IN8P", "input"), ("1",  "IN8N", "input"),
        ("17", "SRB1", "bidirectional"), ("18", "SRB2", "bidirectional"),
        ("60", "BIASREF", "input"), ("61", "BIASINV", "bidirectional"),
        ("62", "BIASIN", "input"), ("63", "BIASOUT", "output"),
        ("24", "VREFP", "bidirectional"), ("25", "VREFN", "input"),
        ("28", "VCAP1", "passive"), ("30", "VCAP2", "passive"),
        ("55", "VCAP3", "passive"), ("26", "VCAP4", "passive"),
    ]
    ads_right = [
        ("40", "SCLK", "input"), ("34", "DIN", "input"),
        ("43", "DOUT", "output"), ("39", "~{CS}", "input"),
        ("47", "~{DRDY}", "output"), ("38", "START", "input"),
        ("36", "~{RESET}", "input"), ("35", "~{PWDN}", "input"),
        ("37", "CLK", "input"), ("52", "CLKSEL", "input"),
        ("41", "DAISY_IN", "input"), ("31", "RESV1", "input"),
        ("42", "GPIO1", "bidirectional"), ("44", "GPIO2", "bidirectional"),
        ("45", "GPIO3", "bidirectional"), ("46", "GPIO4", "bidirectional"),
        ("19", "AVDD_19", "power_in"), ("21", "AVDD_21", "power_in"),
        ("22", "AVDD_22", "power_in"), ("54", "AVDD1", "power_in"),
        ("56", "AVDD_56", "power_in"), ("59", "AVDD_59", "power_in"),
        ("20", "AVSS_20", "power_in"), ("23", "AVSS_23", "power_in"),
        ("32", "AVSS_32", "power_in"), ("53", "AVSS1", "power_in"),
        ("57", "AVSS_57", "power_in"), ("58", "AVSS_58", "power_in"),
        ("48", "DVDD_48", "power_in"), ("50", "DVDD_50", "power_in"),
        ("33", "DGND_33", "power_in"), ("49", "DGND_49", "power_in"),
        ("51", "DGND_51", "power_in"),
        ("27", "NC_27", "no_connect"), ("29", "NC_29", "no_connect"),
        ("64", "RESERVED", "no_connect"),
    ]
    assert len(ads_left) + len(ads_right) == 64
    assert sorted(int(p[0]) for p in ads_left + ads_right) == list(range(1, 65))
    syms.append(_box_symbol(
        "ADS1299IPAG", "U", "Package_QFP:TQFP-64_10x10mm_P0.5mm", "C476817",
        "TI ADS1299 8-Channel 24-Bit Low-Noise EEG Analog Front-End (TQFP-64)",
        left_pins=ads_left, right_pins=ads_right, width=25.4
    ))

    # ESP32-S3-WROOM-1 (41 pins, verified against KiCad RF_Module:ESP32-S3-WROOM-1)
    esp_left = [
        ("2",  "3V3", "power_in"),
        ("3",  "EN", "input"),
        ("4",  "IO4", "bidirectional"),
        ("5",  "IO5", "bidirectional"),
        ("6",  "IO6", "bidirectional"),
        ("7",  "IO7", "bidirectional"),
        ("8",  "IO15", "bidirectional"),
        ("9",  "IO16", "bidirectional"),
        ("10", "IO17", "bidirectional"),
        ("11", "IO18", "bidirectional"),
        ("12", "IO8", "bidirectional"),
        ("13", "IO19_DN", "bidirectional"),
        ("14", "IO20_DP", "bidirectional"),
        ("15", "IO3", "bidirectional"),
        ("16", "IO46", "bidirectional"),
        ("17", "IO9", "bidirectional"),
        ("18", "IO10", "bidirectional"),
        ("19", "IO11", "bidirectional"),
        ("20", "IO12", "bidirectional"),
        ("21", "IO13", "bidirectional"),
        ("22", "IO14", "bidirectional"),
    ]
    esp_right = [
        ("23", "IO21", "bidirectional"),
        ("24", "IO47", "bidirectional"),
        ("25", "IO48", "bidirectional"),
        ("26", "IO45", "bidirectional"),
        ("27", "IO0", "bidirectional"),
        ("28", "IO35_PSRAM", "bidirectional"),
        ("29", "IO36_PSRAM", "bidirectional"),
        ("30", "IO37_PSRAM", "bidirectional"),
        ("31", "IO38", "bidirectional"),
        ("32", "IO39", "bidirectional"),
        ("33", "IO40", "bidirectional"),
        ("34", "IO41", "bidirectional"),
        ("35", "IO42", "bidirectional"),
        ("36", "RXD0", "bidirectional"),
        ("37", "TXD0", "bidirectional"),
        ("38", "IO2", "bidirectional"),
        ("39", "IO1", "bidirectional"),
        ("1",  "GND_1", "power_in"),
        ("40", "GND_40", "power_in"),
        ("41", "GND_EP", "power_in"),
    ]
    assert len(esp_left) + len(esp_right) == 41
    assert sorted(int(p[0]) for p in esp_left + esp_right) == list(range(1, 42))
    syms.append(_box_symbol(
        "ESP32-S3-WROOM-1", "U", "cheapBCI:ESP32-S3-WROOM-1", "C2913202",
        "Espressif ESP32-S3-WROOM-1-N16R8 Dual-Core BLE 5.0 + Wi-Fi Module",
        left_pins=esp_left, right_pins=esp_right, width=25.4
    ))

    # SN74LVC244APWR (TSSOP-20, verified against TI datasheet & KiCad 74LS244)
    syms.append(_box_symbol(
        "SN74LVC244APWR", "U", "Package_SO:TSSOP-20_4.4x6.5mm_P0.65mm", "C7668",
        "TI SN74LVC244A Octal Buffer/Line Driver (TSSOP-20)",
        left_pins=[
            ("1", "1OE#", "input"), ("2", "1A1", "input"), ("4", "1A2", "input"),
            ("6", "1A3", "input"), ("8", "1A4", "input"),
            ("19", "2OE#", "input"), ("11", "2A1", "input"), ("13", "2A2", "input"),
            ("15", "2A3", "input"), ("17", "2A4", "input"),
        ],
        right_pins=[
            ("20", "VCC", "power_in"), ("18", "1Y1", "output"), ("16", "1Y2", "output"),
            ("14", "1Y3", "output"), ("12", "1Y4", "output"),
            ("10", "GND", "power_in"), ("9", "2Y1", "output"), ("7", "2Y2", "output"),
            ("5", "2Y3", "output"), ("3", "2Y4", "output"),
        ],
        width=20.32
    ))

    # OPA333AIDBVR (SOT-23-5: 1=OUT, 2=V-, 3=IN+, 4=IN-, 5=V+)
    syms.append(_box_symbol(
        "OPA333AIDBVR", "U", "Package_TO_SOT_SMD:SOT-23-5", "C30878",
        "TI OPA333 Zero-Drift RRIO Op-Amp (SOT-23-5)",
        left_pins=[("3", "IN+", "input"), ("4", "IN-", "input"), ("5", "V+", "power_in")],
        right_pins=[("1", "OUT", "output"), ("2", "V-", "power_in")],
        width=15.24
    ))

    # TLV75733PDBVR (SOT-23-5: 1=IN, 2=GND, 3=EN, 4=NC, 5=OUT)
    syms.append(_box_symbol(
        "TLV75733PDBVR", "U", "Package_TO_SOT_SMD:SOT-23-5", "C485517",
        "TI TLV75733P 1A 3.3V Low-Dropout Regulator (SOT-23-5)",
        left_pins=[("1", "IN", "power_in"), ("3", "EN", "input"), ("2", "GND", "power_in")],
        right_pins=[("5", "OUT", "power_out"), ("4", "NC", "no_connect")],
        width=17.78
    ))

    # ME6211C50M5G (SOT-23-5: 1=VIN, 2=VSS, 3=CE, 4=NC, 5=VOUT)
    syms.append(_box_symbol(
        "ME6211C50M5G", "U", "Package_TO_SOT_SMD:SOT-23-5", "C236670",
        "MicrOne ME6211C50M5G-N 5.0V 500mA Low-Noise LDO (SOT-23-5)",
        left_pins=[("1", "VIN", "power_in"), ("3", "CE", "input"), ("2", "VSS", "power_in")],
        right_pins=[("5", "VOUT", "power_out"), ("4", "NC", "no_connect")],
        width=17.78
    ))

    # MT3608 (SOT-23-6: 1=SW, 2=GND, 3=FB, 4=EN, 5=IN, 6=NC)
    syms.append(_box_symbol(
        "MT3608", "U", "Package_TO_SOT_SMD:SOT-23-6", "C84817",
        "Aerosemi MT3608 1.2MHz 2A Step-Up Boost Converter (SOT-23-6)",
        left_pins=[("5", "IN", "power_in"), ("4", "EN", "input"), ("2", "GND", "power_in")],
        right_pins=[("1", "SW", "passive"), ("3", "FB", "input"), ("6", "NC", "no_connect")],
        width=15.24
    ))

    # TP4056 (ESOP-8 + EP=9: 1=TEMP, 2=PROG, 3=GND, 4=VCC, 5=BAT, 6=STDBY#, 7=CHRG#, 8=CE, 9=EP)
    syms.append(_box_symbol(
        "TP4056", "U", "Package_SO:SOIC-8-1EP_3.9x4.9mm_P1.27mm_EP2.29x3mm", "C382139",
        "TP4056 1A Standalone Linear Li-Ion Battery Charger (ESOP-8)",
        left_pins=[("4", "VCC", "power_in"), ("8", "CE", "input"), ("1", "TEMP", "input"),
                   ("2", "PROG", "passive"), ("3", "GND", "power_in")],
        right_pins=[("5", "BAT", "power_out"), ("7", "CHRG#", "open_collector"),
                    ("6", "STDBY#", "open_collector"), ("9", "EP", "power_in")],
        width=17.78
    ))

    # USBLC6-2SC6 (SOT-23-6: 1=IO1, 2=GND, 3=IO2, 4=IO2, 5=VBUS, 6=IO1)
    syms.append(_box_symbol(
        "USBLC6-2SC6", "U", "Package_TO_SOT_SMD:SOT-23-6", "C7519",
        "STMicroelectronics USBLC6-2SC6 USB 2.0 ESD Protection (SOT-23-6)",
        left_pins=[("1", "IO1_A", "passive"), ("3", "IO2_A", "passive"), ("2", "GND", "power_in")],
        right_pins=[("6", "IO1_B", "passive"), ("4", "IO2_B", "passive"), ("5", "VBUS", "power_in")],
        width=17.78
    ))

    # 1553H-2.048JWVDTS Oscillator (SMD5032-4P: 1=OE, 2=GND, 3=OUT, 4=VDD)
    syms.append(_box_symbol(
        "Osc_2M048", "Y", "Oscillator:Oscillator_SMD_EuroQuartz_XO53-4Pin_5.0x3.2mm", "C51822813",
        "HCI 1553H-2.048JWVDTS 2.048MHz +/-10ppm HCMOS Oscillator (SMD5032-4P)",
        left_pins=[("4", "VDD", "power_in"), ("1", "OE", "input")],
        right_pins=[("3", "OUT", "output"), ("2", "GND", "power_in")],
        width=15.24
    ))

    # USB-C 16-pin Receptacle HRO TYPE-C-31-M-12 (exact pad names from KiCad footprint!)
    syms.append(_box_symbol(
        "USB_C_16P", "J", "cheapBCI:USB_C_Receptacle_HRO_TYPE-C-31-M-12", "C165948",
        "HRO TYPE-C-31-M-12 16-Pin USB 2.0 Type-C Receptacle",
        left_pins=[
            ("A4", "VBUS_A4", "passive"), ("B4", "VBUS_B4", "passive"),
            ("A9", "VBUS_A9", "passive"), ("B9", "VBUS_B9", "passive"),
            ("A5", "CC1", "bidirectional"), ("B5", "CC2", "bidirectional"),
            ("A6", "DP1", "bidirectional"), ("B6", "DP2", "bidirectional"),
            ("A7", "DN1", "bidirectional"), ("B7", "DN2", "bidirectional"),
        ],
        right_pins=[
            ("A1", "GND_A1", "passive"), ("B1", "GND_B1", "passive"),
            ("A12", "GND_A12", "passive"), ("B12", "GND_B12", "passive"),
            ("A8", "SBU1", "bidirectional"), ("B8", "SBU2", "bidirectional"),
            ("SH", "SHIELD", "passive"),
        ],
        width=20.32
    ))

    # JST PH 2-pin Battery Header (two isolated mounting tabs)
    syms.append(_box_symbol(
        "JST_PH_2P", "J", "cheapBCI:JST_PH_S2B-PH-SM4-TB_1x02-1MP_P2.00mm_Horizontal", "C295747",
        "JST S2B-PH-SM4-TB 2-Pin 2.0mm SMD Right-Angle Battery Header",
        left_pins=[("1", "BAT+", "passive"), ("2", "GND", "passive"), ("MP1", "MOUNT1", "passive"),
                   ("MP2", "MOUNT2", "passive")],
        right_pins=[], width=12.7
    ))

    # Electrode 1x12 Header
    syms.append(_box_symbol(
        "Conn_01x12", "J", "cheapBCI:PinHeader_1x12_P2.54mm_Horizontal", "C725243",
        "1x12 2.54mm Right-Angle Electrode Header",
        left_pins=[],
        right_pins=[(str(i), f"P{i}", "passive") for i in range(1, 13)],
        width=10.16
    ))

    # 2x6 Analog Stacking Bus Connector
    syms.append(_box_symbol(
        "Conn_02x06", "J", "Connector_PinSocket_2.00mm:PinSocket_2x06_P2.00mm_Vertical_SMD", "",
        "2x6 2.00mm Vertical SMD Analog Stacking Connector",
        left_pins=[(str(2*i), f"P{2*i}", "passive") for i in range(1, 7)],
        right_pins=[(str(2*i-1), f"P{2*i-1}", "passive") for i in range(1, 7)],
        width=15.24
    ))

    # 2x10 Digital Stacking Bus Connector
    syms.append(_box_symbol(
        "Conn_02x10", "J", "Connector_PinSocket_2.00mm:PinSocket_2x10_P2.00mm_Vertical_SMD", "",
        "2x10 2.00mm Vertical SMD Digital Stacking Connector",
        left_pins=[(str(2*i), f"P{2*i}", "passive") for i in range(1, 11)],
        right_pins=[(str(2*i-1), f"P{2*i-1}", "passive") for i in range(1, 11)],
        width=15.24
    ))

    LIB_PATH.parent.mkdir(parents=True, exist_ok=True)
    content = '(kicad_symbol_lib (version 20220914) (generator cheapBCI_symgen)\n' + "\n".join(syms) + "\n)\n"
    LIB_PATH.write_text(content, encoding="utf-8")
    print(f"Wrote {LIB_PATH} ({len(syms)} symbols, {len(content)} bytes)")


if __name__ == "__main__":
    build_library()
