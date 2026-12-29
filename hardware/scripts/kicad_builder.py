#!/usr/bin/env python3
"""
Reusable KiCad 7 Schematic (.kicad_sch) & Project (.kicad_pro) builder
with exact symbol pin coordinate extraction from hardware/lib/cheapBCI.kicad_sym.
"""
import json
import math
import re
import uuid
from pathlib import Path
from typing import Dict, List, Optional, Tuple

LIB_FILE = Path(__file__).resolve().parent.parent / "lib" / "cheapBCI.kicad_sym"


def _uid(seed: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"cheapbci.v1.{seed}"))


def parse_symbol_library(lib_path: Path = LIB_FILE):
    """Extract raw symbol blocks and exact pin local coordinates (x, y, angle, type)."""
    txt = lib_path.read_text(encoding="utf-8")
    blocks: Dict[str, str] = {}
    pins_map: Dict[str, Dict[str, Tuple[float, float, float, str]]] = {}

    i = 0
    while True:
        idx = txt.find('  (symbol "', i)
        if idx < 0:
            break
        m = re.match(r'  \(symbol "([^"]+)"', txt[idx:])
        name = m.group(1)
        depth = 0
        end = idx
        for j in range(idx, len(txt)):
            if txt[j] == "(":
                depth += 1
            elif txt[j] == ")":
                depth -= 1
                if depth == 0:
                    end = j + 1
                    break
        blk = txt[idx:end]
        blocks[name] = blk
        i = end

        pmap = {}
        for pm in re.finditer(r'\(pin\s+(\w+)\s+\w+\s+\(at\s+([\d.-]+)\s+([\d.-]+)\s+([\d.-]+)\)', blk):
            s = pm.start()
            d = 0
            for k in range(s, len(blk)):
                if blk[k] == "(":
                    d += 1
                elif blk[k] == ")":
                    d -= 1
                    if d == 0:
                        pblk = blk[s:k + 1]
                        nu = re.search(r'\(number\s+"([^"]+)"', pblk)
                        if nu:
                            pmap[nu.group(1)] = (
                                float(pm.group(2)),
                                float(pm.group(3)),
                                float(pm.group(4)),
                                pm.group(1),
                            )
                        break
        pins_map[name] = pmap
    return blocks, pins_map


def _transform_pin(lx: float, ly: float, sx: float, sy: float, rot_deg: float) -> Tuple[float, float]:
    """
    Convert symbol-local coordinates (Y-up in .kicad_sym) to schematic coordinates (Y-down in .kicad_sch).
    KiCad schematic applies rotation CCW in Y-up symbol space, then flips Y when placing on sheet:
      x_sheet = sx + (lx*cos(a) - ly*sin(a))
      y_sheet = sy - (lx*sin(a) + ly*cos(a))
    """
    rad = math.radians(rot_deg)
    ca = math.cos(rad)
    sa = math.sin(rad)
    rx = lx * ca - ly * sa
    ry = lx * sa + ly * ca
    return (round(sx + rx, 4), round(sy - ry, 4))


class SchematicBuilder:
    def __init__(self, project_name: str, title: str, rev: str = "1.1", paper: str = "A3"):
        self.project_name = project_name
        self.title = title
        self.rev = rev
        self.paper = paper
        self.blocks, self.pins_map = parse_symbol_library()
        self.used_lib_syms: List[str] = []
        self.instances: List[dict] = []
        self.wires: List[Tuple[float, float, float, float]] = []
        self.junctions: List[Tuple[float, float]] = []
        self.labels: List[Tuple[str, float, float, float]] = []
        self.dnp = set()
        self.no_connects: List[Tuple[float, float]] = []
        self.texts: List[Tuple[str, float, float, float]] = []
        self.boxes: List[Tuple[float, float, float, float, str]] = []
        self.pwr_idx = 1
        self.flg_idx = 1
        # Track electrical netlist: ref -> {pin_num: net_name}
        self.comp_meta: Dict[str, dict] = {}
        self.netlist: Dict[str, Dict[str, str]] = {}

    def _use_sym(self, sym_name: str):
        if sym_name not in self.used_lib_syms:
            self.used_lib_syms.append(sym_name)

    def add_section_box(self, x1: float, y1: float, x2: float, y2: float, title: str):
        self.boxes.append((x1, y1, x2, y2, title))

    def add_text(self, text: str, x: float, y: float, size: float = 1.5):
        self.texts.append((text, x, y, size))

    def add_component(self, sym_name: str, ref: str, value: str, x: float, y: float,
                      rot: float = 0.0, footprint: str = "", lcsc: str = "",
                      in_bom: bool = True, on_board: bool = True) -> dict:
        assert sym_name in self.blocks, f"Unknown symbol: {sym_name}"
        self._use_sym(sym_name)
        x = round(x / 1.27) * 1.27
        y = round(y / 1.27) * 1.27
        inst = {
            "lib_id": f"cheapBCI:{sym_name}",
            "sym_name": sym_name,
            "ref": ref,
            "value": value,
            "x": x,
            "y": y,
            "rot": rot,
            "footprint": footprint,
            "lcsc": lcsc,
            "in_bom": in_bom,
            "on_board": on_board,
            "uuid": _uid(f"{self.project_name}.sym.{ref}"),
        }
        self.instances.append(inst)
        if not ref.startswith("#"):
            self.comp_meta[ref] = {
                "ref": ref,
                "value": value,
                "footprint": footprint,
                "lcsc": lcsc,
                "sym_name": sym_name,
                "in_bom": in_bom,
                "on_board": on_board,
            }
            self.netlist.setdefault(ref, {})
        return inst

    def pin_pos(self, inst: dict, pin_num: str) -> Tuple[float, float, float]:
        """Return (x_sheet, y_sheet, out_dir_deg_sheet) for a symbol pin."""
        pmap = self.pins_map[inst["sym_name"]]
        assert pin_num in pmap, f"Pin {pin_num} not in {inst['sym_name']} ({list(pmap.keys())})"
        lx, ly, lang, _ = pmap[pin_num]
        px, py = _transform_pin(lx, ly, inst["x"], inst["y"], inst["rot"])
        # Direction pointing AWAY from symbol body (opposite to pin inward angle)
        # In Y-up symbol space, pin points from (lx,ly) toward body at angle `lang`.
        # Outward direction in Y-up is (lang + 180) + rot.
        out_ang = (lang + 180.0 + inst["rot"]) % 360.0
        return (px, py, out_ang)

    def _stub_end(self, px: float, py: float, out_ang: float, stub: float) -> Tuple[float, float]:
        rad = math.radians(out_ang)
        dx = stub * math.cos(rad)
        dy = -stub * math.sin(rad)  # Y-down on sheet
        return (round(px + dx, 4), round(py + dy, 4))

    def connect_net(self, inst: dict, pin_num: str, net_name: str, stub: float = 3.81):
        """Attach a short wire stub + net label (or power symbol) directly to a pin."""
        px, py, out_ang = self.pin_pos(inst, pin_num)
        power_nets = {"AVDD_5V", "3V3_DIG", "VBUS_5V", "VBAT", "V_SYS", "V_BOOST_5V5", "AGND", "DGND"}

        if not inst["ref"].startswith("#"):
            self.netlist[inst["ref"]][pin_num] = net_name

        ex, ey = self._stub_end(px, py, out_ang, stub)
        self.wires.append((px, py, ex, ey))

        if net_name in power_nets:
            # Place power symbol directly at wire stub end
            self._use_sym(net_name)
            pref = f"#PWR{self.pwr_idx:03d}"
            self.pwr_idx += 1
            self.instances.append({
                "lib_id": f"cheapBCI:{net_name}",
                "sym_name": net_name,
                "ref": pref,
                "value": net_name,
                "x": ex,
                "y": ey,
                "rot": 0.0,
                "footprint": "",
                "lcsc": "",
                "in_bom": False,
                "on_board": False,
                "uuid": _uid(f"{self.project_name}.pwr.{pref}"),
                "is_power": True,
            })
        else:
            # Label orientation: 0 for right-going, 180 for left-going, 90 for up, 270 for down
            lbl_rot = 0.0
            if 135 <= out_ang <= 225:
                lbl_rot = 180.0
            elif 45 < out_ang < 135:
                lbl_rot = 90.0
            elif 225 < out_ang < 315:
                lbl_rot = 270.0
            self.labels.append((net_name, ex, ey, lbl_rot))

    def connect_nc(self, inst: dict, pin_num: str):
        px, py, _ = self.pin_pos(inst, pin_num)
        self.no_connects.append((px, py))

    def add_power_flag(self, net_name: str, x: float, y: float):
        """Place a PWR_FLAG tied directly to a power symbol to satisfy KiCad ERC."""
        x = round(x / 1.27) * 1.27
        y = round(y / 1.27) * 1.27
        self._use_sym("PWR_FLAG")
        fref = f"#FLG{self.flg_idx:03d}"
        self.flg_idx += 1
        pref = f"#PWR{self.pwr_idx:03d}"
        self.pwr_idx += 1
        self.instances.append({
            "lib_id": "cheapBCI:PWR_FLAG",
            "sym_name": "PWR_FLAG",
            "ref": fref,
            "value": "PWR_FLAG",
            "x": x,
            "y": y,
            "rot": 0.0,
            "footprint": "",
            "lcsc": "",
            "in_bom": False,
            "on_board": False,
            "uuid": _uid(f"{self.project_name}.flg.{fref}"),
            "is_power": True,
        })
        if net_name not in self.blocks:
            self.labels.append((net_name, x, y, 0.0))
            return
        self._use_sym(net_name)
        self.instances.append({
            "lib_id": f"cheapBCI:{net_name}",
            "sym_name": net_name,
            "ref": pref,
            "value": net_name,
            "x": x,
            "y": y,
            "rot": 0.0,
            "footprint": "",
            "lcsc": "",
            "in_bom": False,
            "on_board": False,
            "uuid": _uid(f"{self.project_name}.pwr.{pref}"),
            "is_power": True,
        })

    def connect_power_bus(self, inst: dict, pin_nums: List[str], net_name: str, bus_offset: float = 6.35):
        """Tie multiple adjacent power/GND pins on one side of an IC to a clean shared vertical bus rail + single power symbol."""
        assert len(pin_nums) >= 1
        pts = []
        for pnum in pin_nums:
            px, py, out_ang = self.pin_pos(inst, pnum)
            if not inst["ref"].startswith("#"):
                self.netlist[inst["ref"]][pnum] = net_name
            ex, ey = self._stub_end(px, py, out_ang, bus_offset)
            self.wires.append((px, py, ex, ey))
            pts.append((ex, ey, out_ang))
        # Vertical trunk split node-to-node + explicit KiCad junction dots at every T-connection!
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        bx = xs[0]
        y_min, y_max = min(ys), max(ys)
        is_gnd = net_name in ("AGND", "DGND")
        sym_y = (y_max + 2.54) if is_gnd else (y_min - 2.54)
        sym_pt = (bx, sym_y)

        trunk_ys = sorted(set(ys + [sym_y]))
        for i in range(len(trunk_ys) - 1):
            self.wires.append((bx, trunk_ys[i], bx, trunk_ys[i + 1]))
        # Place KiCad junction dot wherever a pin stub meets an interior point of the vertical trunk
        for y in set(ys):
            if trunk_ys[0] < y < trunk_ys[-1]:
                self.junctions.append((bx, y))

        self._use_sym(net_name)
        pref = f"#PWR{self.pwr_idx:03d}"
        self.pwr_idx += 1
        self.instances.append({
            "lib_id": f"cheapBCI:{net_name}",
            "sym_name": net_name,
            "ref": pref,
            "value": net_name,
            "x": sym_pt[0],
            "y": sym_pt[1],
            "rot": 0.0,
            "footprint": "",
            "lcsc": "",
            "in_bom": False,
            "on_board": False,
            "uuid": _uid(f"{self.project_name}.pwr.{pref}"),
            "is_power": True,
        })

    def write_project(self, out_dir: Path):
        out_dir.mkdir(parents=True, exist_ok=True)
        root_uuid = _uid(f"{self.project_name}.root")

        # 1. sym-lib-table (project-local symbol library)
        (out_dir / "sym-lib-table").write_text(
            '(sym_lib_table\n'
            '  (version 7)\n'
            '  (lib (name "cheapBCI")(type "KiCad")(uri "${KIPRJMOD}/../lib/cheapBCI.kicad_sym")(options "")(descr "cheapBCI Self-Contained Symbols"))\n'
            ')\n',
            encoding="utf-8",
        )

        # 2. .kicad_pro (valid KiCad 7 project with JLCPCB 4-layer rules)
        pro = {
            "board": {
                "design_settings": {
                    "defaults": {
                        "board_outline_line_width": 0.1,
                        "copper_line_width": 0.2,
                        "copper_text_size_h": 1.5,
                        "copper_text_size_v": 1.5,
                        "silk_line_width": 0.12,
                        "silk_text_size_h": 0.8,
                        "silk_text_size_v": 0.8,
                    },
                    "rules": {
                        "min_clearance": 0.15,
                        "min_copper_edge_clearance": 0.3,
                        "min_hole_clearance": 0.25,
                        "min_hole_to_hole": 0.25,
                        "min_microvia_diameter": 0.2,
                        "min_microvia_drill": 0.1,
                        "min_silk_clearance": 0.0,
                        "min_through_hole_diameter": 0.3,
                        "min_track_width": 0.15,
                        "min_via_annular_width": 0.13,
                        "min_via_diameter": 0.5,
                        "solder_mask_clearance": 0.05,
                        "solder_mask_min_width": 0.0,
                    },
                    "drc_exclusions": [],
                },
                "layer_presets": [],
            },
            "meta": {"filename": f"{self.project_name}.kicad_pro", "version": 1},
            "net_settings": {
                "classes": [
                    {
                        "bus_width": 12,
                        "clearance": 0.15,
                        "diff_pair_gap": 0.15,
                        "diff_pair_via_gap": 0.25,
                        "diff_pair_width": 0.2,
                        "name": "Default",
                        "pcb_color": "rgba(0, 0, 0, 0.000)",
                        "schematic_color": "rgba(0, 0, 0, 0.000)",
                        "track_width": 0.2,
                        "via_diameter": 0.6,
                        "via_drill": 0.3,
                        "wire_width": 6,
                    }
                ],
                "meta": {"version": 3},
            },
            "schematic": {
                "annotate_start_num": 0,
                "drawing": {"default_line_thickness": 6.0, "default_text_size": 50.0},
                "erc_exclusions": [],
                "meta": {"version": 1},
            },
        }
        (out_dir / f"{self.project_name}.kicad_pro").write_text(
            json.dumps(pro, indent=2) + "\n", encoding="utf-8"
        )

        # 3. .kicad_sch
        lines = [
            f'(kicad_sch (version 20230121) (generator cheapBCI_schgen)',
            f'  (uuid "{root_uuid}")',
            f'  (paper "{self.paper}")',
            f'  (title_block',
            f'    (title "{self.title}")',
            f'    (date "2026-12-29")',
            f'    (rev "{self.rev}")',
            f'    (company "cheapBCI Open-Source Hardware (MIT)")',
            f'  )',
            f'  (lib_symbols',
        ]
        for sname in self.used_lib_syms:
            blk = self.blocks[sname]
            blk_prefixed = blk.replace(f'(symbol "{sname}"', f'(symbol "cheapBCI:{sname}"', 1)
            lines.append("  " + blk_prefixed.replace("\n", "\n  "))
        lines.append('  )')

        for x1, y1, x2, y2, stitle in self.boxes:
            lines.append(
                f'  (rectangle (start {x1:.2f} {y1:.2f}) (end {x2:.2f} {y2:.2f})\n'
                f'    (stroke (width 0.254) (type dash) (color 80 100 140 1))\n'
                f'    (fill (type none))\n'
                f'    (uuid "{_uid(f"{self.project_name}.box.{stitle}")}")\n'
                f'  )'
            )
            lines.append(
                f'  (text "{stitle}" (at {x1 + 2.54:.2f} {y1 + 3.81:.2f} 0)\n'
                f'    (effects (font (size 1.8 1.8) bold) (justify left top))\n'
                f'    (uuid "{_uid(f"{self.project_name}.boxt.{stitle}")}")\n'
                f'  )'
            )
        for txt, tx, ty, sz in self.texts:
            lines.append(
                f'  (text "{txt}" (at {tx:.2f} {ty:.2f} 0)\n'
                f'    (effects (font (size {sz:.2f} {sz:.2f})) (justify left top))\n'
                f'    (uuid "{_uid(f"{self.project_name}.txt.{txt}.{tx}.{ty}")}")\n'
                f'  )'
            )

        for idx, (x1, y1, x2, y2) in enumerate(self.wires):
            lines.append(
                f'  (wire (pts (xy {x1:.4f} {y1:.4f}) (xy {x2:.4f} {y2:.4f}))\n'
                f'    (stroke (width 0) (type default))\n'
                f'    (uuid "{_uid(f"{self.project_name}.w.{idx}")}")\n'
                f'  )'
            )

        for idx, (jx, jy) in enumerate(self.junctions):
            lines.append(
                f'  (junction (at {jx:.4f} {jy:.4f}) (diameter 0) (color 0 0 0 0)\n'
                f'    (uuid "{_uid(f"{self.project_name}.j.{idx}")}")\n'
                f'  )'
            )

        for idx, (lname, lx, ly, lrot) in enumerate(self.labels):
            just = "right" if lrot == 180.0 else "left"
            lines.append(
                f'  (label "{lname}" (at {lx:.4f} {ly:.4f} {lrot:.0f})\n'
                f'    (effects (font (size 1.016 1.016)) (justify {just} bottom))\n'
                f'    (uuid "{_uid(f"{self.project_name}.lbl.{idx}")}")\n'
                f'  )'
            )

        for idx, (nx, ny) in enumerate(self.no_connects):
            lines.append(
                f'  (no_connect (at {nx:.4f} {ny:.4f}) (uuid "{_uid(f"{self.project_name}.nc.{idx}")}"))'
            )

        for inst in self.instances:
            dnp = "yes" if inst["ref"] in self.dnp else "no"
            if dnp == "yes":
                self.comp_meta[inst["ref"]]["dnp"] = True
            ib = "yes" if inst["in_bom"] else "no"
            ob = "yes" if inst["on_board"] else "no"
            sx, sy, srot = inst["x"], inst["y"], inst["rot"]
            is_pwr = inst.get("is_power", False)
            ref_hide = " hide" if is_pwr else ""
            val_hide = " hide" if inst["sym_name"] == "PWR_FLAG" else ""
            # Compute smart label position above/beside component bounding box
            pmap = self.pins_map[inst["sym_name"]]
            if is_pwr:
                is_gnd = inst["sym_name"] in ("AGND", "DGND")
                rx_off, ry_off = sx, sy + (3.81 if is_gnd else -3.81)
                vx_off, vy_off = sx, sy + (3.81 if is_gnd else -3.81)
            elif len(pmap) > 2:
                ys_loc = [p[1] for p in pmap.values()]
                top_extent = max(ys_loc) + 3.81
                rx_off, ry_off = sx, sy - top_extent - 2.0
                vx_off, vy_off = sx, sy - top_extent
            elif srot in (90.0, 270.0):
                rx_off, ry_off = sx, sy - 2.0
                vx_off, vy_off = sx, sy + 2.0
            else:
                rx_off, ry_off = sx + 2.54, sy - 1.0
                vx_off, vy_off = sx + 2.54, sy + 1.2
            lines.append(
                f'  (symbol (lib_id "{inst["lib_id"]}") (at {sx:.4f} {sy:.4f} {srot:.0f}) (unit 1)\n'
                f'    (in_bom {ib}) (on_board {ob}) (dnp {dnp})\n'
                f'    (uuid "{inst["uuid"]}")\n'
                f'    (property "Reference" "{inst["ref"]}" (at {rx_off:.2f} {ry_off:.2f} 0) (effects (font (size 1.1 1.1)){ref_hide}))\n'
                f'    (property "Value" "{inst["value"]}" (at {vx_off:.2f} {vy_off:.2f} 0) (effects (font (size 1.0 1.0)){val_hide}))\n'
                f'    (property "Footprint" "{inst["footprint"]}" (at {sx:.2f} {sy:.2f} 0) (effects (font (size 1.0 1.0)) hide))\n'
                f'    (property "Datasheet" "~" (at {sx:.2f} {sy:.2f} 0) (effects (font (size 1.0 1.0)) hide))\n'
                f'    (property "LCSC" "{inst["lcsc"]}" (at {sx:.2f} {sy:.2f} 0) (effects (font (size 1.0 1.0)) hide))'
            )
            for pnum in self.pins_map[inst["sym_name"]].keys():
                lines.append(f'    (pin "{pnum}" (uuid "{_uid(f"{self.project_name}.p.{inst["ref"]}.{pnum}")}"))')
            lines.append(
                f'    (instances\n'
                f'      (project "{self.project_name}"\n'
                f'        (path "/{root_uuid}" (reference "{inst["ref"]}") (unit 1))\n'
                f'      )\n'
                f'    )\n'
                f'  )'
            )

        lines.append('  (sheet_instances (path "/" (page "1")))')
        lines.append(')')

        sch_path = out_dir / f"{self.project_name}.kicad_sch"
        sch_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

        spec = {
            "project": self.project_name,
            "title": self.title,
            "rev": self.rev,
            "components": self.comp_meta,
            "netlist": self.netlist,
        }
        (out_dir / f"{self.project_name}_spec.json").write_text(
            json.dumps(spec, indent=2) + "\n", encoding="utf-8"
        )
        print(f"Wrote {sch_path} ({len(self.comp_meta)} components, {len(self.wires)} wire stubs)")
        return sch_path
