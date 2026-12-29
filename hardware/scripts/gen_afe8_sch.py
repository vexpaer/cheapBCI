#!/usr/bin/env python3
"""
Generate complete KiCad 7 Schematic & Project for `cheapBCI-AFE8`
(Stackable 8-Channel ADS1299 Acquisition Layer — stack 1 to 8 identical boards for 8–64 ch).
"""
from pathlib import Path
from kicad_builder import SchematicBuilder

OUT_DIR = Path(__file__).resolve().parent.parent / "cheapBCI-AFE8"


def build_afe8_schematic():
    sb = SchematicBuilder(
        project_name="cheapBCI-AFE8",
        title="cheapBCI-AFE8: Stackable 8-Ch ADS1299 AFE (1..8 Layers)",
        rev="1.0",
        paper="A3",
    )

    # Visual section boxes on A3 sheet (420 x 297 mm)
    sb.add_section_box(12, 18, 132, 206, "1. ELECTRODE HEADER (J1) & RF/EMI INPUT FILTERS (4.7k + 100pF C0G)")
    sb.add_section_box(138, 18, 276, 272, "2. ADS1299IPAG 8-CH 24-BIT AFE (U1) & DECOUPLING")
    sb.add_section_box(12, 212, 132, 272, "3. ANALOG STACKING BUS (J2 TOP / J3 BOT 2x6) & M2.5 HOLES")
    sb.add_section_box(282, 18, 408, 272, "4. DIGITAL STACKING BUS (J4 TOP / J5 BOT 2x10) — CS SHIFT & L1 DRDY")

    # Power flags (on AFE8, rails arrive via stacking connectors J3 & J5)
    sb.add_power_flag("AVDD_5V", 22, 262)
    sb.add_power_flag("AGND", 38, 262)
    sb.add_power_flag("3V3_DIG", 294, 262)
    sb.add_power_flag("DGND", 310, 262)

    # ------------------------------------------------------------------
    # 1. Electrode Header J1 (1x12 2.54mm R/A) & RC Input Filters
    # ------------------------------------------------------------------
    j1 = sb.add_component(
        "Conn_01x12", "J1", "ELEC_1x12", 26, 98,
        footprint="Connector_PinHeader_2.54mm:PinHeader_1x12_P2.54mm_Horizontal",
        lcsc="C725243",
    )
    elec_nets = [
        ("1", "AGND"),
        ("2", "REF_EXT"),
        ("3", "CH1_EXT"),
        ("4", "CH2_EXT"),
        ("5", "CH3_EXT"),
        ("6", "CH4_EXT"),
        ("7", "CH5_EXT"),
        ("8", "CH6_EXT"),
        ("9", "CH7_EXT"),
        ("10", "CH8_EXT"),
        ("11", "BIAS_DRV"),
        ("12", "SHD_DRV"),
    ]
    for pnum, nname in elec_nets:
        sb.connect_net(j1, pnum, nname, stub=3.81)

    # 8x Channel RC EMI Filters (R1..R8 = 4.7k C25900, C1..C8 = 100pF C0G C1546) + REF Filter (R9, C9)
    filter_specs = [(i, f"CH{i}_EXT", f"IN{i}P_F") for i in range(1, 9)] + [(9, "REF_EXT", "REF_BUS")]
    for idx, ext_net, filt_net in filter_specs:
        y = 35 + (idx - 1) * 19.05
        r = sb.add_component(
            "R", f"R{idx}", "4.7k", 76, y, rot=90,
            footprint="Resistor_SMD:R_0402_1005Metric", lcsc="C25900",
        )
        sb.connect_net(r, "1", ext_net, stub=2.54)
        sb.connect_net(r, "2", filt_net, stub=2.54)

        c = sb.add_component(
            "C", f"C{idx}", "100pF_C0G", 112, y, rot=0,
            footprint="Capacitor_SMD:C_0402_1005Metric", lcsc="C1546",
        )
        sb.connect_net(c, "1", filt_net, stub=2.54)
        sb.connect_net(c, "2", "AGND", stub=2.54)

    # ------------------------------------------------------------------
    # 2. ADS1299IPAG (U1) + VCAP / VREF / Supply Decoupling
    # ------------------------------------------------------------------
    u1 = sb.add_component(
        "ADS1299IPAG", "U1", "ADS1299IPAGR", 204, 114,
        footprint="Package_QFP:TQFP-64_10x10mm_P0.5mm", lcsc="C476817",
    )
    for ch in range(1, 9):
        pin_p = str(18 - 2 * ch)
        pin_n = str(17 - 2 * ch)
        sb.connect_net(u1, pin_p, f"IN{ch}P_F", stub=3.81)
        sb.connect_nc(u1, pin_n)

    sb.connect_net(u1, "17", "REF_BUS", stub=3.81)
    sb.connect_nc(u1, "18")
    sb.connect_nc(u1, "60")
    sb.connect_net(u1, "61", "BIAS_INV", stub=3.81)
    sb.connect_net(u1, "62", "BIAS_DRV", stub=3.81)
    sb.connect_net(u1, "63", "BIAS_OUT", stub=3.81)
    sb.connect_net(u1, "24", "VREFP_L", stub=3.81)
    sb.connect_net(u1, "25", "AGND", stub=3.81)
    sb.connect_net(u1, "28", "VCAP1_L", stub=3.81)
    sb.connect_net(u1, "30", "VCAP2_L", stub=3.81)
    sb.connect_net(u1, "55", "VCAP3_L", stub=3.81)
    sb.connect_net(u1, "26", "VCAP4_L", stub=3.81)

    sb.connect_net(u1, "40", "SCLK", stub=3.81)
    sb.connect_net(u1, "34", "MOSI", stub=3.81)
    sb.connect_net(u1, "43", "DOUT_L", stub=3.81)
    sb.connect_net(u1, "39", "CS_LOCAL", stub=3.81)
    sb.connect_net(u1, "47", "DRDY_LOCAL", stub=3.81)
    sb.connect_net(u1, "38", "START", stub=3.81)
    sb.connect_net(u1, "36", "RESET_N", stub=3.81)
    sb.connect_net(u1, "35", "PWDN_PU", stub=3.81)
    sb.connect_net(u1, "37", "CLK_2M", stub=3.81)
    sb.connect_net(u1, "52", "CLKSEL_PD", stub=3.81)
    sb.connect_power_bus(u1, ["41", "31"], "DGND", bus_offset=5.08)

    for nc_pin in ["42", "44", "45", "46", "27", "29", "64"]:
        sb.connect_nc(u1, nc_pin)

    # Clean vertical power buses for adjacent supply/GND pin clusters
    sb.connect_power_bus(u1, ["19", "21", "22", "54", "56", "59"], "AVDD_5V", bus_offset=6.35)
    sb.connect_power_bus(u1, ["20", "23", "32", "53", "57", "58"], "AGND", bus_offset=12.70)
    sb.connect_power_bus(u1, ["48", "50"], "3V3_DIG", bus_offset=19.05)
    sb.connect_power_bus(u1, ["33", "49", "51"], "DGND", bus_offset=25.40)

    # VREFP & VCAP1..4 Capacitors
    cap_specs_vcap = [
        ("C10", "C", "10uF", "Capacitor_SMD:C_0805_2012Metric", "C15850", "VREFP_L", "AGND"),
        ("C11", "C", "100nF", "Capacitor_SMD:C_0402_1005Metric", "C1525", "VREFP_L", "AGND"),
        ("C12", "C_Polarized", "100uF_6V3", "Capacitor_Tantalum_SMD:CP_EIA-3528-21_Kemet-B", "C16133", "VCAP1_L", "AGND"),
        ("C13", "C", "100nF", "Capacitor_SMD:C_0402_1005Metric", "C1525", "VCAP1_L", "AGND"),
        ("C14", "C", "1uF_25V", "Capacitor_SMD:C_0402_1005Metric", "C52923", "VCAP2_L", "AGND"),
        ("C15", "C", "1uF_25V", "Capacitor_SMD:C_0402_1005Metric", "C52923", "VCAP3_L", "AGND"),
        ("C16", "C", "100nF", "Capacitor_SMD:C_0402_1005Metric", "C1525", "VCAP3_L", "AGND"),
        ("C17", "C", "1uF_25V", "Capacitor_SMD:C_0402_1005Metric", "C52923", "VCAP4_L", "AGND"),
    ]
    for i, (ref, sym, val, fp, lcsc, n1, n2) in enumerate(cap_specs_vcap):
        c = sb.add_component(sym, ref, val, 147 + i * 16.51, 218, footprint=fp, lcsc=lcsc)
        sb.connect_net(c, "1", n1, stub=2.54)
        sb.connect_net(c, "2", n2, stub=2.54)

    # AVDD & DVDD Decoupling Capacitors
    cap_specs_pwr = [
        ("C18", "10uF", "Capacitor_SMD:C_0805_2012Metric", "C15850", "AVDD_5V", "AGND"),
        ("C19", "1uF_25V", "Capacitor_SMD:C_0402_1005Metric", "C52923", "AVDD_5V", "AGND"),
        ("C20", "100nF", "Capacitor_SMD:C_0402_1005Metric", "C1525", "AVDD_5V", "AGND"),
        ("C21", "100nF", "Capacitor_SMD:C_0402_1005Metric", "C1525", "AVDD_5V", "AGND"),
        ("C22", "100nF", "Capacitor_SMD:C_0402_1005Metric", "C1525", "AVDD_5V", "AGND"),
        ("C23", "100nF", "Capacitor_SMD:C_0402_1005Metric", "C1525", "AVDD_5V", "AGND"),
        ("C24", "1uF_25V", "Capacitor_SMD:C_0402_1005Metric", "C52923", "3V3_DIG", "DGND"),
        ("C25", "100nF", "Capacitor_SMD:C_0402_1005Metric", "C1525", "3V3_DIG", "DGND"),
        ("C26", "100nF", "Capacitor_SMD:C_0402_1005Metric", "C1525", "3V3_DIG", "DGND"),
    ]
    for i, (ref, val, fp, lcsc, n1, n2) in enumerate(cap_specs_pwr):
        c = sb.add_component("C", ref, val, 146 + i * 15.24, 250, footprint=fp, lcsc=lcsc)
        sb.connect_net(c, "1", n1, stub=2.54)
        sb.connect_net(c, "2", n2, stub=2.54)

    # Local Digital Pull-ups / Pull-downs & MISO Source Termination
    dig_res = [
        ("R10", "10k", "C25744", "CLKSEL_PD", "DGND"),
        ("R11", "10k", "C25744", "PWDN_PU", "3V3_DIG"),
        ("R12", "10k", "C25744", "RESET_N", "3V3_DIG"),
        ("R13", "33R", "C25105", "DOUT_L", "MISO"),
        ("R14", "10k", "C25744", "CS_LOCAL", "3V3_DIG"),
        ("R15", "10k", "C25744", "CS_TERM_HIGH", "3V3_DIG"),
    ]
    for i, (ref, val, lcsc, n1, n2) in enumerate(dig_res):
        r = sb.add_component(
            "R", ref, val, 296 + i * 19.05, 224,
            footprint="Resistor_SMD:R_0402_1005Metric", lcsc=lcsc,
        )
        sb.connect_net(r, "1", n1, stub=2.54)
        sb.connect_net(r, "2", n2, stub=2.54)

    # ------------------------------------------------------------------
    # 3. Analog Stacking Bus: J2 (Top Female, F.Cu) <-> J3 (Bot Male, B.Cu)
    # ------------------------------------------------------------------
    ana_pins = [
        ("1", "AVDD_5V"), ("2", "AVDD_5V"),
        ("3", "AGND"), ("4", "AGND"),
        ("5", "REF_BUS"), ("6", "AGND"),
        ("7", "BIAS_INV"), ("8", "AGND"),
        ("9", "BIAS_OUT"), ("10", "BIAS_DRV"),
        ("11", "SHD_DRV"), ("12", "AGND"),
    ]
    j3 = sb.add_component(
        "Conn_02x06", "J3", "ANA_BOT_2x6_M", 44, 240,
        footprint="Connector_PinHeader_2.00mm:PinHeader_2x06_P2.00mm_Vertical_SMD",
        lcsc="C917611",
    )
    j2 = sb.add_component(
        "Conn_02x06", "J2", "ANA_TOP_2x6_F", 100, 240,
        footprint="Connector_PinSocket_2.00mm:PinSocket_2x06_P2.00mm_Vertical_SMD",
        lcsc="C22373874",
    )
    for pnum, nname in ana_pins:
        sb.connect_net(j3, pnum, nname, stub=3.81)
        sb.connect_net(j2, pnum, nname, stub=3.81)

    for idx in range(1, 5):
        sb.add_component(
            "MountingHole", f"H{idx}", "M2.5_NPTH", 58 + idx * 15.24, 263,
            footprint="MountingHole:MountingHole_2.7mm_M2.5", lcsc="", in_bom=False, on_board=True,
        )

    # ------------------------------------------------------------------
    # 4. Digital Stacking Bus: J5 (Bot Male, B.Cu) -> J4 (Top Female, F.Cu)
    # ------------------------------------------------------------------
    j5 = sb.add_component(
        "Conn_02x10", "J5", "DIG_BOT_2x10_M", 316, 114,
        footprint="Connector_PinHeader_2.00mm:PinHeader_2x10_P2.00mm_Vertical_SMD",
        lcsc="C917615",
    )
    j4 = sb.add_component(
        "Conn_02x10", "J4", "DIG_TOP_2x10_F", 374, 114,
        footprint="Connector_PinSocket_2.00mm:PinSocket_2x10_P2.00mm_Vertical_SMD",
        lcsc="C2938449",
    )

    dig_bot_map = [
        ("1", "3V3_DIG"), ("2", "3V3_DIG"),
        ("3", "DGND"), ("4", "CLK_2M"),
        ("5", "DGND"), ("6", "SCLK"),
        ("7", "MOSI"), ("8", "MISO"),
        ("9", "START"), ("10", "RESET_N"),
        ("11", "DGND"), ("12", "DRDY_LOCAL"),
        ("13", "CS_LOCAL"), ("14", "CS_S0"),
        ("15", "CS_S1"), ("16", "CS_S2"),
        ("17", "CS_S3"), ("18", "CS_S4"),
        ("19", "CS_S5"), ("20", "CS_S6"),
    ]
    dig_top_map = [
        ("1", "3V3_DIG"), ("2", "3V3_DIG"),
        ("3", "DGND"), ("4", "CLK_2M"),
        ("5", "DGND"), ("6", "SCLK"),
        ("7", "MOSI"), ("8", "MISO"),
        ("9", "START"), ("10", "RESET_N"),
        ("11", "DGND"), ("12", None),          # NC! Prevents Layer 2..8 DRDY contention!
        ("13", "CS_S0"), ("14", "CS_S1"),      # Shifted -1 from J5 pins 14..20!
        ("15", "CS_S2"), ("16", "CS_S3"),
        ("17", "CS_S4"), ("18", "CS_S5"),
        ("19", "CS_S6"), ("20", "CS_TERM_HIGH"),
    ]
    for pnum, nname in dig_bot_map:
        sb.connect_net(j5, pnum, nname, stub=3.81)
    for pnum, nname in dig_top_map:
        if nname is None:
            sb.connect_nc(j4, pnum)
        else:
            sb.connect_net(j4, pnum, nname, stub=3.81)

    sb.add_text(
        "LEGO CS-SHIFT: J5.P13->U1.~CS; J5.P14..20->J4.P13..19; J4.P20->10k->3V3; J4.P12=NC.",
        286, 192, size=1.35,
    )

    return sb.write_project(OUT_DIR)


if __name__ == "__main__":
    build_afe8_schematic()
