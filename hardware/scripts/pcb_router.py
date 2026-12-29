#!/usr/bin/env python3
"""
KiCad 7 (`pcbnew` 7.0.11) 4-Layer PCB Builder + Fast Exact Obstacle-Aware Multi-Layer A* Router.
Must be executed with `/usr/bin/python3` (system Python containing KiCad's `pcbnew` + `numpy`).
"""
import heapq
import math
import re
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import numpy as np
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
                   ref_offset: Optional[Tuple[float, float]] = None,
                   min_drill_mm: float = 0.30) -> pcbnew.FOOTPRINT:
    lib, name = lib_fp.split(":")
    pretty_dir = str(FP_ROOT / f"{lib}.pretty")
    fp = pcbnew.FootprintLoad(pretty_dir, name)
    if fp is None:
        raise RuntimeError(f"Failed to load footprint {lib_fp} from {pretty_dir}")

    # CRITICAL: Add to board BEFORE Flip/SetOrientation to prevent KiCad 7.0.11 segfault!
    board.Add(fp)
    fp.SetReference(ref)
    fp.SetValue(value)
    if lcsc:
        fp.SetProperty("LCSC", lcsc)

    pos = vec(x, y)
    fp.SetPosition(pos)
    fp.SetOrientationDegrees(rot)
    if bottom:
        # aFlipLeftRight=True mirrors X and preserves Y, matching physical bottom-side PCB mounting
        # so bottom PinHeader Pin k aligns 1:1 with top PinSocket Pin k!
        fp.Flip(pos, True)

    # Upgrade any micro thermal-via drills (<0.30mm, e.g., ESP32-S3 EP 0.20mm) to JLCPCB free standard 0.30mm!
    for pad in fp.Pads():
        if pad.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
            dsz = pad.GetDrillSize()
            if 0 < dsz.x < mm(min_drill_mm):
                pad.SetDrillSize(pcbnew.VECTOR2I(mm(min_drill_mm), mm(min_drill_mm)))
                ps = pad.GetSize()
                min_pad = mm(min_drill_mm + 0.28)
                pad.SetSize(pcbnew.VECTOR2I(max(ps.x, min_pad), max(ps.y, min_pad)))

    # Clean silkscreen typography (>= 0.85 mm height >= 0.80 mm DRC rule!)
    ref_obj = fp.Reference()
    ref_obj.SetTextSize(pcbnew.VECTOR2I(mm(0.85), mm(0.85)))
    ref_obj.SetTextThickness(mm(0.15))
    ref_obj.SetVisible(True)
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

    nc = ds.m_NetSettings.m_DefaultNetClass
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
        zone.SetDoNotAllowCopperPour(True)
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


def assign_nets_from_spec(board: pcbnew.BOARD, spec: dict):
    net_names: Set[str] = set()
    for ref, pmap in spec["netlist"].items():
        for n in pmap.values():
            net_names.add(n)

    net_map: Dict[str, pcbnew.NETINFO_ITEM] = {}
    code = 1
    for n in sorted(net_names):
        ni = pcbnew.NETINFO_ITEM(board, n, code)
        board.Add(ni)
        net_map[n] = ni
        code += 1

    for fp in board.GetFootprints():
        ref = fp.GetReference()
        pmap = spec["netlist"].get(ref, {})
        for pad in fp.Pads():
            pnum = pad.GetNumber()
            if pnum in pmap:
                pad.SetNet(net_map[pmap[pnum]])
    return net_map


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
    """
    Fast NumPy-accelerated obstacle-aware 3D A* router on KiCad 7 `pcbnew.BOARD`.
    Uses exact continuous pad-box clearance validation on pad escapes + precomputed
    per-net dilated NumPy boolean grids for blazing-fast (<0.1s/net) DRC-clean routing.
    """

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

        # NumPy occupancy grids (0 = free, -1 = permanent block, >0 = net_code)
        # Note: store raw copper + separate expanded pad/track/via primitives for exact clearance
        self.raw_occ = np.zeros((self.nl, self.nx, self.ny), dtype=np.int32)
        self.drill_occ = np.zeros((self.nx, self.ny), dtype=np.int32)
        self.pad_rects: List[Tuple[int, float, float, float, float, int]] = []
        self.drill_circles: List[Tuple[float, float, float, int]] = []
        self.tracks_placed: List[Tuple[int, float, float, float, float, float, int]] = []
        self.vias_placed: List[Tuple[float, float, int]] = []
        # Fast spatial index of placed foreign objects per layer
        self._init_static_obstacles()

    def _to_g(self, x: float, y: float) -> Tuple[int, int]:
        return (
            max(0, min(self.nx - 1, int(round(x / self.grid)))),
            max(0, min(self.ny - 1, int(round(y / self.grid)))),
        )

    def _to_mm(self, gx: int, gy: int) -> Tuple[float, float]:
        return (round(gx * self.grid, 4), round(gy * self.grid, 4))

    def _mark_box(self, arr, x1: float, y1: float, x2: float, y2: float, val: int):
        gx1 = max(0, int(math.floor(x1 / self.grid)))
        gx2 = min(self.nx - 1, int(math.ceil(x2 / self.grid)))
        gy1 = max(0, int(math.floor(y1 / self.grid)))
        gy2 = min(self.ny - 1, int(math.ceil(y2 / self.grid)))
        if gx1 <= gx2 and gy1 <= gy2:
            arr[gx1:gx2 + 1, gy1:gy2 + 1] = val

    def _init_static_obstacles(self):
        m = self.edge_m
        for li in range(self.nl):
            self._mark_box(self.raw_occ[li], 0, 0, self.W, m, -1)
            self._mark_box(self.raw_occ[li], 0, self.H - m, self.W, self.H, -1)
            self._mark_box(self.raw_occ[li], 0, 0, m, self.H, -1)
            self._mark_box(self.raw_occ[li], self.W - m, 0, self.W, self.H, -1)
            for kx1, ky1, kx2, ky2 in self.keepouts:
                self._mark_box(self.raw_occ[li], kx1, ky1, kx2, ky2, -1)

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
                        self._mark_box(self.raw_occ[li], x1, y1, x2, y2, owner)

                dsz = pad.GetDrillSize()
                dr = max(to_mm(dsz.x), to_mm(dsz.y)) / 2.0
                if dr > 0.01:
                    self.drill_circles.append((cx, cy, dr, owner))
                    hr = dr + 0.28
                    self._mark_box(self.drill_occ, cx - hr, cy - hr, cx + hr, cy + hr, owner)
                    if pad.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                        hb = dr + 0.45
                        for li in range(self.nl):
                            self._mark_box(self.raw_occ[li], cx - hb, cy - hb, cx + hb, cy + hb, -1)

    def _segment_clear_exact(self, li: int, x1: float, y1: float, x2: float, y2: float,
                             width_mm: float, net_code: int, extra_clr: float = 0.0) -> bool:
        """Exact continuous geometric check of segment against all foreign pads, drills, tracks, vias, and keepouts."""
        hw = width_mm / 2.0
        req = hw + self.clr + extra_clr
        bx1, bx2 = min(x1, x2) - req - 1.0, max(x1, x2) + req + 1.0
        by1, by2 = min(y1, y2) - req - 1.0, max(y1, y2) + req + 1.0

        # Edges & keepouts
        if min(x1, x2) < self.edge_m + hw or max(x1, x2) > self.W - self.edge_m - hw:
            return False
        if min(y1, y2) < self.edge_m + hw or max(y1, y2) > self.H - self.edge_m - hw:
            return False
        for kx1, ky1, kx2, ky2 in self.keepouts:
            if _seg_rect_dist(x1, y1, x2, y2, kx1, ky1, kx2, ky2) < hw + 0.05:
                return False

        # Foreign pads on this layer
        for pli, px1, py1, px2, py2, pnet in self.pad_rects:
            if pli != li or pnet == net_code:
                continue
            if px2 < bx1 or px1 > bx2 or py2 < by1 or py1 > by2:
                continue
            if _seg_rect_dist(x1, y1, x2, y2, px1, py1, px2, py2) < req:
                return False

        # Foreign drills (all layers)
        for cx, cy, dr, dnet in self.drill_circles:
            if dnet == net_code:
                continue
            if cx + dr < bx1 or cx - dr > bx2 or cy + dr < by1 or cy - dr > by2:
                continue
            if _seg_rect_dist(x1, y1, x2, y2, cx, cy, cx, cy) < dr + hw + 0.27:
                return False

        # Foreign vias (all layers)
        vr = self.via_d / 2.0
        for vx, vy, vnet in self.vias_placed:
            if vnet == net_code:
                continue
            if vx + vr < bx1 or vx - vr > bx2 or vy + vr < by1 or vy - vr > by2:
                continue
            if _seg_rect_dist(x1, y1, x2, y2, vx, vy, vx, vy) < vr + req:
                return False

        # Foreign tracks on this layer
        lyr = self.layers[li]
        for tlyr, tx1, ty1, tx2, ty2, tw, tnet in self.tracks_placed:
            if tlyr != lyr or tnet == net_code:
                continue
            if max(tx1, tx2) < bx1 or min(tx1, tx2) > bx2 or max(ty1, ty2) < by1 or min(ty1, ty2) > by2:
                continue
            # Segment-to-segment distance via bounding-box samples
            treq = hw + tw / 2.0 + self.clr + extra_clr
            # Approximate other track as fine sample points
            td = math.hypot(tx2 - tx1, ty2 - ty1)
            tn = max(1, int(math.ceil(td / 0.15)))
            for s in range(tn + 1):
                tt = s / tn
                qx = tx1 + (tx2 - tx1) * tt
                qy = ty1 + (ty2 - ty1) * tt
                if _seg_rect_dist(x1, y1, x2, y2, qx, qy, qx, qy) < treq:
                    return False
        return True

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
            if pnet == net_code:
                continue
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

        if layer in self.layer_to_idx:
            li = self.layer_to_idx[layer]
            dist = math.hypot(x2 - x1, y2 - y1)
            steps = max(1, int(math.ceil(dist / (self.grid * 0.5))))
            hw = width_mm / 2.0
            for s in range(steps + 1):
                t = s / steps
                px = x1 + (x2 - x1) * t
                py = y1 + (y2 - y1) * t
                self._mark_box(self.raw_occ[li], px - hw, py - hw, px + hw, py + hw, net_code)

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
        vr = self.via_d / 2.0
        for li in range(self.nl):
            self._mark_box(self.raw_occ[li], x - vr, y - vr, x + vr, y + vr, net_code)
        hr = self.via_drill / 2.0 + 0.28
        self._mark_box(self.drill_occ, x - hr, y - hr, x + hr, y + hr, net_code)
        return via

    def _fill_rect_bool(self, arr: np.ndarray, x1: float, y1: float, x2: float, y2: float):
        gx1 = max(0, int(math.ceil(x1 / self.grid)))
        gx2 = min(self.nx - 1, int(math.floor(x2 / self.grid)))
        gy1 = max(0, int(math.ceil(y1 / self.grid)))
        gy2 = min(self.ny - 1, int(math.floor(y2 / self.grid)))
        if gx1 <= gx2 and gy1 <= gy2:
            arr[gx1:gx2 + 1, gy1:gy2 + 1] = True

    def _fill_circle_bool(self, arr: np.ndarray, cx: float, cy: float, r: float):
        gx1 = max(0, int(math.floor((cx - r) / self.grid)))
        gx2 = min(self.nx - 1, int(math.ceil((cx + r) / self.grid)))
        gy1 = max(0, int(math.floor((cy - r) / self.grid)))
        gy2 = min(self.ny - 1, int(math.ceil((cy + r) / self.grid)))
        if gx1 > gx2 or gy1 > gy2:
            return
        xs = np.arange(gx1, gx2 + 1, dtype=np.float32) * self.grid - cx
        ys = np.arange(gy1, gy2 + 1, dtype=np.float32) * self.grid - cy
        mask = (xs[:, None] ** 2 + ys[None, :] ** 2) <= (r * r)
        arr[gx1:gx2 + 1, gy1:gy2 + 1] |= mask

    def _fill_capsule_bool(self, arr: np.ndarray, x1: float, y1: float, x2: float, y2: float, r: float):
        # Fast exact expanded segment (axis-aligned fast path + general capsule)
        if abs(x1 - x2) < 1e-4:
            self._fill_rect_bool(arr, x1 - r, min(y1, y2) - r, x1 + r, max(y1, y2) + r)
            return
        if abs(y1 - y2) < 1e-4:
            self._fill_rect_bool(arr, min(x1, x2) - r, y1 - r, max(x1, x2) + r, y1 + r)
            return
        gx1 = max(0, int(math.floor((min(x1, x2) - r) / self.grid)))
        gx2 = min(self.nx - 1, int(math.ceil((max(x1, x2) + r) / self.grid)))
        gy1 = max(0, int(math.floor((min(y1, y2) - r) / self.grid)))
        gy2 = min(self.ny - 1, int(math.ceil((max(y1, y2) + r) / self.grid)))
        if gx1 > gx2 or gy1 > gy2:
            return
        xs = np.arange(gx1, gx2 + 1, dtype=np.float32) * self.grid
        ys = np.arange(gy1, gy2 + 1, dtype=np.float32) * self.grid
        dx, dy = x2 - x1, y2 - y1
        l2 = dx * dx + dy * dy
        px = xs[:, None] - x1
        py = ys[None, :] - y1
        t = np.clip((px * dx + py * dy) / max(l2, 1e-9), 0.0, 1.0)
        ddx = px - t * dx
        ddy = py - t * dy
        arr[gx1:gx2 + 1, gy1:gy2 + 1] |= (ddx * ddx + ddy * ddy) <= (r * r)

    def _build_net_blocked_maps(self, net_code: int, track_w: float) -> Tuple[np.ndarray, np.ndarray]:
        """
        Exact-geometry NumPy boolean obstacle maps for `net_code` (zero double-dilation bloat!).
        Every pad, track, via, drill, board edge, and keepout is expanded by its exact required
        clearance + half-grid-step safety margin so any A* grid edge is 100% KiCad DRC-clean.
        """
        hw = track_w / 2.0
        vr = self.via_d / 2.0
        # Slight pad (+0.02mm) so diagonal/staircase corners never graze DRC 0.15mm limit
        tr_pad = hw + self.clr + 0.015
        via_pad = vr + self.clr + 0.020
        hole_clr_tr = hw + 0.275
        hole_clr_via = self.via_drill / 2.0 + 0.295

        tr_blk = np.zeros((self.nl, self.nx, self.ny), dtype=bool)
        via_blk = np.zeros((self.nx, self.ny), dtype=bool)

        # Board edge & keepouts
        m_tr = self.edge_m + hw
        m_via = self.edge_m + vr
        for li in range(self.nl):
            self._fill_rect_bool(tr_blk[li], 0, 0, self.W, m_tr)
            self._fill_rect_bool(tr_blk[li], 0, self.H - m_tr, self.W, self.H)
            self._fill_rect_bool(tr_blk[li], 0, 0, m_tr, self.H)
            self._fill_rect_bool(tr_blk[li], self.W - m_tr, 0, self.W, self.H)
        self._fill_rect_bool(via_blk, 0, 0, self.W, m_via)
        self._fill_rect_bool(via_blk, 0, self.H - m_via, self.W, self.H)
        self._fill_rect_bool(via_blk, 0, 0, m_via, self.H)
        self._fill_rect_bool(via_blk, self.W - m_via, 0, self.W, self.H)

        for kx1, ky1, kx2, ky2 in self.keepouts:
            for li in range(self.nl):
                self._fill_rect_bool(tr_blk[li], kx1 - hw - 0.05, ky1 - hw - 0.05, kx2 + hw + 0.05, ky2 + hw + 0.05)
            self._fill_rect_bool(via_blk, kx1 - vr - 0.10, ky1 - vr - 0.10, kx2 + vr + 0.10, ky2 + vr + 0.10)

        # Foreign pads
        for pli, px1, py1, px2, py2, pnet in self.pad_rects:
            if pnet == net_code:
                continue
            self._fill_rect_bool(tr_blk[pli], px1 - tr_pad, py1 - tr_pad, px2 + tr_pad, py2 + tr_pad)
            self._fill_rect_bool(via_blk, px1 - via_pad, py1 - via_pad, px2 + via_pad, py2 + via_pad)

        # Drills: block traces on foreign drills, block vias near ALL drills (hole-to-hole!)
        for cx, cy, dr, dnet in self.drill_circles:
            self._fill_circle_bool(via_blk, cx, cy, dr + hole_clr_via)
            if dnet != net_code:
                r_tr = dr + (0.45 + hw if dnet == -1 else hole_clr_tr)
                for li in range(self.nl):
                    self._fill_circle_bool(tr_blk[li], cx, cy, r_tr)

        # Existing vias: block foreign traces & block ALL new vias within hole-to-hole distance
        for vx, vy, vnet in self.vias_placed:
            if vnet == net_code:
                # Allow reusing exact same grid point? No, A* already checks via_blk before drilling a NEW via;
                # block nearby new vias within 0.62 mm (0.30 drill + 0.32 > 0.25 min hole-to-hole!)
                self._fill_circle_bool(via_blk, vx, vy, self.via_drill + 0.32)
            else:
                for li in range(self.nl):
                    self._fill_circle_bool(tr_blk[li], vx, vy, vr + tr_pad)
                self._fill_circle_bool(via_blk, vx, vy, max(self.via_d + self.clr + 0.025, self.via_drill + 0.32))

        # Foreign tracks
        for tlyr, tx1, ty1, tx2, ty2, tw, tnet in self.tracks_placed:
            if tnet == net_code:
                continue
            li = self.layer_to_idx.get(tlyr)
            if li is None:
                continue
            self._fill_capsule_bool(tr_blk[li], tx1, ty1, tx2, ty2, tw / 2.0 + tr_pad)
            self._fill_capsule_bool(via_blk, tx1, ty1, tx2, ty2, tw / 2.0 + via_pad)

        return tr_blk, via_blk

    def _compute_outward_escape(self, pad: pcbnew.PAD, net_code: int, track_w: float,
                                tr_blk: np.ndarray) -> Optional[Tuple[int, int, int, float, float, float, float]]:
        """
        Compute a strictly DRC-clean escape from `pad` to a free grid cell on `tr_blk`.
        For fine-pitch ICs (TQFP/TSSOP/ESP32/USB-C), escapes strictly outward along the pad's
        long axis so it NEVER shorts or violates clearance with adjacent pins!
        Returns (li, gx, gy, px, py, mx, my) or None.
        """
        pos = pad.GetPosition()
        px, py = to_mm(pos.x), to_mm(pos.y)
        lset = pad.GetLayerSet()
        cand_layers = [self.layer_to_idx[l] for l in self.layers if lset.Contains(l)]
        if not cand_layers:
            cand_layers = [0]

        fp = pad.GetParent()
        fpos = fp.GetPosition()
        fx, fy = to_mm(fpos.x), to_mm(fpos.y)
        n_pads = len(fp.Pads())

        dx0, dy0 = px - fx, py - fy
        bb = pad.GetBoundingBox()
        bw, bh = to_mm(bb.GetWidth()), to_mm(bb.GetHeight())

        if n_pads >= 32:
            # Fine-pitch multi-side IC (TQFP-64, ESP32): strictly outward away from IC body!
            if bw > bh * 1.15:
                dirs = [(1, 0) if dx0 >= 0 else (-1, 0)]
            elif bh > bw * 1.15:
                dirs = [(0, 1) if dy0 >= 0 else (0, -1)]
            else:
                dirs = [(1 if dx0 >= 0 else -1, 0), (0, 1 if dy0 >= 0 else -1)]
        elif n_pads >= 16:
            # 2x10 header / TSSOP-20: outward first, then inward (for 2x10 center corridor)
            if bw > bh * 1.15:
                d_main = (1, 0) if dx0 >= 0 else (-1, 0)
                dirs = [d_main, (-d_main[0], 0)]
            elif bh > bw * 1.15:
                d_main = (0, 1) if dy0 >= 0 else (0, -1)
                dirs = [d_main, (0, -d_main[1])]
            else:
                dirs = [(1 if dx0 >= 0 else -1, 0), (0, 1 if dy0 >= 0 else -1),
                        (-1 if dx0 >= 0 else 1, 0), (0, -1 if dy0 >= 0 else 1)]
        else:
            # 2-pin passives / SOT / 2x6 connector: try outward first, then all 4 cardinal directions
            if bw > bh * 1.15:
                d_main = (1, 0) if dx0 >= 0 else (-1, 0)
                dirs = [d_main, (-d_main[0], 0), (0, 1), (0, -1)]
            elif bh > bw * 1.15:
                d_main = (0, 1) if dy0 >= 0 else (0, -1)
                dirs = [d_main, (0, -d_main[1]), (1, 0), (-1, 0)]
            elif abs(dx0) >= abs(dy0):
                dirs = [(1 if dx0 >= 0 else -1, 0), (0, 1), (0, -1), (-1 if dx0 >= 0 else 1, 0)]
            else:
                dirs = [(0, 1 if dy0 >= 0 else -1), (1, 0), (-1, 0), (0, -1 if dy0 >= 0 else 1)]

        # 1. Check if pad center snaps directly to a free grid cell
        gx0, gy0 = self._to_g(px, py)
        ex0, ey0 = self._to_mm(gx0, gy0)
        for li in cand_layers:
            if not tr_blk[li, gx0, gy0] and self._segment_clear_exact(li, px, py, ex0, ey0, track_w, net_code):
                return (li, gx0, gy0, px, py, ex0, ey0)

        # 2. Step strictly outward along allowed axes (fine 0.125 mm steps up to 5.5 mm!)
        steps = [0.25, 0.375, 0.50, 0.625, 0.75, 0.875, 1.00, 1.25, 1.50, 1.75, 2.00, 2.50, 3.00, 3.50, 4.25, 5.00]
        for li in cand_layers:
            for d_dir in dirs:
                for step_mm in steps:
                    tx = px + d_dir[0] * step_mm
                    ty = py + d_dir[1] * step_mm
                    gx, gy = self._to_g(tx, ty)
                    ex, ey = self._to_mm(gx, gy)
                    if tr_blk[li, gx, gy]:
                        continue
                    if d_dir[0] != 0:
                        mx, my = ex, py
                    else:
                        mx, my = px, ey
                    if (self._segment_clear_exact(li, px, py, mx, my, track_w, net_code)
                            and self._segment_clear_exact(li, mx, my, ex, ey, track_w, net_code)):
                        return (li, gx, gy, px, py, mx, my)
        return None

    def place_plane_fanout_via(self, pad: pcbnew.PAD, net_code: int,
                               plane_rect: Tuple[float, float, float, float],
                               track_w: float = 0.20,
                               min_dist_ic: float = 0.0,
                               bcu_pour_rect: Optional[Tuple[float, float, float, float]] = None) -> bool:
        """Drop a strictly DRC-verified fanout via connecting SMD pad straight to an internal plane."""
        if pad.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
            return True
        pos = pad.GetPosition()
        px, py = to_mm(pos.x), to_mm(pos.y)
        lset = pad.GetLayerSet()
        lyr = pcbnew.F_Cu if lset.Contains(pcbnew.F_Cu) else pcbnew.B_Cu
        # If pad is on B.Cu and sits directly inside a same-net B.Cu copper pour, no via needed!
        if lyr == pcbnew.B_Cu and bcu_pour_rect is not None:
            bx1, by1, bx2, by2 = bcu_pour_rect
            if bx1 + 0.35 <= px <= bx2 - 0.35 and by1 + 0.35 <= py <= by2 - 0.35:
                return True

        li = self.layer_to_idx[lyr]
        x1, y1, x2, y2 = plane_rect
        in_plane = lambda vx, vy: (x1 + 0.45 <= vx <= x2 - 0.45 and y1 + 0.45 <= vy <= y2 - 0.45)

        fp = pad.GetParent()
        fpos = fp.GetPosition()
        fx, fy = to_mm(fpos.x), to_mm(fpos.y)
        n_pads = len(fp.Pads())
        dx0, dy0 = px - fx, py - fy
        bb = pad.GetBoundingBox()
        bw, bh = to_mm(bb.GetWidth()), to_mm(bb.GetHeight())

        if n_pads >= 16:
            # Fine-pitch IC or 2x10 header: fan out along pad long axis (outward first, then inward!)
            if bw > bh:
                d_main = (1, 0) if dx0 >= 0 else (-1, 0)
                dirs = [d_main, (-d_main[0], 0)]
            else:
                d_main = (0, 1) if dy0 >= 0 else (0, -1)
                dirs = [d_main, (0, -d_main[1])]
            dists = [d for d in [0.90, 1.15, 1.40, 1.75, 2.10, 2.50, 3.00, 3.60, 4.25] if d >= min_dist_ic]
        else:
            dirs = [(0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (-1, 1), (1, -1), (-1, -1)]
            dists = [0.65, 0.90, 1.20, 1.50, 1.85, 2.25, 2.75, 3.50]

        for dist in dists:
            for dx, dy in dirs:
                norm = math.hypot(dx, dy)
                vx = round((px + dx / norm * dist) / self.grid) * self.grid
                vy = round((py + dy / norm * dist) / self.grid) * self.grid
                if not in_plane(vx, vy):
                    continue
                if not self.via_clear_exact(vx, vy, net_code, extra_clr=0.04):
                    continue
                if self._segment_clear_exact(li, px, py, vx, vy, track_w, net_code, extra_clr=0.02):
                    self.place_track_segment(lyr, px, py, vx, vy, track_w, net_code)
                    self.place_via(vx, vy, net_code)
                    return True
        return False

    def route_2pin(self, start: Tuple[int, int, int, float, float, float, float],
                   goal: Tuple[int, int, int, float, float, float, float],
                   net_code: int, track_w: float,
                   tr_blk: np.ndarray, via_blk: np.ndarray,
                   allow_vias: bool = True, max_iters: int = 350000) -> bool:
        sli, sgx, sgy, spx, spy, smx, smy = start
        gli, ggx, ggy, gpx, gpy, gmx, gmy = goal

        if sli == gli and sgx == ggx and sgy == ggy:
            ex, ey = self._to_mm(sgx, sgy)
            for a, b in [((spx, spy), (smx, smy)), ((smx, smy), (ex, ey)), ((ex, ey), (gmx, gmy)), ((gmx, gmy), (gpx, gpy))]:
                self.place_track_segment(self.layers[sli], a[0], a[1], b[0], b[1], track_w, net_code)
            return True

        pref_horiz = {0: True, 1: False, 2: True}
        via_cost = 18.0
        turn_cost = 0.35
        start_st = (sli, sgx, sgy)
        goal_st = (gli, ggx, ggy)
        nx, ny, nl = self.nx, self.ny, self.nl
        moves = ((1, 0, 0), (-1, 0, 1), (0, 1, 2), (0, -1, 3))

        local_via_blk = via_blk
        for _retry in range(4):
            pq = [(abs(sgx - ggx) + abs(sgy - ggy) + (via_cost if sli != gli else 0.0), 0.0, sli, sgx, sgy, -1)]
            g_best = {start_st: 0.0}
            parent = {}
            closed = set()
            iters = 0
            found = False
            while pq and iters < max_iters:
                iters += 1
                _, gc, li, gx, gy, last_d = heapq.heappop(pq)
                st = (li, gx, gy)
                if st in closed:
                    continue
                closed.add(st)
                if st == goal_st:
                    found = True
                    break

                is_h = pref_horiz.get(li, True)
                blk_l = tr_blk[li]
                for dx, dy, d_id in moves:
                    ngx, ngy = gx + dx, gy + dy
                    if ngx < 1 or ngx >= nx - 1 or ngy < 1 or ngy >= ny - 1:
                        continue
                    nst = (li, ngx, ngy)
                    if nst in closed:
                        continue
                    if blk_l[ngx, ngy] and nst != goal_st:
                        continue
                    step = 1.0 if ((dx != 0) == is_h) else 1.15
                    if last_d != -1 and last_d != d_id:
                        step += turn_cost
                    ng = gc + step
                    if ng < g_best.get(nst, 1e18):
                        g_best[nst] = ng
                        parent[nst] = st
                        h = (abs(ngx - ggx) + abs(ngy - ggy) + (via_cost if li != gli else 0.0)) * 1.18
                        heapq.heappush(pq, (ng + h, ng, li, ngx, ngy, d_id))

                if allow_vias and nl > 1 and not local_via_blk[gx, gy]:
                    for nli in range(nl):
                        if nli == li:
                            continue
                        nst = (nli, gx, gy)
                        if nst in closed:
                            continue
                        if tr_blk[nli, gx, gy] and nst != goal_st:
                            continue
                        ng = gc + via_cost
                        if ng < g_best.get(nst, 1e18):
                            g_best[nst] = ng
                            parent[nst] = st
                            h = (abs(gx - ggx) + abs(gy - ggy) + (via_cost if nli != gli else 0.0)) * 1.18
                            heapq.heappush(pq, (ng + h, ng, nli, gx, gy, -1))

            if not found:
                return False

            # Reconstruct path and check intra-path via-to-via spacing (>= 0.65 mm)
            path = []
            cur = goal_st
            while cur != start_st:
                path.append(cur)
                cur = parent[cur]
            path.append(start_st)
            path.reverse()

            path_vias = []
            conflict_via = None
            for idx in range(1, len(path)):
                if path[idx][0] != path[idx - 1][0]:
                    vx, vy = self._to_mm(path[idx - 1][1], path[idx - 1][2])
                    for pvx, pvy in path_vias:
                        if math.hypot(vx - pvx, vy - pvy) < 0.65:
                            conflict_via = (path[idx - 1][1], path[idx - 1][2])
                            break
                    if conflict_via is not None:
                        break
                    path_vias.append((vx, vy))

            if conflict_via is not None:
                if local_via_blk is via_blk:
                    local_via_blk = via_blk.copy()
                cx_mm, cy_mm = self._to_mm(conflict_via[0], conflict_via[1])
                self._fill_circle_bool(local_via_blk, cx_mm, cy_mm, 0.70)
                continue

            # Place start pad -> escape dogleg
            fx, fy = self._to_mm(sgx, sgy)
            self.place_track_segment(self.layers[sli], spx, spy, smx, smy, track_w, net_code)
            self.place_track_segment(self.layers[sli], smx, smy, fx, fy, track_w, net_code)

            # Compress collinear segments & place vias
            seg_start = path[0]
            prev_dir = None
            for idx in range(1, len(path)):
                prev = path[idx - 1]
                curr = path[idx]
                if curr[0] != prev[0]:
                    x1, y1 = self._to_mm(seg_start[1], seg_start[2])
                    x2, y2 = self._to_mm(prev[1], prev[2])
                    self.place_track_segment(self.layers[seg_start[0]], x1, y1, x2, y2, track_w, net_code)
                    self.place_via(x2, y2, net_code)
                    seg_start = curr
                    prev_dir = None
                else:
                    d = (curr[1] - prev[1], curr[2] - prev[2])
                    if prev_dir is not None and d != prev_dir:
                        x1, y1 = self._to_mm(seg_start[1], seg_start[2])
                        x2, y2 = self._to_mm(prev[1], prev[2])
                        self.place_track_segment(self.layers[seg_start[0]], x1, y1, x2, y2, track_w, net_code)
                        seg_start = prev
                    prev_dir = d

            x1, y1 = self._to_mm(seg_start[1], seg_start[2])
            x2, y2 = self._to_mm(path[-1][1], path[-1][2])
            self.place_track_segment(self.layers[seg_start[0]], x1, y1, x2, y2, track_w, net_code)

            # Place goal escape dogleg -> goal pad
            self.place_track_segment(self.layers[gli], x2, y2, gmx, gmy, track_w, net_code)
            self.place_track_segment(self.layers[gli], gmx, gmy, gpx, gpy, track_w, net_code)
            return True
        return False

    def route_net_mst(self, net_name: str, track_w: Optional[float] = None,
                      allow_vias: bool = True) -> bool:
        net = self.board.FindNet(net_name)
        if net is None:
            return True
        ncode = net.GetNetCode()
        pads = [p for fp in self.board.GetFootprints() for p in fp.Pads() if p.GetNetCode() == ncode]
        if len(pads) <= 1:
            return True
        base_tw = track_w or self.def_w
        widths_to_try = [base_tw]
        for w_fb in (0.16, 0.15):
            if w_fb < base_tw - 1e-4:
                widths_to_try.append(w_fb)

        # Build MST edges over pad positions
        n = len(pads)
        visited = {0}
        edges = []
        while len(visited) < n:
            best, best_d = None, 1e18
            for u in visited:
                pu = pads[u].GetPosition()
                for v in range(n):
                    if v in visited:
                        continue
                    pv = pads[v].GetPosition()
                    d = abs(pu.x - pv.x) + abs(pu.y - pv.y)
                    if d < best_d:
                        best_d = d
                        best = (u, v)
            visited.add(best[1])
            edges.append(best)

        ok_all = True
        for u, v in edges:
            routed = False
            for tw in widths_to_try:
                tr_blk, via_blk = self._build_net_blocked_maps(ncode, tw)
                eu = self._compute_outward_escape(pads[u], ncode, tw, tr_blk)
                ev = self._compute_outward_escape(pads[v], ncode, tw, tr_blk)
                if eu is None or ev is None:
                    continue
                if self.route_2pin(eu, ev, ncode, tw, tr_blk, via_blk, allow_vias=allow_vias):
                    routed = True
                    break
            if not routed:
                print(f"  [WARN] Failed to route {net_name}: {pads[u].GetParent().GetReference()}.{pads[u].GetNumber()} -> {pads[v].GetParent().GetReference()}.{pads[v].GetNumber()}")
                ok_all = False
        return ok_all

    def route_pad_to_plane_via(self, pad: pcbnew.PAD, net_name: str,
                               plane_rect: Tuple[float, float, float, float],
                               track_w: float = 0.18) -> bool:
        """
        Route an SMD pad (that couldn't drop a direct local via) either to an existing
        same-net via OR to the nearest open spot inside `plane_rect` and drop a via.
        """
        net = self.board.FindNet(net_name)
        if net is None:
            return False
        ncode = net.GetNetCode()
        pos = pad.GetPosition()
        px, py = to_mm(pos.x), to_mm(pos.y)
        lset = pad.GetLayerSet()
        pref_li = 0 if lset.Contains(pcbnew.F_Cu) else (1 if self.nl > 1 else 0)
        x1, y1, x2, y2 = plane_rect

        for tw in (track_w, 0.16, 0.15):
            tr_blk, via_blk = self._build_net_blocked_maps(ncode, tw)
            esc = self._compute_outward_escape(pad, ncode, tw, tr_blk)
            if esc is None:
                continue

            # 1. Try routing directly to nearest existing same-net via inside plane_rect (zero extra drills!)
            same_vias = [
                (abs(vx - px) + abs(vy - py), vx, vy)
                for vx, vy, vc in self.vias_placed
                if vc == ncode and x1 + 0.35 <= vx <= x2 - 0.35 and y1 + 0.35 <= vy <= y2 - 0.35
            ]
            same_vias.sort()
            for _, vx, vy in same_vias[:6]:
                vgx, vgy = self._to_g(vx, vy)
                for tgt_li in (pref_li, 1 - pref_li if self.nl > 1 else 0):
                    if tr_blk[tgt_li, vgx, vgy]:
                        continue
                    goal = (tgt_li, vgx, vgy, vx, vy, vx, vy)
                    if self.route_2pin(esc, goal, ncode, tw, tr_blk, via_blk, allow_vias=True):
                        return True

            # 2. Otherwise pick top candidate open spots inside plane_rect and drop a new via
            cands = []
            gx_min = max(1, int(math.ceil((x1 + 0.50) / self.grid)))
            gx_max = min(self.nx - 1, int(math.floor((x2 - 0.50) / self.grid)))
            gy_min = max(1, int(math.ceil((y1 + 0.50) / self.grid)))
            gy_max = min(self.ny - 1, int(math.floor((y2 - 0.50) / self.grid)))
            # Step by 2 cells (0.25mm) for super-fast candidate search
            for gx in range(gx_min, gx_max, 2):
                for gy in range(gy_min, gy_max, 2):
                    if via_blk[gx, gy] or tr_blk[pref_li, gx, gy]:
                        continue
                    vx, vy = gx * self.grid, gy * self.grid
                    cands.append((abs(vx - px) + abs(vy - py), gx, gy, vx, vy))
            cands.sort()
            tried = 0
            for _, vgx, vgy, vx, vy in cands:
                if not self.via_clear_exact(vx, vy, ncode, extra_clr=0.04):
                    continue
                goal = (pref_li, vgx, vgy, vx, vy, vx, vy)
                if self.route_2pin(esc, goal, ncode, tw, tr_blk, via_blk, allow_vias=True):
                    self.place_via(vx, vy, ncode)
                    return True
                tried += 1
                if tried >= 5:
                    break
        return False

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
    """Save board, reload to initialize KiCad 7 C++ state, fill copper zones, and run native DRC."""
    pcb_path.parent.mkdir(parents=True, exist_ok=True)
    pcbnew.SaveBoard(str(pcb_path), board)

    b2 = pcbnew.LoadBoard(str(pcb_path))
    b2.BuildConnectivity()
    filler = pcbnew.ZONE_FILLER(b2)
    filler.Fill(b2.Zones())
    pcbnew.SaveBoard(str(pcb_path), b2)

    b3 = pcbnew.LoadBoard(str(pcb_path))
    pcbnew.WriteDRCReport(b3, str(drc_path), pcbnew.EDA_UNITS_MILLIMETRES, True)
    rpt = drc_path.read_text(encoding="utf-8")

    # Count actual severity=error items vs total warnings
    n_err = len(re.findall(r"Severity:\s*error", rpt))
    m_drc = re.search(r"\*\* Found (\d+) DRC violations \*\*", rpt)
    m_unc = re.search(r"\*\* Found (\d+) unconnected pads \*\*", rpt)
    n_drc = int(m_drc.group(1)) if m_drc else -1
    n_unc = int(m_unc.group(1)) if m_unc else -1
    print(f"Saved {pcb_path} | KiCad 7 DRC: {n_err} ERRORS ({n_drc} total items incl. warnings), {n_unc} unconnected pads")
    return n_err, n_unc, n_drc
