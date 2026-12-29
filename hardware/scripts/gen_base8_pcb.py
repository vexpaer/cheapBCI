#!/usr/bin/env python3
"""
Generate 4-layer KiCad 7 PCB for `cheapBCI-Base8` (118.0 x 46.0 mm, Top-side F.Cu components ONLY
for JLCPCB Economic 1-sided PCBA!) using `/usr/bin/python3` (`pcbnew` 7.0.11).

Architecture:
  - Left 60.0 x 46.0 mm: EXACT 0.000 mm mechanical & split-plane match with `cheapBCI-AFE8`!
    Contains on-board Layer-1 ADS1299 (U9, Ch1-8), symmetric zero-via EEG fanout comb,
    shared RLD + OPA333 shield driver, ME6211 5.0V low-noise LDO, and J3/J4 top sockets
    (stack 0..7 identical `cheapBCI-AFE8` boards directly on top -> 8..64 channels!).
  - Middle 26.0 x 46.0 mm (X = 58..86): Power switch, shielded MT3608 boost (>40mm from ADS1299!),
    TLV75733 1A LDO, TP4056 + JST-PH LiPo, 2.048MHz master osc + SN74LVC244 octal buffer.
  - Right 32.0 x 46.0 mm (X = 86..118): Exposed ESP32-S3-WROOM-1-N16R8 terrace with 4-layer
    copper-free PCB antenna keepout at X = 111.5..118.0 (>111 mm from electrodes!), USB-C, LEDs, buttons.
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

BOARD_DIR = Path(__file__).resolve().parent.parent / "cheapBCI-Base8"
SPEC_PATH = BOARD_DIR / "cheapBCI-Base8_spec.json"
PCB_PATH = BOARD_DIR / "cheapBCI-Base8.kicad_pcb"
DRC_PATH = BOARD_DIR / "cheapBCI-Base8_drc.rpt"

W, H = 118.0, 46.0


def build_base8_pcb():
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

    # Left-Edge 1x12 R/A Electrode Header (Ch 1-8 aligned vertically with stacked AFE8 J1!)
    place("J5", 2.0, 36.97, rot=180.0, ref_offset=(4.8, 3.0))

    # Top Female Stacking Sockets (exact same coordinates as AFE8 J2/J4!)
    place("J3", 13.0, 23.0, rot=0.0, ref_offset=(0.0, -7.8))    # ANA_TOP 2x6
    place("J4", 52.0, 23.0, rot=0.0, ref_offset=(0.0, -11.8))   # DIG_TOP 2x10 (CS1..CS7)

    # ------------------------------------------------------------------
    # 2. On-Board Layer-1 ADS1299 (U9) + Symmetric 8-Ch EMI Filter Bank
    # ------------------------------------------------------------------
    place("U9", 32.5, 23.0, rot=0.0, ref_offset=(0.0, 0.0))

    for idx in range(1, 9):
        y = 30.8 - (idx - 1) * 2.2
        place(f"R{24 + idx}", 19.6, y, rot=0.0, ref_offset=(-1.9, 0.0))
        place(f"C{23 + idx}", 22.4, y, rot=90.0, ref_offset=(1.5, 0.0))
    place("R33", 19.6, 35.5, rot=0.0, ref_offset=(-1.9, 0.0))
    place("C32", 22.4, 35.5, rot=90.0, ref_offset=(1.5, 0.0))

    # U9 Bottom Analog Decoupling & VCAP1..4 (proven AFE8 coordinates)
    place("C43", 26.2, 33.5, rot=90.0, ref_offset=(0, 2.7))     # 100nF AVDD
    place("C34", 28.8, 33.5, rot=90.0, ref_offset=(0, 2.7))     # 100nF VREFP
    place("C40", 31.4, 33.5, rot=90.0, ref_offset=(0, 2.7))     # 1uF VCAP4
    place("C36", 34.0, 33.5, rot=90.0, ref_offset=(0, 2.7))     # 100nF VCAP1
    place("C37", 36.6, 33.5, rot=90.0, ref_offset=(0, 2.7))     # 1uF VCAP2
    place("C44", 21.5, 40.5, rot=0.0, ref_offset=(0, 1.8))      # 100nF AVDD
    place("C33", 26.5, 40.5, rot=0.0, ref_offset=(0, 2.1))      # 10uF VREFP
    place("C35", 34.0, 40.2, rot=0.0, ref_offset=(0, 2.6))      # 100uF Case-B Tantalum VCAP1

    # U9 Top Analog Decoupling
    place("C41", 23.0, 8.2,  rot=0.0, ref_offset=(0, -2.0))     # 10uF AVDD
    place("C45", 27.5, 12.2, rot=90.0, ref_offset=(0, -2.7))    # 100nF AVDD
    place("C42", 30.0, 12.2, rot=90.0, ref_offset=(0, -2.7))    # 1uF 25V AVDD CP
    place("C38", 32.5, 12.2, rot=90.0, ref_offset=(0, -2.7))    # 1uF 25V VCAP3
    place("C39", 32.5, 7.6,  rot=0.0, ref_offset=(0, -1.5))     # 100nF VCAP3
    place("C46", 35.0, 12.2, rot=90.0, ref_offset=(0, -2.7))    # 100nF AVDD1

    # U9 Digital Decoupling & Pull-ups (X = 37.8..45.2)
    place("R34", 37.8, 8.8,  rot=0.0, ref_offset=(0, -1.5))     # 10k CLKSEL PD
    place("C48", 40.5, 12.2, rot=90.0, ref_offset=(0, -2.7))    # 100nF DVDD
    place("C49", 43.0, 12.2, rot=90.0, ref_offset=(0, -2.7))    # 100nF DVDD
    place("C47", 45.2, 8.8,  rot=0.0, ref_offset=(0, -1.5))     # 1uF DVDD
    place("R37", 43.2, 19.5, rot=0.0, ref_offset=(0, -1.3))     # 33R MISO series
    place("R38", 43.2, 23.75, rot=0.0, ref_offset=(0, -1.3))    # 10k CS0 PU (aligned with U9.39!)
    place("R36", 43.2, 26.5, rot=0.0, ref_offset=(0, -1.3))     # 10k RESET_N PU
    place("R35", 43.2, 30.0, rot=0.0, ref_offset=(0, -1.3))     # 10k PWDN PU
    place("R39", 44.5, 37.5, rot=0.0, ref_offset=(0, 1.5))      # 10k CS_TERM_HIGH PU

    # ------------------------------------------------------------------
    # 3. Shared RLD, OPA333 Shield Driver & ME6211 5.0V LDO (Strictly in AGND X <= 36.2!)
    # ------------------------------------------------------------------
    # Above J3 (X = 8..18, Y = 4.5..15.0)
    place("R13", 10.5, 5.5,  rot=0.0, ref_offset=(0, -1.3))     # 1M RLD FB
    place("C17", 10.5, 8.0,  rot=0.0, ref_offset=(0, -1.3))     # 1.5nF RLD FB
    place("R14", 10.5, 10.5, rot=0.0, ref_offset=(0, 1.3))      # 100k RLD LIM
    place("U6",  15.2, 6.8,  rot=0.0, ref_offset=(0, -2.5))     # OPA333 Shield Buf
    place("C18", 15.2, 10.5, rot=0.0, ref_offset=(0, 1.3))      # 100nF OPA333
    place("R15", 15.2, 13.5, rot=0.0, ref_offset=(0, 1.3))      # 1k SHD ISO

    # Below J3 (X = 8..18.5, Y = 31.5..43.5)
    place("C15", 10.5, 32.5, rot=0.0, ref_offset=(0, -1.8))     # 10uF AVDD_5V
    place("C16", 15.0, 32.5, rot=0.0, ref_offset=(0, -1.3))     # 100nF AVDD_5V
    place("U5",  11.5, 37.0, rot=0.0, ref_offset=(0, -2.5))     # ME6211C50M5G 5.0V LDO
    place("C14", 16.0, 37.0, rot=90.0, ref_offset=(1.6, 0))     # 100nF V_LDO5_IN
    place("C13", 11.5, 42.2, rot=0.0, ref_offset=(0, 1.9))      # 10uF V_LDO5_IN
    place("FB1", 16.8, 42.2, rot=0.0, ref_offset=(0, 1.6))      # 600R Ferrite Bead

    # Single-Point AGND <-> DGND 0R Star Tie right across the X = 36.2..37.2 moat!
    place("R12", 38.8, 43.2, rot=0.0, ref_offset=(0, 1.4))

    # ------------------------------------------------------------------
    # 4. Middle Digital Power & Clock/Buffer Terrace (X = 58..85.5)
    # ------------------------------------------------------------------
    # 5x 33R Series Termination Resistors right between J4 (X<=56.50) and U7 (X>=60.70)
    for idx, y_r in enumerate([17.4, 19.7, 22.0, 24.3, 26.6], start=17):
        place(f"R{idx}", 58.0, y_r, rot=90.0, ref_offset=(0, 0))

    place("U7",  64.3, 22.0, rot=0.0, ref_offset=(0, -4.3))     # SN74LVC244 TSSOP-20
    place("C20", 64.3, 27.5, rot=0.0, ref_offset=(0, 1.4))      # 100nF BUF VCC
    place("Y1",  64.3, 14.2, rot=0.0, ref_offset=(0, -2.7))     # 2.048MHz 5032-4P
    place("R16", 64.3, 9.8,  rot=0.0, ref_offset=(0, -1.3))     # 10k OSC OE
    place("C19", 68.0, 11.2, rot=0.0, ref_offset=(0, -1.3))     # 100nF OSC VDD

    # Edge-actuated Power Slide Switch + TLV75733 1A 3.3V Digital LDO
    place("SW1", 66.0, 4.6,  rot=180.0, ref_offset=(0, 5.2))
    place("R9",  72.5, 9.8,  rot=0.0, ref_offset=(0, 1.3))      # 100k PWR_EN PD
    place("C5",  74.8, 4.5,  rot=0.0, ref_offset=(0, -1.9))     # 10uF V_SYS
    place("C6",  78.6, 4.5,  rot=0.0, ref_offset=(0, -1.3))     # 100nF V_SYS
    place("U3",  77.2, 8.8,  rot=0.0, ref_offset=(0, -2.5))     # TLV75733 1A
    place("C7",  82.6, 4.5,  rot=0.0, ref_offset=(0, -1.9))     # 22uF 3V3_DIG
    place("C8",  82.6, 8.8,  rot=0.0, ref_offset=(0, 1.4))      # 100nF 3V3_DIG

    # Shielded MT3608 5.52V Boost Converter (>40 mm isolated from ADS1299!)
    place("R10", 71.5, 14.0, rot=0.0, ref_offset=(0, -1.3))     # 82k FB
    place("R11", 71.5, 16.5, rot=0.0, ref_offset=(0, 1.3))      # 10k FB
    place("U4",  76.2, 15.0, rot=0.0, ref_offset=(0, -2.5))     # MT3608
    place("C11", 71.2, 20.8, rot=90.0, ref_offset=(-1.9, 0))    # 22uF V_BOOST_5V5
    place("C12", 71.2, 24.5, rot=0.0, ref_offset=(-1.9, 0))     # 100nF V_BOOST_5V5
    place("L1",  76.5, 22.0, rot=0.0, ref_offset=(0, -3.6))     # MWSA0503S 10uH Shielded
    place("D2",  75.5, 28.0, rot=0.0, ref_offset=(0, -2.5))     # SS34 Boost Diode
    place("C9",  82.0, 22.0, rot=90.0, ref_offset=(0, -2.6))    # 22uF V_SYS
    place("C10", 84.5, 22.0, rot=90.0, ref_offset=(0, -2.6))    # 100nF V_SYS

    # LiPo Battery JST-PH (bottom opening +Y), TP4056 Charger, AO3401A Power-Path & Bat Divider
    place("J2",  64.5, 40.5, rot=0.0, ref_offset=(0, -6.0))     # JST-PH 2P Battery
    place("R7",  61.5, 31.5, rot=0.0, ref_offset=(0, -1.3))     # 100k VBAT top
    place("R8",  64.8, 31.5, rot=0.0, ref_offset=(0, -1.3))     # 100k VBAT bot
    place("C4",  68.0, 31.5, rot=0.0, ref_offset=(0, -1.3))     # 100nF VBAT_ADC
    place("C3",  71.5, 37.2, rot=90.0, ref_offset=(0, -2.6))    # 10uF VBAT
    place("U2",  77.2, 37.2, rot=0.0, ref_offset=(0, -3.6))     # TP4056 ESOP-8
    place("R3",  77.2, 42.5, rot=0.0, ref_offset=(0, 1.5))      # 2.2k PROG
    place("C2",  83.0, 37.2, rot=90.0, ref_offset=(0, -2.6))    # 10uF VBUS
    place("Q1",  82.5, 31.8, rot=0.0, ref_offset=(0, -2.4))     # AO3401A
    place("R6",  77.5, 32.0, rot=0.0, ref_offset=(0, -1.3))     # 100k VBUS PD
    place("D1",  83.5, 42.5, rot=0.0, ref_offset=(0, -2.4))     # SS34 ORing

    # ------------------------------------------------------------------
    # 5. Far-Right Exposed RF & UI Terrace (X = 91..118, wide 7.5mm routing highway left of U8!)
    # ------------------------------------------------------------------
    place("U8",  105.0, 23.0, rot=270.0, ref_offset=(0, 0))
    place("C21", 92.5, 8.6,  rot=0.0, ref_offset=(0, 1.8))      # 10uF ESP 3V3
    place("C22", 96.5, 8.6,  rot=0.0, ref_offset=(0, 1.5))      # 100nF ESP 3V3
    place("R22", 99.5, 8.6,  rot=0.0, ref_offset=(0, 1.5))      # 10k ESP EN PU
    place("C23", 102.5, 8.6, rot=0.0, ref_offset=(0, 1.5))      # 1uF ESP EN delay

    place("SW2", 107.5, 9.2, rot=0.0, ref_offset=(0, 2.5))      # RESET
    place("SW3", 107.5, 4.0, rot=0.0, ref_offset=(0, -2.5))     # BOOT

    place("D3",  92.5, 2.6,  rot=0.0, ref_offset=(0, -1.6))     # Red CHG
    place("R4",  92.5, 5.4,  rot=0.0, ref_offset=(0, 1.4))
    place("D4",  96.0, 2.6,  rot=0.0, ref_offset=(0, -1.6))     # Green FULL
    place("R5",  96.0, 5.4,  rot=0.0, ref_offset=(0, 1.4))
    place("D5",  99.5, 2.6,  rot=0.0, ref_offset=(0, -1.6))     # Green PWR
    place("R23", 99.5, 5.4,  rot=0.0, ref_offset=(0, 1.4))
    place("D6",  103.0, 2.6, rot=0.0, ref_offset=(0, -1.6))     # Blue STAT
    place("R24", 103.0, 5.4, rot=0.0, ref_offset=(0, 1.4))

    place("J1",  102.0, 41.8, rot=0.0, ref_offset=(0, -6.2))    # USB-C TYPE-C-31-M-12
    place("U1",  93.2, 36.2, rot=0.0, ref_offset=(0, -2.6))     # USBLC6-2SC6 ESD
    place("C1",  93.2, 39.8, rot=0.0, ref_offset=(-1.9, 0))     # 100nF VBUS ESD
    place("R1",  93.2, 42.6, rot=0.0, ref_offset=(-1.9, 0))     # 5.1k CC1
    place("R2",  109.5, 40.5, rot=90.0, ref_offset=(0, -2.0))   # 5.1k CC2

    # ------------------------------------------------------------------
    # 6. Silkscreen Board Legends & Safety Warnings (>= 0.85 mm height!)
    # ------------------------------------------------------------------
    add_silk_text(board, "cheapBCI-Base8 v1.0", 30.0, 2.6, size=1.05, thickness=0.16)
    add_silk_text(board, "8CH STANDALONE + 0..7x AFE8", 30.0, 4.7, size=0.85, thickness=0.15)
    add_silk_text(board, "SHD", 6.8, 9.0, size=0.85, thickness=0.15)
    add_silk_text(board, "CH8-1", 6.8, 23.0, size=0.85, thickness=0.15, angle=90)
    add_silk_text(board, "GND", 6.8, 37.0, size=0.85, thickness=0.15)
    add_silk_text(board, "ON  OFF", 66.0, 1.2, size=0.85, thickness=0.15)
    add_silk_text(board, "LiPo", 59.5, 44.0, size=0.85, thickness=0.15)
    add_silk_text(board, "USB-C", 102.0, 34.4, size=0.85, thickness=0.15)
    add_silk_text(board, "ANTENNA KEEPOUT", 114.8, 23.0, size=0.85, thickness=0.15, angle=90)
    add_silk_text(board, "cheapBCI-Base8 v1.0 (BATTERY ONLY ON HUMAN SUBJECTS)", 56.0, 23.0,
                  size=1.0, thickness=0.15, layer=pcbnew.B_SilkS, mirrored=True)

    # ------------------------------------------------------------------
    # 7. Bind Nets & Define 4-Layer Split Planes + RF Antenna Keepout
    # ------------------------------------------------------------------
    net_map = assign_nets_from_spec(board, spec)

    ANT_KEEPOUT = (111.5, 0.0, 118.0, 46.0)
    add_zone(board, "", pcbnew.F_Cu, ANT_KEEPOUT, is_keepout=True,
             keepout_layers=[pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu])

    # In1.Cu + B.Cu Split Ground Planes: exact X=36.2..37.2 moat aligns 100% with stacked AFE8s!
    AGND_RECT = (0.4, 0.4, 36.2, 45.6)
    DGND_RECT = (37.2, 0.4, 111.2, 45.6)
    add_zone(board, "AGND", pcbnew.In1_Cu, AGND_RECT, priority=0, clearance=0.20)
    add_zone(board, "DGND", pcbnew.In1_Cu, DGND_RECT, priority=0, clearance=0.20)
    add_zone(board, "AGND", pcbnew.B_Cu, AGND_RECT, priority=0, clearance=0.22, full_connect=True)
    add_zone(board, "DGND", pcbnew.B_Cu, DGND_RECT, priority=0, clearance=0.22, full_connect=True)

    # In2.Cu Power Planes: AVDD_5V (analog left), 3V3_DIG (digital right, strictly X <= 111.0)
    AVDD_RECT = (8.0, 5.0, 36.2, 41.0)
    DIG3V3_RECT = (37.2, 3.0, 111.0, 39.0)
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

    fp_by_ref = {fp.GetReference(): fp for fp in board.GetFootprints()}
    fanned_pads = set()

    # Step 8a-0a: Textbook symmetric zero-via F.Cu planar comb for all 8 EEG channels (R25..32 -> C24..31 -> U9)
    u9_pads = {p.GetNumber(): p for p in fp_by_ref["U9"].Pads()}
    agnd_code = net_map["AGND"].GetNetCode()
    for k in range(1, 9):
        nname = f"IN{k}P_F"
        ncode = net_map[nname].GetNetCode()
        r_pad = next(p for p in fp_by_ref[f"R{24 + k}"].Pads() if p.GetNumber() == "2")
        c1_pad = next(p for p in fp_by_ref[f"C{23 + k}"].Pads() if p.GetNumber() == "1")
        c2_pad = next(p for p in fp_by_ref[f"C{23 + k}"].Pads() if p.GetNumber() == "2")
        u_pad = u9_pads[str(18 - 2 * k)]

        rx, ry = to_mm(r_pad.GetPosition().x), to_mm(r_pad.GetPosition().y)
        cx1, cy1 = to_mm(c1_pad.GetPosition().x), to_mm(c1_pad.GetPosition().y)
        cx2, cy2 = to_mm(c2_pad.GetPosition().x), to_mm(c2_pad.GetPosition().y)
        ux, uy = to_mm(u_pad.GetPosition().x), to_mm(u_pad.GetPosition().y)

        router.place_track_segment(pcbnew.F_Cu, rx, ry, cx1 - 0.55, ry, 0.18, ncode)
        router.place_track_segment(pcbnew.F_Cu, cx1 - 0.55, ry, cx1 - 0.55, cy1, 0.18, ncode)
        router.place_track_segment(pcbnew.F_Cu, cx1 - 0.55, cy1, cx1, cy1, 0.18, ncode)

        x_lane = 25.45 - min(k - 1, 8 - k) * 0.45
        router.place_track_segment(pcbnew.F_Cu, cx1, cy1, x_lane, cy1, 0.18, ncode)
        router.place_track_segment(pcbnew.F_Cu, x_lane, cy1, x_lane, uy, 0.18, ncode)
        router.place_track_segment(pcbnew.F_Cu, x_lane, uy, ux, uy, 0.18, ncode)

        vx, vy = 23.35, cy2
        if router.via_clear_exact(vx, vy, agnd_code, extra_clr=0.02):
            router.place_track_segment(pcbnew.F_Cu, cx2, cy2, vx, vy, 0.20, agnd_code)
            router.place_via(vx, vy, agnd_code)
            fanned_pads.add((f"C{23 + k}", "2"))

    # Step 8a-0b: Interleaved USB-C D+/D- bridges at J1 + internal DGND spine under U7
    j1_pads = {p.GetNumber(): p for p in fp_by_ref["J1"].Pads()}
    dp_code = net_map["USB_DP_RAW"].GetNetCode()
    dn_code = net_map["USB_DN_RAW"].GetNetCode()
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

    u7_pads = {p.GetNumber(): p for p in fp_by_ref["U7"].Pads()}
    dgnd_code = net_map["DGND"].GetNetCode()
    ys_u7 = []
    for pnum in ("13", "15", "17", "19"):
        px, py = to_mm(u7_pads[pnum].GetPosition().x), to_mm(u7_pads[pnum].GetPosition().y)
        router.place_track_segment(pcbnew.F_Cu, px, py, 65.40, py, 0.20, dgnd_code)
        ys_u7.append(py)
        fanned_pads.add(("U7", pnum))
    router.place_track_segment(pcbnew.F_Cu, 65.40, min(ys_u7), 65.40, max(ys_u7), 0.24, dgnd_code)
    router.place_track_segment(pcbnew.F_Cu, 65.40, 22.00, 64.30, 22.00, 0.24, dgnd_code)
    router.place_via(64.30, 22.00, dgnd_code)

    # Step 8a-0c: Monotonic 8-lane F.Cu staircase escape for U8.p4..p11 (CS0..CS7) above U8!
    # Cleanly occupies Y = 10.375..13.000 (0.375mm pitch) between C22/R22/C23/SW2 and U8 top pads.
    u8_pads = {p.GetNumber(): p for p in fp_by_ref["U8"].Pads()}
    j4_pads = {p.GetNumber(): p for p in fp_by_ref["J4"].Pads()}
    cs_escape_pts = {}
    for k in range(8):
        cname = f"CS{k}"
        ncode = net_map[cname].GetNetCode()
        upad = u8_pads[str(4 + k)]
        ux, uy = to_mm(upad.GetPosition().x), to_mm(upad.GetPosition().y)
        y_lane = round(10.375 + k * 0.375, 4)
        x_end = 95.250
        router.place_track_segment(pcbnew.F_Cu, ux, uy, ux, y_lane, 0.18, ncode)
        router.place_track_segment(pcbnew.F_Cu, ux, y_lane, x_end, y_lane, 0.18, ncode)
        cs_escape_pts[cname] = (x_end, y_lane)

    # Step 8a: Route high-current power nets, local U9 analog/VCAP, USB, analog, and digital bus!
    power_order = [
        ("VCAP1_L", 0.20), ("VCAP2_L", 0.18), ("VCAP3_L", 0.18), ("VCAP4_L", 0.18), ("VREFP_L", 0.20),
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

    # Route J1.A6 -> U1.1 and J1.B7 -> U1.3 directly
    u1_pads = {p.GetNumber(): p for p in fp_by_ref["U1"].Pads()}
    for nname, j_pad, u_pin in [("USB_DP_RAW", j1_pads["A6"], "1"), ("USB_DN_RAW", j1_pads["B7"], "3")]:
        ncode = net_map[nname].GetNetCode()
        ok_u = False
        for tw_u in (0.18, 0.16, 0.15):
            tr_blk, via_blk = router._build_net_blocked_maps(ncode, tw_u)
            eu = router._compute_outward_escape(j_pad, ncode, tw_u, tr_blk)
            ev = router._compute_outward_escape(u1_pads[u_pin], ncode, tw_u, tr_blk)
            if eu and ev and router.route_2pin(eu, ev, ncode, tw_u, tr_blk, via_blk):
                ok_u = True
                break
        if not ok_u:
            print(f"  [WARN] Failed USB route {nname}")
            failed.append(nname)

    # Early fanout for U9.41/48/50 and top-right LED/decoupling pads before dense digital buses!
    dig3v3_code = net_map["3V3_DIG"].GetNetCode()
    for pnum in ("48", "50"):
        if router.place_plane_fanout_via(u9_pads[pnum], dig3v3_code, DIG3V3_RECT, track_w=0.20):
            fanned_pads.add(("U9", pnum))
    if router.place_plane_fanout_via(u9_pads["41"], dgnd_code, DGND_RECT, track_w=0.18):
        fanned_pads.add(("U9", "41"))
    for ref, pnum, pname, prect in [
        ("C21", "1", "3V3_DIG", DIG3V3_RECT), ("C21", "2", "DGND", DGND_RECT),
        ("C22", "1", "3V3_DIG", DIG3V3_RECT), ("C22", "2", "DGND", DGND_RECT),
        ("R22", "1", "3V3_DIG", DIG3V3_RECT), ("C23", "2", "DGND", DGND_RECT),
        ("D3", "1", "DGND", DGND_RECT), ("D4", "1", "DGND", DGND_RECT),
        ("D5", "1", "DGND", DGND_RECT), ("D6", "1", "DGND", DGND_RECT),
        ("R8", "2", "DGND", DGND_RECT), ("C4", "2", "DGND", DGND_RECT),
    ]:
        pad = next(p for p in fp_by_ref[ref].Pads() if p.GetNumber() == pnum)
        if router.place_plane_fanout_via(pad, net_map[pname].GetNetCode(), prect, track_w=0.20):
            fanned_pads.add((ref, pnum))

    # Local CS0 pull-up hop (R38.1 -> U9.39) BEFORE long SPI buses cross between U9 and J4!
    r38_p1 = next(p for p in fp_by_ref["R38"].Pads() if p.GetNumber() == "1")
    cs0_code = net_map["CS0"].GetNetCode()
    ok_cs0_loc = False
    for tw_c in (0.18, 0.16, 0.15):
        tr_blk, via_blk = router._build_net_blocked_maps(cs0_code, tw_c)
        eu = router._compute_outward_escape(r38_p1, cs0_code, tw_c, tr_blk)
        ev = router._compute_outward_escape(u9_pads["39"], cs0_code, tw_c, tr_blk)
        if eu and ev and router.route_2pin(eu, ev, cs0_code, tw_c, tr_blk, via_blk):
            ok_cs0_loc = True
            break
    if not ok_cs0_loc:
        print("  [WARN] Failed early CS0 local hop R38.1 -> U9.39")
        failed.append("CS0_local")

    signal_order = [
        ("USB_DP", 0.18), ("USB_DN", 0.18),
        # Shared Analog RLD, Shield & REF_BUS
        ("BIAS_INV", 0.18), ("BIAS_OUT", 0.18), ("BIAS_DRV", 0.18),
        ("SHD_BUF_OUT", 0.18), ("SHD_DRV", 0.18), ("REF_BUS", 0.18),
        # Electrode Header -> 4.7k Filter Resistors
        ("CH8_EXT", 0.20), ("CH7_EXT", 0.20), ("CH6_EXT", 0.20), ("CH5_EXT", 0.20),
        ("CH4_EXT", 0.20), ("CH3_EXT", 0.20), ("CH2_EXT", 0.20), ("CH1_EXT", 0.20),
        ("REF_EXT", 0.20),
        # Local U9 digital pull-ups / MISO
        ("CLKSEL_PD", 0.18), ("DOUT_L1", 0.18), ("PWDN_PU", 0.18), ("CS_TERM_HIGH", 0.18),
        # Master osc + U8 left-side SPI/control pins (bottom-to-top BEFORE LED_STAT_DRV/ESP_BOOT wall off U8 left!)
        ("ESP_EN", 0.18),
        ("OSC_OE", 0.18), ("CLK_2M_RAW", 0.18),
        ("ESP_RESET_N", 0.18), ("ESP_START", 0.18), ("MISO", 0.18),
        ("ESP_SCLK", 0.18), ("ESP_MOSI", 0.18), ("DRDY_L1", 0.18),
        # Buffered SPI, Clock & Sync Control (U7 -> R17..21 -> J4 & U9)
        ("CLK_2M_BUF", 0.18), ("SCLK_BUF", 0.18), ("MOSI_BUF", 0.18), ("START_BUF", 0.18), ("RESET_BUF", 0.18),
        ("CLK_2M", 0.18), ("SCLK", 0.18), ("MOSI", 0.18), ("START", 0.18), ("RESET_N", 0.18),
        # Non-critical U8 bottom/UI/LED nets routed after high-speed SPI bus
        ("LED_STAT_DRV", 0.18), ("ESP_BOOT", 0.18),
        ("VBAT_ADC", 0.18),
        ("LED_CHG_K", 0.18), ("LED_CHG_A", 0.18),
        ("LED_FULL_K", 0.18), ("LED_FULL_A", 0.18),
        ("LED_PWR_A", 0.18), ("LED_STAT_A", 0.18),
    ]
    pre_routed = {f"IN{k}P_F" for k in range(1, 9)} | {"USB_DP_RAW", "USB_DN_RAW"} | {f"CS{k}" for k in range(8)}
    plane_nets = ["AVDD_5V", "3V3_DIG", "AGND", "DGND"]
    for nname, tw in signal_order:
        if nname not in net_map:
            continue
        if not router.route_net_mst(nname, track_w=tw):
            failed.append(nname)

    # Route CS1..CS7 from clean staircase endpoints (96.50, y_lane) -> J4.13..19 in top-to-bottom J4 order,
    # and CS0 from (96.50, 10.50) -> R38.1 (already connected to U9.39 above)!
    cs_targets = [(f"CS{k}", j4_pads[str(12 + k)]) for k in range(1, 8)] + [("CS0", r38_p1)]
    for cname, target_pad in cs_targets:
        ncode = net_map[cname].GetNetCode()
        sx, sy = cs_escape_pts[cname]
        sgx, sgy = router._to_g(sx, sy)
        ok_cs = False
        for tw_c in (0.18, 0.16, 0.15):
            tr_blk, via_blk = router._build_net_blocked_maps(ncode, tw_c)
            eu = (0, sgx, sgy, sx, sy, sx, sy)
            ev = router._compute_outward_escape(target_pad, ncode, tw_c, tr_blk)
            if ev and router.route_2pin(eu, ev, ncode, tw_c, tr_blk, via_blk):
                ok_cs = True
                break
        if not ok_cs:
            print(f"  [WARN] Failed CS staircase route {cname}")
            failed.append(cname)

    routed_set = {n for n, _ in power_order + signal_order} | set(plane_nets) | pre_routed
    for nname in sorted(net_map.keys()):
        if nname not in routed_set:
            print(f"  [EXTRA] Routing {nname}")
            if not router.route_net_mst(nname, track_w=0.18):
                failed.append(nname)

    # Step 8b: Fanout vias for plane nets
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

    # Step 8c: Perimeter Ground Stitching Vias (strictly X <= 106.5 outside antenna keepout!)
    agnd_stitch = [(x, y) for x in [9.0, 17.5, 25.0, 34.0] for y in [2.5, 16.0, 30.0, 43.5]]
    dgnd_stitch = [(x, y) for x in [40.0, 48.0, 59.5, 70.0, 82.0, 92.0, 102.0] for y in [7.0, 18.0, 30.0, 43.5]]
    n_ag = router.add_stitching_vias("AGND", agnd_stitch)
    n_dg = router.add_stitching_vias("DGND", dgnd_stitch)
    print(f"Placed stitching vias: {n_ag} AGND, {n_dg} DGND | Failed routes: {failed}")

    # Step 9: Fill Zones, Save PCB & Run Native KiCad 7 DRC
    n_err, n_unc, n_all = finalize_and_drc(board, PCB_PATH, DRC_PATH)
    return n_err, n_unc


if __name__ == "__main__":
    build_base8_pcb()
