#!/bin/sh
set -eu
mkdir -p validation manufacturing .cache
b=hardware/cheapBCI.kicad_pcb
s=hardware/cheapBCI.kicad_sch
kicad-cli version > validation/kicad.txt
kicad-cli sch erc --severity-all --exit-code-violations -o validation/erc.rpt "$s"
kicad-cli pcb drc --refill-zones --schematic-parity --all-track-errors --severity-all --exit-code-violations -o validation/drc.rpt "$b"
kicad-cli sch export netlist --format kicadxml -o .cache/sch.xml "$s"
kicad-cli sch export pdf -o manufacturing/schematic.pdf "$s"
kicad-cli pcb export pos --format csv --units mm --use-drill-file-origin -o .cache/pos.csv "$b"
dir=$(mktemp -d .cache/plot.XXXXXXXX)
kicad-cli pcb export gerbers --use-drill-file-origin --check-zones -l F.Cu,In1.Cu,In2.Cu,B.Cu,F.Mask,B.Mask,F.Silkscreen,B.Silkscreen,F.Paste,Edge.Cuts -o "$dir/" "$b"
kicad-cli pcb export drill --drill-origin plot --excellon-separate-th -o "$dir/" "$b"
/usr/bin/python3 tools/audit.py
/usr/bin/python3 tools/return_paths.py
python tools/assembly.py "$dir"
/usr/bin/python3 tools/footprints.py
python tools/procurement.py
python - <<'PY'
from zipfile import ZipFile,ZIP_DEFLATED
with ZipFile('manufacturing/Gerber.zip') as z,ZipFile('manufacturing/Stencil-top.zip','w',ZIP_DEFLATED) as out:
    for f in z.namelist():
        if f.endswith(('.gtp','.gm1')):out.writestr(f,z.read(f))
    assert len(out.namelist())==2
PY
