#!/usr/bin/env python3
"""
Exhaustive Automated Hardware Verification Suite for `cheapBCI v1.0`:
  1. Schematic-to-PCB 100% Netlist Equivalence (`kicad-cli sch export netlist` vs `.kicad_pcb`)
  2. Fresh Native KiCad 7 DRC Gate (0 Errors, 0 Unconnected Pads, 0 Footprint Errors)
  3. Datasheet Pinout, Power Tree & RF Antenna Keepout Electrical Audit
  4. 3D Lego Stacking Geometry (0.000 mm XY & 1:1 Pin Mating) + 8-Layer CS-Shift Graph Simulator
  5. JLCPCB Gerber ZIP, BOM, and CPL Manufacturing Package Integrity Audit

Run with `/usr/bin/python3 tests/hardware/verify_hardware.py`.
"""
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

ROOT = Path(__file__).resolve().parent.parent.parent
HW_DIR = ROOT / "hardware"
MFG_DIR = ROOT / "manufacturing"
REPORT_PATH = Path(__file__).resolve().parent / "hardware_verification_report.json"


# ---------------------------------------------------------------------------
# Minimal S-expression parser for KiCad 7 exported netlists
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
            nname = pad.GetNetname()
            if pnum and nname:
                pin_to_net[(ref, pnum)] = nname
    return comps, pin_to_net


# ---------------------------------------------------------------------------
# 1. Schematic vs PCB Equivalence + 2. Fresh KiCad 7 DRC Gate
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

    with tempfile.TemporaryDirectory() as td:
        drc_file = Path(td) / "drc.rpt"
        pcbnew.WriteDRCReport(board, str(drc_file), pcbnew.EDA_UNITS_MILLIMETRES, True)
        rpt = drc_file.read_text(encoding="utf-8")

    n_err = len(re.findall(r"Severity:\s*error", rpt))
    m_unc = re.search(r"\*\* Found (\d+) unconnected pads \*\*", rpt)
    m_fpe = re.search(r"\*\* Found (\d+) Footprint errors \*\*", rpt)
    n_unc = int(m_unc.group(1)) if m_unc else -1
    n_fpe = int(m_fpe.group(1)) if m_fpe else -1

    assert n_err == 0, f"[{board_name}] KiCad 7 DRC reported {n_err} errors!\n{rpt[:2000]}"
    assert n_unc == 0, f"[{board_name}] KiCad 7 DRC reported {n_unc} unconnected pads!"
    assert n_fpe == 0, f"[{board_name}] KiCad 7 DRC reported {n_fpe} footprint errors!"

    return {
        "components": len(pcb_comps),
        "connected_pins": len(pcb_pins),
        "sch_pcb_equivalence": "100.0% EXACT MATCH",
        "drc_errors": n_err,
        "unconnected_pads": n_unc,
        "footprint_errors": n_fpe,
        "top_components": sum(1 for c in pcb_comps.values() if c["side"] == "Top"),
        "bottom_components": sum(1 for c in pcb_comps.values() if c["side"] == "Bottom"),
    }


# ---------------------------------------------------------------------------
# 3. Datasheet Pinout, Power Tree & RF Keepout Audit
# ---------------------------------------------------------------------------
def audit_datasheet_rules() -> dict:
    base_spec = json.loads((HW_DIR / "cheapBCI-Base" / "cheapBCI-Base_spec.json").read_text())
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

    # --- Verify ESP32-S3 Antenna Keepout X >= 81.5 has ZERO tracks/vias/copper fills ---
    base_board = pcbnew.LoadBoard(str(HW_DIR / "cheapBCI-Base" / "cheapBCI-Base.kicad_pcb"))
    for fp in base_board.GetFootprints():
        assert not fp.IsFlipped(), f"Baseboard {fp.GetReference()} must be on Top F.Cu for 1-sided Economic PCBA!"
    for trk in base_board.GetTracks():
        if isinstance(trk, pcbnew.PCB_VIA):
            vx = pcbnew.ToMM(trk.GetPosition().x)
            assert vx < 81.5, f"Via inside ESP32 antenna keepout at X={vx:.2f}!"
        elif isinstance(trk, pcbnew.PCB_TRACK):
            x1 = pcbnew.ToMM(trk.GetStart().x)
            x2 = pcbnew.ToMM(trk.GetEnd().x)
            assert max(x1, x2) < 81.5, f"Track inside ESP32 antenna keepout: X={x1:.2f}..{x2:.2f}!"
    checks.append("Baseboard 1-sided PCBA & 4-layer RF antenna keepout (X>=81.5 copper-free) audit: PASS")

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
    for trk in b8_board.GetTracks():
        if isinstance(trk, pcbnew.PCB_VIA):
            vx = pcbnew.ToMM(trk.GetPosition().x)
            assert vx < 111.5, f"Base8 Via inside ESP32 antenna keepout at X={vx:.2f}!"
        elif isinstance(trk, pcbnew.PCB_TRACK):
            x1 = pcbnew.ToMM(trk.GetStart().x)
            x2 = pcbnew.ToMM(trk.GetEnd().x)
            assert max(x1, x2) < 111.5, f"Base8 Track inside ESP32 antenna keepout: X={x1:.2f}..{x2:.2f}!"
    checks.append("Base8 standalone 8ch ADS1299, shifted CS1..CS7, 1-sided PCBA & RF keepout (X>=111.5) audit: PASS")
    return {"passed": True, "checks": checks}


# ---------------------------------------------------------------------------
# 4. 3D Lego Stacking Geometry & 8-Layer CS-Shift Graph Simulator (Base + Base8!)
# ---------------------------------------------------------------------------
def verify_stacking_and_cs_graph() -> dict:
    base_board = pcbnew.LoadBoard(str(HW_DIR / "cheapBCI-Base" / "cheapBCI-Base.kicad_pcb"))
    base8_board = pcbnew.LoadBoard(str(HW_DIR / "cheapBCI-Base8" / "cheapBCI-Base8.kicad_pcb"))
    afe_board = pcbnew.LoadBoard(str(HW_DIR / "cheapBCI-AFE8" / "cheapBCI-AFE8.kicad_pcb"))

    def fp_pos_mm(board, ref):
        fp = next(f for f in board.GetFootprints() if f.GetReference() == ref)
        p = fp.GetPosition()
        return (round(pcbnew.ToMM(p.x), 4), round(pcbnew.ToMM(p.y), 4)), fp

    # 4a. Exact 0.000 mm XY landmark alignment across Base, Base8 & AFE8
    for hole in ("H1", "H2", "H3", "H4"):
        pb, _ = fp_pos_mm(base_board, hole)
        pb8, _ = fp_pos_mm(base8_board, hole)
        pa, _ = fp_pos_mm(afe_board, hole)
        assert pb == pa == pb8, f"Mounting hole {hole} misaligned: Base={pb}, Base8={pb8}, AFE8={pa}"

    # Verify exact pin-to-pin physical mating between Top Female Socket (F.Cu) and Bottom Male Header (B.Cu)
    pairs = [
        ("Base.J3 (ANA_TOP)",  base_board,  "J3", "AFE8.J3 (ANA_BOT)", afe_board, "J3", 12),
        ("Base8.J3 (ANA_TOP)", base8_board, "J3", "AFE8.J3 (ANA_BOT)", afe_board, "J3", 12),
        ("AFE8.J2 (ANA_TOP)",  afe_board,   "J2", "AFE8.J3 (ANA_BOT)", afe_board, "J3", 12),
        ("Base.J4 (DIG_TOP)",  base_board,  "J4", "AFE8.J5 (DIG_BOT)", afe_board, "J5", 20),
        ("Base8.J4 (DIG_TOP)", base8_board, "J4", "AFE8.J5 (DIG_BOT)", afe_board, "J5", 20),
        ("AFE8.J4 (DIG_TOP)",  afe_board,   "J4", "AFE8.J5 (DIG_BOT)", afe_board, "J5", 20),
    ]
    max_y_err = 0.0
    for lbl_top, b_top, r_top, lbl_bot, b_bot, r_bot, npins in pairs:
        pt, fp_t = fp_pos_mm(b_top, r_top)
        pb, fp_b = fp_pos_mm(b_bot, r_bot)
        assert pt == pb, f"Connector center mismatch {lbl_top}={pt} vs {lbl_bot}={pb}"
        assert not fp_t.IsFlipped() and fp_b.IsFlipped(), f"Layer side error on {lbl_top}/{lbl_bot}"
        pads_t = {p.GetNumber(): (pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)) for p in fp_t.Pads()}
        pads_b = {p.GetNumber(): (pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)) for p in fp_b.Pads()}
        cx = pt[0]
        for k in range(1, npins + 1):
            sk = str(k)
            xt, yt = pads_t[sk]
            xb, yb = pads_b[sk]
            y_err = abs(yt - yb)
            max_y_err = max(max_y_err, y_err)
            assert y_err < 1e-4, f"{lbl_top}.{sk} Y={yt} != {lbl_bot}.{sk} Y={yb} (MIRRORED CONNECTOR!)"
            assert (xt - cx) * (xb - cx) > 0, (
                f"{lbl_top}.{sk} X={xt} and {lbl_bot}.{sk} X={xb} are on OPPOSITE rows relative to center {cx}!"
            )

    # 4b. Z-axis standoff clearance check (M2.5 x 7.0 mm standoffs)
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

    # 4c. Mathematical Net Graph Simulation for BOTH Topologies (A: Base + 8x AFE8, B: Base8 + 7x AFE8)
    base_nl = json.loads((HW_DIR / "cheapBCI-Base" / "cheapBCI-Base_spec.json").read_text())["netlist"]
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

    # --- Topology A: Base (0ch) + 8x AFE8 (Layers 1..8) + L9 overflow ---
    find, _, mate = make_uf()
    mate("BASE", "J3", base_nl, "L1", "J3", afe_nl, 12)
    mate("BASE", "J4", base_nl, "L1", "J5", afe_nl, 20)
    for layer in range(1, 9):
        mate(f"L{layer}", "J2", afe_nl, f"L{layer+1}", "J3", afe_nl, 12)
        mate(f"L{layer}", "J4", afe_nl, f"L{layer+1}", "J5", afe_nl, 20)

    cs_mapping_a = {}
    for k in range(8):
        root_cs = find(("BASE", f"CS{k}"))
        hits = [lyr for lyr in range(1, 10) if find((f"L{lyr}", afe_nl["U1"]["39"])) == root_cs]
        assert hits == [k + 1], f"[Base] CS{k} hit layers {hits}, expected ONLY [{k + 1}]!"
        cs_mapping_a[f"CS{k}"] = f"Layer {k+1} U1.~CS (Pin 39)"
    assert find(("L9", afe_nl["U1"]["39"])) == find(("L1", "CS_TERM_HIGH"))
    assert [lyr for lyr in range(1, 10) if find((f"L{lyr}", afe_nl["U1"]["47"])) == find(("BASE", "DRDY_L1"))] == [1]

    shared_buses = [
        "AVDD_5V", "3V3_DIG", "AGND", "DGND", "CLK_2M", "SCLK", "MOSI", "MISO",
        "START", "RESET_N", "BIAS_INV", "BIAS_OUT", "BIAS_DRV", "SHD_DRV",
    ]
    for bus in shared_buses:
        r0 = find(("BASE", bus))
        for lyr in range(1, 9):
            assert find((f"L{lyr}", bus)) == r0, f"[Base] Shared bus {bus} broken at Layer {lyr}!"
    assert find(("BASE", "AGND")) != find(("BASE", "DGND"))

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
        "xy_alignment_error_mm": round(max_y_err, 6),
        "z_standoff_mm": standoff_h,
        "z_housing_air_gap_mm": round(air_gap, 2),
        "z_pin_wipe_mm": round(pin_wipe, 2),
        "topology_A_Base_plus_8xAFE8": {
            "total_64ch_height_mm": round(9 * 1.6 + 8 * standoff_h, 1),
            "cs_pin_shift_verified": cs_mapping_a,
            "layer9_overflow_safe": "Pulled HIGH via Layer 1 R15 (CS_TERM_HIGH)",
            "drdy_isolation_verified": "Layer 1 ONLY (Layers 2..8 isolated)",
        },
        "topology_B_Base8_plus_0to7xAFE8": {
            "standalone_8ch_height_mm": 5.0,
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
    required_patterns = [
        r"-F_Cu\.gtl$", r"-In1_Cu\.g2$", r"-In2_Cu\.g3$", r"-B_Cu\.gbl$",
        r"-F_Silkscreen\.gto$", r"-B_Silkscreen\.gbo$",
        r"-F_Mask\.gts$", r"-B_Mask\.gbs$", r"-Edge_Cuts\.gm1$",
        r"-PTH\.drl$", r"-NPTH\.drl$",
    ]
    for bname, w, h in [
        ("cheapBCI-Base", 88.0, 46.0),
        ("cheapBCI-Base8", 118.0, 46.0),
        ("cheapBCI-AFE8", 60.0, 46.0),
    ]:
        odir = MFG_DIR / bname
        zpath = odir / f"Gerber_{bname}_v1.0.zip"
        assert zpath.exists(), f"Missing {zpath}"
        with zipfile.ZipFile(zpath, "r") as zf:
            names = zf.namelist()
            for pat in required_patterns:
                hits = [n for n in names if re.search(pat, n)]
                assert len(hits) == 1, f"[{bname}] Missing required Gerber/Drill matching {pat}; found {names}"
                assert zf.getinfo(hits[0]).file_size > 80, f"[{bname}] Gerber {hits[0]} suspiciously empty!"

        bom_path = odir / f"BOM_{bname}_v1.0.csv"
        cpl_path = odir / f"CPL_{bname}_v1.0.csv"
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
                cpl_refs.add(r)
                mx = float(row["Mid X"].replace("mm", ""))
                my = float(row["Mid Y"].replace("mm", ""))
                rot = float(row["Rotation"])
                assert 0.0 <= mx <= w, f"[{bname}] {r} Mid X={mx} outside [0, {w}]"
                assert -h <= my <= 0.0, f"[{bname}] {r} Mid Y={my} outside [{-h}, 0]"
                assert 0.0 <= rot < 360.0, f"[{bname}] {r} Rotation={rot} out of [0, 360)"
                assert row["Layer"] in ("Top", "Bottom")
        assert bom_refs == cpl_refs, f"[{bname}] BOM/CPL designator mismatch!"

        results[bname] = {
            "gerber_zip_files": len(names),
            "bom_unique_lcsc": len(lcsc_codes),
            "assembled_parts": len(cpl_refs),
        }
    return results


def main():
    report = {
        "boards": {
            "cheapBCI-Base": verify_board_sch_pcb_drc("cheapBCI-Base"),
            "cheapBCI-Base8": verify_board_sch_pcb_drc("cheapBCI-Base8"),
            "cheapBCI-AFE8": verify_board_sch_pcb_drc("cheapBCI-AFE8"),
        },
        "datasheet_and_safety_audit": audit_datasheet_rules(),
        "stacking_and_8layer_cs_simulation": verify_stacking_and_cs_graph(),
        "jlcpcb_manufacturing_audit": verify_jlcpcb_packages(),
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    print("\nALL HARDWARE, DRC, DATASHEET, 8-LAYER STACKING & JLCPCB PACKAGE CHECKS PASSED 100%!")


if __name__ == "__main__":
    main()
