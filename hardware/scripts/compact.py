"""Shared v1.1 mechanical datum and acquisition channel layout, mm, front view."""
import json
from pathlib import Path
import pcbnew
from pcb_router import (GridRouter, add_silk_text, add_zone, assign_nets_from_spec,
                        configure_board_4layer, finalize_and_drc, load_footprint, to_mm)

HEIGHT = 40
STACK = 40
WIDTH = 70
HOLES = [(6.45, 2.6), (37.4, 3), (6.45, 37.4), (37, 37)]
ANA = (15.55, 5.5)
DIG = (34.5, 20)
ADC = (19.75, 21.75)


def layout(place, base):
    for i, pos in enumerate(HOLES, 1):
        place(f"H{i}", *pos)
    place("J5" if base else "J1", 2, 33.97, 180)
    place("J3" if base else "J2", *ANA, 90)
    place("J4", *DIG)
    if not base:
        # Flip mirrors X in board coordinates, so reverse rotation first.
        place("J3", *ANA, -90, bottom=True)
        place("J5", *DIG, bottom=True)

    place("U9" if base else "U1", *ADC)
    def resistor(i, *coords):
        place(f"R{i + (24 if base else 0)}", *coords)
    def cap(i, *coords):
        place(f"C{i + (23 if base else 0)}", *coords)
    # U1 / U9 input pad row and filter bank are parallel.
    for i in range(1, 9):
        y = 29.55 - 2.2 * (i - 1)
        resistor(i, 6.85, y)
        cap(i, 9.65, y, 90)
    resistor(9, 6.85, 32)
    cap(9, 9.65, 32, 90)

    for i, x in zip([20, 11, 17, 13, 14], [14, 16.3, 18.6, 20.9, 23.2]):
        cap(i, x, 30.5, 90)
    cap(21, 13.5, 32.6)
    cap(10, 17, 33)
    cap(12, 22, 33.7)
    cap(18, 24.4, 6.7)
    for i, x in zip([22, 19, 15, 23, 25, 26], [15.9, 18, 20.1, 22.2, 24.3, 26.4]):
        cap(i, x, 12.55, 90)
    cap(16, 23.55, 8.8)
    cap(24, 27.5, 9)
    resistor(10, 25.2, 10)
    for i, y in [(13, 18.25), (14, 22.5), (12, 25.5), (11, 28.5)]:
        resistor(i, 27.75, y)
    resistor(15, *((26.2, 30.45) if base else (27.75, 31)))


def build(base):
    name = "cheapBCI-" + ("Base8" if base else "AFE8")
    folder = Path(__file__).resolve().parents[1] / name
    spec = json.loads((folder / (name + "_spec.json")).read_text())
    board = pcbnew.BOARD()
    width = WIDTH if base else STACK
    configure_board_4layer(board, width, HEIGHT)

    from kicad_builder import _uid

    def place(ref, x, y, rot=0, bottom=False):
        c = spec["components"][ref]
        fp = load_footprint(board, c["footprint"], ref, c["value"], x, y,
                              rot=rot, bottom=bottom, lcsc=c["lcsc"])

        fp.SetFPIDAsString(c["footprint"])
        path = pcbnew.KIID_PATH()
        for key in (f"{name}.root", f"{name}.sym.{ref}"):
            path.push_back(pcbnew.KIID(_uid(key)))
        fp.SetPath(path)
        fp.SetDNP(c.get("dnp", False))
        # Move overhanging connector outlines only on silk, keep the full Fab contours.
        for item in list(fp.GraphicalItems()):
            if item.GetLayer() == pcbnew.F_SilkS:
                bb = item.GetBoundingBox()
                if min(to_mm(bb.GetLeft()), to_mm(bb.GetTop()),
                       width-to_mm(bb.GetRight()), HEIGHT-to_mm(bb.GetBottom())) < 0.12:
                    item.SetLayer(pcbnew.Dwgs_User)
        return fp

    layout(place, base)
    if base:
        controller(place)
    add_silk_text(board, name + " 1.1  BENCH ONLY", 21.3, 37.7, size=0.85,
                  layer=pcbnew.B_SilkS, mirrored=True)
    net_map = assign_nets_from_spec(board, spec)
    fp_by_ref = {fp.GetReference(): fp for fp in board.GetFootprints()}
    assert set(fp_by_ref) == set(spec['components'])
    right = width - 0.4
    planes = {
        "AGND": (0.4, 0.4, 23.5, 39.6), "DGND": (24, 0.4, right, 39.6),
        "AVDD_5V": (4, 0.4, 23.5, 39.6), "3V3_DIG": (24, 0.4, right, 39.6),
    }
    for net, rect in planes.items():
        ground = net.endswith("GND")
        add_zone(board, net, pcbnew.In1_Cu if ground else pcbnew.In2_Cu, rect)
        if ground:
            add_zone(board, net, pcbnew.B_Cu, rect, clearance=0.22, full_connect=True)
    router = GridRouter(board, width, HEIGHT, grid_mm=0.125, clearance_mm=0.165,
                        default_track_mm=0.18, via_diam_mm=0.60, via_drill_mm=0.30,
                        edge_margin_mm=0.45, route_layers=[pcbnew.F_Cu, pcbnew.B_Cu])
    adc = "U9" if base else "U1"
    u1_pads = {p.GetNumber(): p for p in fp_by_ref[adc].Pads()}
    agnd_code = net_map["AGND"].GetNetCode()
    fanned_pads = set()
    for k in range(1, 9):
        nname = f"IN{k}P_F"
        ncode = net_map[nname].GetNetCode()
        r_pad = next(p for p in fp_by_ref[f"R{k + (24 if base else 0)}"].Pads() if p.GetNumber() == "2")
        c1_pad = next(p for p in fp_by_ref[f"C{k + (23 if base else 0)}"].Pads() if p.GetNumber() == "1")
        c2_pad = next(p for p in fp_by_ref[f"C{k + (23 if base else 0)}"].Pads() if p.GetNumber() == "2")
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
        x_lane = 12.70 - min(k - 1, 8 - k) * 0.45
        router.place_track_segment(pcbnew.F_Cu, cx1, cy1, x_lane, cy1, 0.18, ncode)
        router.place_track_segment(pcbnew.F_Cu, x_lane, cy1, x_lane, uy, 0.18, ncode)
        router.place_track_segment(pcbnew.F_Cu, x_lane, uy, ux, uy, 0.18, ncode)

        # Dedicated AGND via immediately to the right of C_k.2 (cleanly clear of R_k & lanes!)
        vx, vy = 10.60, cy2
        if router.via_clear_exact(vx, vy, agnd_code, extra_clr=0.02):
            router.place_track_segment(pcbnew.F_Cu, cx2, cy2, vx, vy, 0.20, agnd_code)
            router.place_via(vx, vy, agnd_code)
            fanned_pads.add((f"C{k + (23 if base else 0)}", "2"))

    if base:
        bridge_usb(router, fp_by_ref, net_map)
    negotiate(router, planes, net_map, fanned_pads)
    for net, xs in [('AGND', [5, 10, 15, 20]), ('DGND', range(26, width-1, 5))]:
        router.add_stitching_vias(net, [(x, y) for x in xs for y in (1, 8, 31, 39)])

    errors, opens, count = finalize_and_drc(board, folder/(name+".kicad_pcb"), folder/(name+"_drc.json"))
    print(name, errors, "errors,", opens, "unconnected,", count, "DRC items")
    if errors or opens:
        raise SystemExit(1)


def controller(place):
    # Shared bias loop and optional shield buffer. Keep all packages on top.
    place("R13", 6.4, 7)
    place("C17", 6.4, 8.5)
    place("R14", 6.4, 10)
    place("U6", 24.25, 3)
    place("C18", 27.4, 2)
    place("R15", 27.4, 4)
    place("C15", 10.9, 35.3)
    place("C16", 10.9, 37.3)
    place("U5", 15.2, 37)
    place("C13", 19.5, 37)
    place("C14", 19.5, 38.8)
    place("FB1", 23, 36.7)
    place("R12", 23.75, 38.6)

    # Clock and bus drivers.
    place("Y1", 31.45, 3)
    place("C19", 32, 6.2)
    place("R16", 29.7, 6.2)
    for i in range(5):
        place(f"R{i+17}", 40.9, 10 + i*1.55, 180)
    place("U7", 46, 13.35, 180)
    place("C20", 44.7, 17.5)
    place("SW1", 45, 4, 180)
    place("R9", 48.4, 9.1)
    place("U3", 53.2, 4)
    place("C5", 53, 1.2)
    place("C6", 51.6, 6.2)
    place("C7", 57.25, 2)
    place("C8", 57.2, 4)
    place("U4", 45.15, 20.25)
    place("R10", 41.6, 20)
    place("R11", 41.5, 21.75)
    place("L1", 46.8, 26, 180)
    place("D2", 41.7, 26, -90)
    place("C11", 41.26, 18.15)
    place("C12", 47.5, 17.5)
    place("C9", 48.7, 20, 90)
    place("C10", 48.5, 22.4)

    place("J2", 44.8, 34.75)
    place("U2", 30, 34.2)
    place("R3", 27.5, 38)
    place("C3", 35, 32.65, 90)
    place("C2", 32, 38.5)
    place("Q1", 51.6, 31)
    place("R6", 51.6, 33.6)
    place("D1", 53.75, 37.4)
    place("R7", 38, 32.5)
    place("R8", 38, 31.2)
    place("C4", 36.9, 33.8)
    place("U8", WIDTH - 6.5, 17.9, 270)
    place("SW2", 67, 2.5)
    place("SW3", 61.75, 2.5)
    place("C21", 67.6, 5.7)
    place("C22", 64.7, 5.7)
    place("R22", 62.5, 5.7)
    place("C23", 60.3, 5.7)
    place("D6", 66.8, 29.2)
    place("R24", 63.7, 29.2)
    place("J1", 64, 36.2)
    place("U1", 56.25, 30.7)
    place("C1", 56.2, 33.5)
    place("R1", 57.8, 36.3, 90)
    place("R2", 60.6, 29.3)


def bridge_usb(router, fp_by_ref, net_map):
    j1_pads = {p.GetNumber(): p for p in fp_by_ref["J1"].Pads()}
    dp_code = net_map["USB_DP_RAW"].GetNetCode()
    dn_code = net_map["USB_DN_RAW"].GetNetCode()
    a6x, a6y = to_mm(j1_pads["A6"].GetPosition().x), to_mm(j1_pads["A6"].GetPosition().y)
    b6x, b6y = to_mm(j1_pads["B6"].GetPosition().x), to_mm(j1_pads["B6"].GetPosition().y)
    a7x, a7y = to_mm(j1_pads["A7"].GetPosition().x), to_mm(j1_pads["A7"].GetPosition().y)
    b7x, b7y = to_mm(j1_pads["B7"].GetPosition().x), to_mm(j1_pads["B7"].GetPosition().y)
    router.place_track_segment(pcbnew.F_Cu, a6x, a6y, a6x, 30.90, 0.18, dp_code)
    router.place_track_segment(pcbnew.F_Cu, a6x, 30.90, b6x, 30.90, 0.18, dp_code)
    router.place_track_segment(pcbnew.F_Cu, b6x, 30.90, b6x, b6y, 0.18, dp_code)
    router.place_track_segment(pcbnew.F_Cu, b7x, b7y, b7x, 33.35, 0.18, dn_code)
    router.place_track_segment(pcbnew.F_Cu, b7x, 33.35, a7x, 33.35, 0.18, dn_code)
    router.place_track_segment(pcbnew.F_Cu, a7x, 33.35, a7x, a7y, 0.18, dn_code)


def negotiate(router, planes, net_map, skip):
    """Route short local branches first within each net. Reserve the inner layers for planes."""
    import subprocess
    import tempfile
    from collections import defaultdict
    from io import StringIO
    data = StringIO()
    def send(*row):
        print(*row, file=data)
    send(router.nx, router.ny)
    for rect in router.pad_rects:
        send("B", *rect, 0)
    for l in (0, 1):
        for rect in router.keepouts:
            send("B", l, *rect, -1, 0)
        for x, y, radius, net in router.drill_circles:
            send("B", l, x, y, x, y, net, radius + 0.12)
        for x, y, net in router.vias_placed:
            send("B", l, x, y, x, y, net, 0.3)
    for layer, x, y, a, b, width, net in router.tracks_placed:
        send("B", router.layer_to_idx[layer], min(x,a), min(y,b), max(x,a), max(y,b), net, width/2)

    pads = defaultdict(list)
    for fp in router.board.GetFootprints():
        for p in fp.Pads():
            ref = fp.GetReference()
            name = p.GetNetname()
            if not name or (ref, p.GetNumber()) in skip:
                continue
            if name.startswith('IN') and name.endswith('P_F'):
                continue
            if ref == "J1" and p.GetNumber() in ("B6", "A7"):
                continue  # connected by the two local USB bridges
            if name in planes and p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
                continue
            if ref == "U8" and p.GetNumber() == "41":
                continue  # exposed pad has its own plated thermal holes
            pos = p.GetPosition()
            pads[name].append((int(fp.IsFlipped()), to_mm(pos.x), to_mm(pos.y)))
    power = {'V_SYS', 'V_BOOST_5V5', 'V_LDO5_IN', 'VBUS_5V', 'VBAT', 'BOOST_SW'}
    for name, pins in sorted(pads.items()):
        code = net_map[name].GetNetCode()
        pins.sort()
        if name in planes:
            for p in pins:
                send("P", code, 0, *p, -1, *planes[name])
            continue
        tree = [pins.pop(0)]
        while pins:
            _, a, b = min((abs(a[1]-b[1])+abs(a[2]-b[2]), a, b)
                          for a in tree for b in pins)
            send("U" if name.startswith("USB_D") else "T", code, int(name in power), *a, *b)
            tree.append(b)
            pins.remove(b)

    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / "route"
        subprocess.run(["g++", "-std=c++17", "-O3", str(Path(__file__).with_name("route.cpp")),
                        "-o", str(exe)], check=True)
        result = subprocess.run([str(exe)], input=data.getvalue(), stdout=subprocess.PIPE,
                                text=True, check=True)
    for line in result.stdout.splitlines():
        op, net, *coords = line.split()
        if op == "V":
            router.place_via(*(int(c)*router.grid for c in coords), int(net))
        else:
            router.place_track_segment(router.layers[int(coords[0])],
                *(int(c)*router.grid for c in coords[1:5]), float(coords[5]), int(net))
