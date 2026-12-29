#!/usr/bin/env python3
"""
Generate complete KiCad 7 Schematic & Project for `cheapBCI-Base`
(ESP32-S3-WROOM-1 Baseboard with USB-C, LiPo Power-Path, Dual-Rail 3.3V/5.0V Low-Noise Supply,
2.048MHz Buffered Master Clock, Shared RLD + OPA333 Shield Driver, and 8-Layer Stacking Bus).
"""
from pathlib import Path
from kicad_builder import SchematicBuilder

OUT_DIR = Path(__file__).resolve().parent.parent / "cheapBCI-Base"


def build_base_schematic():
    sb = SchematicBuilder(
        project_name="cheapBCI-Base",
        title="cheapBCI-Base: ESP32-S3 Master Controller & Low-Noise Power (1..8 AFE8)",
        rev="1.0",
        paper="A2",
    )

    # Clean functional blocks on A2 sheet (594 x 420 mm)
    sb.add_section_box(14, 18, 180, 145, "1. USB-C, ESD PROTECTION & LIPO CHARGER / POWER-PATH (TP4056 + AO3401A)")
    sb.add_section_box(14, 152, 180, 295, "2. DUAL-RAIL POWER TREE (TLV75733 1A DIG + MT3608 -> ME6211 5.0V ANA)")
    sb.add_section_box(14, 302, 180, 398, "3. SHARED RLD FEEDBACK, OPA333 SHIELD & ANALOG BUS (J3 2x6)")
    sb.add_section_box(190, 18, 390, 398, "4. ESP32-S3-WROOM-1-N16R8 MCU, BUTTONS, LEDS & BATTERY ADC")
    sb.add_section_box(400, 18, 578, 398, "5. 2.048MHz MASTER CLOCK, 74LVC244 BUS BUFFER & DIGITAL BUS (J4 2x10)")

    # Power flags for ERC completeness
    for idx, net in enumerate(["VBUS_5V", "VBAT", "V_SYS", "V_BOOST_5V5", "3V3_DIG", "AVDD_5V", "DGND", "AGND"]):
        sb.add_power_flag(net, 24 + idx * 17.78, 388)

    # ==================================================================
    # 1. USB-C, ESD & LiPo Charger + Power-Path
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
    sb.connect_power_bus(j1, ["A1", "B1", "A12", "B12", "S1"], "DGND", bus_offset=6.35)
    sb.connect_nc(j1, "A8")
    sb.connect_nc(j1, "B8")

    # CC1 / CC2 5.1k pull-downs (mandatory USB-C sink compliance!)
    for idx, cc in [(1, "USB_CC1"), (2, "USB_CC2")]:
        r = sb.add_component("R", f"R{idx}", "5.1k", 24 + (idx - 1) * 16.51, 118,
                             footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C25905")
        sb.connect_net(r, "1", cc, stub=2.54)
        sb.connect_net(r, "2", "DGND", stub=2.54)

    # USBLC6-2SC6 ESD Protection
    u1 = sb.add_component(
        "USBLC6-2SC6", "U1", "USBLC6-2SC6", 92, 54,
        footprint="Package_TO_SOT_SMD:SOT-23-6", lcsc="C7519",
    )
    sb.connect_net(u1, "1", "USB_DP_RAW", stub=3.81)
    sb.connect_net(u1, "3", "USB_DN_RAW", stub=3.81)
    sb.connect_net(u1, "2", "DGND", stub=3.81)
    sb.connect_net(u1, "6", "USB_DP", stub=3.81)
    sb.connect_net(u1, "4", "USB_DN", stub=3.81)
    sb.connect_net(u1, "5", "VBUS_5V", stub=3.81)

    c1 = sb.add_component("C", "C1", "100nF", 92, 82,
                          footprint="Capacitor_SMD:C_0402_1005Metric", lcsc="C1525")
    sb.connect_net(c1, "1", "VBUS_5V", stub=2.54)
    sb.connect_net(c1, "2", "DGND", stub=2.54)

    # JST-PH 2P Battery Header (J2)
    j2 = sb.add_component(
        "JST_PH_2P", "J2", "LIPO_1S_3V7", 156, 118,
        footprint="Connector_JST:JST_PH_S2B-PH-SM4-TB_1x02-1MP_P2.00mm_Horizontal", lcsc="C295747",
    )
    sb.connect_net(j2, "1", "VBAT", stub=3.81)
    sb.connect_net(j2, "2", "DGND", stub=3.81)
    sb.connect_net(j2, "MP", "DGND", stub=3.81)

    # TP4056 1A LiPo Charger (configured to 545 mA via R3 = 2.2k)
    u2 = sb.add_component(
        "TP4056", "U2", "TP4056", 148, 56,
        footprint="Package_SO:SOIC-8-1EP_3.9x4.9mm_P1.27mm_EP2.29x3mm", lcsc="C382139",
    )
    sb.connect_net(u2, "4", "VBUS_5V", stub=3.81)
    sb.connect_net(u2, "8", "VBUS_5V", stub=3.81)
    sb.connect_net(u2, "1", "DGND", stub=3.81)
    sb.connect_net(u2, "2", "CHG_PROG", stub=3.81)
    sb.connect_net(u2, "3", "DGND", stub=3.81)
    sb.connect_net(u2, "5", "VBAT", stub=3.81)
    sb.connect_net(u2, "7", "LED_CHG_K", stub=3.81)
    sb.connect_net(u2, "6", "LED_FULL_K", stub=3.81)
    sb.connect_net(u2, "9", "DGND", stub=3.81)

    r3 = sb.add_component("R", "R3", "2.2k", 114, 82,
                          footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C25879")
    sb.connect_net(r3, "1", "CHG_PROG", stub=2.54)
    sb.connect_net(r3, "2", "DGND", stub=2.54)

    c2 = sb.add_component("C", "C2", "10uF", 132, 88,
                          footprint="Capacitor_SMD:C_0805_2012Metric", lcsc="C15850")
    sb.connect_net(c2, "1", "VBUS_5V", stub=2.54)
    sb.connect_net(c2, "2", "DGND", stub=2.54)

    c3 = sb.add_component("C", "C3", "10uF", 148, 88,
                          footprint="Capacitor_SMD:C_0805_2012Metric", lcsc="C15850")
    sb.connect_net(c3, "1", "VBAT", stub=2.54)
    sb.connect_net(c3, "2", "DGND", stub=2.54)

    # Power-Path ORing: D1 (SS34) VBUS->V_SYS & Q1 (AO3401A) VBAT->V_SYS
    d1 = sb.add_component("D_Schottky", "D1", "SS34", 62, 118, rot=90,
                          footprint="Diode_SMD:D_SMA", lcsc="C8678")
    sb.connect_net(d1, "2", "VBUS_5V", stub=2.54)  # Anode
    sb.connect_net(d1, "1", "V_SYS", stub=2.54)    # Cathode

    q1 = sb.add_component("AO3401A", "Q1", "AO3401A", 104, 118,
                          footprint="Package_TO_SOT_SMD:SOT-23", lcsc="C15127")
    sb.connect_net(q1, "1", "VBUS_5V", stub=3.81)  # Gate (0V when USB unplugged -> ON)
    sb.connect_net(q1, "2", "V_SYS", stub=3.81)    # Source
    sb.connect_net(q1, "3", "VBAT", stub=3.81)     # Drain (body diode D->S)

    r6 = sb.add_component("R", "R6", "100k", 84, 134,
                          footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C25741")
    sb.connect_net(r6, "1", "VBUS_5V", stub=2.54)
    sb.connect_net(r6, "2", "DGND", stub=2.54)

    # Charger status LEDs (D3 Red CHG, D4 Green FULL)
    r4 = sb.add_component("R", "R4", "1k", 118, 134,
                          footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C11702")
    sb.connect_net(r4, "1", "VBUS_5V", stub=2.54)
    sb.connect_net(r4, "2", "LED_CHG_A", stub=2.54)
    d3 = sb.add_component("LED", "D3", "LED_RED_CHG", 132, 134,
                          footprint="LED_SMD:LED_0603_1608Metric", lcsc="C2286")
    sb.connect_net(d3, "2", "LED_CHG_A", stub=2.54)
    sb.connect_net(d3, "1", "LED_CHG_K", stub=2.54)

    r5 = sb.add_component("R", "R5", "1k", 148, 134,
                          footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C11702")
    sb.connect_net(r5, "1", "VBUS_5V", stub=2.54)
    sb.connect_net(r5, "2", "LED_FULL_A", stub=2.54)
    d4 = sb.add_component("LED", "D4", "LED_GRN_FULL", 164, 134,
                          footprint="LED_SMD:LED_0603_1608Metric", lcsc="C72043")
    sb.connect_net(d4, "2", "LED_FULL_A", stub=2.54)
    sb.connect_net(d4, "1", "LED_FULL_K", stub=2.54)

    # ==================================================================
    # 2. Power Switch, 3.3V Digital LDO (1A) & 5.52V Boost -> 5.0V Analog LDO
    # ==================================================================
    sw1 = sb.add_component("SW_SPDT", "SW1", "PWR_SLIDE", 38, 178,
                           footprint="Button_Switch_SMD:SW_SPDT_CK_JS102011SAQN", lcsc="C221660")
    sb.connect_net(sw1, "1", "DGND", stub=3.81)
    sb.connect_net(sw1, "2", "PWR_EN", stub=3.81)
    sb.connect_net(sw1, "3", "V_SYS", stub=3.81)

    r9 = sb.add_component("R", "R9", "100k", 64, 178,
                          footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C25741")
    sb.connect_net(r9, "1", "PWR_EN", stub=2.54)
    sb.connect_net(r9, "2", "DGND", stub=2.54)

    # 3.3V 1A Digital LDO (TLV75733PDBVR)
    u3 = sb.add_component("TLV75733PDBVR", "U3", "TLV75733PDBVR", 118, 178,
                          footprint="Package_TO_SOT_SMD:SOT-23-5", lcsc="C485517")
    sb.connect_net(u3, "1", "V_SYS", stub=3.81)
    sb.connect_net(u3, "3", "PWR_EN", stub=3.81)
    sb.connect_net(u3, "2", "DGND", stub=3.81)
    sb.connect_net(u3, "5", "3V3_DIG", stub=3.81)
    sb.connect_nc(u3, "4")

    for ref, val, fp, lcsc, x, n1 in [
        ("C5", "10uF", "Capacitor_SMD:C_0805_2012Metric", "C15850", 84, "V_SYS"),
        ("C6", "100nF", "Capacitor_SMD:C_0402_1005Metric", "C1525", 96, "V_SYS"),
        ("C7", "22uF", "Capacitor_SMD:C_0805_2012Metric", "C45783", 148, "3V3_DIG"),
        ("C8", "100nF", "Capacitor_SMD:C_0402_1005Metric", "C1525", 162, "3V3_DIG"),
    ]:
        c = sb.add_component("C", ref, val, x, 198, footprint=fp, lcsc=lcsc)
        sb.connect_net(c, "1", n1, stub=2.54)
        sb.connect_net(c, "2", "DGND", stub=2.54)

    # MT3608 Boost Converter (V_SYS -> 5.52V)
    u4 = sb.add_component("MT3608", "U4", "MT3608", 52, 232,
                          footprint="Package_TO_SOT_SMD:SOT-23-6", lcsc="C84817")
    sb.connect_net(u4, "5", "V_SYS", stub=3.81)
    sb.connect_net(u4, "4", "PWR_EN", stub=3.81)
    sb.connect_net(u4, "2", "DGND", stub=3.81)
    sb.connect_net(u4, "1", "BOOST_SW", stub=3.81)
    sb.connect_net(u4, "3", "BOOST_FB", stub=3.81)
    sb.connect_nc(u4, "6")

    l1 = sb.add_component("L", "L1", "10uH_MWSA0503", 86, 224, rot=90,
                          footprint="Inductor_SMD:L_Sunlord_MWSA0503S", lcsc="C408412")
    sb.connect_net(l1, "1", "V_SYS", stub=2.54)
    sb.connect_net(l1, "2", "BOOST_SW", stub=2.54)

    d2 = sb.add_component("D_Schottky", "D2", "SS34", 112, 224, rot=90,
                          footprint="Diode_SMD:D_SMA", lcsc="C8678")
    sb.connect_net(d2, "2", "BOOST_SW", stub=2.54)
    sb.connect_net(d2, "1", "V_BOOST_5V5", stub=2.54)

    # Feedback divider: 0.6V * (1 + 82k / 10k) = 5.52V
    r10 = sb.add_component("R", "R10", "82k", 86, 248,
                           footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C4142")
    sb.connect_net(r10, "1", "V_BOOST_5V5", stub=2.54)
    sb.connect_net(r10, "2", "BOOST_FB", stub=2.54)

    r11 = sb.add_component("R", "R11", "10k", 104, 248,
                           footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C25744")
    sb.connect_net(r11, "1", "BOOST_FB", stub=2.54)
    sb.connect_net(r11, "2", "DGND", stub=2.54)

    for ref, val, fp, lcsc, x, n1 in [
        ("C9", "22uF", "Capacitor_SMD:C_0805_2012Metric", "C45783", 24, "V_SYS"),
        ("C10", "100nF", "Capacitor_SMD:C_0402_1005Metric", "C1525", 38, "V_SYS"),
        ("C11", "22uF", "Capacitor_SMD:C_0805_2012Metric", "C45783", 122, "V_BOOST_5V5"),
        ("C12", "100nF", "Capacitor_SMD:C_0402_1005Metric", "C1525", 136, "V_BOOST_5V5"),
    ]:
        c = sb.add_component("C", ref, val, x, 266, footprint=fp, lcsc=lcsc)
        sb.connect_net(c, "1", n1, stub=2.54)
        sb.connect_net(c, "2", "DGND", stub=2.54)

    # Ferrite Pi-filter + ME6211C50M5G Low-Noise 5.0V Analog LDO + Star Ground Bridge R12
    fb1 = sb.add_component("FerriteBead", "FB1", "600R@100MHz", 156, 224, rot=90,
                           footprint="Inductor_SMD:L_0603_1608Metric", lcsc="C1002")
    sb.connect_net(fb1, "1", "V_BOOST_5V5", stub=2.54)
    sb.connect_net(fb1, "2", "V_LDO5_IN", stub=2.54)

    u5 = sb.add_component("ME6211C50M5G", "U5", "ME6211C50M5G", 158, 258,
                          footprint="Package_TO_SOT_SMD:SOT-23-5", lcsc="C236670")
    sb.connect_net(u5, "1", "V_LDO5_IN", stub=3.81)
    sb.connect_net(u5, "3", "3V3_DIG", stub=3.81)  # Gated cleanly OFF when SW1 is OFF!
    sb.connect_net(u5, "2", "AGND", stub=3.81)
    sb.connect_net(u5, "5", "AVDD_5V", stub=3.81)
    sb.connect_nc(u5, "4")

    for ref, val, fp, lcsc, x, n1 in [
        ("C13", "10uF", "Capacitor_SMD:C_0805_2012Metric", "C15850", 24, "V_LDO5_IN"),
        ("C14", "100nF", "Capacitor_SMD:C_0402_1005Metric", "C1525", 40, "V_LDO5_IN"),
        ("C15", "10uF", "Capacitor_SMD:C_0805_2012Metric", "C15850", 58, "AVDD_5V"),
        ("C16", "100nF", "Capacitor_SMD:C_0402_1005Metric", "C1525", 74, "AVDD_5V"),
    ]:
        c = sb.add_component("C", ref, val, x, 286, footprint=fp, lcsc=lcsc)
        sb.connect_net(c, "1", n1, stub=2.54)
        sb.connect_net(c, "2", "AGND", stub=2.54)

    # Single-point AGND <-> DGND star bridge (ONLY on Baseboard!)
    r12 = sb.add_component("R", "R12", "0R_STAR_TIE", 108, 286, rot=90,
                           footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C17168")
    sb.connect_net(r12, "1", "AGND", stub=2.54)
    sb.connect_net(r12, "2", "DGND", stub=2.54)

    # ==================================================================
    # 3. Shared RLD Feedback, OPA333 Shield Driver & Analog Bus (J3 2x6)
    # ==================================================================
    r13 = sb.add_component("R", "R13", "1M", 32, 326, rot=90,
                           footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C26087")
    sb.connect_net(r13, "1", "BIAS_INV", stub=2.54)
    sb.connect_net(r13, "2", "BIAS_OUT", stub=2.54)

    c17 = sb.add_component("C", "C17", "1.5nF", 32, 344, rot=90,
                           footprint="Capacitor_SMD:C_0402_1005Metric", lcsc="C424827")
    sb.connect_net(c17, "1", "BIAS_INV", stub=2.54)
    sb.connect_net(c17, "2", "BIAS_OUT", stub=2.54)

    r14 = sb.add_component("R", "R14", "100k", 32, 362, rot=90,
                           footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C25741")
    sb.connect_net(r14, "1", "BIAS_OUT", stub=2.54)
    sb.connect_net(r14, "2", "BIAS_DRV", stub=2.54)

    u6 = sb.add_component("OPA333AIDBVR", "U6", "OPA333AIDBVR", 82, 336,
                          footprint="Package_TO_SOT_SMD:SOT-23-5", lcsc="C30878")
    sb.connect_net(u6, "3", "BIAS_DRV", stub=3.81)
    sb.connect_net(u6, "4", "SHD_BUF_OUT", stub=3.81)
    sb.connect_net(u6, "5", "AVDD_5V", stub=3.81)
    sb.connect_net(u6, "1", "SHD_BUF_OUT", stub=3.81)
    sb.connect_net(u6, "2", "AGND", stub=3.81)

    c18 = sb.add_component("C", "C18", "100nF", 66, 362,
                           footprint="Capacitor_SMD:C_0402_1005Metric", lcsc="C1525")
    sb.connect_net(c18, "1", "AVDD_5V", stub=2.54)
    sb.connect_net(c18, "2", "AGND", stub=2.54)

    r15 = sb.add_component("R", "R15", "1k", 94, 362, rot=90,
                           footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C11702")
    sb.connect_net(r15, "1", "SHD_BUF_OUT", stub=2.54)
    sb.connect_net(r15, "2", "SHD_DRV", stub=2.54)

    # Analog Stacking Bus Female Socket J3 (2x6, exact match with AFE8!)
    j3 = sb.add_component(
        "Conn_02x06", "J3", "ANA_TOP_2x6_F", 148, 344,
        footprint="Connector_PinSocket_2.00mm:PinSocket_2x06_P2.00mm_Vertical_SMD", lcsc="C22373874",
    )
    for pnum, nname in [
        ("1", "AVDD_5V"), ("2", "AVDD_5V"),
        ("3", "AGND"), ("4", "AGND"),
        ("5", None),  # REF_BUS belongs to stacked AFE8 layers (unloaded on Baseboard!)
        ("6", "AGND"),
        ("7", "BIAS_INV"), ("8", "AGND"),
        ("9", "BIAS_OUT"), ("10", "BIAS_DRV"),
        ("11", "SHD_DRV"), ("12", "AGND"),
    ]:
        if nname is None:
            sb.connect_nc(j3, pnum)
        else:
            sb.connect_net(j3, pnum, nname, stub=3.81)

    # 4x M2.5 Isolated Mounting Holes (exact same coordinates as AFE8)
    for idx in range(1, 5):
        sb.add_component(
            "MountingHole", f"H{idx}", "M2.5_NPTH", 198 + idx * 16.51, 386,
            footprint="MountingHole:MountingHole_2.7mm_M2.5", lcsc="", in_bom=False, on_board=True,
        )

    # ==================================================================
    # 4. ESP32-S3-WROOM-1-N16R8 MCU, Controls, Status LEDs & Battery ADC
    # ==================================================================
    u8 = sb.add_component(
        "ESP32-S3-WROOM-1", "U8", "ESP32-S3-WROOM-1-N16R8", 290, 128,
        footprint="RF_Module:ESP32-S3-WROOM-1", lcsc="C2913202",
    )
    sb.connect_net(u8, "2", "3V3_DIG", stub=3.81)
    sb.connect_net(u8, "3", "ESP_EN", stub=3.81)
    # 8x CS0..CS7 on consecutive Pins 4..11 (GPIO4..7, 15..18)
    for i, pin_num in enumerate(["4", "5", "6", "7", "8", "9", "10", "11"]):
        sb.connect_net(u8, pin_num, f"CS{i}", stub=3.81)
    sb.connect_nc(u8, "12")                     # IO8 unused
    sb.connect_net(u8, "13", "USB_DN", stub=3.81)
    sb.connect_net(u8, "14", "USB_DP", stub=3.81)
    sb.connect_nc(u8, "15")                     # IO3 strapping
    sb.connect_nc(u8, "16")                     # IO46 strapping
    sb.connect_nc(u8, "17")                     # IO9 unused
    sb.connect_net(u8, "18", "DRDY_L1", stub=3.81)
    sb.connect_net(u8, "19", "ESP_MOSI", stub=3.81)
    sb.connect_net(u8, "20", "ESP_SCLK", stub=3.81)
    sb.connect_net(u8, "21", "MISO", stub=3.81)
    sb.connect_net(u8, "22", "ESP_START", stub=3.81)
    sb.connect_net(u8, "23", "ESP_RESET_N", stub=3.81)
    sb.connect_nc(u8, "24")                     # IO47 unused
    sb.connect_net(u8, "25", "LED_STAT_DRV", stub=3.81)
    sb.connect_nc(u8, "26")                     # IO45 strapping
    sb.connect_net(u8, "27", "ESP_BOOT", stub=3.81)
    # IO35..37 Octal PSRAM + unused GPIOs cleanly NC
    for nc_p in ["28", "29", "30", "31", "32", "33", "34", "35", "36", "37", "38"]:
        sb.connect_nc(u8, nc_p)
    sb.connect_net(u8, "39", "VBAT_ADC", stub=3.81)
    sb.connect_power_bus(u8, ["1", "40", "41"], "DGND", bus_offset=6.35)

    # ESP32 Decoupling, Reset RC, BOOT/RST Buttons, Battery Divider, PWR & STAT LEDs
    c21 = sb.add_component("C", "C21", "10uF", 212, 232,
                           footprint="Capacitor_SMD:C_0805_2012Metric", lcsc="C15850")
    sb.connect_net(c21, "1", "3V3_DIG", stub=2.54)
    sb.connect_net(c21, "2", "DGND", stub=2.54)

    c22 = sb.add_component("C", "C22", "100nF", 228, 232,
                           footprint="Capacitor_SMD:C_0402_1005Metric", lcsc="C1525")
    sb.connect_net(c22, "1", "3V3_DIG", stub=2.54)
    sb.connect_net(c22, "2", "DGND", stub=2.54)

    r22 = sb.add_component("R", "R22", "10k", 248, 232,
                           footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C25744")
    sb.connect_net(r22, "1", "3V3_DIG", stub=2.54)
    sb.connect_net(r22, "2", "ESP_EN", stub=2.54)

    c23 = sb.add_component("C", "C23", "1uF_25V", 266, 232,
                           footprint="Capacitor_SMD:C_0402_1005Metric", lcsc="C52923")
    sb.connect_net(c23, "1", "ESP_EN", stub=2.54)
    sb.connect_net(c23, "2", "DGND", stub=2.54)

    sw2 = sb.add_component("SW_Push", "SW2", "RESET_BTN", 286, 232,
                           footprint="Button_Switch_SMD:SW_SPST_B3U-1000P", lcsc="C231329")
    sb.connect_net(sw2, "1", "ESP_EN", stub=2.54)
    sb.connect_net(sw2, "2", "DGND", stub=2.54)

    sw3 = sb.add_component("SW_Push", "SW3", "BOOT_BTN", 312, 232,
                           footprint="Button_Switch_SMD:SW_SPST_B3U-1000P", lcsc="C231329")
    sb.connect_net(sw3, "1", "ESP_BOOT", stub=2.54)
    sb.connect_net(sw3, "2", "DGND", stub=2.54)

    # Battery Voltage Divider (VBAT -> 100k / 100k + 100nF -> VBAT_ADC)
    r7 = sb.add_component("R", "R7", "100k", 216, 286,
                          footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C25741")
    sb.connect_net(r7, "1", "VBAT", stub=2.54)
    sb.connect_net(r7, "2", "VBAT_ADC", stub=2.54)

    r8 = sb.add_component("R", "R8", "100k", 238, 286,
                          footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C25741")
    sb.connect_net(r8, "1", "VBAT_ADC", stub=2.54)
    sb.connect_net(r8, "2", "DGND", stub=2.54)

    c4 = sb.add_component("C", "C4", "100nF", 260, 286,
                          footprint="Capacitor_SMD:C_0402_1005Metric", lcsc="C1525")
    sb.connect_net(c4, "1", "VBAT_ADC", stub=2.54)
    sb.connect_net(c4, "2", "DGND", stub=2.54)

    # Power Green LED (D5) & Status Blue LED (D6)
    r23 = sb.add_component("R", "R23", "1k", 296, 286,
                           footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C11702")
    sb.connect_net(r23, "1", "3V3_DIG", stub=2.54)
    sb.connect_net(r23, "2", "LED_PWR_A", stub=2.54)
    d5 = sb.add_component("LED", "D5", "LED_GRN_PWR", 314, 286,
                          footprint="LED_SMD:LED_0603_1608Metric", lcsc="C72043")
    sb.connect_net(d5, "2", "LED_PWR_A", stub=2.54)
    sb.connect_net(d5, "1", "DGND", stub=2.54)

    r24 = sb.add_component("R", "R24", "1k", 342, 286,
                           footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C11702")
    sb.connect_net(r24, "1", "LED_STAT_DRV", stub=2.54)
    sb.connect_net(r24, "2", "LED_STAT_A", stub=2.54)
    d6 = sb.add_component("LED", "D6", "LED_BLU_STAT", 362, 286,
                          footprint="LED_SMD:LED_0603_1608Metric", lcsc="C72041")
    sb.connect_net(d6, "2", "LED_STAT_A", stub=2.54)
    sb.connect_net(d6, "1", "DGND", stub=2.54)

    # ==================================================================
    # 5. 2.048MHz Master Clock, SN74LVC244 Bus Buffer & Digital Bus (J4 2x10)
    # ==================================================================
    y1 = sb.add_component(
        "Osc_2M048", "Y1", "2.048MHz_10ppm", 436, 56,
        footprint="Oscillator:Oscillator_SMD_EuroQuartz_XO53-4Pin_5.0x3.2mm", lcsc="C51822813",
    )
    sb.connect_net(y1, "4", "3V3_DIG", stub=3.81)
    sb.connect_net(y1, "1", "OSC_OE", stub=3.81)
    sb.connect_net(y1, "3", "CLK_2M_RAW", stub=3.81)
    sb.connect_net(y1, "2", "DGND", stub=3.81)

    r16 = sb.add_component("R", "R16", "10k", 418, 86,
                           footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C25744")
    sb.connect_net(r16, "1", "3V3_DIG", stub=2.54)
    sb.connect_net(r16, "2", "OSC_OE", stub=2.54)

    c19 = sb.add_component("C", "C19", "100nF", 436, 86,
                           footprint="Capacitor_SMD:C_0402_1005Metric", lcsc="C1525")
    sb.connect_net(c19, "1", "3V3_DIG", stub=2.54)
    sb.connect_net(c19, "2", "DGND", stub=2.54)

    # SN74LVC244APWR Octal Buffer driving high-fanout 8-layer clock/SPI/sync lines
    u7 = sb.add_component(
        "SN74LVC244APWR", "U7", "SN74LVC244APWR", 442, 160,
        footprint="Package_SO:TSSOP-20_4.4x6.5mm_P0.65mm", lcsc="C7668",
    )
    sb.connect_net(u7, "1", "DGND", stub=3.81)
    sb.connect_net(u7, "2", "CLK_2M_RAW", stub=3.81)
    sb.connect_net(u7, "4", "ESP_SCLK", stub=3.81)
    sb.connect_net(u7, "6", "ESP_MOSI", stub=3.81)
    sb.connect_net(u7, "8", "ESP_START", stub=3.81)
    sb.connect_net(u7, "19", "DGND", stub=3.81)
    sb.connect_net(u7, "11", "ESP_RESET_N", stub=3.81)
    sb.connect_power_bus(u7, ["13", "15", "17"], "DGND", bus_offset=6.35)  # Tie unused CMOS inputs LOW!
    sb.connect_net(u7, "20", "3V3_DIG", stub=3.81)
    sb.connect_net(u7, "18", "CLK_2M_BUF", stub=3.81)
    sb.connect_net(u7, "16", "SCLK_BUF", stub=3.81)
    sb.connect_net(u7, "14", "MOSI_BUF", stub=3.81)
    sb.connect_net(u7, "12", "START_BUF", stub=3.81)
    sb.connect_net(u7, "10", "DGND", stub=3.81)
    sb.connect_net(u7, "9", "RESET_BUF", stub=3.81)
    for nc_o in ["7", "5", "3"]:
        sb.connect_nc(u7, nc_o)

    c20 = sb.add_component("C", "C20", "100nF", 436, 214,
                           footprint="Capacitor_SMD:C_0402_1005Metric", lcsc="C1525")
    sb.connect_net(c20, "1", "3V3_DIG", stub=2.54)
    sb.connect_net(c20, "2", "DGND", stub=2.54)

    # 5x 33R Series Termination Resistors right at SN74LVC244 outputs
    term_specs = [
        ("R17", "CLK_2M_BUF", "CLK_2M"),
        ("R18", "SCLK_BUF", "SCLK"),
        ("R19", "MOSI_BUF", "MOSI"),
        ("R20", "START_BUF", "START"),
        ("R21", "RESET_BUF", "RESET_N"),
    ]
    for idx, (ref, a, b) in enumerate(term_specs):
        r = sb.add_component("R", ref, "33R", 436, 250 + idx * 17.78, rot=90,
                             footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C25105")
        sb.connect_net(r, "1", a, stub=2.54)
        sb.connect_net(r, "2", b, stub=2.54)

    # Digital Stacking Bus Female Socket J4 (2x10, exact match with AFE8!)
    j4 = sb.add_component(
        "Conn_02x10", "J4", "DIG_TOP_2x10_F", 532, 160,
        footprint="Connector_PinSocket_2.00mm:PinSocket_2x10_P2.00mm_Vertical_SMD", lcsc="C2938449",
    )
    for pnum, nname in [
        ("1", "3V3_DIG"), ("2", "3V3_DIG"),
        ("3", "DGND"), ("4", "CLK_2M"),
        ("5", "DGND"), ("6", "SCLK"),
        ("7", "MOSI"), ("8", "MISO"),
        ("9", "START"), ("10", "RESET_N"),
        ("11", "DGND"), ("12", "DRDY_L1"),
        ("13", "CS0"), ("14", "CS1"),
        ("15", "CS2"), ("16", "CS3"),
        ("17", "CS4"), ("18", "CS5"),
        ("19", "CS6"), ("20", "CS7"),
    ]:
        sb.connect_net(j4, pnum, nname, stub=3.81)

    return sb.write_project(OUT_DIR)


if __name__ == "__main__":
    build_base_schematic()
