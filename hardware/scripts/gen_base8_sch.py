#!/usr/bin/env python3
"""
Generate KiCad 7 schematic (`cheapBCI-Base8.kicad_sch`) + `.kicad_pro` + `sym-lib-table`
+ `_spec.json` for `cheapBCI-Base8` (Option B: Standalone 0-stack 8-channel single board
with integrated Layer-1 ADS1299, expandable up to 64 channels by stacking 0..7 identical
`cheapBCI-AFE8` boards on top with ZERO firmware or AFE8 hardware changes!).

Key electrical architecture (100% compatible with cheapBCI-AFE8 & existing ESP32-S3 firmware):
  - On-board ADS1299 (`U9`) = Layer 1 (Ch 1..8): wired to `CS0` (GPIO4) and `DRDY_L1` (GPIO10).
  - Top Digital Stacking Socket `J4` (2x10):
      - Pin 12 (DRDY) = NC (isolated so stacked AFE8 Layers 2..8 never contend with on-board U9!)
      - Pins 13..19 = `CS1..CS7` (shifted -1 so first stacked AFE8 becomes Layer 2 = Ch 9..16!)
      - Pin 20 = `CS_TERM_HIGH` (10k pull-up to 3V3_DIG for safe overflow termination)
  - Top Analog Stacking Socket `J3` (2x6): shares AVDD_5V, AGND, REF_BUS, BIAS_INV/OUT/DRV, SHD_DRV.
  - All components Top-side (`F.Cu`) ONLY -> eligible for JLCPCB Economic 1-sided PCBA!
"""
from pathlib import Path
from kicad_builder import SchematicBuilder

OUT_DIR = Path(__file__).resolve().parent.parent / "cheapBCI-Base8"


def build_base8_schematic():
    sb = SchematicBuilder(
        project_name="cheapBCI-Base8",
        title="cheapBCI-Base8 v1.0 — Standalone 8ch ESP32-S3 + ADS1299 Baseboard (0..7x AFE8 -> 64ch)",
        rev="1.0",
        paper="A1",
    )

    # Section layout boxes (clean 6-block A1 engineering schematic: 841 x 594 mm)
    sb.add_section_box(12, 16, 210, 275, "1. USB-C, ESD & LiPo Seamless Power-Path")
    sb.add_section_box(220, 16, 445, 275, "2. Dual-Rail Power Tree (1A 3.3V Dig + 5.0V Low-Noise Analog)")
    sb.add_section_box(455, 16, 650, 275, "3. ESP32-S3-WROOM-1-N16R8, Controls & LEDs")
    sb.add_section_box(660, 16, 828, 275, "4. Master 2.048MHz Osc, SN74LVC244 Buffer & Shifted DIG_TOP (CS1..CS7)")
    sb.add_section_box(12, 286, 445, 560, "5. On-Board Layer-1 ADS1299IPAG (Ch 1-8, CS0, DRDY_L1) & EMI Filters")
    sb.add_section_box(455, 286, 828, 560, "6. Shared RLD Feedback, OPA333 Shield Driver, ANA_TOP & Mechanical")

    # Power flags for KiCad ERC completeness
    for idx, net in enumerate(["VBUS_5V", "VBAT", "V_SYS", "V_BOOST_5V5", "3V3_DIG", "AVDD_5V", "DGND", "AGND"]):
        sb.add_power_flag(net, 470 + idx * 24.0, 540)

    # ==================================================================
    # 1. USB-C, ESD & LiPo Charger + Seamless Power-Path
    # ==================================================================
    j1 = sb.add_component(
        "USB_C_16P", "J1", "USB_C_16P", 42, 66,
        footprint="Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12", lcsc="C165948",
    )
    sb.connect_power_bus(j1, ["A4", "B4", "A9", "B9"], "VBUS_5V", bus_offset=5.08)
    sb.connect_net(j1, "A5", "USB_CC1", stub=3.81)
    sb.connect_net(j1, "B5", "USB_CC2", stub=3.81)
    sb.connect_net(j1, "A6", "USB_DP_RAW", stub=3.81)
    sb.connect_net(j1, "B6", "USB_DP_RAW", stub=3.81)
    sb.connect_net(j1, "A7", "USB_DN_RAW", stub=3.81)
    sb.connect_net(j1, "B7", "USB_DN_RAW", stub=3.81)
    sb.connect_nc(j1, "A8")
    sb.connect_nc(j1, "B8")
    sb.connect_power_bus(j1, ["A1", "B12", "B1", "A12", "S1"], "DGND", bus_offset=5.08)

    r1 = sb.add_component("R", "R1", "5.1k", 94, 48, rot=90,
                          footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C25905")
    sb.connect_net(r1, "1", "USB_CC1", stub=2.54)
    sb.connect_net(r1, "2", "DGND", stub=2.54)

    r2 = sb.add_component("R", "R2", "5.1k", 94, 68, rot=90,
                          footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C25905")
    sb.connect_net(r2, "1", "USB_CC2", stub=2.54)
    sb.connect_net(r2, "2", "DGND", stub=2.54)

    u1 = sb.add_component("USBLC6-2SC6", "U1", "USBLC6-2SC6", 156, 66,
                          footprint="Package_TO_SOT_SMD:SOT-23-6", lcsc="C7519")
    sb.connect_net(u1, "1", "USB_DP_RAW", stub=3.81)
    sb.connect_net(u1, "2", "DGND", stub=3.81)
    sb.connect_net(u1, "3", "USB_DN_RAW", stub=3.81)
    sb.connect_net(u1, "4", "USB_DN", stub=3.81)
    sb.connect_net(u1, "5", "VBUS_5V", stub=3.81)
    sb.connect_net(u1, "6", "USB_DP", stub=3.81)

    c1 = sb.add_component("C", "C1", "100nF", 156, 102,
                          footprint="Capacitor_SMD:C_0402_1005Metric", lcsc="C1525")
    sb.connect_net(c1, "1", "VBUS_5V", stub=2.54)
    sb.connect_net(c1, "2", "DGND", stub=2.54)

    j2 = sb.add_component("JST_PH_2P", "J2", "LIPO_1S_3V7", 40, 146,
                          footprint="Connector_JST:JST_PH_S2B-PH-SM4-TB_1x02-1MP_P2.00mm_Horizontal", lcsc="C295747")
    sb.connect_net(j2, "1", "VBAT", stub=3.81)
    sb.connect_net(j2, "2", "DGND", stub=3.81)

    u2 = sb.add_component("TP4056", "U2", "TP4056", 104, 152,
                          footprint="Package_SO:SOIC-8-1EP_3.9x4.9mm_P1.27mm_EP2.29x3mm", lcsc="C382139")
    sb.connect_net(u2, "1", "DGND", stub=3.81)
    sb.connect_net(u2, "2", "CHG_PROG", stub=3.81)
    sb.connect_net(u2, "3", "DGND", stub=3.81)
    sb.connect_net(u2, "4", "VBUS_5V", stub=3.81)
    sb.connect_net(u2, "5", "VBAT", stub=3.81)
    sb.connect_net(u2, "6", "LED_FULL_K", stub=3.81)
    sb.connect_net(u2, "7", "LED_CHG_K", stub=3.81)
    sb.connect_net(u2, "8", "VBUS_5V", stub=3.81)
    sb.connect_net(u2, "9", "DGND", stub=3.81)

    r3 = sb.add_component("R", "R3", "2.2k", 70, 186,
                          footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C25879")
    sb.connect_net(r3, "1", "CHG_PROG", stub=2.54)
    sb.connect_net(r3, "2", "DGND", stub=2.54)

    c2 = sb.add_component("C", "C2", "10uF", 104, 198,
                          footprint="Capacitor_SMD:C_0805_2012Metric", lcsc="C15850")
    sb.connect_net(c2, "1", "VBUS_5V", stub=2.54)
    sb.connect_net(c2, "2", "DGND", stub=2.54)

    c3 = sb.add_component("C", "C3", "10uF", 128, 198,
                          footprint="Capacitor_SMD:C_0805_2012Metric", lcsc="C15850")
    sb.connect_net(c3, "1", "VBAT", stub=2.54)
    sb.connect_net(c3, "2", "DGND", stub=2.54)

    d1 = sb.add_component("D_Schottky", "D1", "SS34", 162, 138,
                          footprint="Diode_SMD:D_SMA", lcsc="C8678")
    sb.connect_net(d1, "2", "VBUS_5V", stub=2.54)
    sb.connect_net(d1, "1", "V_SYS", stub=2.54)

    q1 = sb.add_component("AO3401A", "Q1", "AO3401A", 166, 174,
                          footprint="Package_TO_SOT_SMD:SOT-23", lcsc="C15127")
    sb.connect_net(q1, "1", "VBUS_5V", stub=3.81)
    sb.connect_net(q1, "2", "V_SYS", stub=3.81)
    sb.connect_net(q1, "3", "VBAT", stub=3.81)

    r6 = sb.add_component("R", "R6", "100k", 166, 206,
                          footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C25741")
    sb.connect_net(r6, "1", "VBUS_5V", stub=2.54)
    sb.connect_net(r6, "2", "DGND", stub=2.54)

    r4 = sb.add_component("R", "R4", "1k", 44, 232,
                          footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C11702")
    sb.connect_net(r4, "1", "VBUS_5V", stub=2.54)
    sb.connect_net(r4, "2", "LED_CHG_A", stub=2.54)
    d3 = sb.add_component("LED", "D3", "LED_RED_CHG", 80, 232,
                          footprint="LED_SMD:LED_0603_1608Metric", lcsc="C2286")
    sb.connect_net(d3, "2", "LED_CHG_A", stub=2.54)
    sb.connect_net(d3, "1", "LED_CHG_K", stub=2.54)

    r5 = sb.add_component("R", "R5", "1k", 122, 232,
                          footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C11702")
    sb.connect_net(r5, "1", "VBUS_5V", stub=2.54)
    sb.connect_net(r5, "2", "LED_FULL_A", stub=2.54)
    d4 = sb.add_component("LED", "D4", "LED_GRN_FULL", 158, 232,
                          footprint="LED_SMD:LED_0603_1608Metric", lcsc="C72043")
    sb.connect_net(d4, "2", "LED_FULL_A", stub=2.54)
    sb.connect_net(d4, "1", "LED_FULL_K", stub=2.54)

    # Battery Voltage Divider -> ESP32-S3 GPIO1 (ADC1_CH0)
    r7 = sb.add_component("R", "R7", "100k", 48, 260,
                          footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C25741")
    sb.connect_net(r7, "1", "VBAT", stub=2.54)
    sb.connect_net(r7, "2", "VBAT_ADC", stub=2.54)
    r8 = sb.add_component("R", "R8", "100k", 96, 260,
                          footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C25741")
    sb.connect_net(r8, "1", "VBAT_ADC", stub=2.54)
    sb.connect_net(r8, "2", "DGND", stub=2.54)
    c4 = sb.add_component("C", "C4", "100nF", 142, 260,
                          footprint="Capacitor_SMD:C_0402_1005Metric", lcsc="C1525")
    sb.connect_net(c4, "1", "VBAT_ADC", stub=2.54)
    sb.connect_net(c4, "2", "DGND", stub=2.54)

    # ==================================================================
    # 2. Dual-Rail Power Tree (SW1, TLV75733 1A, MT3608 5.52V -> ME6211 5.0V)
    # ==================================================================
    sw1 = sb.add_component("SW_SPDT", "SW1", "PWR_SLIDE", 248, 52,
                           footprint="Button_Switch_SMD:SW_SPDT_CK_JS102011SAQN", lcsc="C221660")
    sb.connect_net(sw1, "1", "V_SYS", stub=3.81)
    sb.connect_net(sw1, "2", "PWR_EN", stub=3.81)
    sb.connect_net(sw1, "3", "DGND", stub=3.81)

    r9 = sb.add_component("R", "R9", "100k", 248, 86,
                          footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C25741")
    sb.connect_net(r9, "1", "PWR_EN", stub=2.54)
    sb.connect_net(r9, "2", "DGND", stub=2.54)

    u3 = sb.add_component("TLV75733PDBVR", "U3", "TLV75733PDBVR", 342, 58,
                          footprint="Package_TO_SOT_SMD:SOT-23-5", lcsc="C485517")
    sb.connect_net(u3, "1", "V_SYS", stub=3.81)
    sb.connect_net(u3, "2", "DGND", stub=3.81)
    sb.connect_net(u3, "3", "PWR_EN", stub=3.81)
    sb.connect_nc(u3, "4")
    sb.connect_net(u3, "5", "3V3_DIG", stub=3.81)

    for ref, val, x, y, fp, lc, net in [
        ("C5", "10uF",  302, 92, "Capacitor_SMD:C_0805_2012Metric", "C15850", "V_SYS"),
        ("C6", "100nF", 326, 92, "Capacitor_SMD:C_0402_1005Metric", "C1525",  "V_SYS"),
        ("C7", "22uF",  368, 92, "Capacitor_SMD:C_0805_2012Metric", "C45783", "3V3_DIG"),
        ("C8", "100nF", 392, 92, "Capacitor_SMD:C_0402_1005Metric", "C1525",  "3V3_DIG"),
    ]:
        c = sb.add_component("C", ref, val, x, y, footprint=fp, lcsc=lc)
        sb.connect_net(c, "1", net, stub=2.54)
        sb.connect_net(c, "2", "DGND", stub=2.54)

    u4 = sb.add_component("MT3608", "U4", "MT3608", 290, 148,
                          footprint="Package_TO_SOT_SMD:SOT-23-6", lcsc="C84817")
    sb.connect_net(u4, "1", "BOOST_SW", stub=3.81)
    sb.connect_net(u4, "2", "DGND", stub=3.81)
    sb.connect_net(u4, "3", "BOOST_FB", stub=3.81)
    sb.connect_net(u4, "4", "PWR_EN", stub=3.81)
    sb.connect_net(u4, "5", "V_SYS", stub=3.81)
    sb.connect_nc(u4, "6")

    l1 = sb.add_component("L", "L1", "10uH_MWSA0503", 242, 134,
                          footprint="Inductor_SMD:L_Sunlord_MWSA0503S", lcsc="C408412")
    sb.connect_net(l1, "1", "V_SYS", stub=2.54)
    sb.connect_net(l1, "2", "BOOST_SW", stub=2.54)

    d2 = sb.add_component("D_Schottky", "D2", "SS34", 350, 134,
                          footprint="Diode_SMD:D_SMA", lcsc="C8678")
    sb.connect_net(d2, "2", "BOOST_SW", stub=2.54)
    sb.connect_net(d2, "1", "V_BOOST_5V5", stub=2.54)

    r10 = sb.add_component("R", "R10", "82k", 352, 166,
                           footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C4142")
    sb.connect_net(r10, "1", "V_BOOST_5V5", stub=2.54)
    sb.connect_net(r10, "2", "BOOST_FB", stub=2.54)

    r11 = sb.add_component("R", "R11", "10k", 392, 166,
                           footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C25744")
    sb.connect_net(r11, "1", "BOOST_FB", stub=2.54)
    sb.connect_net(r11, "2", "DGND", stub=2.54)

    for ref, val, x, y, fp, lc, net in [
        ("C9",  "22uF",  244, 186, "Capacitor_SMD:C_0805_2012Metric", "C45783", "V_SYS"),
        ("C10", "100nF", 268, 186, "Capacitor_SMD:C_0402_1005Metric", "C1525",  "V_SYS"),
        ("C11", "22uF",  314, 186, "Capacitor_SMD:C_0805_2012Metric", "C45783", "V_BOOST_5V5"),
        ("C12", "100nF", 338, 186, "Capacitor_SMD:C_0402_1005Metric", "C1525",  "V_BOOST_5V5"),
    ]:
        c = sb.add_component("C", ref, val, x, y, footprint=fp, lcsc=lc)
        sb.connect_net(c, "1", net, stub=2.54)
        sb.connect_net(c, "2", "DGND", stub=2.54)

    fb1 = sb.add_component("FerriteBead", "FB1", "600R@100MHz", 248, 224,
                           footprint="Inductor_SMD:L_0603_1608Metric", lcsc="C1002")
    sb.connect_net(fb1, "1", "V_BOOST_5V5", stub=2.54)
    sb.connect_net(fb1, "2", "V_LDO5_IN", stub=2.54)

    u5 = sb.add_component("ME6211C50M5G", "U5", "ME6211C50M5G", 326, 228,
                          footprint="Package_TO_SOT_SMD:SOT-23-5", lcsc="C236670")
    sb.connect_net(u5, "1", "V_LDO5_IN", stub=3.81)
    sb.connect_net(u5, "2", "AGND", stub=3.81)
    sb.connect_net(u5, "3", "3V3_DIG", stub=3.81)  # Gated by 3V3_DIG -> 0 mA leak when SW1 OFF!
    sb.connect_nc(u5, "4")
    sb.connect_net(u5, "5", "AVDD_5V", stub=3.81)

    for ref, val, x, y, fp, lc, net in [
        ("C13", "10uF",  266, 256, "Capacitor_SMD:C_0805_2012Metric", "C15850", "V_LDO5_IN"),
        ("C14", "100nF", 292, 256, "Capacitor_SMD:C_0402_1005Metric", "C1525",  "V_LDO5_IN"),
        ("C15", "10uF",  362, 256, "Capacitor_SMD:C_0805_2012Metric", "C15850", "AVDD_5V"),
        ("C16", "100nF", 388, 256, "Capacitor_SMD:C_0402_1005Metric", "C1525",  "AVDD_5V"),
    ]:
        c = sb.add_component("C", ref, val, x, y, footprint=fp, lcsc=lc)
        sb.connect_net(c, "1", net, stub=2.54)
        sb.connect_net(c, "2", "AGND", stub=2.54)

    r12 = sb.add_component("R", "R12", "0R_STAR_TIE", 422, 256,
                           footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C17168")
    sb.connect_net(r12, "1", "AGND", stub=2.54)
    sb.connect_net(r12, "2", "DGND", stub=2.54)

    # ==================================================================
    # 3. ESP32-S3-WROOM-1-N16R8 MCU, Controls & Status LEDs
    # ==================================================================
    u8 = sb.add_component(
        "ESP32-S3-WROOM-1", "U8", "ESP32-S3-WROOM-1-N16R8", 552, 118,
        footprint="RF_Module:ESP32-S3-WROOM-1", lcsc="C2913202",
    )
    sb.connect_net(u8, "2", "3V3_DIG", stub=3.81)
    sb.connect_net(u8, "3", "ESP_EN", stub=3.81)
    for i, pin_num in enumerate(["4", "5", "6", "7", "8", "9", "10", "11"]):
        sb.connect_net(u8, pin_num, f"CS{i}", stub=3.81)
    sb.connect_nc(u8, "12")
    sb.connect_net(u8, "13", "USB_DN", stub=3.81)
    sb.connect_net(u8, "14", "USB_DP", stub=3.81)
    sb.connect_nc(u8, "15")  # IO3 strapping NC
    sb.connect_nc(u8, "16")  # IO46 strapping NC
    sb.connect_nc(u8, "17")
    sb.connect_net(u8, "18", "DRDY_L1", stub=3.81)
    sb.connect_net(u8, "19", "ESP_MOSI", stub=3.81)
    sb.connect_net(u8, "20", "ESP_SCLK", stub=3.81)
    sb.connect_net(u8, "21", "MISO", stub=3.81)
    sb.connect_net(u8, "22", "ESP_START", stub=3.81)
    sb.connect_net(u8, "23", "ESP_RESET_N", stub=3.81)
    sb.connect_nc(u8, "24")
    sb.connect_net(u8, "25", "LED_STAT_DRV", stub=3.81)
    sb.connect_nc(u8, "26")  # IO45 strapping NC
    sb.connect_net(u8, "27", "ESP_BOOT", stub=3.81)
    for p in ["28", "29", "30", "31", "32", "33", "34", "35", "36", "37", "38"]:
        sb.connect_nc(u8, p)  # PSRAM GPIO35-37 & unused pins strictly NC!
    sb.connect_net(u8, "39", "VBAT_ADC", stub=3.81)
    sb.connect_power_bus(u8, ["1", "40", "41"], "DGND", bus_offset=6.35)

    c21 = sb.add_component("C", "C21", "10uF", 476, 210,
                           footprint="Capacitor_SMD:C_0805_2012Metric", lcsc="C15850")
    sb.connect_net(c21, "1", "3V3_DIG", stub=2.54)
    sb.connect_net(c21, "2", "DGND", stub=2.54)
    c22 = sb.add_component("C", "C22", "100nF", 500, 210,
                           footprint="Capacitor_SMD:C_0402_1005Metric", lcsc="C1525")
    sb.connect_net(c22, "1", "3V3_DIG", stub=2.54)
    sb.connect_net(c22, "2", "DGND", stub=2.54)

    r22 = sb.add_component("R", "R22", "10k", 528, 210,
                           footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C25744")
    sb.connect_net(r22, "1", "3V3_DIG", stub=2.54)
    sb.connect_net(r22, "2", "ESP_EN", stub=2.54)
    c23 = sb.add_component("C", "C23", "1uF_25V", 554, 210,
                           footprint="Capacitor_SMD:C_0402_1005Metric", lcsc="C52923")
    sb.connect_net(c23, "1", "ESP_EN", stub=2.54)
    sb.connect_net(c23, "2", "DGND", stub=2.54)

    sw2 = sb.add_component("SW_Push", "SW2", "RESET_BTN", 590, 210,
                           footprint="Button_Switch_SMD:SW_SPST_B3U-1000P", lcsc="C231329")
    sb.connect_net(sw2, "1", "ESP_EN", stub=2.54)
    sb.connect_net(sw2, "2", "DGND", stub=2.54)

    sw3 = sb.add_component("SW_Push", "SW3", "BOOT_BTN", 624, 210,
                           footprint="Button_Switch_SMD:SW_SPST_B3U-1000P", lcsc="C231329")
    sb.connect_net(sw3, "1", "ESP_BOOT", stub=2.54)
    sb.connect_net(sw3, "2", "DGND", stub=2.54)

    r23 = sb.add_component("R", "R23", "1k", 482, 248,
                           footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C11702")
    sb.connect_net(r23, "1", "3V3_DIG", stub=2.54)
    sb.connect_net(r23, "2", "LED_PWR_A", stub=2.54)
    d5 = sb.add_component("LED", "D5", "LED_GRN_PWR", 518, 248,
                          footprint="LED_SMD:LED_0603_1608Metric", lcsc="C72043")
    sb.connect_net(d5, "2", "LED_PWR_A", stub=2.54)
    sb.connect_net(d5, "1", "DGND", stub=2.54)

    r24 = sb.add_component("R", "R24", "1k", 566, 248,
                           footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C11702")
    sb.connect_net(r24, "1", "LED_STAT_DRV", stub=2.54)
    sb.connect_net(r24, "2", "LED_STAT_A", stub=2.54)
    d6 = sb.add_component("LED", "D6", "LED_BLU_STAT", 602, 248,
                          footprint="LED_SMD:LED_0603_1608Metric", lcsc="C72041")
    sb.connect_net(d6, "2", "LED_STAT_A", stub=2.54)
    sb.connect_net(d6, "1", "DGND", stub=2.54)

    # ==================================================================
    # 4. Master 2.048MHz Osc, SN74LVC244 Buffer & Shifted DIG_TOP (CS1..CS7)
    # ==================================================================
    y1 = sb.add_component("Osc_2M048", "Y1", "2.048MHz_10ppm", 706, 56,
                          footprint="Oscillator:Oscillator_SMD_EuroQuartz_XO53-4Pin_5.0x3.2mm", lcsc="C51822813")
    sb.connect_net(y1, "1", "OSC_OE", stub=3.81)
    sb.connect_net(y1, "2", "DGND", stub=3.81)
    sb.connect_net(y1, "3", "CLK_2M_RAW", stub=3.81)
    sb.connect_net(y1, "4", "3V3_DIG", stub=3.81)

    r16 = sb.add_component("R", "R16", "10k", 760, 48,
                           footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C25744")
    sb.connect_net(r16, "1", "3V3_DIG", stub=2.54)
    sb.connect_net(r16, "2", "OSC_OE", stub=2.54)
    c19 = sb.add_component("C", "C19", "100nF", 792, 48,
                           footprint="Capacitor_SMD:C_0402_1005Metric", lcsc="C1525")
    sb.connect_net(c19, "1", "3V3_DIG", stub=2.54)
    sb.connect_net(c19, "2", "DGND", stub=2.54)

    u7 = sb.add_component("SN74LVC244APWR", "U7", "SN74LVC244APWR", 706, 134,
                          footprint="Package_SO:TSSOP-20_4.4x6.5mm_P0.65mm", lcsc="C7668")
    sb.connect_net(u7, "1", "DGND", stub=3.81)
    sb.connect_net(u7, "2", "CLK_2M_RAW", stub=3.81)
    sb.connect_net(u7, "4", "ESP_SCLK", stub=3.81)
    sb.connect_net(u7, "6", "ESP_MOSI", stub=3.81)
    sb.connect_net(u7, "8", "ESP_START", stub=3.81)
    sb.connect_net(u7, "19", "DGND", stub=3.81)
    sb.connect_net(u7, "11", "ESP_RESET_N", stub=3.81)
    sb.connect_power_bus(u7, ["13", "15", "17"], "DGND", bus_offset=5.08)
    sb.connect_net(u7, "10", "DGND", stub=3.81)
    sb.connect_net(u7, "20", "3V3_DIG", stub=3.81)
    sb.connect_net(u7, "18", "CLK_2M_BUF", stub=3.81)
    sb.connect_net(u7, "16", "SCLK_BUF", stub=3.81)
    sb.connect_net(u7, "14", "MOSI_BUF", stub=3.81)
    sb.connect_net(u7, "12", "START_BUF", stub=3.81)
    sb.connect_net(u7, "9",  "RESET_BUF", stub=3.81)
    sb.connect_nc(u7, "7")
    sb.connect_nc(u7, "5")
    sb.connect_nc(u7, "3")

    c20 = sb.add_component("C", "C20", "100nF", 706, 184,
                           footprint="Capacitor_SMD:C_0402_1005Metric", lcsc="C1525")
    sb.connect_net(c20, "1", "3V3_DIG", stub=2.54)
    sb.connect_net(c20, "2", "DGND", stub=2.54)

    for idx, (src, dst) in enumerate([
        ("CLK_2M_BUF", "CLK_2M"),
        ("SCLK_BUF",   "SCLK"),
        ("MOSI_BUF",   "MOSI"),
        ("START_BUF",  "START"),
        ("RESET_BUF",  "RESET_N"),
    ], start=17):
        rx = sb.add_component("R", f"R{idx}", "33R", 762, 102 + (idx - 17) * 14,
                              footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C25105")
        sb.connect_net(rx, "1", src, stub=2.54)
        sb.connect_net(rx, "2", dst, stub=2.54)

    # Top Digital Stacking Socket J4 (2x10): SHIFTED -1 so existing AFE8 plugs directly on top as Layer 2..8!
    j4 = sb.add_component(
        "Conn_02x10", "J4", "DIG_TOP_2x10_F", 796, 212,
        footprint="Connector_PinSocket_2.00mm:PinSocket_2x10_P2.00mm_Vertical_SMD", lcsc="C2938449",
    )
    dig_top_map = {
        "1": "3V3_DIG", "2": "3V3_DIG", "3": "DGND", "4": "CLK_2M",
        "5": "DGND", "6": "SCLK", "7": "MOSI", "8": "MISO",
        "9": "START", "10": "RESET_N", "11": "DGND",
        # Pin 12 (DRDY) intentionally NC! On-board U9 drives DRDY_L1 directly -> zero contention with stacked layers!
        "13": "CS1", "14": "CS2", "15": "CS3", "16": "CS4",
        "17": "CS5", "18": "CS6", "19": "CS7", "20": "CS_TERM_HIGH",
    }
    for pin, net in dig_top_map.items():
        sb.connect_net(j4, pin, net, stub=3.81)
    sb.connect_nc(j4, "12")

    r39 = sb.add_component("R", "R39", "10k", 740, 246,
                           footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C25744")
    sb.connect_net(r39, "1", "CS_TERM_HIGH", stub=2.54)
    sb.connect_net(r39, "2", "3V3_DIG", stub=2.54)

    # ==================================================================
    # 5. On-Board Layer-1 ADS1299IPAG (U9: Ch 1-8, CS0, DRDY_L1) & EMI Filters
    # ==================================================================
    j5 = sb.add_component(
        "Conn_01x12", "J5", "ELEC_1x12", 42, 376,
        footprint="Connector_PinHeader_2.54mm:PinHeader_1x12_P2.54mm_Horizontal", lcsc="C725243",
    )
    sb.connect_net(j5, "1",  "AGND", stub=3.81)
    sb.connect_net(j5, "2",  "REF_EXT", stub=3.81)
    for ch in range(1, 9):
        sb.connect_net(j5, str(ch + 2), f"CH{ch}_EXT", stub=3.81)
    sb.connect_net(j5, "11", "BIAS_DRV", stub=3.81)
    sb.connect_net(j5, "12", "SHD_DRV", stub=3.81)

    # 8x Channel EMI Filters (R25..R32 = 4.7k, C24..C31 = 100pF C0G) + REF Filter (R33, C32)
    for ch in range(1, 9):
        y = 326 + (ch - 1) * 18.0
        rk = sb.add_component("R", f"R{24 + ch}", "4.7k", 112, y,
                              footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C25900")
        sb.connect_net(rk, "1", f"CH{ch}_EXT", stub=2.54)
        sb.connect_net(rk, "2", f"IN{ch}P_F", stub=2.54)

        ck = sb.add_component("C", f"C{23 + ch}", "100pF_C0G", 154, y,
                              footprint="Capacitor_SMD:C_0402_1005Metric", lcsc="C1546")
        sb.connect_net(ck, "1", f"IN{ch}P_F", stub=2.54)
        sb.connect_net(ck, "2", "AGND", stub=2.54)

    r33 = sb.add_component("R", "R33", "4.7k", 112, 476,
                           footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C25900")
    sb.connect_net(r33, "1", "REF_EXT", stub=2.54)
    sb.connect_net(r33, "2", "REF_BUS", stub=2.54)
    c32 = sb.add_component("C", "C32", "100pF_C0G", 154, 476,
                           footprint="Capacitor_SMD:C_0402_1005Metric", lcsc="C1546")
    sb.connect_net(c32, "1", "REF_BUS", stub=2.54)
    sb.connect_net(c32, "2", "AGND", stub=2.54)

    # On-Board Layer-1 ADS1299IPAGR (U9)
    u9 = sb.add_component(
        "ADS1299IPAG", "U9", "ADS1299IPAGR", 268, 390,
        footprint="Package_QFP:TQFP-64_10x10mm_P0.5mm", lcsc="C476817",
    )
    for ch in range(1, 9):
        sb.connect_net(u9, str(18 - 2 * ch), f"IN{ch}P_F", stub=3.81)
        sb.connect_nc(u9, str(17 - 2 * ch))
    sb.connect_net(u9, "17", "REF_BUS", stub=3.81)
    sb.connect_nc(u9, "18")
    sb.connect_nc(u9, "60")
    sb.connect_net(u9, "61", "BIAS_INV", stub=3.81)
    sb.connect_net(u9, "62", "BIAS_DRV", stub=3.81)
    sb.connect_net(u9, "63", "BIAS_OUT", stub=3.81)
    sb.connect_net(u9, "24", "VREFP_L", stub=3.81)
    sb.connect_net(u9, "25", "AGND", stub=3.81)
    sb.connect_net(u9, "28", "VCAP1_L", stub=3.81)
    sb.connect_net(u9, "30", "VCAP2_L", stub=3.81)
    sb.connect_net(u9, "55", "VCAP3_L", stub=3.81)
    sb.connect_net(u9, "26", "VCAP4_L", stub=3.81)

    sb.connect_net(u9, "40", "SCLK", stub=3.81)
    sb.connect_net(u9, "34", "MOSI", stub=3.81)
    sb.connect_net(u9, "43", "DOUT_L1", stub=3.81)
    sb.connect_net(u9, "39", "CS0", stub=3.81)        # Layer 1 chip select = CS0!
    sb.connect_net(u9, "47", "DRDY_L1", stub=3.81)    # Layer 1 /DRDY -> ESP32 GPIO10 directly!
    sb.connect_net(u9, "38", "START", stub=3.81)
    sb.connect_net(u9, "36", "RESET_N", stub=3.81)
    sb.connect_net(u9, "35", "PWDN_PU", stub=3.81)
    sb.connect_net(u9, "37", "CLK_2M", stub=3.81)
    sb.connect_net(u9, "52", "CLKSEL_PD", stub=3.81)
    sb.connect_power_bus(u9, ["41", "31"], "DGND", bus_offset=5.08)
    for nc_pin in ["27", "29", "42", "44", "45", "46", "64"]:
        sb.connect_nc(u9, nc_pin)  # Pin 64 RESERVED strictly NC per TI SBAS499C!

    sb.connect_power_bus(u9, ["19", "21", "22", "54", "56", "59"], "AVDD_5V", bus_offset=6.35)
    sb.connect_power_bus(u9, ["20", "23", "32", "53", "57", "58"], "AGND", bus_offset=12.70)
    sb.connect_power_bus(u9, ["48", "50"], "3V3_DIG", bus_offset=19.05)
    sb.connect_power_bus(u9, ["33", "49", "51"], "DGND", bus_offset=25.40)

    # U9 Local Pull-ups / Pull-downs / MISO 33R
    for ref, val, x, y, n1, n2, lc in [
        ("R34", "10k", 356, 332, "CLKSEL_PD", "DGND",    "C25744"),
        ("R35", "10k", 356, 356, "PWDN_PU",   "3V3_DIG", "C25744"),
        ("R36", "10k", 356, 380, "RESET_N",   "3V3_DIG", "C25744"),
        ("R37", "33R", 356, 404, "DOUT_L1",   "MISO",    "C25105"),
        ("R38", "10k", 356, 428, "CS0",       "3V3_DIG", "C25744"),
    ]:
        rr = sb.add_component("R", ref, val, x, y,
                              footprint="Resistor_SMD:R_0402_1005Metric", lcsc=lc)
        sb.connect_net(rr, "1", n1, stub=2.54)
        sb.connect_net(rr, "2", n2, stub=2.54)

    # U9 VREFP, VCAP1..4 (incl. 100uF Case-B Tantalum C35 & 25V VCAP3 C38) & Decoupling
    ads_caps = [
        ("C",           "C33", "10uF",      "Capacitor_SMD:C_0805_2012Metric",           "C15850", "VREFP_L", "AGND", 26,  526),
        ("C",           "C34", "100nF",     "Capacitor_SMD:C_0402_1005Metric",           "C1525",  "VREFP_L", "AGND", 52,  526),
        ("C_Polarized", "C35", "100uF_6V3", "Capacitor_Tantalum_SMD:CP_EIA-3528-21_Kemet-B", "C16133", "VCAP1_L", "AGND", 80, 526),
        ("C",           "C36", "100nF",     "Capacitor_SMD:C_0402_1005Metric",           "C1525",  "VCAP1_L", "AGND", 108, 526),
        ("C",           "C37", "1uF_25V",   "Capacitor_SMD:C_0402_1005Metric",           "C52923", "VCAP2_L", "AGND", 134, 526),
        ("C",           "C38", "1uF_25V",   "Capacitor_SMD:C_0402_1005Metric",           "C52923", "VCAP3_L", "AGND", 160, 526),
        ("C",           "C39", "100nF",     "Capacitor_SMD:C_0402_1005Metric",           "C1525",  "VCAP3_L", "AGND", 186, 526),
        ("C",           "C40", "1uF_25V",   "Capacitor_SMD:C_0402_1005Metric",           "C52923", "VCAP4_L", "AGND", 212, 526),
        ("C",           "C41", "10uF",      "Capacitor_SMD:C_0805_2012Metric",           "C15850", "AVDD_5V", "AGND", 240, 526),
        ("C",           "C42", "1uF_25V",   "Capacitor_SMD:C_0402_1005Metric",           "C52923", "AVDD_5V", "AGND", 266, 526),
        ("C",           "C43", "100nF",     "Capacitor_SMD:C_0402_1005Metric",           "C1525",  "AVDD_5V", "AGND", 292, 526),
        ("C",           "C44", "100nF",     "Capacitor_SMD:C_0402_1005Metric",           "C1525",  "AVDD_5V", "AGND", 318, 526),
        ("C",           "C45", "100nF",     "Capacitor_SMD:C_0402_1005Metric",           "C1525",  "AVDD_5V", "AGND", 344, 526),
        ("C",           "C46", "100nF",     "Capacitor_SMD:C_0402_1005Metric",           "C1525",  "AVDD_5V", "AGND", 370, 526),
        ("C",           "C47", "1uF_25V",   "Capacitor_SMD:C_0402_1005Metric",           "C52923", "3V3_DIG", "DGND", 396, 526),
        ("C",           "C48", "100nF",     "Capacitor_SMD:C_0402_1005Metric",           "C1525",  "3V3_DIG", "DGND", 414, 526),
        ("C",           "C49", "100nF",     "Capacitor_SMD:C_0402_1005Metric",           "C1525",  "3V3_DIG", "DGND", 432, 526),
    ]
    for sym, ref, val, fp, lc, n1, n2, cx, cy in ads_caps:
        c = sb.add_component(sym, ref, val, cx, cy, footprint=fp, lcsc=lc)
        sb.connect_net(c, "1", n1, stub=2.54)
        sb.connect_net(c, "2", n2, stub=2.54)

    # ==================================================================
    # 6. Shared RLD Feedback, OPA333 Shield Driver, ANA_TOP & Mechanical
    # ==================================================================
    r13 = sb.add_component("R", "R13", "1M", 500, 336,
                           footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C26087")
    sb.connect_net(r13, "1", "BIAS_INV", stub=2.54)
    sb.connect_net(r13, "2", "BIAS_OUT", stub=2.54)

    c17 = sb.add_component("C", "C17", "1.5nF", 500, 362,
                           footprint="Capacitor_SMD:C_0402_1005Metric", lcsc="C424827")
    sb.connect_net(c17, "1", "BIAS_INV", stub=2.54)
    sb.connect_net(c17, "2", "BIAS_OUT", stub=2.54)

    r14 = sb.add_component("R", "R14", "100k", 554, 348,
                           footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C25741")
    sb.connect_net(r14, "1", "BIAS_OUT", stub=2.54)
    sb.connect_net(r14, "2", "BIAS_DRV", stub=2.54)

    u6 = sb.add_component("OPA333AIDBVR", "U6", "OPA333AIDBVR", 522, 412,
                          footprint="Package_TO_SOT_SMD:SOT-23-5", lcsc="C30878")
    sb.connect_net(u6, "1", "SHD_BUF_OUT", stub=3.81)
    sb.connect_net(u6, "2", "AGND", stub=3.81)
    sb.connect_net(u6, "3", "BIAS_OUT", stub=3.81)
    sb.connect_net(u6, "4", "SHD_BUF_OUT", stub=3.81)
    sb.connect_net(u6, "5", "AVDD_5V", stub=3.81)

    c18 = sb.add_component("C", "C18", "100nF", 522, 452,
                           footprint="Capacitor_SMD:C_0402_1005Metric", lcsc="C1525")
    sb.connect_net(c18, "1", "AVDD_5V", stub=2.54)
    sb.connect_net(c18, "2", "AGND", stub=2.54)

    r15 = sb.add_component("R", "R15", "1k", 576, 412,
                           footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C11702")
    sb.connect_net(r15, "1", "SHD_BUF_OUT", stub=2.54)
    sb.connect_net(r15, "2", "SHD_DRV", stub=2.54)

    # Top Analog Stacking Socket J3 (2x6) — identical pinout to AFE8 J2/J3 (includes REF_BUS Pin 5!)
    j3 = sb.add_component(
        "Conn_02x06", "J3", "ANA_TOP_2x6_F", 700, 382,
        footprint="Connector_PinSocket_2.00mm:PinSocket_2x06_P2.00mm_Vertical_SMD", lcsc="C22373874",
    )
    ana_map = {
        "1": "AVDD_5V", "2": "AVDD_5V", "3": "AGND", "4": "AGND",
        "5": "REF_BUS", "6": "AGND", "7": "BIAS_INV", "8": "AGND",
        "9": "BIAS_OUT", "10": "BIAS_DRV", "11": "SHD_DRV", "12": "AGND",
    }
    for pin, net in ana_map.items():
        sb.connect_net(j3, pin, net, stub=3.81)

    for idx in range(1, 5):
        sb.add_component(
            "MountingHole", f"H{idx}", "M2.5_NPTH", 680 + idx * 24.0, 496,
            footprint="MountingHole:MountingHole_2.7mm_M2.5", lcsc="", in_bom=False, on_board=True,
        )

    sb.write_project(OUT_DIR)


if __name__ == "__main__":
    build_base8_schematic()
