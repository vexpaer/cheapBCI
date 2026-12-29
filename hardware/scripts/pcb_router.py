#!/usr/bin/env python3
"""KiCad 10 geometry adapter for the compact board router."""
import math
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import pcbnew

FP_ROOT = Path("/usr/share/kicad/footprints")


def mm(v: float) -> int:
    return pcbnew.FromMM(float(v))


def to_mm(v: int) -> float:
    return pcbnew.ToMM(v)


def vec(x: float, y: float) -> pcbnew.VECTOR2I:
    return pcbnew.VECTOR2I(mm(x), mm(y))


def load_footprint(board: pcbnew.BOARD, lib_fp: str, ref: str, value: str,
                   x: float, y: float, rot: float = 0.0, bottom: bool = False,
                   lcsc: str = "", hide_val: bool = True,
                   ref_offset: Optional[Tuple[float, float]] = None) -> pcbnew.FOOTPRINT:
    lib, name = lib_fp.split(":")
    root = Path(__file__).resolve().parents[1] / "lib" if lib == "cheapBCI" else FP_ROOT
    pretty_dir = str(root / f"{lib}.pretty")
    fp = pcbnew.FootprintLoad(pretty_dir, name)
    if fp is None:
        raise RuntimeError(f"Failed to load footprint {lib_fp} from {pretty_dir}")

    # Bind the footprint to its parent before rotating or flipping.
    board.Add(fp)
    fp.SetReference(ref)
    fp.SetValue(value)
    fp.SetField("LCSC", lcsc)
    fp.GetField("LCSC").SetVisible(False)

    pos = vec(x, y)
    fp.SetPosition(pos)
    fp.SetOrientationDegrees(rot)
    if bottom:
        # aFlipLeftRight=True mirrors X and preserves Y, matching physical bottom-side PCB mounting
        # so bottom PinHeader Pin k aligns 1:1 with top PinSocket Pin k!
        fp.Flip(pos, pcbnew.FLIP_DIRECTION_LEFT_RIGHT)

    # Clean silkscreen typography (>= 0.85 mm height >= 0.80 mm DRC rule!)
    ref_obj = fp.Reference()
    ref_obj.SetTextSize(pcbnew.VECTOR2I(mm(0.85), mm(0.85)))
    ref_obj.SetTextThickness(mm(0.15))
    ref_obj.SetVisible(False)
    if ref_offset is not None:
        ref_obj.SetPosition(vec(x + ref_offset[0], y + ref_offset[1]))
    val_obj = fp.Value()
    val_obj.SetTextSize(pcbnew.VECTOR2I(mm(0.85), mm(0.85)))
    val_obj.SetTextThickness(mm(0.15))
    val_obj.SetVisible(not hide_val)

    return fp


def configure_board_4layer(board: pcbnew.BOARD, width_mm: float, height_mm: float):
    board.SetCopperLayerCount(4)
    ds = board.GetDesignSettings()
    ds.SetCopperLayerCount(4)
    ds.m_MinClearance = mm(0.15)
    ds.m_TrackMinWidth = mm(0.15)
    ds.m_ViasMinSize = mm(0.50)
    ds.m_ViasMinAnnularWidth = mm(0.12)
    ds.m_MinThroughDrill = mm(0.30)
    ds.m_HoleClearance = mm(0.25)
    ds.m_HoleToHoleMin = mm(0.25)
    ds.m_CopperEdgeClearance = mm(0.30)
    ds.m_SilkClearance = mm(0.0)
    ds.m_SolderMaskMinWidth = mm(0.0)

    nc = ds.m_NetSettings.GetDefaultNetclass()
    nc.SetClearance(mm(0.15))
    nc.SetTrackWidth(mm(0.20))
    nc.SetViaDiameter(mm(0.60))
    nc.SetViaDrill(mm(0.30))

    corners = [(0.0, 0.0), (width_mm, 0.0), (width_mm, height_mm), (0.0, height_mm)]
    for i in range(4):
        x1, y1 = corners[i]
        x2, y2 = corners[(i + 1) % 4]
        seg = pcbnew.PCB_SHAPE(board)
        seg.SetShape(pcbnew.SHAPE_T_SEGMENT)
        seg.SetLayer(pcbnew.Edge_Cuts)
        seg.SetWidth(mm(0.10))
        seg.SetStart(vec(x1, y1))
        seg.SetEnd(vec(x2, y2))
        board.Add(seg)


def add_silk_text(board: pcbnew.BOARD, text: str, x: float, y: float,
                  size: float = 0.90, thickness: float = 0.15,
                  layer: int = pcbnew.F_SilkS, angle: float = 0.0,
                  mirrored: bool = False):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(text)
    t.SetLayer(layer)
    t.SetPosition(vec(x, y))
    t.SetTextSize(pcbnew.VECTOR2I(mm(max(0.85, size)), mm(max(0.85, size))))
    t.SetTextThickness(mm(max(0.15, thickness)))
    t.SetTextAngleDegrees(angle)
    t.SetMirrored(mirrored)
    board.Add(t)
    return t


def add_zone(board: pcbnew.BOARD, net_name: str, layer: int,
             rect: Tuple[float, float, float, float], priority: int = 0,
             clearance: float = 0.20, thermal_gap: float = 0.20,
             thermal_bridge: float = 0.30, is_keepout: bool = False,
             keepout_layers: Optional[List[int]] = None,
             full_connect: bool = False):
    zone = pcbnew.ZONE(board)
    if is_keepout:
        zone.SetIsRuleArea(True)
        zone.SetDoNotAllowZoneFills(True)
        zone.SetDoNotAllowTracks(True)
        zone.SetDoNotAllowVias(True)
        zone.SetDoNotAllowPads(False)
        lset = pcbnew.LSET()
        for lyr in (keepout_layers or [pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu]):
            lset.AddLayer(lyr)
        zone.SetLayerSet(lset)
    else:
        net = board.FindNet(net_name)
        assert net is not None, f"Net {net_name} not found for zone"
        zone.SetNet(net)
        zone.SetLayer(layer)
        zone.SetAssignedPriority(priority)
        zone.SetLocalClearance(mm(clearance))
        zone.SetMinThickness(mm(0.18))
        zone.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        if full_connect:
            zone.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
        else:
            zone.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
            zone.SetThermalReliefGap(mm(thermal_gap))
            zone.SetThermalReliefSpokeWidth(mm(thermal_bridge))

    x1, y1, x2, y2 = rect
    outline = zone.Outline()
    outline.NewOutline()
    for px, py in [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]:
        outline.Append(mm(px), mm(py))
    board.Add(zone)
    return zone


def assign_nets_from_spec(board, spec, schematic):
    """Keep native KiCad sheet paths and explicit NC nets. Route by logical name."""
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "nets.xml"
        subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadxml",
                        "-o", str(path), str(schematic)], check=True)
        nets = ET.parse(path).findall("./nets/net")
    pins = {}
    net_map = {}
    for net in sorted(nets, key=lambda n: n.get("name").lstrip("/")):
        name = net.attrib["name"]
        key = name.lstrip("/")
        if key in net_map:
            raise ValueError(f"Ambiguous sheet net {name}")
        item = pcbnew.NETINFO_ITEM(board, name, len(net_map) + 1)
        board.Add(item)
        net_map[key] = item
        for node in net.findall("node"):
            pins[node.attrib["ref"], node.attrib["pin"]] = (key, node.attrib)
    expected = {(r, p): n for r, m in spec["netlist"].items() for p, n in m.items()}
    if {pin: n for pin, (n, _) in pins.items() if not n.startswith("unconnected-")} != expected:
        raise ValueError("Connectivity differs from design spec")
    seen = set()
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            pin = (fp.GetReference(), pad.GetNumber())
            if not pin[1]:
                continue
            name, node = pins[pin]
            if not name.startswith("unconnected-"):
                pad.SetNet(net_map[name])
            pad.SetPinFunction(node.get("pinfunction", ""))
            pad.SetPinType(node.get("pintype", ""))
            seen.add(pin)
    if set(pins) != seen:
        raise ValueError(f"Missing schematic pads: {set(pins) - seen}")
    # Isolated lands stay obstacles, never route targets. Attach NC metadata after routing.
    nc = {pin: net_map[name] for pin, (name, _) in pins.items() if name.startswith("unconnected-")}
    return net_map, nc


def _seg_rect_dist(x1: float, y1: float, x2: float, y2: float,
                   rx1: float, ry1: float, rx2: float, ry2: float) -> float:
    """Exact minimum Euclidean distance from segment (x1,y1)-(x2,y2) to axis-aligned box [rx1,rx2]x[ry1,ry2]."""
    # Sample at fine intervals + endpoints (segment lengths are short/axis-aligned)
    dist = math.hypot(x2 - x1, y2 - y1)
    n = max(1, int(math.ceil(dist / 0.12)))
    best = 1e9
    for i in range(n + 1):
        t = i / n
        px = x1 + (x2 - x1) * t
        py = y1 + (y2 - y1) * t
        dx = max(rx1 - px, 0.0, px - rx2)
        dy = max(ry1 - py, 0.0, py - ry2)
        d = math.hypot(dx, dy)
        if d < best:
            best = d
            if best == 0.0:
                return 0.0
    return best


class GridRouter:
    """Collect KiCad obstacles and materialize the route.cpp output."""

    def __init__(self, board: pcbnew.BOARD, width_mm: float, height_mm: float,
                 grid_mm: float = 0.25, clearance_mm: float = 0.17,
                 default_track_mm: float = 0.18, via_diam_mm: float = 0.60,
                 via_drill_mm: float = 0.30, edge_margin_mm: float = 0.45,
                 keepouts: Optional[List[Tuple[float, float, float, float]]] = None,
                 route_layers: Optional[List[int]] = None):
        self.board = board
        self.W = width_mm
        self.H = height_mm
        self.grid = grid_mm
        self.clr = clearance_mm
        self.def_w = default_track_mm
        self.via_d = via_diam_mm
        self.via_drill = via_drill_mm
        self.edge_m = edge_margin_mm
        self.keepouts = list(keepouts or [])
        self.layers = route_layers or [pcbnew.F_Cu, pcbnew.B_Cu]
        self.nx = int(round(width_mm / grid_mm)) + 1
        self.ny = int(round(height_mm / grid_mm)) + 1
        self.nl = len(self.layers)
        self.layer_to_idx = {l: i for i, l in enumerate(self.layers)}

        # Collect footprint internal keepouts (like ESP32-S3 antenna keepout!)
        for fp in board.GetFootprints():
            for z in fp.Zones():
                if z.GetIsRuleArea() and z.GetDoNotAllowTracks():
                    zb = z.GetBoundingBox()
                    self.keepouts.append((
                        to_mm(zb.GetLeft()), to_mm(zb.GetTop()),
                        to_mm(zb.GetRight()), to_mm(zb.GetBottom()),
                    ))

        self.pad_rects: List[Tuple[int, float, float, float, float, int]] = []
        self.drill_circles: List[Tuple[float, float, float, int]] = []
        self.tracks_placed: List[Tuple[int, float, float, float, float, float, int]] = []
        self.vias_placed: List[Tuple[float, float, int]] = []
        self._init_static_obstacles()

    def _init_static_obstacles(self):
        for fp in self.board.GetFootprints():
            for pad in fp.Pads():
                pos = pad.GetPosition()
                cx, cy = to_mm(pos.x), to_mm(pos.y)
                bb = pad.GetBoundingBox()
                x1, y1 = to_mm(bb.GetLeft()), to_mm(bb.GetTop())
                x2, y2 = to_mm(bb.GetRight()), to_mm(bb.GetBottom())
                ncode = pad.GetNetCode()
                owner = ncode if ncode > 0 else -1
                lset = pad.GetLayerSet()
                for li, lyr in enumerate(self.layers):
                    if lset.Contains(lyr):
                        self.pad_rects.append((li, x1, y1, x2, y2, owner))

                dsz = pad.GetDrillSize()
                dr = max(to_mm(dsz.x), to_mm(dsz.y)) / 2.0
                if dr > 0.01:
                    self.drill_circles.append((cx, cy, dr, owner))

    def via_clear_exact(self, x: float, y: float, net_code: int, extra_clr: float = 0.0) -> bool:
        vr = self.via_d / 2.0
        req = vr + self.clr + extra_clr
        if x < self.edge_m + vr or x > self.W - self.edge_m - vr:
            return False
        if y < self.edge_m + vr or y > self.H - self.edge_m - vr:
            return False
        for kx1, ky1, kx2, ky2 in self.keepouts:
            dx = max(kx1 - x, 0.0, x - kx2)
            dy = max(ky1 - y, 0.0, y - ky2)
            if math.hypot(dx, dy) < vr + 0.10:
                return False
        for pli, px1, py1, px2, py2, pnet in self.pad_rects:
            dx = max(px1 - x, 0.0, x - px2)
            dy = max(py1 - y, 0.0, y - py2)
            if math.hypot(dx, dy) < req:
                return False
        # Hole-to-hole against ALL existing drills & vias (even same net!)
        for cx, cy, dr, _ in self.drill_circles:
            if math.hypot(x - cx, y - cy) < dr + self.via_drill / 2.0 + 0.30:
                return False
        for vx, vy, vnet in self.vias_placed:
            min_d = (self.via_drill + 0.30) if vnet == net_code else (self.via_d + self.clr + extra_clr)
            if math.hypot(x - vx, y - vy) < min_d:
                return False
        for tlyr, tx1, ty1, tx2, ty2, tw, tnet in self.tracks_placed:
            if tnet == net_code:
                continue
            if _seg_rect_dist(tx1, ty1, tx2, ty2, x, y, x, y) < vr + tw / 2.0 + self.clr + extra_clr:
                return False
        return True

    def place_track_segment(self, layer: int, x1: float, y1: float, x2: float, y2: float,
                            width_mm: float, net_code: int):
        if abs(x1 - x2) < 1e-4 and abs(y1 - y2) < 1e-4:
            return
        trk = pcbnew.PCB_TRACK(self.board)
        trk.SetLayer(layer)
        trk.SetWidth(mm(width_mm))
        trk.SetStart(vec(x1, y1))
        trk.SetEnd(vec(x2, y2))
        trk.SetNetCode(net_code)
        self.board.Add(trk)
        self.tracks_placed.append((layer, x1, y1, x2, y2, width_mm, net_code))

    def place_via(self, x: float, y: float, net_code: int) -> Optional[pcbnew.PCB_VIA]:
        # Never place a co-located or near-duplicate via on top of an existing via/drill!
        for vx, vy, vnet in self.vias_placed:
            if math.hypot(x - vx, y - vy) < 0.05 and vnet == net_code:
                return None
        via = pcbnew.PCB_VIA(self.board)
        via.SetViaType(pcbnew.VIATYPE_THROUGH)
        via.SetPosition(vec(x, y))
        via.SetWidth(mm(self.via_d))
        via.SetDrill(mm(self.via_drill))
        via.SetNetCode(net_code)
        self.board.Add(via)
        self.vias_placed.append((x, y, net_code))
        return via

    def add_stitching_vias(self, net_name: str, points: List[Tuple[float, float]]):
        net = self.board.FindNet(net_name)
        if net is None:
            return 0
        ncode = net.GetNetCode()
        placed = 0
        for x, y in points:
            vx = round(x / self.grid) * self.grid
            vy = round(y / self.grid) * self.grid
            if self.via_clear_exact(vx, vy, ncode, extra_clr=0.12):
                self.place_via(vx, vy, ncode)
                placed += 1
        return placed


def finalize_and_drc(board: pcbnew.BOARD, pcb_path: Path, drc_path: Path) -> Tuple[int, int, int]:
    """Save board, reload to initialize KiCad 10 C++ state, fill copper zones, and run native DRC."""
    pcb_path.parent.mkdir(parents=True, exist_ok=True)
    pcbnew.SaveBoard(str(pcb_path), board)

    b2 = pcbnew.LoadBoard(str(pcb_path))
    b2.BuildConnectivity()
    filler = pcbnew.ZONE_FILLER(b2)
    filler.Fill(b2.Zones())
    pcbnew.SaveBoard(str(pcb_path), b2)

    return check_drc(pcb_path, drc_path)


def check_drc(pcb_path, drc_path):
    """Run KiCad's DRC. Missing fields or a failed invocation must fail the build."""
    import json
    subprocess.run(["kicad-cli", "pcb", "drc", "--schematic-parity", "--format", "json", "--refill-zones",
                    "-o", str(drc_path), str(pcb_path)], check=True)
    report = json.loads(drc_path.read_text())
    items = report["violations"] + report["schematic_parity"]
    errors = sum(i["severity"] == "error" for i in items)
    return errors, len(report["unconnected_items"]), len(items)
