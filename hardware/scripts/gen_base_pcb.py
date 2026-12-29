#!/usr/bin/env python3
"""
Generate 4-layer KiCad 7 PCB for `cheapBCI-Base` (88.0 x 46.0 mm, Top-side F.Cu components ONLY
for JLCPCB Economic 1-sided PCBA!) using `/usr/bin/python3` (`pcbnew` 7.0.11).

Left 60.0 x 46.0 mm overlaps `cheapBCI-AFE8` with 0.000 mm mechanical tolerance;
Right 28.0 x 46.0 mm is the exposed RF antenna (X = 81.75..88.0, 4-layer copper keepout),
USB-C, visible status LED, and RESET/BOOT button terrace.
"""
import json
from pathlib import Path
import pcbnew

from pcb_router import (
    GridRouter,
    add_silk_text,
    add_zone,
    assign_nets_from_spec,
    configure_board_4layer,
    finalize_and_drc,
    load_footprint,
    to_mm,
)

BOARD_DIR = Path(__file__).resolve().parent.parent / "cheapBCI-Base"
SPEC_PATH = BOARD_DIR / "cheapBCI-Base_spec.json"
PCB_PATH = BOARD_DIR / "cheapBCI-Base.kicad_pcb"
DRC_PATH = BOARD_DIR / "cheapBCI-Base_drc.rpt"

W, H = 88.0, 46.0


def build_base_pcb():
    spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
    comps = spec["components"]
    board = pcbnew.BOARD()
    configure_board_4layer(board, W, H)

    def place(ref, x, y, rot=0.0, ref_offset=None):
        c = comps[ref]
        return load_footprint(
            board, c["footprint"], ref, c["value"], x, y, rot=rot,
            bottom=False, lcsc=c["lcsc"], hide_val=True, ref_offset=ref_offset,
        )

    # ------------------------------------------------------------------
    # 1. Exact Stacking Landmarks (0.000 mm match with cheapBCI-AFE8!)
    # ------------------------------------------------------------------
    place("H1", 4.0, 4.0, ref_offset=(0, -2.5))
    place("H2", 56.0, 4.0, ref_offset=(0, -2.5))
    place("H3", 4.0, 42.0, ref_offset=(0, 2.5))
    place("H4", 56.0, 42.0, ref_offset=(0, 2.5))

    # Top Female Stacking Sockets (exact same coordinates as AFE8 J2/J4!)
    place("J3", 13.0, 23.0, rot=0.0, ref_offset=(0.0, -7.8))    # ANA_TOP 2x6
    place("J4", 52.0, 23.0, rot=0.0, ref_offset=(0.0, -11.8))   # DIG_TOP 2x10

    # ------------------------------------------------------------------
    # 2. Analog Zone: Shared RLD, OPA333 Shield Driver & ME6211 5.0V LDO (X < 25.0)
    # ------------------------------------------------------------------
    place("R13", 4.2, 11.5, rot=0.0, ref_offset=(0, -1.3))      # 1M RLD FB
    place("C17", 4.2, 14.0, rot=0.0, ref_offset=(0, -1.3))      # 1.5nF RLD FB
    place("R14", 4.2, 16.5, rot=0.0, ref_offset=(0, -1.3))      # 100k RLD LIM
    place("U6",  4.2, 21.0, rot=0.0, ref_offset=(0, -2.6))      # OPA333 Shield Buf
    place("C18", 4.2, 25.5, rot=0.0, ref_offset=(0, 1.3))       # 100nF OPA333
    place("R15", 4.2, 28.5, rot=0.0, ref_offset=(0, 1.3))       # 1k SHD ISO

    place("C15", 13.0, 6.5,  rot=0.0, ref_offset=(0, -2.0))     # 10uF AVDD_5V
    place("C16", 13.0, 10.5, rot=0.0, ref_offset=(0, -1.3))     # 100nF AVDD_5V
    place("U5",  19.0, 11.5, rot=0.0, ref_offset=(0, -2.6))     # ME6211C50M5G 5.0V LDO
    place("C13", 19.0, 6.0,  rot=0.0, ref_offset=(0, -2.0))     # 10uF V_LDO5_IN
    place("C14", 23.2, 11.5, rot=90.0, ref_offset=(1.6, 0))     # 100nF V_LDO5_IN
    place("FB1", 23.5, 6.0,  rot=0.0, ref_offset=(0, -1.7))     # 600R Ferrite Bead
    place("R12", 23.2, 16.0, rot=0.0, ref_offset=(0, -1.3))     # 0R AGND<->DGND Star Tie

    # Battery Voltage Divider (clear of H3, J3, J2)
    place("R7", 13.0, 32.5, rot=0.0, ref_offset=(0, -1.3))      # 100k VBAT top
    place("R8", 13.0, 35.2, rot=0.0, ref_offset=(0, -1.3))      # 100k VBAT bot
    place("C4", 13.0, 38.0, rot=0.0, ref_offset=(0, 1.4))       # 100nF VBAT_ADC

    # ------------------------------------------------------------------
    # 3. Power Management Zone: SW1, MT3608 Boost, TLV75733 1A, TP4056 & J2 Battery
    # ------------------------------------------------------------------
    # Edge-actuated Power Slide Switch at top edge (rot=180 -> actuator faces -Y edge)
    place("SW1", 32.5, 4.6, rot=180.0, ref_offset=(0, 5.2))
    place("R9",  32.5, 10.8, rot=0.0, ref_offset=(2.4, 0))      # 100k PWR_EN PD

    # MT3608 5.52V Shielded Boost Converter
    place("R10", 27.5, 13.5, rot=0.0, ref_offset=(0, -1.3))     # 82k FB
    place("R11", 27.5, 16.0, rot=0.0, ref_offset=(0, 1.3))      # 10k FB
    place("U4",  32.2, 15.0, rot=0.0, ref_offset=(0, -2.6))     # MT3608
    place("C11", 27.2, 20.5, rot=90.0, ref_offset=(-2.0, 0))    # 22uF V_BOOST_5V5
    place("C12", 27.2, 24.2, rot=0.0, ref_offset=(-2.0, 0))     # 100nF V_BOOST_5V5
    place("L1",  32.5, 22.0, rot=0.0, ref_offset=(0, -3.6))     # MWSA0503S 10uH Shielded
    place("D2",  28.5, 28.0, rot=0.0, ref_offset=(0, -2.5))     # SS34 Boost Diode
    place("C9",  35.0, 28.0, rot=90.0, ref_offset=(0, -2.6))    # 22uF V_SYS
    place("C10", 37.5, 28.0, rot=90.0, ref_offset=(0, -2.6))    # 100nF V_SYS

    # TLV75733PDBVR 1A 3.3V Digital LDO (clear of SW1, H2, J4)
    place("C5",  40.8, 4.5,  rot=0.0, ref_offset=(0, -1.9))     # 10uF V_SYS
    place("C6",  44.6, 4.5,  rot=0.0, ref_offset=(0, -1.3))     # 100nF V_SYS
    place("U3",  43.0, 8.8,  rot=0.0, ref_offset=(0, -2.5))     # TLV75733
    place("C7",  48.6, 4.5,  rot=0.0, ref_offset=(0, -1.9))     # 22uF 3V3_DIG
    place("C8",  48.6, 8.8,  rot=0.0, ref_offset=(0, 1.4))      # 100nF 3V3_DIG

    # LiPo JST-PH 2P (bottom edge opening +Y), TP4056 Charger & AO3401A Power-Path
    place("J2",  23.5, 40.5, rot=0.0, ref_offset=(0, -6.0))     # JST-PH 2P Battery
    place("C3",  30.5, 37.2, rot=90.0, ref_offset=(0, -2.6))    # 10uF VBAT
    place("U2",  36.2, 37.2, rot=0.0, ref_offset=(0, -3.6))     # TP4056 ESOP-8
    place("R3",  36.2, 42.5, rot=0.0, ref_offset=(0, 1.5))      # 2.2k PROG (545mA)
    place("C2",  42.0, 37.2, rot=90.0, ref_offset=(0, -2.6))    # 10uF VBUS
    place("Q1",  42.5, 32.0, rot=0.0, ref_offset=(0, -2.5))     # AO3401A Power-Path
    place("R6",  37.5, 32.0, rot=0.0, ref_offset=(0, -1.3))     # 100k VBUS Gate PD
    place("D1",  47.2, 41.5, rot=0.0, ref_offset=(0, -2.5))     # SS34 VBUS ORing

    # ------------------------------------------------------------------
    # 4. Master 2.048MHz Clock & SN74LVC244 Bus Buffer + 5x 33R Series Termination
    # ------------------------------------------------------------------
    place("Y1",  41.5, 14.2, rot=0.0, ref_offset=(0, -2.8))     # 2.048MHz 5032-4P
    place("R16", 37.2, 13.5, rot=0.0, ref_offset=(-1.8, 0))     # 10k OSC OE
    place("C19", 37.2, 16.0, rot=0.0, ref_offset=(-1.8, 0))     # 100nF OSC VDD
    place("U7",  41.5, 22.0, rot=0.0, ref_offset=(0, -4.3))     # SN74LVC244 TSSOP-20
    place("C20", 41.5, 27.5, rot=0.0, ref_offset=(0, 1.4))      # 100nF BUF VCC

    # 5x 33R Series Termination Resistors cleanly between U7 (X<=45.38) and J4 (X>=46.97)
    for idx, y_r in enumerate([17.4, 19.7, 22.0, 24.3, 26.6], start=17):
        place(f"R{idx}", 46.15, y_r, rot=90.0, ref_offset=(0, 0))

    # ------------------------------------------------------------------
    # 5. Exposed Right-Side RF & User-Interface Terrace (X = 60..88)
    # ------------------------------------------------------------------
    # ESP32-S3-WROOM-1 rotated 270 deg: body X=[61.55..81.75], Y=[13.25..32.75]
    # Antenna strictly at X=[81.75..88.0] (100% open air & 4-layer copper keepout!)
    place("U8",  75.0, 23.0, rot=270.0, ref_offset=(0, 0))

    # Top-Right Terrace (Y < 13.0, X <= 80.5 — completely outside U8 courtyard!)
    place("C21", 62.5, 9.8,  rot=0.0, ref_offset=(0, 1.8))      # 10uF ESP 3V3
    place("C22", 66.5, 9.8,  rot=0.0, ref_offset=(0, 1.5))      # 100nF ESP 3V3
    place("R22", 69.5, 9.8,  rot=0.0, ref_offset=(0, 1.5))      # 10k ESP EN PU
    place("C23", 72.5, 9.8,  rot=0.0, ref_offset=(0, 1.5))      # 1uF ESP EN delay

    # Tactile Switches (RESET & BOOT) on exposed top-right terrace
    place("SW2", 77.5, 9.5,  rot=0.0, ref_offset=(0, 2.5))      # RESET
    place("SW3", 77.5, 4.2,  rot=0.0, ref_offset=(0, -2.5))     # BOOT

    # 4x Visible Status LEDs (CHG, FULL, PWR, STAT) on top-right edge
    place("D3",  62.5, 3.0,  rot=0.0, ref_offset=(0, -1.6))     # Red CHG
    place("R4",  62.5, 5.8,  rot=0.0, ref_offset=(0, 1.4))      # 1k
    place("D4",  66.0, 3.0,  rot=0.0, ref_offset=(0, -1.6))     # Green FULL
    place("R5",  66.0, 5.8,  rot=0.0, ref_offset=(0, 1.4))      # 1k
    place("D5",  69.5, 3.0,  rot=0.0, ref_offset=(0, -1.6))     # Green PWR
    place("R23", 69.5, 5.8,  rot=0.0, ref_offset=(0, 1.4))      # 1k
    place("D6",  73.0, 3.0,  rot=0.0, ref_offset=(0, -1.6))     # Blue STAT
    place("R24", 73.0, 5.8,  rot=0.0, ref_offset=(0, 1.4))      # 1k

    # Bottom-Right Terrace (Y > 33.0, X <= 81.0 — completely outside U8 courtyard!)
    place("J1",  72.0, 41.8, rot=0.0, ref_offset=(0, -6.2))     # USB-C TYPE-C-31-M-12
    place("U1",  63.2, 36.2, rot=0.0, ref_offset=(0, -2.6))     # USBLC6-2SC6 ESD
    place("C1",  63.2, 39.8, rot=0.0, ref_offset=(-1.9, 0))     # 100nF VBUS ESD
    place("R1",  63.2, 42.6, rot=0.0, ref_offset=(-1.9, 0))     # 5.1k CC1
    place("R2",  79.5, 40.5, rot=90.0, ref_offset=(0, -2.0))    # 5.1k CC2

    # ------------------------------------------------------------------
    # 6. Silkscreen Board Legends & Safety Markings (all >= 0.85 mm height!)
    # ------------------------------------------------------------------
    add_silk_text(board, "cheapBCI-Base v1.0", 15.0, 2.5, size=1.0, thickness=0.15)
    add_silk_text(board, "ON  OFF", 32.5, 1.2, size=0.85, thickness=0.15)
    add_silk_text(board, "+ -", 23.5, 33.8, size=0.95, thickness=0.15)
    add_silk_text(board, "LiPo", 18.0, 41.0, size=0.85, thickness=0.15)
    add_silk_text(board, "USB-C", 72.0, 34.4, size=0.85, thickness=0.15)
    add_silk_text(board, "ANTENNA KEEPOUT", 84.8, 23.0, size=0.85, thickness=0.15, angle=90)
    add_silk_text(board, "cheapBCI-Base v1.0 (BATTERY ONLY ON HUMAN SUBJECTS)", 41.0, 23.0,
                  size=1.0, thickness=0.15, layer=pcbnew.B_SilkS, mirrored=True)

    # ------------------------------------------------------------------
    # 7. Bind Nets & Define 4-Layer Split Planes + RF Antenna Keepout
    # ------------------------------------------------------------------
    net_map = assign_nets_from_spec(board, spec)

    # RF Antenna Keepout across ALL 4 copper layers under ESP32-S3 PCB antenna (X >= 81.75)
    ANT_KEEPOUT = (81.5, 0.0, 88.0, 46.0)
    add_zone(board, "", pcbnew.F_Cu, ANT_KEEPOUT, is_keepout=True,
             keepout_layers=[pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu])

    # In1.Cu (L2) + B.Cu (L4) Split Ground Planes (AGND left X<=24.5, DGND right X=25.5..81.2)
    AGND_RECT = (0.4, 0.4, 24.5, 45.6)
    DGND_RECT = (25.5, 0.4, 81.2, 45.6)
    add_zone(board, "AGND", pcbnew.In1_Cu, AGND_RECT, priority=0, clearance=0.20)
    add_zone(board, "DGND", pcbnew.In1_Cu, DGND_RECT, priority=0, clearance=0.20)
    add_zone(board, "AGND", pcbnew.B_Cu, AGND_RECT, priority=0, clearance=0.22, full_connect=True)
    add_zone(board, "DGND", pcbnew.B_Cu, DGND_RECT, priority=0, clearance=0.22, full_connect=True)

    # In2.Cu (L3): Power Pours (AVDD_5V left, 3V3_DIG right strictly X <= 81.0)
    AVDD_RECT = (2.0, 5.0, 24.0, 38.0)
    DIG3V3_RECT = (38.0, 3.0, 81.0, 38.0)
    add_zone(board, "AVDD_5V", pcbnew.In2_Cu, AVDD_RECT, priority=0, clearance=0.20)
    add_zone(board, "3V3_DIG", pcbnew.In2_Cu, DIG3V3_RECT, priority=0, clearance=0.20)

    # ------------------------------------------------------------------
    # 8. Fast Exact Multi-Layer Routing (`F.Cu` & `B.Cu`, 0.125mm exact grid)
    # ------------------------------------------------------------------
    router = GridRouter(
        board, W, H, grid_mm=0.125, clearance_mm=0.165,
        default_track_mm=0.18, via_diam_mm=0.60, via_drill_mm=0.30,
        edge_margin_mm=0.45, keepouts=[ANT_KEEPOUT],
        route_layers=[pcbnew.F_Cu, pcbnew.B_Cu],
    )

    # Step 8a-0: Textbook interleaved USB-C D+/D- pair bridges at J1 + internal DGND spine under U7!
    fp_by_ref = {fp.GetReference(): fp for fp in board.GetFootprints()}
    j1_pads = {p.GetNumber(): p for p in fp_by_ref["J1"].Pads()}
    dp_code = net_map["USB_DP_RAW"].GetNetCode()
    dn_code = net_map["USB_DN_RAW"].GetNetCode()
    # Bridge A6 <-> B6 above pads (Y = 36.50), A7 <-> B7 below pads under shell (Y = 38.95)
    a6x, a6y = to_mm(j1_pads["A6"].GetPosition().x), to_mm(j1_pads["A6"].GetPosition().y)
    b6x, b6y = to_mm(j1_pads["B6"].GetPosition().x), to_mm(j1_pads["B6"].GetPosition().y)
    a7x, a7y = to_mm(j1_pads["A7"].GetPosition().x), to_mm(j1_pads["A7"].GetPosition().y)
    b7x, b7y = to_mm(j1_pads["B7"].GetPosition().x), to_mm(j1_pads["B7"].GetPosition().y)
    router.place_track_segment(pcbnew.F_Cu, a6x, a6y, a6x, 36.50, 0.18, dp_code)
    router.place_track_segment(pcbnew.F_Cu, a6x, 36.50, b6x, 36.50, 0.18, dp_code)
    router.place_track_segment(pcbnew.F_Cu, b6x, 36.50, b6x, b6y, 0.18, dp_code)
    router.place_track_segment(pcbnew.F_Cu, b7x, b7y, b7x, 38.95, 0.18, dn_code)
    router.place_track_segment(pcbnew.F_Cu, b7x, 38.95, a7x, 38.95, 0.18, dn_code)
    router.place_track_segment(pcbnew.F_Cu, a7x, 38.95, a7x, a7y, 0.18, dn_code)

    # Connect U7 right-side DGND pins (13, 15, 17, 19) to internal DGND spine + central via under U7
    u7_pads = {p.GetNumber(): p for p in fp_by_ref["U7"].Pads()}
    dgnd_code = net_map["DGND"].GetNetCode()
    fanned_pads = set()
    ys_u7_gnd = []
    for pnum in ("13", "15", "17", "19"):
        px, py = to_mm(u7_pads[pnum].GetPosition().x), to_mm(u7_pads[pnum].GetPosition().y)
        router.place_track_segment(pcbnew.F_Cu, px, py, 42.60, py, 0.20, dgnd_code)
        ys_u7_gnd.append(py)
        fanned_pads.add(("U7", pnum))
    router.place_track_segment(pcbnew.F_Cu, 42.60, min(ys_u7_gnd), 42.60, max(ys_u7_gnd), 0.24, dgnd_code)
    router.place_track_segment(pcbnew.F_Cu, 42.60, 22.00, 41.50, 22.00, 0.24, dgnd_code)
    router.place_via(41.50, 22.00, dgnd_code)

    # Step 8a: Route high-current power nets + USB CC/D+/D- cleanly!
    power_order = [
        ("BOOST_SW", 0.40),
        ("V_BOOST_5V5", 0.35),
        ("V_LDO5_IN", 0.30),
        ("V_SYS", 0.35),
        ("USB_CC1", 0.18),
        ("USB_CC2", 0.18),
        ("VBUS_5V", 0.35),
        ("VBAT", 0.35),
        ("PWR_EN", 0.20),
        ("BOOST_FB", 0.18),
        ("CHG_PROG", 0.18),
    ]
    failed = []
    for nname, tw in power_order:
        if nname not in net_map:
            continue
        if not router.route_net_mst(nname, track_w=tw):
            failed.append(nname)

    # Route J1.A6 -> U1 (USB_DP_RAW) and J1.B7 -> U1 (USB_DN_RAW) directly (A6/B6 and A7/B7 already bridged!)
    u1_pads = {p.GetNumber(): p for p in fp_by_ref["U1"].Pads()}
    for nname, j_pad, u_pin in [("USB_DP_RAW", j1_pads["A6"], "1"), ("USB_DN_RAW", j1_pads["B7"], "3")]:
        ncode = net_map[nname].GetNetCode()
        routed_usb = False
        for tw_u in (0.18, 0.16, 0.15):
            tr_blk, via_blk = router._build_net_blocked_maps(ncode, tw_u)
            eu = router._compute_outward_escape(j_pad, ncode, tw_u, tr_blk)
            ev = router._compute_outward_escape(u1_pads[u_pin], ncode, tw_u, tr_blk)
            if eu and ev and router.route_2pin(eu, ev, ncode, tw_u, tr_blk, via_blk):
                routed_usb = True
                break
        if not routed_usb:
            print(f"  [WARN] Failed USB bridge route {nname}")
            failed.append(nname)

    signal_order = [
        # USB 2.0 differential pair (USB_DP_RAW, USB_DN_RAW, CC1, CC2 already routed above!)
        ("USB_DP", 0.18), ("USB_DN", 0.18),
        # Shared RLD & Shield Analog
        ("BIAS_INV", 0.18), ("BIAS_OUT", 0.18), ("BIAS_DRV", 0.18),
        ("SHD_BUF_OUT", 0.18), ("SHD_DRV", 0.18),
        # Master 2.048MHz Clock & Buffer
        ("OSC_OE", 0.18), ("CLK_2M_RAW", 0.18), ("CLK_2M_BUF", 0.18), ("CLK_2M", 0.18),
        # Buffered SPI & Sync Control
        ("SCLK_BUF", 0.18), ("MOSI_BUF", 0.18), ("START_BUF", 0.18), ("RESET_BUF", 0.18),
        ("SCLK", 0.18), ("MOSI", 0.18), ("START", 0.18), ("RESET_N", 0.18),
        ("ESP_SCLK", 0.18), ("ESP_MOSI", 0.18), ("MISO", 0.18),
        ("ESP_START", 0.18), ("ESP_RESET_N", 0.18), ("DRDY_L1", 0.18),
        ("LED_STAT_DRV", 0.18),
        # 8x Direct CS0..CS7 lines
        ("CS0", 0.18), ("CS1", 0.18), ("CS2", 0.18), ("CS3", 0.18),
        ("CS4", 0.18), ("CS5", 0.18), ("CS6", 0.18), ("CS7", 0.18),
        # MCU controls, battery ADC & status LEDs
        ("ESP_EN", 0.18), ("ESP_BOOT", 0.18), ("VBAT_ADC", 0.18),
        ("LED_CHG_K", 0.18), ("LED_CHG_A", 0.18),
        ("LED_FULL_K", 0.18), ("LED_FULL_A", 0.18),
        ("LED_PWR_A", 0.18), ("LED_STAT_A", 0.18),
    ]
    plane_nets = ["AVDD_5V", "3V3_DIG", "AGND", "DGND"]
    for nname, tw in signal_order:
        if nname not in net_map:
            continue
        if not router.route_net_mst(nname, track_w=tw):
            failed.append(nname)

    routed_set = {n for n, _ in power_order + signal_order} | set(plane_nets) | {"USB_DP_RAW", "USB_DN_RAW"}
    for nname in sorted(net_map.keys()):
        if nname not in routed_set:
            print(f"  [EXTRA] Routing {nname}")
            if not router.route_net_mst(nname, track_w=0.18):
                failed.append(nname)

    # Step 8b: Fanout vias for plane nets (connecting every SMD plane pad to In1.Cu/In2.Cu!)
    plane_defs = [
        ("AVDD_5V", AVDD_RECT, 0.22),
        ("3V3_DIG", DIG3V3_RECT, 0.22),
        ("AGND", AGND_RECT, 0.22),
        ("DGND", DGND_RECT, 0.22),
    ]
    for pname, prect, pw in plane_defs:
        ncode = net_map[pname].GetNetCode()
        pads = [p for fp in board.GetFootprints() for p in fp.Pads() if p.GetNetCode() == ncode]
        for pad in pads:
            if (pad.GetParent().GetReference(), pad.GetNumber()) in fanned_pads:
                continue
            if not router.place_plane_fanout_via(pad, ncode, prect, track_w=pw):
                ok = router.route_pad_to_plane_via(pad, pname, prect, track_w=0.18)
                if not ok:
                    print(f"  [WARN] Plane-fanout failed: {pname} {pad.GetParent().GetReference()}.{pad.GetNumber()}")
                    failed.append(f"{pname}:{pad.GetParent().GetReference()}.{pad.GetNumber()}")

    # Step 8c: Ground stitching vias (AGND & DGND, strictly X <= 80.5 outside antenna keepout!)
    agnd_stitch = [(x, y) for x in [2.5, 9.0, 17.5, 22.5] for y in [9.0, 18.0, 30.0, 38.0]]
    dgnd_stitch = [(x, y) for x in [28.0, 38.0, 48.0, 58.0, 66.0, 76.0] for y in [7.0, 18.0, 30.0, 43.0]]
    n_ag = router.add_stitching_vias("AGND", agnd_stitch)
    n_dg = router.add_stitching_vias("DGND", dgnd_stitch)
    print(f"Placed stitching vias: {n_ag} AGND, {n_dg} DGND | Failed routes: {failed}")

    # Step 9: Fill Zones, Save PCB & Run Native KiCad 7 DRC
    n_err, n_unc, n_all = finalize_and_drc(board, PCB_PATH, DRC_PATH)
    return n_err, n_unc


if __name__ == "__main__":
    build_base_pcb()
