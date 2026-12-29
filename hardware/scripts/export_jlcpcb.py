#!/usr/bin/env python3
"""
Export bench prototype JLCPCB manufacturing packages for both `cheapBCI-Base8` and `cheapBCI-AFE8`:
  - Gerbers (F.Cu, In1.Cu, In2.Cu, B.Cu, F.SilkS, B.SilkS, F.Mask, B.Mask, Edge.Cuts)
  - Excellon Drill files (PTH + NPTH)
  - Zipped Gerber archive (`Gerber_<board>_v1.1.zip`)
  - JLCPCB BOM CSV (`Comment,Designator,Footprint,LCSC Part #`)
  - JLCPCB CPL CSV (`Designator,Mid X,Mid Y,Layer,Rotation`) with candidate JLCPCB rotation offsets
  - Bonus for `cheapBCI-AFE8`: Top-only Economic PCBA BOM/CPL variant (excludes J3/J5 bottom male headers)
"""
import csv
import json
import re
import shutil
import subprocess
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Tuple

ROOT = Path(__file__).resolve().parent.parent.parent
HW_DIR = ROOT / "hardware"
MFG_DIR = ROOT / "manufacturing"

# Inherited KiCad-to-JLCPCB CPL rotation offsets (degrees CCW, cross-checked against
# JLCKicadTools cpl_rotations_db.csv & JLCPCB Fabrication Toolkit transformations.csv)
JLCPCB_ROT_RULES: List[Tuple[str, float]] = [
    (r"^TQFP-", 270.0),
    (r"^TSSOP-", 270.0),
    (r"^SOIC-", 270.0),
    (r"^SOT-23", 180.0),
    (r"^CP_EIA-", 180.0),
    (r"^LED_0603_", 180.0),
    (r"^USB_C_Receptacle_HRO_TYPE-C-31-M-12", 180.0),
    (r"^JST_PH_S2B-PH-SM4-TB", 180.0),
    (r"^ESP32-S3-WROOM-1", 270.0),
    (r"^SW_SPST_B3U-1000P", 90.0),
    (r"^SW_SPDT_CK_JS102011SAQN", 0.0),
    (r"^Oscillator_SMD_EuroQuartz_XO53", 0.0),
    (r"^D_SMA", 0.0),
    (r"^PinSocket_2x", 0.0),
    (r"^PinHeader_2x", 0.0),
]

# Designators excluded from SMT assembly (NPTH holes or optional hand-solder THT parts)
ALWAYS_EXCLUDE_REFS = {"H1", "H2", "H3", "H4"}


def run(cmd: List[str]):
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Command failed: {' '.join(cmd)}\nSTDOUT: {res.stdout}\nSTDERR: {res.stderr}")
    return res.stdout


def rot_offset_for(fp_short: str) -> float:
    for pat, deg in JLCPCB_ROT_RULES:
        if re.search(pat, fp_short):
            return deg
    return 0.0


def export_board(board_name: str, top_only_variant: bool = False):
    bdir = HW_DIR / board_name
    pcb_path = bdir / f"{board_name}.kicad_pcb"
    spec_path = bdir / f"{board_name}_spec.json"
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    comps = spec["components"]

    out_dir = MFG_DIR / board_name
    gerber_dir = out_dir / "gerbers"
    if gerber_dir.exists():
        shutil.rmtree(gerber_dir)
    gerber_dir.mkdir(parents=True, exist_ok=True)

    # 1. Export all 9 JLCPCB 4-layer Gerbers (subtract soldermask from silkscreen!)
    layers = "F.Cu,In1.Cu,In2.Cu,B.Cu,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts"
    run([
        "kicad-cli", "pcb", "export", "gerbers",
        "--output", str(gerber_dir) + "/",
        "--layers", layers,
        "--subtract-soldermask",
        "--no-x2",
        str(pcb_path),
    ])

    # 2. Export Excellon Drill files (separate PTH + NPTH files as required by JLCPCB!)
    run([
        "kicad-cli", "pcb", "export", "drill",
        "--output", str(gerber_dir) + "/",
        "--format", "excellon",
        "--excellon-units", "mm",
        "--excellon-zeros-format", "decimal",
        "--excellon-separate-th",
        str(pcb_path),
    ])

    # 3. Create Gerber ZIP
    zip_path = out_dir / f"Gerber_{board_name}_v1.1.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(gerber_dir.iterdir()):
            if f.is_file():
                zf.write(f, arcname=f.name)

    # 4. Export raw KiCad Pick-and-Place CSV (exact same origin as Gerbers!)
    raw_pos_path = out_dir / f"_raw_pos_{board_name}.csv"
    run([
        "kicad-cli", "pcb", "export", "pos",
        "--output", str(raw_pos_path),
        "--format", "csv",
        "--units", "mm",
        "--side", "both",
        str(pcb_path),
    ])

    # Parse raw KiCad POS rows: Ref,Val,Package,PosX,PosY,Rot,Side
    pos_rows = []
    with raw_pos_path.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            ref = row["Ref"].strip()
            if ref in ALWAYS_EXCLUDE_REFS or ref not in comps:
                continue
            c = comps[ref]
            if not c.get("lcsc"):
                continue
            fp_short = c["footprint"].split(":")[-1]
            side_raw = row["Side"].strip().lower()
            layer = "Top" if side_raw == "top" else "Bottom"
            mid_x = float(row["PosX"])
            mid_y = float(row["PosY"])
            # The horizontal THT header is anchored at pad 1, not the drill row center.
            # It overhangs the edge. Use the insertion axis for manual placement.
            if fp_short == "PinHeader_1x12_P2.54mm_Horizontal":
                if float(row["Rot"]) % 360 != 180 or layer != "Top":
                    raise ValueError("Recalculate electrode header insertion axis")
                mid_y += 11 * 2.54 / 2
            kicad_rot = float(row["Rot"])
            offset = rot_offset_for(fp_short)
            if layer == "Top":
                jlc_rot = (kicad_rot + offset) % 360.0
            else:
                # JLCPCB bottom-side CPL convention: top-view X/Y, CCW bottom rotation mirrored
                jlc_rot = ((180.0 - kicad_rot) + offset) % 360.0
            pos_rows.append({
                "Designator": ref,
                "Mid X": f"{mid_x:.4f}mm",
                "Mid Y": f"{mid_y:.4f}mm",
                "Layer": layer,
                "Rotation": f"{jlc_rot:.1f}",
                "_fp_short": fp_short,
                "_lcsc": c["lcsc"],
                "_value": c["value"],
            })
    raw_pos_path.unlink(missing_ok=True)

    def write_bom_and_cpl(rows: List[dict], bom_path: Path, cpl_path: Path):
        # Write JLCPCB CPL CSV
        with cpl_path.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
            for r in sorted(rows, key=lambda x: (re.sub(r"\d+", "", x["Designator"]), int(re.sub(r"\D+", "", x["Designator"]) or "0"))):
                w.writerow([r["Designator"], r["Mid X"], r["Mid Y"], r["Layer"], r["Rotation"]])

        # Group identical (LCSC, Value, Footprint) for JLCPCB BOM CSV
        groups: Dict[Tuple[str, str, str], List[str]] = defaultdict(list)
        for r in rows:
            groups[(r["_value"], r["_fp_short"], r["_lcsc"])].append(r["Designator"])

        with bom_path.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
            for (val, fp_short, lcsc), refs in sorted(groups.items(), key=lambda kv: kv[0][2]):
                refs_sorted = sorted(refs, key=lambda s: (re.sub(r"\d+", "", s), int(re.sub(r"\D+", "", s) or "0")))
                w.writerow([val, ",".join(refs_sorted), fp_short, lcsc])

    if board_name == "cheapBCI-Base8":
        write_bom_and_cpl(pos_rows, out_dir/f"BOM_{board_name}_v1.1_WithShield.csv",
                          out_dir/f"CPL_{board_name}_v1.1_WithShield.csv")
        pos_rows = [r for r in pos_rows if not comps[r["Designator"]].get("dnp")]

    bom_full = out_dir / f"BOM_{board_name}_v1.1.csv"
    cpl_full = out_dir / f"CPL_{board_name}_v1.1.csv"
    write_bom_and_cpl(pos_rows, bom_full, cpl_full)

    # Both boards can also be assembled without ordering THT insertion.
    tht = "J5" if board_name.endswith("Base8") else "J1"
    smd = [r for r in pos_rows if r["Designator"] != tht]
    write_bom_and_cpl(smd, out_dir/f"BOM_{board_name}_v1.1_StackSMD.csv",
                      out_dir/f"CPL_{board_name}_v1.1_StackSMD.csv")
    orders = MFG_DIR / "order"
    orders.mkdir(exist_ok=True)
    for suffix in ("", "_StackSMD"):
        stem = f"{board_name}_v1.1{suffix}"
        with zipfile.ZipFile(orders / f"{stem}.zip", "w", zipfile.ZIP_DEFLATED) as zf:
            for file in (zip_path, out_dir/f"BOM_{stem}.csv", out_dir/f"CPL_{stem}.csv"):
                zf.write(file, file.name)

    n_top = sum(1 for r in pos_rows if r["Layer"] == "Top")
    n_bot = sum(1 for r in pos_rows if r["Layer"] == "Bottom")
    print(f"[{board_name}] Gerber ZIP: {zip_path.name} ({len(list(gerber_dir.iterdir()))} files) | "
          f"BOM+CPL: {len(pos_rows)} parts (Top={n_top}, Bot={n_bot})")

    if top_only_variant:
        # Economic 1-sided PCBA option for AFE8: only Top SMD components (exclude J3/J5 bottom male headers & J1 THT)
        top_smd = [r for r in pos_rows if r["Layer"] == "Top" and r["Designator"] != "J1"]
        bom_eco = out_dir / f"BOM_{board_name}_v1.1_EconomicTopOnly.csv"
        cpl_eco = out_dir / f"CPL_{board_name}_v1.1_EconomicTopOnly.csv"
        write_bom_and_cpl(top_smd, bom_eco, cpl_eco)
        print(f"[{board_name}] Economic Top-Only PCBA variant: {len(top_smd)} SMD parts (hand-solder J1, J3, J5)")

    if board_name == "cheapBCI-Base8":
        # Pure 0-stack 8-channel standalone SMD variant (omits J3/J4 stacking sockets & THT J5 header)
        standalone_smd = [r for r in pos_rows if r["Designator"] not in {"J3", "J4", "J5"}]
        bom_s8 = out_dir / f"BOM_{board_name}_v1.1_Standalone8ch_SMDOnly.csv"
        cpl_s8 = out_dir / f"CPL_{board_name}_v1.1_Standalone8ch_SMDOnly.csv"
        write_bom_and_cpl(standalone_smd, bom_s8, cpl_s8)
        print(f"[{board_name}] Standalone 8ch SMD-Only variant: {len(standalone_smd)} SMD parts (0 stacking sockets; hand-solder J5 1x12)")


def main():
    export_board("cheapBCI-Base8", top_only_variant=False)
    export_board("cheapBCI-AFE8", top_only_variant=True)


if __name__ == "__main__":
    main()
