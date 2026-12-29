"""Generate the v1.1 review sheets directly from the KiCad projects."""
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]


def export(name):
    project = ROOT / "hardware" / name / name
    out = ROOT / "docs" / "pdf"
    out.mkdir(parents=True, exist_ok=True)
    subprocess.run(["kicad-cli", "sch", "export", "pdf", "-o", out / f"{name}_Schematic.pdf",
                    project.with_suffix(".kicad_sch")], check=True)
    subprocess.run(["kicad-cli", "pcb", "export", "pdf", "--mode-multipage", "--scale", "0",
                    "--common-layers", "Edge.Cuts", "--layers",
                    "F.Fab,F.Silkscreen,F.Cu,In1.Cu,In2.Cu,B.Cu,B.Silkscreen,B.Fab",
                    "-o", out / f"{name}_PCB_Layers.pdf", project.with_suffix(".kicad_pcb")], check=True)


if __name__ == "__main__":
    for board in ["cheapBCI-Base8", "cheapBCI-AFE8"]:
        export(board)
