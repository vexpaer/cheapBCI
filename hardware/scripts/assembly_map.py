"""Draw order-preview orientation references from actual KiCad pads (front projection)."""
from pathlib import Path
import pcbnew as pcb

ROOT = Path(__file__).resolve().parents[2]


def draw(name, width, bottom=False):
    project = "cheapBCI-" + name
    board = pcb.LoadBoard(str(ROOT / "hardware" / project / (project + ".kicad_pcb")))
    side = "Bottom" if bottom else "Top"
    w = width + 2
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-1 -6 {w} 52" width="{20*w}" height="1040">',
        '<rect x="-1" y="-6" width="100%" height="100%" fill="#f6f8fa"/>',
        '<g font-family="sans-serif" fill="#152e46">',
        f'<text y="-2.1" font-size="2" font-weight="bold">{name}   /   {side}   ·   front projection</text>',
        f'<rect width="{width}" height="40" fill="#163b44" rx=".08"/>',
        '<text y="43.5" font-size="1.2">Orange = pin 1 or A1    ·    K on D    ·    + on tantalum</text>',
    ]
    for fp in sorted(board.GetFootprints(), key=lambda f: f.GetReference()):
        ref = fp.GetReference()
        x, y = map(pcb.ToMM, fp.GetPosition())
        if ref.startswith("H"):
            svg.append(f'<circle cx="{x}" cy="{y}" r="1.1" fill="#f6f8fa"/>')
            continue
        if fp.IsFlipped() != bottom or fp.IsDNP():
            continue
        mark = ref[0] in "UQDYJ" or "CP_EIA" in fp.GetFPIDAsString()
        for pad in sorted(fp.Pads(), key=lambda p: p.GetNumber() in {"1", "A1"}):
            bb = pad.GetBoundingBox()
            px, py = map(pcb.ToMM, pad.GetPosition())
            pw, ph = map(pcb.ToMM, (bb.GetWidth(), bb.GetHeight()))
            hot = mark and pad.GetNumber() in {"1", "A1"}
            fill = "#ffa13a" if hot else "#89b5bc"
            svg.append(f'<rect x="{px-pw/2:.4f}" y="{py-ph/2:.4f}" width="{pw:.4f}" '
                       f'height="{ph:.4f}" rx=".05" fill="{fill}"/>')
            if hot:
                svg.append(f'<circle cx="{px}" cy="{py}" r=".23" fill="#ff7826"/>')
        if not mark and not ref.startswith("SW"):
            continue
        if "1x12" in fp.GetFPIDAsString():
            x, y = 4, 20
        font = .88 if ref[0] in "JYU" else .67
        svg.append(f'<text x="{x}" y="{y+.32*font:.3f}" font-size="{font}" text-anchor="middle" '
                   f'fill="white" stroke="#163b44" stroke-width=".22" paint-order="stroke" '
                   f'font-weight="bold">{ref}</text>')
    svg.append('</g></svg>')
    path = ROOT / "manufacturing" / "order" / f"{name}-{side}.svg"
    path.write_text("\n".join(svg) + "\n")


if __name__ == "__main__":
    draw("Base8", 70)
    draw("AFE8", 40)
    draw("AFE8", 40, bottom=True)
