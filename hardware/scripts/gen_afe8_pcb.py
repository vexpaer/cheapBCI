#!/usr/bin/env python3
"""
Generate 4-layer KiCad 7 PCB for `cheapBCI-AFE8` (60.0 x 46.0 mm stackable ADS1299 board)
using `/usr/bin/python3` (`pcbnew` 7.0.11) and verify 0 DRC errors + 0 unconnected pads.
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

BOARD_DIR = Path(__file__).resolve().parent.parent / "cheapBCI-AFE8"
SPEC_PATH = BOARD_DIR / "cheapBCI-AFE8_spec.json"
PCB_PATH = BOARD_DIR / "cheapBCI-AFE8.kicad_pcb"
DRC_PATH = BOARD_DIR / "cheapBCI-AFE8_drc.rpt"

W, H = 60.0, 46.0


def build_afe8_pcb():
    spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
    comps = spec["components"]
    board = pcbnew.BOARD()
    configure_board_4layer(board, W, H)

    def place(ref, x, y, rot=0.0, bottom=False, ref_offset=None):
        c = comps[ref]
        return load_footprint(
            board, c["footprint"], ref, c["value"], x, y, rot=rot,
            bottom=bottom, lcsc=c["lcsc"], hide_val=True, ref_offset=ref_offset,
        )

    # ------------------------------------------------------------------
    # 1. Exact Mechanical & Stacking Landmarks (0.000 mm match with Baseboard!)
    # ------------------------------------------------------------------
    place("H1", 4.0, 4.0, ref_offset=(0, -2.5))
    place("H2", 56.0, 4.0, ref_offset=(0, -2.5))
    place("H3", 4.0, 42.0, ref_offset=(0, 2.5))
    place("H4", 56.0, 42.0, ref_offset=(0, 2.5))

    # Electrode 1x12 R/A Header on Left Edge (rot=180 -> pins exit -X, Pin 1 bottom, Pin 12 top)
    place("J1", 2.0, 36.97, rot=180.0, ref_offset=(4.8, 3.0))

    # Analog 2x6 Stacking Bus: J2 Female (Top F.Cu) & J3 Male (Bot B.Cu flipped) at exact (13.0, 23.0)
    place("J2", 13.0, 23.0, rot=0.0, bottom=False, ref_offset=(0.0, -7.8))
    place("J3", 13.0, 23.0, rot=0.0, bottom=True, ref_offset=(0.0, 7.8))

    # Digital 2x10 Stacking Bus: J4 Female (Top F.Cu) & J5 Male (Bot B.Cu flipped) at exact (52.0, 23.0)
    place("J4", 52.0, 23.0, rot=0.0, bottom=False, ref_offset=(0.0, -11.8))
    place("J5", 52.0, 23.0, rot=0.0, bottom=True, ref_offset=(0.0, 11.8))

    # ------------------------------------------------------------------
    # 2. ADS1299IPAG (U1) Centered with Wide Routing Corridors All Around
    # ------------------------------------------------------------------
    place("U1", 32.5, 23.0, rot=0.0, ref_offset=(0.0, 0.0))

    # ------------------------------------------------------------------
    # 3. 8x Channel RC EMI Filters (R1..R8, C1..C8) + REF Filter (R9, C9)
    # ------------------------------------------------------------------
    for idx in range(1, 9):
        y = 30.8 - (idx - 1) * 2.2
        place(f"R{idx}", 19.6, y, rot=0.0, ref_offset=(-1.9, 0.0))
        place(f"C{idx}", 22.4, y, rot=90.0, ref_offset=(1.5, 0.0))
    place("R9", 19.6, 35.5, rot=0.0, ref_offset=(-1.9, 0.0))
    place("C9", 22.4, 35.5, rot=90.0, ref_offset=(1.5, 0.0))

    # ------------------------------------------------------------------
    # 4. VREFP, VCAP1..4 & Analog Decoupling Capacitors (Generous Clearance >= 3.5 mm from U1 pins)
    # ------------------------------------------------------------------
    # Bottom analog cluster (Y = 33.5..41.0, well below U1 bottom pads at Y=28.66)
    place("C20", 26.2, 33.5, rot=90.0, ref_offset=(0, 2.7))    # 100nF AVDD (pin 19)
    place("C11", 28.8, 33.5, rot=90.0, ref_offset=(0, 2.7))    # 100nF VREFP
    place("C17", 31.4, 33.5, rot=90.0, ref_offset=(0, 2.7))    # 1uF VCAP4
    place("C13", 34.0, 33.5, rot=90.0, ref_offset=(0, 2.7))    # 100nF VCAP1
    place("C14", 36.6, 33.5, rot=90.0, ref_offset=(0, 2.7))    # 1uF VCAP2
    place("C21", 21.5, 40.5, rot=0.0, ref_offset=(0, 1.8))     # 100nF AVDD (pin 21/22)
    place("C10", 26.5, 40.5, rot=0.0, ref_offset=(0, 2.1))     # 10uF 0805 VREFP
    place("C12", 34.0, 40.2, rot=0.0, ref_offset=(0, 2.6))     # 100uF Case-B Tantalum VCAP1

    # Top analog cluster (Y = 7.5..12.5, well above U1 top pads at Y=17.34)
    place("C18", 23.0, 8.2,  rot=0.0, ref_offset=(0, -2.0))    # 10uF 0805 AVDD bulk
    place("C22", 27.5, 12.2, rot=90.0, ref_offset=(0, -2.7))   # 100nF AVDD (pin 56)
    place("C19", 30.0, 12.2, rot=90.0, ref_offset=(0, -2.7))   # 1uF 25V AVDD charge-pump (59/58)
    place("C15", 32.5, 12.2, rot=90.0, ref_offset=(0, -2.7))   # 1uF 25V VCAP3 (pin 55)
    place("C16", 32.5, 7.6,  rot=0.0, ref_offset=(0, -1.5))    # 100nF VCAP3 (pin 55)
    place("C23", 35.0, 12.2, rot=90.0, ref_offset=(0, -2.7))   # 100nF AVDD1 (pin 54)

    # ------------------------------------------------------------------
    # 5. Digital Decoupling, Pull-ups & MISO Termination (Right of U1, X = 39.5..45.2)
    # ------------------------------------------------------------------
    place("R10", 37.8, 8.8,  rot=0.0, ref_offset=(0, -1.5))    # 10k CLKSEL PD (pin 52)
    place("C25", 40.5, 12.2, rot=90.0, ref_offset=(0, -2.7))   # 100nF DVDD (pin 50)
    place("C26", 43.0, 12.2, rot=90.0, ref_offset=(0, -2.7))   # 100nF DVDD (pin 48)
    place("C24", 45.2, 8.8,  rot=0.0, ref_offset=(0, -1.5))    # 1uF DVDD bulk
    place("R13", 43.2, 19.5, rot=0.0, ref_offset=(0, -1.3))    # 33R MISO series term
    place("R14", 43.2, 23.0, rot=0.0, ref_offset=(0, -1.3))    # 10k CS_LOCAL PU
    place("R12", 43.2, 26.5, rot=0.0, ref_offset=(0, -1.3))    # 10k RESET_N PU
    place("R11", 43.2, 30.0, rot=0.0, ref_offset=(0, -1.3))    # 10k PWDN PU
    place("R15", 44.5, 37.5, rot=0.0, ref_offset=(0, 1.5))     # 10k CS_TERM_HIGH PU (J4.P20)

    # ------------------------------------------------------------------
    # 6. Silkscreen Board Title & Pin Legends (all >= 0.85 mm height!)
    # ------------------------------------------------------------------
    add_silk_text(board, "cheapBCI-AFE8 v1.0", 30.0, 2.8, size=1.1, thickness=0.16)
    add_silk_text(board, "8CH ADS1299 STACK", 30.0, 4.9, size=0.85, thickness=0.15)
    add_silk_text(board, "SHD", 6.8, 9.0, size=0.85, thickness=0.15)
    add_silk_text(board, "CH8-1", 6.8, 23.0, size=0.85, thickness=0.15, angle=90)
    add_silk_text(board, "GND", 6.8, 37.0, size=0.85, thickness=0.15)
    add_silk_text(board, "cheapBCI-AFE8 BOT (STACK DOWN)", 30.0, 43.2, size=0.95, thickness=0.15,
                  layer=pcbnew.B_SilkS, mirrored=True)

    # ------------------------------------------------------------------
    # 7. Bind Nets & Define 4-Layer Split Planes (In1.Cu + B.Cu GND shielding, In2.Cu PWR)
    # ------------------------------------------------------------------
    net_map = assign_nets_from_spec(board, spec)

    AGND_RECT = (0.4, 0.4, 36.2, 45.6)
    DGND_RECT = (37.2, 0.4, 59.6, 45.6)
    # Solid ground planes on In1.Cu AND secondary ground shielding pours on B.Cu!
    add_zone(board, "AGND", pcbnew.In1_Cu, AGND_RECT, priority=0, clearance=0.20)
    add_zone(board, "DGND", pcbnew.In1_Cu, DGND_RECT, priority=0, clearance=0.20)
    add_zone(board, "AGND", pcbnew.B_Cu, AGND_RECT, priority=0, clearance=0.22, full_connect=True)
    add_zone(board, "DGND", pcbnew.B_Cu, DGND_RECT, priority=0, clearance=0.22, full_connect=True)

    # Power planes on In2.Cu
    AVDD_RECT = (8.0, 6.0, 36.2, 41.0)
    DIG3V3_RECT = (37.2, 6.0, 58.0, 41.0)
    add_zone(board, "AVDD_5V", pcbnew.In2_Cu, AVDD_RECT, priority=0, clearance=0.20)
    add_zone(board, "3V3_DIG", pcbnew.In2_Cu, DIG3V3_RECT, priority=0, clearance=0.20)

    # ------------------------------------------------------------------
    # 8. Fast Exact Multi-Layer Routing (`F.Cu` & `B.Cu`, 0.125mm exact grid)
    # ------------------------------------------------------------------
    router = GridRouter(
        board, W, H, grid_mm=0.125, clearance_mm=0.165,
        default_track_mm=0.18, via_diam_mm=0.60, via_drill_mm=0.30,
        edge_margin_mm=0.45, route_layers=[pcbnew.F_Cu, pcbnew.B_Cu],
    )

    # Step 8a-0: Textbook symmetric zero-via F.Cu parallel comb for all 8 EEG analog channels
    # (R1..R8 -> C1..C8 -> U1.16..U1.2) + dedicated low-inductance AGND vias on C1.2..C8.2!
    fp_by_ref = {fp.GetReference(): fp for fp in board.GetFootprints()}
    u1_pads = {p.GetNumber(): p for p in fp_by_ref["U1"].Pads()}
    agnd_code = net_map["AGND"].GetNetCode()
    fanned_pads = set()
    for k in range(1, 9):
        nname = f"IN{k}P_F"
        ncode = net_map[nname].GetNetCode()
        r_pad = next(p for p in fp_by_ref[f"R{k}"].Pads() if p.GetNumber() == "2")
        c1_pad = next(p for p in fp_by_ref[f"C{k}"].Pads() if p.GetNumber() == "1")
        c2_pad = next(p for p in fp_by_ref[f"C{k}"].Pads() if p.GetNumber() == "2")
        u_pin = str(18 - 2 * k)  # k=1->16, k=2->14, ..., k=8->2
        u_pad = u1_pads[u_pin]

        rx, ry = to_mm(r_pad.GetPosition().x), to_mm(r_pad.GetPosition().y)
        cx1, cy1 = to_mm(c1_pad.GetPosition().x), to_mm(c1_pad.GetPosition().y)
        cx2, cy2 = to_mm(c2_pad.GetPosition().x), to_mm(c2_pad.GetPosition().y)
        ux, uy = to_mm(u_pad.GetPosition().x), to_mm(u_pad.GetPosition().y)

        # R_k.2 -> C_k.1 (horizontal then slight drop into C_k.1)
        router.place_track_segment(pcbnew.F_Cu, rx, ry, cx1 - 0.55, ry, 0.18, ncode)
        router.place_track_segment(pcbnew.F_Cu, cx1 - 0.55, ry, cx1 - 0.55, cy1, 0.18, ncode)
        router.place_track_segment(pcbnew.F_Cu, cx1 - 0.55, cy1, cx1, cy1, 0.18, ncode)

        # Symmetric planar river-routing fanout from C_k.1 -> U1.INkP (zero crossings, zero vias!)
        x_lane = 25.45 - min(k - 1, 8 - k) * 0.45
        router.place_track_segment(pcbnew.F_Cu, cx1, cy1, x_lane, cy1, 0.18, ncode)
        router.place_track_segment(pcbnew.F_Cu, x_lane, cy1, x_lane, uy, 0.18, ncode)
        router.place_track_segment(pcbnew.F_Cu, x_lane, uy, ux, uy, 0.18, ncode)

        # Dedicated AGND via immediately to the right of C_k.2 (cleanly clear of R_k & lanes!)
        vx, vy = 23.35, cy2
        if router.via_clear_exact(vx, vy, agnd_code, extra_clr=0.02):
            router.place_track_segment(pcbnew.F_Cu, cx2, cy2, vx, vy, 0.20, agnd_code)
            router.place_via(vx, vy, agnd_code)
            fanned_pads.add((f"C{k}", "2"))

    # Step 8a: Route remaining fine-pitch signal nets FIRST (before plane vias crowd U1!)
    signal_order = [
        # Local VCAP & VREF (keep super short!)
        ("VCAP1_L", 0.20), ("VCAP2_L", 0.18), ("VCAP3_L", 0.18), ("VCAP4_L", 0.18), ("VREFP_L", 0.20),
        # Shared Analog BIAS/RLD & REF_BUS
        ("BIAS_INV", 0.18), ("BIAS_OUT", 0.18), ("BIAS_DRV", 0.18), ("SHD_DRV", 0.18),
        ("REF_BUS", 0.18),
        # Electrode header -> filter resistors
        ("CH8_EXT", 0.20), ("CH7_EXT", 0.20), ("CH6_EXT", 0.20), ("CH5_EXT", 0.20),
        ("CH4_EXT", 0.20), ("CH3_EXT", 0.20), ("CH2_EXT", 0.20), ("CH1_EXT", 0.20),
        ("REF_EXT", 0.20),
        # Local digital pull-ups / MISO series
        ("CLKSEL_PD", 0.18), ("DOUT_L", 0.18), ("PWDN_PU", 0.18), ("CS_TERM_HIGH", 0.18),
        # High-speed SPI & Clock & DRDY (U1 -> J4/J5)
        ("CLK_2M", 0.18), ("SCLK", 0.18), ("MOSI", 0.18), ("MISO", 0.18),
        ("START", 0.18), ("RESET_N", 0.18), ("DRDY_LOCAL", 0.18),
        # CS Pin-Shift Bus (J5 BOT -> J4 TOP shifted -1!)
        ("CS_LOCAL", 0.18),
        ("CS_S0", 0.18), ("CS_S1", 0.18), ("CS_S2", 0.18), ("CS_S3", 0.18),
        ("CS_S4", 0.18), ("CS_S5", 0.18), ("CS_S6", 0.18),
    ]
    failed = []
    for nname, tw in signal_order:
        if nname not in net_map:
            continue
        if not router.route_net_mst(nname, track_w=tw):
            failed.append(nname)

    # Step 8b: Fanout vias for plane nets (AGND, DGND, AVDD_5V, 3V3_DIG)
    plane_defs = [
        ("AVDD_5V", AVDD_RECT, 0.20),
        ("3V3_DIG", DIG3V3_RECT, 0.20),
        ("AGND", AGND_RECT, 0.20),
        ("DGND", DGND_RECT, 0.20),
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

    # Step 8c: Add perimeter ground stitching vias (connecting In1.Cu <-> B.Cu pours!)
    agnd_stitch = [(x, y) for x in [9.0, 17.5, 25.0, 34.0] for y in [3.0, 6.5, 43.0]]
    dgnd_stitch = [(x, y) for x in [40.0, 45.0, 50.0, 57.5] for y in [3.0, 6.5, 43.0]]
    n_ag = router.add_stitching_vias("AGND", agnd_stitch)
    n_dg = router.add_stitching_vias("DGND", dgnd_stitch)
    print(f"Placed stitching vias: {n_ag} AGND, {n_dg} DGND | Failed routes: {failed}")

    # Step 9: Fill Zones, Save PCB & Run Native KiCad 7 DRC
    n_err, n_unc, n_all = finalize_and_drc(board, PCB_PATH, DRC_PATH)
    return n_err, n_unc


if __name__ == "__main__":
    build_afe8_pcb()
