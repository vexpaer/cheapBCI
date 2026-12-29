#!/usr/bin/env python3
"""
Automated Hardware Verification Suite for `cheapBCI v1.1`:
  1. Schematic-to-PCB Pin netlist Equivalence (`kicad-cli sch export netlist` vs `.kicad_pcb`)
  2. Fresh Native KiCad 10 DRC Gate (0 Errors, 0 Unconnected Pads, 0 Footprint Errors)
  3. Datasheet Pinout, Power Tree & RF Antenna Keepout Electrical Audit
  4. Nominal stacking Geometry (0.000 mm XY & 1:1 Pin Mating) + 8-Layer CS-Shift Graph Simulator
  5. JLCPCB Gerber ZIP, BOM, and CPL Manufacturing Package Integrity Audit

Run with `/usr/bin/python3 tests/hardware/verify_hardware.py`.
"""
import math
import csv
import json
import re
import subprocess
import sys
import tempfile
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Set, Tuple

import pcbnew

if not __debug__:
    raise RuntimeError("Checks require assertions enabled")

ROOT = Path(__file__).resolve().parent.parent.parent
HW_DIR = ROOT / "hardware"
sys.path.insert(0, str(HW_DIR / "scripts"))
from pcb_router import check_drc
MFG_DIR = ROOT / "manufacturing"
REPORT_PATH = Path(__file__).resolve().parent / "hardware_verification_report.json"


# ---------------------------------------------------------------------------
# Minimal S-expression parser for KiCad 10 exported netlists
# ---------------------------------------------------------------------------
def parse_sexp(text: str):
    tokens = re.findall(r'"(?:\\.|[^"\\])*"|\(|\)|[^\s()]+', text)
    stack = [[]]
    for tok in tokens:
        if tok == "(":
            node = []
            stack[-1].append(node)
            stack.append(node)
        elif tok == ")":
            stack.pop()
        elif tok.startswith('"'):
            stack[-1].append(bytes(tok[1:-1], "utf-8").decode("unicode_escape"))
        else:
            stack[-1].append(tok)
    return stack[0][0]


def export_and_parse_sch_netlist(sch_path: Path) -> Tuple[Dict[str, dict], Dict[Tuple[str, str], str]]:
    with tempfile.TemporaryDirectory() as td:
        net_file = Path(td) / "out.net"
        res = subprocess.run(
            ["kicad-cli", "sch", "export", "netlist", "--output", str(net_file), str(sch_path)],
            capture_output=True, text=True,
        )
        assert res.returncode == 0, f"Netlist export failed for {sch_path}: {res.stderr}"
        assert "warning" not in res.stderr.lower() and "error" not in res.stderr.lower(), (
            f"Schematic netlist export warnings/errors on {sch_path}: {res.stderr}"
        )
        tree = parse_sexp(net_file.read_text(encoding="utf-8"))

    comps: Dict[str, dict] = {}
    pin_to_net: Dict[Tuple[str, str], str] = {}
    for item in tree:
        if not isinstance(item, list) or not item:
            continue
        if item[0] == "components":
            for comp in item[1:]:
                if isinstance(comp, list) and comp[0] == "comp":
                    ref = ""
                    val = ""
                    fp = ""
                    for sub in comp[1:]:
                        if isinstance(sub, list) and len(sub) >= 2:
                            if sub[0] == "ref":
                                ref = sub[1]
                            elif sub[0] == "value":
                                val = sub[1]
                            elif sub[0] == "footprint":
                                fp = sub[1]
                    comps[ref] = {"value": val, "footprint": fp}
        elif item[0] == "nets":
            for net in item[1:]:
                if isinstance(net, list) and net[0] == "net":
                    nname = ""
                    nodes = []
                    for sub in net[1:]:
                        if isinstance(sub, list) and sub:
                            if sub[0] == "name":
                                nname = sub[1].lstrip("/")
                            elif sub[0] == "node":
                                r, p = "", ""
                                for kv in sub[1:]:
                                    if isinstance(kv, list) and len(kv) >= 2:
                                        if kv[0] == "ref":
                                            r = kv[1]
                                        elif kv[0] == "pin":
                                            p = kv[1]
                                nodes.append((r, p))
                    if nname.startswith("unconnected-"):
                        continue
                    for r, p in nodes:
                        pin_to_net[(r, p)] = nname
    return comps, pin_to_net


def extract_pcb_netlist(board: pcbnew.BOARD) -> Tuple[Dict[str, dict], Dict[Tuple[str, str], str]]:
    comps = {}
    pin_to_net = {}
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        fpid = str(fp.GetFPID().GetUniStringLibId())
        comps[ref] = {"value": fp.GetValue(), "footprint": fpid, "side": "Bottom" if fp.IsFlipped() else "Top"}
        for pad in fp.Pads():
            pnum = pad.GetNumber()
            nname = pad.GetNetname().lstrip("/")
            if pnum and nname and not nname.startswith("unconnected-"):
                pin_to_net[(ref, pnum)] = nname
    return comps, pin_to_net


# ---------------------------------------------------------------------------
# 1. Schematic vs PCB Equivalence + 2. Fresh KiCad 10 DRC Gate
# ---------------------------------------------------------------------------
def verify_board_sch_pcb_drc(board_name: str) -> dict:
    bdir = HW_DIR / board_name
    sch_path = bdir / f"{board_name}.kicad_sch"
    pcb_path = bdir / f"{board_name}.kicad_pcb"

    sch_comps, sch_pins = export_and_parse_sch_netlist(sch_path)
    board = pcbnew.LoadBoard(str(pcb_path))
    pcb_comps, pcb_pins = extract_pcb_netlist(board)

    assert set(sch_comps.keys()) == set(pcb_comps.keys()), (
        f"[{board_name}] Component set mismatch: "
        f"only_sch={set(sch_comps) - set(pcb_comps)}, only_pcb={set(pcb_comps) - set(sch_comps)}"
    )
    assert sch_pins == pcb_pins, (
        f"[{board_name}] Pin-netlist mismatch! "
        f"only_sch={set(sch_pins.items()) - set(pcb_pins.items())}, "
        f"only_pcb={set(pcb_pins.items()) - set(sch_pins.items())}"
    )

    spec = json.loads((bdir / f"{board_name}_spec.json").read_text())
    assert sch_pins == {(r, p): n for r, pins in spec["netlist"].items() for p, n in pins.items()}
    assert board.GetCopperLayerCount() == 4
    # Board dimensions follow the edge centerlines, excluding the pen width.
    edges = [e for e in board.GetDrawings() if e.GetLayer() == pcbnew.Edge_Cuts]
    points = [pt for e in edges for pt in (e.GetStart(), e.GetEnd())]
    dims = [pcbnew.ToMM(max(axis)-min(axis)) for axis in ([p.x for p in points], [p.y for p in points])]
    assert dims == ([70, 40] if board_name.endswith("Base8") else [40, 40]), dims
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        for key in ("value", "footprint"):
            assert pcb_comps[ref][key] == sch_comps[ref][key] == spec["components"][ref][key], ref
        assert fp.IsDNP() == spec["components"][ref].get("dnp", False), ref
    if board_name.endswith("Base8"):
        thermal = [p for p in board.FindFootprintByReference("U8").Pads()
                   if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH]
        assert len(thermal) == 12
        for pad in thermal:
            assert pad.GetNumber() == "41" and pad.GetNetname() == "DGND"
            assert tuple(pad.GetDrillSize()) == (300000, 300000)
            assert min(pad.GetSize()) >= 580000
        tabs = [p for p in board.FindFootprintByReference("J2").Pads()
                if p.GetNumber().startswith("MP")]
        assert len({p.GetNetname() for p in tabs}) == 2
        assert all(p.GetNetname().startswith("unconnected-") for p in tabs)
    # Same-net via holes can wick paste even when the electrical DRC is clean.
    pads = [(fp.GetReference(), pad.GetNumber(), pad.GetBoundingBox())
            for fp in board.GetFootprints() for pad in fp.Pads()]
    via_count = 0
    for t in board.GetTracks():
        if isinstance(t, pcbnew.PCB_VIA):
            via_count += 1
            pos = t.GetPosition()
            via_radius = t.GetWidth(pcbnew.F_Cu) / 2
            for ref, pin, bb in pads:
                dx = max(bb.GetLeft() - pos.x, pos.x - bb.GetRight(), 0)
                dy = max(bb.GetTop() - pos.y, pos.y - bb.GetBottom(), 0)
                assert math.hypot(dx, dy) >= via_radius, (board_name, ref, pin, pos)

        if re.fullmatch(r"IN[1-8]P_F", t.GetNetname().lstrip("/")):
            assert not isinstance(t, pcbnew.PCB_VIA) and t.GetLayer() == pcbnew.F_Cu
    with tempfile.TemporaryDirectory() as td:
        subprocess.run(["kicad-cli", "sch", "erc", "--exit-code-violations",
                        "-o", str(Path(td) / "erc.rpt"), str(sch_path)], check=True)
        n_err, n_unc, n_total = check_drc(pcb_path, Path(td) / "drc.json")
    assert n_err == n_unc == n_total == 0, (board_name, n_err, n_unc, n_total)
    return {
        "routing_vias": via_count, "via_pad_overlaps": 0,
        "components": len(pcb_comps),
        "connected_pins": len(pcb_pins),
        "sch_pcb_equivalence": "100.0% EXACT MATCH",
        "drc_errors": n_err,
        "unconnected_pads": n_unc,
        "erc_errors": 0, "erc_warnings": 0, "schematic_parity_issues": 0, "drc_warnings": n_total, "dimensions_mm": dims,
        "top_components": sum(1 for c in pcb_comps.values() if c["side"] == "Top"),
        "bottom_components": sum(1 for c in pcb_comps.values() if c["side"] == "Bottom"),
    }


# ---------------------------------------------------------------------------
# 3. Datasheet Pinout, Power Tree & RF Keepout Audit
# ---------------------------------------------------------------------------
def audit_datasheet_rules() -> dict:
    base_spec = json.loads((HW_DIR / "cheapBCI-Base8" / "cheapBCI-Base8_spec.json").read_text())
    afe_spec = json.loads((HW_DIR / "cheapBCI-AFE8" / "cheapBCI-AFE8_spec.json").read_text())
    base_nl = base_spec["netlist"]
    afe_nl = afe_spec["netlist"]
    checks = []

    # --- ADS1299IPAG 64-pin datasheet checks (TI SBAS499C) ---
    u1 = afe_nl["U1"]
    assert "64" not in u1, "ADS1299 Pin 64 RESERVED MUST BE NC!"
    assert u1["31"] == "DGND", "ADS1299 Pin 31 RESV1 MUST be tied to DGND!"
    assert u1["28"] == "VCAP1_L" and afe_spec["components"]["C12"]["value"] == "100uF_6V3" and afe_nl["C12"]["1"] == "VCAP1_L"
    assert u1["30"] == "VCAP2_L" and afe_nl["C14"]["1"] == "VCAP2_L"
    assert u1["55"] == "VCAP3_L" and afe_spec["components"]["C15"]["lcsc"] == "C52923", "VCAP3 must use 25V-rated cap!"
    assert u1["52"] == "CLKSEL_PD" and afe_nl["R10"]["1"] == "CLKSEL_PD" and afe_nl["R10"]["2"] == "DGND"
    assert u1["35"] == "PWDN_PU" and afe_nl["R11"]["1"] == "PWDN_PU" and afe_nl["R11"]["2"] == "3V3_DIG"
    assert u1["39"] == "CS_LOCAL" and afe_nl["R14"]["1"] == "CS_LOCAL" and afe_nl["R14"]["2"] == "3V3_DIG"
    assert u1["43"] == "DOUT_L" and afe_nl["R13"]["1"] == "DOUT_L" and afe_nl["R13"]["2"] == "MISO"
    for ch in range(1, 9):
        pin = str(18 - 2 * ch)
        assert u1[pin] == f"IN{ch}P_F", f"ADS1299 CH{ch} pin {pin} mismatch"
        assert afe_nl[f"R{ch}"]["1"] == f"CH{ch}_EXT" and afe_nl[f"R{ch}"]["2"] == f"IN{ch}P_F"
        assert afe_nl[f"C{ch}"]["1"] == f"IN{ch}P_F" and afe_nl[f"C{ch}"]["2"] == "AGND"
    assert u1["17"] == "REF_BUS" and afe_nl["R9"]["2"] == "REF_BUS" and afe_nl["C9"]["1"] == "REF_BUS"
    checks.append("ADS1299IPAG 64-pin datasheet & EMI filter audit: PASS")

    # --- ESP32-S3-WROOM-1-N16R8 GPIO & Strapping/PSRAM safety ---
    u8 = base_nl["U8"]
    for forbidden in ("28", "29", "30", "15", "26", "16"):  # GPIO35/36/37 PSRAM, GPIO3/45/46 strapping
        assert forbidden not in u8, f"ESP32-S3 forbidden PSRAM/strapping pin {forbidden} is connected!"
    assert u8["13"] == "USB_DN" and u8["14"] == "USB_DP"
    assert u8["39"] == "VBAT_ADC"  # GPIO1 = ADC1_CH0 (Wi-Fi compatible!)
    for k in range(8):
        assert u8[str(4 + k)] == f"CS{k}", f"ESP32-S3 CS{k} pin mapping mismatch"
    assert u8["18"] == "DRDY_L1" and u8["19"] == "ESP_MOSI" and u8["20"] == "ESP_SCLK" and u8["21"] == "MISO"
    checks.append("ESP32-S3-WROOM-1-N16R8 PSRAM/strapping/GPIO audit: PASS")

    # --- USB-C, Power-Path ORing, Boost/LDO Gating, Single-Point Star Ground ---
    assert base_nl["R1"]["1"] == "USB_CC1" and base_nl["R1"]["2"] == "DGND" and base_spec["components"]["R1"]["value"] == "5.1k"
    assert base_nl["R2"]["1"] == "USB_CC2" and base_nl["R2"]["2"] == "DGND" and base_spec["components"]["R2"]["value"] == "5.1k"
    assert base_nl["Q1"]["1"] == "VBUS_5V" and base_nl["Q1"]["2"] == "V_SYS" and base_nl["Q1"]["3"] == "VBAT"
    assert base_nl["U5"]["3"] == "3V3_DIG", "ME6211C50 CE MUST be gated by 3V3_DIG to block MT3608 passive leakage when OFF!"
    assert base_spec["components"]["R10"]["value"] == "82k" and base_spec["components"]["R11"]["value"] == "10k"
    assert base_nl["R12"]["1"] == "AGND" and base_nl["R12"]["2"] == "DGND" and base_spec["components"]["R12"]["value"] == "0R_STAR_TIE"
    # Verify NO passive/connector bridges AGND and DGND on AFE8 (only U1 mixed-signal ADC has separate AGND & DGND pins!)
    for ref, pmap in afe_nl.items():
        if ref == "U1":
            continue
        nets = set(pmap.values())
        assert not ("AGND" in nets and "DGND" in nets), f"AFE8 component {ref} illegally bridges AGND and DGND!"
    checks.append("USB-C 5.1k CC, AO3401A power-path, ME6211 CE gating & single star-ground audit: PASS")

    # --- cheapBCI-Base8 (Standalone 8ch + 0..7x AFE8) Datasheet, Safety & Antenna Keepout ---
    b8_spec = json.loads((HW_DIR / "cheapBCI-Base8" / "cheapBCI-Base8_spec.json").read_text())
    b8_nl = b8_spec["netlist"]
    u9 = b8_nl["U9"]
    assert "64" not in u9, "Base8 U9 ADS1299 Pin 64 RESERVED MUST BE NC!"
    assert u9["31"] == "DGND", "Base8 U9 ADS1299 Pin 31 RESV1 MUST be DGND!"
    assert u9["28"] == "VCAP1_L" and b8_spec["components"]["C35"]["value"] == "100uF_6V3"
    assert u9["55"] == "VCAP3_L" and b8_spec["components"]["C38"]["lcsc"] == "C52923"
    assert u9["39"] == "CS0" and u9["47"] == "DRDY_L1"
    assert "12" not in b8_nl["J4"], "Base8 J4.Pin12 (DRDY) MUST be NC to avoid contention with on-board U9!"
    assert b8_nl["J4"]["13"] == "CS1" and b8_nl["J4"]["19"] == "CS7" and b8_nl["J4"]["20"] == "CS_TERM_HIGH"
    assert b8_nl["U5"]["3"] == "3V3_DIG", "Base8 ME6211C50 CE MUST be gated by 3V3_DIG!"
    assert b8_nl["R12"]["1"] == "AGND" and b8_nl["R12"]["2"] == "DGND"

    b8_board = pcbnew.LoadBoard(str(HW_DIR / "cheapBCI-Base8" / "cheapBCI-Base8.kicad_pcb"))
    for fp in b8_board.GetFootprints():
        assert not fp.IsFlipped(), f"Base8 {fp.GetReference()} must be on Top F.Cu for 1-sided Economic PCBA!"
    u8_fp = next(fp for fp in b8_board.GetFootprints() if fp.GetReference() == "U8")
    assert u8_fp.GetOrientationDegrees() % 360 == 270
    assert any(z.GetIsRuleArea() and z.GetDoNotAllowTracks() and z.GetDoNotAllowVias()
               and z.GetDoNotAllowZoneFills() and pcbnew.ToMM(z.GetBoundingBox().GetLeft()) >= 70
               for z in u8_fp.Zones()), "ESP antenna must overhang the right edge"
    assert u8["38"] == "LED_STAT_DRV" and "25" not in u8
    assert set(b8_nl).isdisjoint({"D3","D4","D5","R4","R5","R23"})
    checks.append("Base8 shifted CS, top assembly, GPIO2 status and antenna overhang: PASS")
    return {"passed": True, "checks": checks}


# ---------------------------------------------------------------------------
# 4. Nominal stacking Geometry & 8-Layer CS-Shift Graph Simulator (Base8)
# ---------------------------------------------------------------------------
def verify_stacking_and_cs_graph() -> dict:
    base8_board = pcbnew.LoadBoard(str(HW_DIR / "cheapBCI-Base8" / "cheapBCI-Base8.kicad_pcb"))
    afe_board = pcbnew.LoadBoard(str(HW_DIR / "cheapBCI-AFE8" / "cheapBCI-AFE8.kicad_pcb"))

    def fp_pos_mm(board, ref):
        fp = next(f for f in board.GetFootprints() if f.GetReference() == ref)
        p = fp.GetPosition()
        return (round(pcbnew.ToMM(p.x), 4), round(pcbnew.ToMM(p.y), 4)), fp

    # 4a. Exact 0.000 mm XY landmark alignment across Base8 & AFE8
    for hole in ("H1", "H2", "H3", "H4"):
        pb8, _ = fp_pos_mm(base8_board, hole)
        pa, _ = fp_pos_mm(afe_board, hole)
        assert pa == pb8, f"Mounting hole {hole} misaligned: Base8={pb8}, AFE8={pa}"

    # Verify exact pin-to-pin physical mating between Top Female Socket (F.Cu) and Bottom Male Header (B.Cu)
    pairs = [
        ("Base8.J3 (ANA_TOP)", base8_board, "J3", "AFE8.J3 (ANA_BOT)", afe_board, "J3", 12),
        ("AFE8.J2 (ANA_TOP)",  afe_board,   "J2", "AFE8.J3 (ANA_BOT)", afe_board, "J3", 12),
        ("Base8.J4 (DIG_TOP)", base8_board, "J4", "AFE8.J5 (DIG_BOT)", afe_board, "J5", 20),
        ("AFE8.J4 (DIG_TOP)",  afe_board,   "J4", "AFE8.J5 (DIG_BOT)", afe_board, "J5", 20),
    ]
    max_pitch_error = 0.0
    for lbl_top, b_top, r_top, lbl_bot, b_bot, r_bot, npins in pairs:
        pt, fp_t = fp_pos_mm(b_top, r_top)
        pb, fp_b = fp_pos_mm(b_bot, r_bot)
        assert pt == pb, f"Connector center mismatch {lbl_top}={pt} vs {lbl_bot}={pb}"
        assert not fp_t.IsFlipped() and fp_b.IsFlipped(), f"Layer side error on {lbl_top}/{lbl_bot}"
        pads_t = {p.GetNumber(): (pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)) for p in fp_t.Pads()}
        pads_b = {p.GetNumber(): (pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)) for p in fp_b.Pads()}
        # Analog headers run horizontally. Check pitch and contact row,
        # allowing different solder toe lengths for plug and socket.
        along = 0 if npins == 12 else 1
        across = 1 - along
        assert len(pads_t) == len(pads_b) == npins
        for k in range(1, npins + 1):
            t, b = pads_t[str(k)], pads_b[str(k)]
            err = abs(t[along] - b[along])
            max_pitch_error = max(max_pitch_error, err)
            assert err < 1e-4 and (t[across]-pt[across])*(b[across]-pt[across]) > 0, (lbl_top, k, t, b)

    # 4b. Z-axis standoff clearance check (M2 x 7.0 mm standoffs)
    standoff_h = 7.0
    socket_h = 4.3
    header_ins_h = 2.0
    header_pin_l = 4.0
    tallest_base_under_stack = 4.5  # JST-PH J2 (on Base8, JST-PH is outside stack so tallest under stack is 2.1 mm!)
    tallest_afe_top = 2.1           # TAJB107 C12 / C35
    air_gap = standoff_h - (socket_h + header_ins_h)
    pin_wipe = header_pin_l - air_gap
    assert air_gap > 0.3, f"Insufficient connector housing air gap: {air_gap} mm"
    assert 2.5 <= pin_wipe <= socket_h - 0.5, f"Unsafe pin engagement wipe: {pin_wipe} mm"
    assert standoff_h - tallest_base_under_stack >= 2.0, "Baseboard tallest part too close to Layer 1!"
    assert standoff_h - tallest_afe_top >= 4.0, "AFE8 tallest part too close to next layer!"

    # 4c. Mathematical Net Graph Simulation for Base8 + 7x AFE8
    base8_nl = json.loads((HW_DIR / "cheapBCI-Base8" / "cheapBCI-Base8_spec.json").read_text())["netlist"]
    afe_nl = json.loads((HW_DIR / "cheapBCI-AFE8" / "cheapBCI-AFE8_spec.json").read_text())["netlist"]

    def make_uf():
        parent = {}
        def find(x):
            parent.setdefault(x, x)
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x
        def union(a, b):
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[ra] = rb
        def mate(b_lo, r_top, nl_lo, b_hi, r_bot, nl_hi, npins):
            for k in range(1, npins + 1):
                sk = str(k)
                n_lo = nl_lo[r_top].get(sk)
                n_hi = nl_hi[r_bot].get(sk)
                if n_lo and n_hi:
                    union((b_lo, n_lo), (b_hi, n_hi))
        return find, union, mate

    shared_buses = [
        "AVDD_5V", "3V3_DIG", "AGND", "DGND", "CLK_2M", "SCLK", "MOSI", "MISO",
        "START", "RESET_N", "BIAS_INV", "BIAS_OUT", "BIAS_DRV", "SHD_DRV",
    ]

    # --- Topology B: Base8 (Layer 1 on-board 8ch) + 7x AFE8 (Layers 2..8) + L9 overflow ---
    find8, _, mate8 = make_uf()
    mate8("BASE8", "J3", base8_nl, "L2", "J3", afe_nl, 12)
    mate8("BASE8", "J4", base8_nl, "L2", "J5", afe_nl, 20)
    for layer in range(2, 9):
        mate8(f"L{layer}", "J2", afe_nl, f"L{layer+1}", "J3", afe_nl, 12)
        mate8(f"L{layer}", "J4", afe_nl, f"L{layer+1}", "J5", afe_nl, 20)

    cs_mapping_b = {}
    # CS0 must hit ONLY on-board Base8 U9.~CS (Layer 1), NOT any stacked AFE8!
    r_cs0 = find8(("BASE8", "CS0"))
    assert find8(("BASE8", base8_nl["U9"]["39"])) == r_cs0
    assert [lyr for lyr in range(2, 10) if find8((f"L{lyr}", afe_nl["U1"]["39"])) == r_cs0] == []
    cs_mapping_b["CS0"] = "Base8 On-Board U9.~CS (Layer 1, Ch 1-8)"
    # CS1..CS7 must hit ONLY stacked AFE8 Layers 2..8!
    for k in range(1, 8):
        rk = find8(("BASE8", f"CS{k}"))
        hits = [lyr for lyr in range(2, 10) if find8((f"L{lyr}", afe_nl["U1"]["39"])) == rk]
        assert hits == [k + 1], f"[Base8] CS{k} hit stacked layers {hits}, expected ONLY [{k + 1}]!"
        cs_mapping_b[f"CS{k}"] = f"Stacked AFE8 Layer {k+1} U1.~CS (Ch {k*8+1}-{(k+1)*8})"
    # Layer 9 overflow (8th stacked AFE8 on Base8) must connect to Base8 R39 (CS_TERM_HIGH), NOT CS0..CS7!
    l9_b8 = find8(("L9", afe_nl["U1"]["39"]))
    assert l9_b8 == find8(("BASE8", "CS_TERM_HIGH")), "Base8 Layer 9 overflow must pull HIGH via Base8 R39!"
    for k in range(8):
        assert l9_b8 != find8(("BASE8", f"CS{k}"))
    # DRDY_L1 must connect ONLY to Base8 on-board U9.~DRDY, isolated from ALL stacked AFE8 layers 2..8!
    assert find8(("BASE8", base8_nl["U9"]["47"])) == find8(("BASE8", "DRDY_L1"))
    assert [lyr for lyr in range(2, 10) if find8((f"L{lyr}", afe_nl["U1"]["47"])) == find8(("BASE8", "DRDY_L1"))] == []
    # Verify all 15 shared buses including REF_BUS propagate from Base8 through ALL 7 stacked AFE8 layers!
    for bus in shared_buses + ["REF_BUS"]:
        r0 = find8(("BASE8", bus))
        for lyr in range(2, 9):
            assert find8((f"L{lyr}", bus)) == r0, f"[Base8] Shared bus {bus} broken at Layer {lyr}!"
    assert find8(("BASE8", "AGND")) != find8(("BASE8", "DGND"))

    return {
        "max_header_pitch_axis_error_mm": round(max_pitch_error, 6),
        "z_standoff_mm": standoff_h,
        "z_housing_air_gap_mm": round(air_gap, 2),
        "z_pin_wipe_mm": round(pin_wipe, 2),
        "topology_B_Base8_plus_0to7xAFE8": {
            "total_64ch_height_mm": round(8 * 1.6 + 7 * standoff_h, 1),
            "cs_pin_shift_verified": cs_mapping_b,
            "layer9_overflow_safe": "Pulled HIGH via Base8 R39 (CS_TERM_HIGH)",
            "drdy_isolation_verified": "Base8 On-Board U9 ONLY (Stacked Layers 2..8 isolated)",
        },
        "shared_buses_verified": len(shared_buses) + 1,
    }


# ---------------------------------------------------------------------------
# 5. JLCPCB Manufacturing Package Integrity Audit
# ---------------------------------------------------------------------------
def verify_jlcpcb_packages() -> dict:
    results = {}
    with (MFG_DIR / "parts.csv").open() as f:
        catalog = {(r["LCSC"], r["Value"], r["Footprint"]) for r in csv.DictReader(f)
                   if r["MPN"] and r["Source"].startswith("https://")}
    used = set()
    required_patterns = [
        r"-F_Cu\.gtl$", r"-In1_Cu\.g1$", r"-In2_Cu\.g2$", r"-B_Cu\.gbl$",
        r"-F_Silkscreen\.gto$", r"-B_Silkscreen\.gbo$",
        r"-F_Mask\.gts$", r"-B_Mask\.gbs$", r"-Edge_Cuts\.gm1$",
        r"-PTH\.drl$", r"-NPTH\.drl$",
    ]
    for bname, w, h in [
        ("cheapBCI-Base8", 70.0, 40.0),
        ("cheapBCI-AFE8", 40.0, 40.0),
    ]:
        odir = MFG_DIR / bname
        zpath = odir / f"Gerber_{bname}_v1.1.zip"
        assert zpath.exists(), f"Missing {zpath}"
        with zipfile.ZipFile(zpath, "r") as zf:
            names = zf.namelist()
            assert zf.testzip() is None
            outline = zf.read(f"{bname}-Edge_Cuts.gm1").decode("ascii")
            assert "%FSLAX46Y46*%" in outline and "%MOMM*%" in outline
            corners = {(int(x),int(y)) for x,y in re.findall(r"X(-?\d+)Y(-?\d+)D0[12]", outline)}
            assert corners == {(x,y) for x in (0, int(w*1e6)) for y in (0, -int(h*1e6))}

            for pat in required_patterns:
                hits = [n for n in names if re.search(pat, n)]
                assert len(hits) == 1, f"[{bname}] Missing required Gerber/Drill matching {pat}; found {names}"
                assert zf.getinfo(hits[0]).file_size > 80, f"[{bname}] Gerber {hits[0]} suspiciously empty!"

        bom_path = odir / f"BOM_{bname}_v1.1.csv"
        cpl_path = odir / f"CPL_{bname}_v1.1.csv"
        bom_refs: Set[str] = set()
        lcsc_codes: Set[str] = set()
        with bom_path.open("r", encoding="utf-8") as f:
            rdr = csv.DictReader(f)
            assert rdr.fieldnames == ["Comment", "Designator", "Footprint", "LCSC Part #"]
            for row in rdr:
                lcsc = row["LCSC Part #"].strip()
                assert re.match(r"^C\d+$", lcsc), f"[{bname}] Invalid LCSC code: {lcsc}"
                lcsc_codes.add(lcsc)
                for r in row["Designator"].split(","):
                    r = r.strip()
                    assert r not in bom_refs, f"[{bname}] Duplicate designator {r} in BOM"
                    bom_refs.add(r)

        cpl_refs: Set[str] = set()
        with cpl_path.open("r", encoding="utf-8") as f:
            rdr = csv.DictReader(f)
            assert rdr.fieldnames == ["Designator", "Mid X", "Mid Y", "Layer", "Rotation"]
            for row in rdr:
                r = row["Designator"].strip()
                assert r not in cpl_refs, r
                cpl_refs.add(r)
                mx = float(row["Mid X"].replace("mm", ""))
                my = float(row["Mid Y"].replace("mm", ""))
                rot = float(row["Rotation"])
                assert 0.0 <= mx <= w, f"[{bname}] {r} Mid X={mx} outside [0, {w}]"
                assert -h <= my <= 0.0, f"[{bname}] {r} Mid Y={my} outside [{-h}, 0]"
                assert 0.0 <= rot < 360.0, f"[{bname}] {r} Rotation={rot} out of [0, 360)"
                assert row["Layer"] in ("Top", "Bottom")
        assert bom_refs == cpl_refs, f"[{bname}] BOM/CPL designator mismatch!"

        spec = json.loads((HW_DIR/bname/f"{bname}_spec.json").read_text())
        parts = {ref for ref, c in spec["components"].items() if c["lcsc"]}
        assert bom_refs == parts - ({"R15", "C18", "U6"} if bname.endswith("Base8") else set())
        variants = ({"WithShield": parts, "Standalone8ch_SMDOnly": bom_refs-{"J3","J4","J5"}}
                    if bname.endswith("Base8") else {"EconomicTopOnly": parts-{"J1","J3","J5"}})
        board = pcbnew.LoadBoard(str(HW_DIR/bname/f"{bname}.kicad_pcb"))
        coords = {fp.GetReference(): (pcbnew.ToMM(fp.GetPosition().x), -pcbnew.ToMM(fp.GetPosition().y),
                  "Bottom" if fp.IsFlipped() else "Top") for fp in board.GetFootprints()}
        tht = "J5" if bname.endswith("Base8") else "J1"
        variants["StackSMD"] = bom_refs - {tht}
        ends = [p.GetPosition() for p in board.FindFootprintByReference(tht).Pads()
                if p.GetNumber() in ("1", "12")]
        assert len(ends) == 2
        coords[tht] = (pcbnew.ToMM(sum(p.x for p in ends)) / 2,
                       -pcbnew.ToMM(sum(p.y for p in ends)) / 2, "Top")
        for suffix in ("", "_StackSMD"):
            stem = f"{bname}_v1.1{suffix}"
            with zipfile.ZipFile(MFG_DIR/"order"/f"{stem}.zip") as archive:
                files = [zpath.name, f"BOM_{stem}.csv", f"CPL_{stem}.csv"]
                assert sorted(archive.namelist()) == sorted(files)
                for file in files:
                    assert archive.read(file) == (odir/file).read_bytes()
        for path in odir.glob(f"BOM_{bname}_v1.1*.csv"):
            with path.open() as f:
                for row in csv.DictReader(f):
                    part = (row["LCSC Part #"], row["Comment"], row["Footprint"])
                    assert part in catalog, (path, part)
                    used.add(part)
                    for ref in row["Designator"].split(","):
                        c = spec["components"][ref]
                        assert part == (c["lcsc"], c["value"], c["footprint"].split(":")[-1]), ref
        for path in odir.glob(f"CPL_{bname}_v1.1*.csv"):
            with path.open() as f:
                for row in csv.DictReader(f):
                    assert 0 <= float(row["Rotation"]) < 360
                    x, y, layer = coords[row["Designator"]]
                    assert layer == row["Layer"] and abs(x - float(row["Mid X"][:-2])) < 0.0001
                    assert abs(y - float(row["Mid Y"][:-2])) < 0.0001
        for suffix, expected in variants.items():
            for kind in ("BOM","CPL"):
                with (odir/f"{kind}_{bname}_v1.1_{suffix}.csv").open() as f:
                    refs = [r for row in csv.DictReader(f) for r in row["Designator"].split(",")]
                assert len(refs) == len(expected) and set(refs) == expected, (kind, suffix)

        results[bname] = {
            "gerber_zip_files": len(names),
            "bom_unique_lcsc": len(lcsc_codes),
            "assembled_parts": len(cpl_refs),
            "stack_smd_parts": len(variants["StackSMD"]),
            "verified_order_archives": 2,
        }
    assert catalog == used
    return results


def main():
    report = {
        "boards": {
            "cheapBCI-Base8": verify_board_sch_pcb_drc("cheapBCI-Base8"),
            "cheapBCI-AFE8": verify_board_sch_pcb_drc("cheapBCI-AFE8"),
        },
        "selected_pin_and_layout_checks": audit_datasheet_rules(),
        "stacking_and_8layer_cs_simulation": verify_stacking_and_cs_graph(),
        "jlcpcb_manufacturing_audit": verify_jlcpcb_packages(),
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    print("\nHardware design and package checks passed.")


if __name__ == "__main__":
    main()
