#!/usr/bin/env bash
# Requires KiCad 10 (with pcbnew and footprints), g++ and Python 3.
set -euo pipefail
cd "$(dirname "$0")/.."
py="${KICAD_PYTHON:-/usr/bin/python3}"
"$py" hardware/scripts/gen_symbols.py
for board in base8 afe8; do
    "$py" "hardware/scripts/gen_${board}_sch.py"
    "$py" "hardware/scripts/gen_${board}_pcb.py"
done
"$py" hardware/scripts/export_jlcpcb.py
"$py" hardware/scripts/assembly_map.py
"$py" tests/hardware/verify_hardware.py
"$py" hardware/scripts/export_pdfs.py
for name in cheapBCI-Base8 cheapBCI-AFE8; do
    mkdir -p docs/renders
    kicad-cli pcb render --width 1050 --height 770 --zoom 1.08 \
        -o "docs/renders/${name}_pcb.png" "hardware/$name/$name.kicad_pcb"
done
