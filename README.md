<div align="center">

# cheapBCI v2.3.1

**Modular 8-to-64-channel, 24-bit synchronous biopotential acquisition stack**

**English** | [中文](README.zh-CN.md)

[Download First-Article Bundle](https://github.com/vexpaer/cheapBCI/releases/download/v2.3.1/cheapBCI-v2.3.1-JLC.zip) · [SHA-256](https://github.com/vexpaer/cheapBCI/releases/download/v2.3.1/cheapBCI-v2.3.1-JLC.zip.sha256) · [Order & Flashing Guide](manufacturing/ORDER.zh-CN.md) · [Design](docs/design.md) · [Protocol & API](docs/protocol.md) · [Validation](docs/validation.md)

**Engineering prerelease. Floating simulator only. Never connect people.** Use a 5 V data port rated at least 1.5 A for battery-free startup. Check the [stack load limits](docs/design.md) before powering eight boards. Keep [v2.2](https://github.com/vexpaer/cheapBCI/tree/39ff49a1e4d57aff734c6f9e10e5e3688335525c) hardware and firmware separate.

<br>

![1-, 2-, 4-, and 8-board stacks](docs/img/stack.jpg)

[1-board (8 ch)](docs/img/n1.png) · [2-board (16 ch)](docs/img/n2.png) · [4-board (32 ch)](docs/img/n4.png) · [8-board (64 ch)](docs/img/n8.png)

</div>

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
| **PCB & Assembly** | 50 × 49 × 1.6 mm, 4-layer FR-4, 111 top-side SMT parts + 3 hand-soldered THT connectors (`J2`, `J3`, `J4`) |
| **Power** | Protected 1S pack, JST PH 2.0 mm, pin 1 positive. Root USB-C powers, flashes and debugs without a battery and charges an attached pack at nominal 270 mA. |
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
- **Power and interlock**　BQ24074 separates system load from charging. Hardware suspends lower USB inputs. LM73100 adds reverse blocking, soft start and hardware undervoltage shutdown. Typical local start / stop thresholds are 3.46 / 3.15 V. The mandatory shutter exposes either all J1 ports or only root J5.
- **Synchronous Acquisition & Fail-Safe Link**: Root drives hardware `CLK` and `START` down the chain through `Ioff`-isolated buffers (`U8`, `U3`). Cold-start `ARM`/`READY` control frames use bounded, timeout + CRC-16 sliding-window resynchronization to discard power-on UART glitches, while streaming `SAMPLE` frames enforce strict fixed-length, sequence, configuration, and CRC checks at every hop.

## Quick Start

### 1. Fabricate & Assemble

1. Extract the [First-Article Bundle](https://github.com/vexpaer/cheapBCI/releases/download/v2.3.1/cheapBCI-v2.3.1-JLC.zip) and verify `sha256sum -c CHECKSUMS.sha256`.
2. **PCB**: Upload only [Gerber.zip](manufacturing/Gerber.zip) (4-layer, 1.6 mm, green/white, **ENIG finish recommended**, request **≥5 mm factory edge rails** for standard SMT).
3. **Top-Side SMT**: Upload [BOM.csv](manufacturing/BOM.csv) and [CPL.csv](manufacturing/CPL.csv) (111 top-side references). Check the fab 3D preview against [Assembly.pdf](manufacturing/Assembly.pdf)—confirm **`U2` renders as the 15.4 mm MINI-1U module** (not a bare QFN), verify `J1`/`J5` alignment, and **confirm/touch-up all four `J5` plated USB-C shell slots** before plugging in a cable.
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

The 2027-01-02 [catalog snapshot](manufacturing/Cost.csv) lists 40 board SKUs at US$48.18 per board before fees. ERC, DRC, CAM rebuild and firmware build passed. [Bench validation](docs/validation.md) is pending.
