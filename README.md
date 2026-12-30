<div align="center">

# cheapBCI

**Modular 8-to-64-channel, 24-bit synchronous biopotential acquisition stack**

**English** | [中文](README.zh-CN.md)

[Download First-Article Bundle](https://github.com/vexpaer/cheapBCI/raw/refs/heads/main/dist/cheapBCI-v2.2-JLC.zip) · [SHA-256](https://github.com/vexpaer/cheapBCI/blob/main/dist/cheapBCI-v2.2-JLC.zip.sha256) · [Order & Flashing Guide](manufacturing/ORDER.zh-CN.md) · [Design](docs/design.md) · [Protocol & API](docs/protocol.md) · [Validation](docs/validation.md)

<br>

![1-, 2-, 4-, and 8-board stacks](docs/img/stack.jpg)

[1-board (8 ch)](docs/img/n1.png) · [2-board (16 ch)](docs/img/n2.png) · [4-board (32 ch)](docs/img/n4.png) · [8-board (64 ch)](docs/img/n8.png)

</div>

> [!CAUTION]
> **Floating bench simulator only — never connect to humans.** This hardware has no galvanic patient isolation and shares ground with USB. The full-stack mechanical interlock and break-before-make single-battery harness are mandatory safety fixtures. Design files, firmware build, and host software tests are verified; first-article electrical, mechanical, synchronization, and RF performance must be measured on physical hardware before use.

## Overview

Each board acquires 8 differential 24-bit channels using a **CBM24AD99Q** analog front end and an **ESP32-S3-MINI-1U** module. Up to 8 identical boards stack directly board-to-board to form a **64-channel synchronous system**—sharing one PCB, one BOM, and one firmware image across every layer. Only the top (root) board runs the radio, streaming aggregated packets over **Wi-Fi UDP**, **ESP-NOW v2**, or low-channel-count **BLE**.

### Key Specifications

| Parameter | Specification |
|---|---|
| **Channels** | 8 per board, scalable 1–8 boards (8–64 channels) with identical hardware & firmware |
| **Analog Front End** | CBM24AD99Q (24-bit, 250 / 500 / 1000 SPS, PGA gain 1–24×, local TLV9061S `REF` buffer, root-only `BIAS`) |
| **MCU & Radio** | ESP32-S3-MINI-1U-N8 (external 2.4 GHz antenna); Wi-Fi UDP, ESP-NOW v2 (24 Mbit/s), BLE (≤500 ch·SPS) |
| **ESP-NOW Receiver** | Any generic ≥8 MB ESP32-S3 devkit with native USB-C (`bridge` mode, no jumpers or extra AFE needed), or a spare board |
| **Inter-Board Bus** | Direct 2×6 2.54 mm board-to-board headers (`J3` → `J2`, keyed pin 12, 180° alternating rotation), hardware `CLK` & `START`, 4 Mbaud UART |
| **PCB & Assembly** | 50 × 49 × 1.6 mm, 4-layer FR-4, 94 top-side SMT parts + 3 hand-soldered THT connectors (`J2`, `J3`, `J4`) |
| **Power & Charging** | Single protected 1S Li-ion cell on root `J4` (`RUN / OFF / CHARGE` SPDT switch); native USB-C flashing; ~196 mA on-board charger (`MCP73831`) |
| **Host Tooling** | Python CLI & async API with live plot, CSV, BDF+, LSL outlet, throughput meter, and multi-board phase check |

## Hardware & Mechanical Gallery

| Top (Component Side) | Bottom |
|---|---|
| ![Top view: J2 up, J1 left, J5 USB-C right](docs/img/top.png) | ![Bottom view: J3 down, J1 pin legend, J4 polarity](docs/img/back.png) |

| Isometric Single Board | Three-Board Exploded Stack |
|---|---|
| ![Single-board isometric render](docs/img/iso.png) | ![Alternating 180-degree board stack with M2 standoffs](docs/img/exploded.png) |

Renders are generated directly from the [KiCad board](hardware/cheapBCI.kicad_pcb) via [render.py](tools/render.py) using nominal component dimensions. Harnesses, antenna, base, and slider are omitted for clarity. The [Interlock STL archive](manufacturing/Interlock-STL.zip) contains the insulating base, 1–8 board sliders, and `J1` cable-strain sleeves.

### Architecture Highlights

- **Zero Inter-Board Harnesses**: Upper `J3` plugs directly downward into lower `J2` with alternating 180° board rotation, 12.00 mm M2 insulating standoffs (13.6 mm pitch), 5.04 mm nominal pin engagement, and 0.96 mm shoulder clearance (verified against LCSC `C2897407` / `C124388` specs). Pin 12 is omitted on both sides as a physical polarization key.
- **Single-Root Power & Mechanical Interlock**: Only the top board accepts the keyed 4-pin battery harness (`J4`, 0.88 mm JST-spec PTH holes). `RUN` powers the stack; `CHARGE` disconnects the stack load and charges at ~196 mA from root `J5`. The 3D-printed slider travels 18 mm to expose either all `J1` input ports (acquisition position) or root `J5` USB-C (service/charge position)—never both simultaneously.
- **Synchronous Acquisition & Fail-Safe Link**: Root drives hardware `CLK` and `START` down the chain through `Ioff`-isolated buffers (`U8`, `U3`). Cold-start `ARM`/`READY` control frames use bounded, timeout + CRC-16 sliding-window resynchronization to discard power-on UART glitches, while streaming `SAMPLE` frames enforce strict fixed-length, sequence, configuration, and CRC checks at every hop.

## Quick Start

### 1. Fabricate & Assemble

1. Extract the [First-Article Bundle](https://github.com/vexpaer/cheapBCI/raw/refs/heads/main/dist/cheapBCI-v2.2-JLC.zip) and verify `sha256sum -c CHECKSUMS.sha256`.
2. **PCB**: Upload only [Gerber.zip](manufacturing/Gerber.zip) (4-layer, 1.6 mm, green/white, **ENIG finish recommended**, request **≥5 mm factory edge rails** for standard SMT).
3. **Top-Side SMT**: Upload [BOM.csv](manufacturing/BOM.csv) and [CPL.csv](manufacturing/CPL.csv) (94 top-side references). Check the fab 3D preview against [Assembly.pdf](manufacturing/Assembly.pdf)—confirm **`U2` renders as the 15.4 mm MINI-1U module** (not a bare QFN), verify `J1`/`J5` alignment, and **confirm/touch-up all four `J5` plated USB-C shell slots** before plugging in a cable.
4. **Hand-Fit & Fixtures**: Source through-hole connectors ([Manual.csv](manufacturing/Manual.csv)), harness parts ([Harness.csv](manufacturing/Harness.csv)), and print the matching interlock parts from [Interlock-STL.zip](manufacturing/Interlock-STL.zip).

### 2. Flash & Configure

Follow the step-by-step power bring-up, interlock verification, and native USB-C flashing workflow in [ORDER.zh-CN.md](manufacturing/ORDER.zh-CN.md). All boards share the single merged 8 MB image [cheapBCI-S3.bin](dist/cheapBCI-S3.bin).

Start with a single board in Wi-Fi mode (250 SPS, internal short) and confirm the internal test wave before connecting a floating simulator:

```sh
python -m pip install -r software/requirements.txt
# Connect to Wi-Fi AP "cheapBCI-LAB" (bench passphrase: CB2-bench-only)
python software/cheapbci.py --wifi 192.168.4.1 --boards 1 --plot --csv bench.csv --bdf bench.bdf
```

For full-rate 64-channel streaming over ESP-NOW, flash any generic ≥8 MB ESP32-S3 devkit (with native USB-C) using the same `cheapBCI-S3.bin`, set it to `bridge` mode, and read directly over USB CDC:

```sh
python software/cheapbci.py --set COM8 --radio bridge
python software/measure.py --serial COM8 --boards 8 --sps 1000 --timeout 30 --seconds 600
```

See [Protocol & Python API](docs/protocol.md) for raw packet decoding, LSL streaming, BLE limits, and configuration commands. Use [measure.py](software/measure.py) for throughput/drop/noise checks and [phase.py](software/phase.py) for cross-board phase verification.

## Cost & Verification

- **Component Snapshot (2026-12-30)**: All 32 board part numbers are in stock in [Cost.csv](manufacturing/Cost.csv). Standalone board BOM is **$45.39** (1 board) or **$362.18** (8 boards), excluding PCB, SMT assembly fees, wastage, and external fixtures. `U1` (CBM24AD99Q) is $29.27 (21 pcs snapshot stock). See [Budget.csv](manufacturing/Budget.csv) for 1/2/4/8-board scaling.
- **Design & Software Checks**:
  - **KiCad 10.0.9**: 0 ERC errors/warnings, 0 DRC violations, 0 unconnected pads, 0 schematic parity errors; 28 critical nets have 0 adjacent return-plane voids.
  - **CAM & Placement Audit**: 97 purchased parts pass relative pad-geometry matching and absolute CPL-origin auditing ([land-audit.csv](validation/land-audit.csv)); isolated directory rebuild matches all 13 Gerber/drill/job layers and 30 design/CSV/audit files byte-for-byte ([rebuild.txt](validation/rebuild.txt)).
  - **Firmware & Host Tests**: Clean ESP-IDF 5.4.2 target build with verified merged flash image ([firmware.txt](validation/firmware.txt)). C/Python test suites cover cold-start UART control-frame glitch resync, bridge topology truth tables, misaligned frame rejection, and 64-channel × 1000 SPS streaming over UDP loopback and Linux PTY (~1.56 Mbit/s, 0 missing rows).
  - **Pending Physical Bring-Up**: Live RF throughput, hardware cross-board phase skew, analog noise floor, charger thermal rise, and mechanical fit are tracked in the [bench acceptance checklist](docs/validation.md).

---

<div align="center">

[Design Rationale](docs/design.md) · [Protocol & API](docs/protocol.md) · [Order & Flashing](manufacturing/ORDER.zh-CN.md) · [Validation](docs/validation.md) · [Schematic](manufacturing/schematic.pdf) · [Assembly Map](docs/img/assembly.png) · [KiCad Project](hardware/cheapBCI.kicad_pro) · [Firmware](firmware/main/node.c)

</div>
