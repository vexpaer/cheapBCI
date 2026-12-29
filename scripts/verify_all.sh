#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

echo "================================================================"
echo " cheapBCI v1.1 — End-to-End Automated Verification Suite"
echo "================================================================"

echo ""
echo "[1/4] Running 5x ngspice Analog & Power SPICE Simulations..."
python3 tests/hardware/run_spice_sims.py

echo ""
echo "[2/4] Running KiCad 10 Schematic-PCB Netlist, DRC, Datasheet, 8-Layer Stacking & JLCPCB Package Audit..."
/usr/bin/python3 tests/hardware/verify_hardware.py

echo ""
echo "[3/4] Compiling & Running C Firmware + 8-Layer Virtual ADS1299 Hardware Simulator (ASan + UBSan)..."
make -C firmware/tests clean test

echo ""
echo "[4/4] Running Python Host Receiver & Cross-Language C->Python Binary Golden Tests..."
python3 tests/software/test_receiver.py

echo ""
echo "================================================================"
echo " ALL cheapBCI v1.1 HARDWARE, SPICE, STACKING, FIRMWARE & HOST TESTS PASSED!"
echo "================================================================"
