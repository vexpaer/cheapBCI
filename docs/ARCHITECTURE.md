# cheapBCI System Architecture (v1.0)

> Open-source, low-cost, JLCPCB-manufacturable modular 8–64 channel EEG/EMG/EOG Brain-Computer Interface built around **ESP32-S3** and **Lego-style identical stackable ADS1299 acquisition layers**.

---

## 1. Design Goals & Key Upgrades Over Reference (`RT-BCI V1.5`)

| Aspect | Reference `RT-BCI V1.5` | `cheapBCI v1.0` |
|---|---|---|
| **MCU & Wireless** | STM32F103C8T6 + external BLE module (UART bottleneck) | **ESP32-S3-WROOM-1-N16R8** (Dual-core 240 MHz, native USB-C, BLE 5.0 + Wi-Fi 2.4 GHz UDP for 64ch) |
| **Scalability** | 1 fixed mainboard + limited daisy expansion with manual solder IDs | **1 Baseboard + 1 to 8 identical `cheapBCI-AFE8` Lego boards (8–64 ch)**, zero jumpers/DIP switches |
| **Slot Addressing** | Manual GPIO ID pull-ups + shared daisy-chain SPI | **Hardware CS Pin-Shift Bus (`CS0..CS7`)** + **Layer-1-Only DRDY** — 100% identical AFE8 boards |
| **Power Architecture** | 250 mA LP5907-3.3 feeding boost (insufficient for ESP32 + 64ch) | Split rails: `TLV75733` (**1 A** 3.3 V digital) + `MT3608` (5.52 V shielded boost) → `ME6211C50` (5.0 V 70 dB PSRR analog) |
| **USB-C Compliance** | Floating CC1/CC2 (fails USB-C to USB-C cables) | Dedicated `5.1 kΩ` pull-downs on both `CC1` & `CC2` + `USBLC6-2SC6` ESD |
| **ADS1299 VCAP1 Bug** | Mislabeled `100uF/0402` (impossible) | Genuine **100 µF 6.3 V Case-B Tantalum** (`TAJB107K006RNJ`, `C16133`) |
| **RF / EMI Input Filtering** | `0 Ω` + unpopulated filter caps | Populated **4.7 kΩ + 100 pF C0G** anti-alias & 2.4 GHz RF filter on every channel + REF |
| **Power Switch Safety** | Direct battery current through tiny switch | Edge-actuated **C&K `JS102011SAQN`** driving microamp regulator `EN` pins (`AVDD` + `3V3` cleanly gated OFF) |
| **RF Antenna Isolation** | Mixed near analog | **28 mm right-side RF terrace** on Baseboard (`88 × 46 mm` vs `60 × 46 mm` AFE8 stack) keeps ESP32-S3 antenna on the `+X` edge (`X = 81.75..88.0 mm`) in 100% open air > 80 mm from electrodes |

---

## 2. Mechanical Stackup & "Lego" Geometry

### 2.1 PCB Outlines & 4-Layer Stackup
- **Fabrication Spec (JLCPCB)**: 4-layer FR-4, **1.6 mm** thickness, **JLC04161H-7628** stackup, 1 oz outer copper / 0.5 oz inner copper, ENIG or Lead-Free HASL, minimum trace/clearance **0.15 mm (6 mil)**, minimum via **0.30 mm drill / 0.60 mm diameter**.
- **Layer Assignment**:
  - `F.Cu` (L1): Primary components & short local signal routing
  - `In1.Cu` (L2): Solid split ground reference planes (**`AGND`** on left analog zone, **`DGND`** on right digital zone; bridged at ONE star point `R12` on `cheapBCI-Base` only)
  - `In2.Cu` (L3): Power pours (**`AVDD_5V`** analog zone, **`3V3_DIG`** digital zone) + minimal shielded digital routing
  - `B.Cu` (L4): Secondary routing + split `AGND`/`DGND` ground shielding pours; on `cheapBCI-AFE8`, holds only the 2 bottom male stacking headers (`J3`, `J5`); on `cheapBCI-Base`, **0 components** (eligible for JLCPCB 1-sided Economic PCBA!)

### 2.2 Coordinate System & Mating Alignment (0.000 mm Offset)
Origin `(0, 0)` is the top-left corner of the PCB outline (`+X` right, `+Y` down):

| Feature | `cheapBCI-Base8` (**Option B**, `118.0 × 46.0 mm`) | `cheapBCI-Base` (Option A, `88.0 × 46.0 mm`) | `cheapBCI-AFE8` (`60.0 × 46.0 mm`) |
|---|---|---|---|
| On-Board Channels | **8 ch (`U9` ADS1299, `CS0` + `DRDY_L1`) — 0-stack standalone!** | 0 ch (decoupled MCU/power base) | 8 ch (`U1` ADS1299) |
| Stack Expansion | **+ 0 to 7× `cheapBCI-AFE8` = 8–64 ch** (`J4` outputs shifted `CS1..CS7`, `Pin12=NC`) | + 1 to 8× `cheapBCI-AFE8` = 8–64 ch (`J4` outputs `CS0..CS7`, `Pin12=DRDY_L1`) | Stackable identically up to 8 layers |
| Stack Footprint Overlap | `X ∈ [0.0, 60.0], Y ∈ [0.0, 46.0]` | `X ∈ [0.0, 60.0], Y ∈ [0.0, 46.0]` | `X ∈ [0.0, 60.0], Y ∈ [0.0, 46.0]` |
| Exposed Terrace & RF Keepout | `X ∈ [60.0, 118.0]` (Antenna keepout `X ∈ [111.5, 118.0]`, > 111 mm from electrodes) | `X ∈ [60.0, 88.0]` (Antenna keepout `X ∈ [81.5, 88.0]`) | *(Open air — zero overhang)* |
| Mounting Holes `H1..H4` (M2.5 NPTH Ø2.7 mm) | `(4,4), (56,4), (4,42), (56,42)` | `(4,4), (56,4), (4,42), (56,42)` | `(4,4), (56,4), (4,42), (56,42)` |
| Analog Top Socket `J_ANA_TOP` (`2×6`, 2.0 mm SMD Female) | `F.Cu` @ `(13.0, 23.0)`, rot `0°` *(DNP for pure 8ch)* | `F.Cu` @ `(13.0, 23.0)`, rot `0°` | `F.Cu` @ `(13.0, 23.0)`, rot `0°` |
| Analog Bottom Header `J_ANA_BOT` (`2×6`, 2.0 mm SMD Male) | *(None — 1-sided PCBA!)* | *(None — 1-sided PCBA!)* | `B.Cu` (flipped) @ `(13.0, 23.0)`, rot `0°` |
| Digital Top Socket `J_DIG_TOP` (`2×10`, 2.0 mm SMD Female) | `F.Cu` @ `(52.0, 23.0)`, rot `0°` *(DNP for pure 8ch)* | `F.Cu` @ `(52.0, 23.0)`, rot `0°` | `F.Cu` @ `(52.0, 23.0)`, rot `0°` |
| Digital Bottom Header `J_DIG_BOT` (`2×10`, 2.0 mm SMD Male) | *(None — 1-sided PCBA!)* | *(None — 1-sided PCBA!)* | `B.Cu` (flipped) @ `(52.0, 23.0)`, rot `0°` |
| Electrode Header `J_ELEC` (`1×12`, 2.54 mm R/A THT) | `F.Cu` @ `(2.0, 36.97)`, rot `180°` (pins exit `-X`) | *(None)* | `F.Cu` @ `(2.0, 36.97)`, rot `180°` (pins exit `-X`) |

### 2.3 Z-Axis Mated Height & Standoff Selection
- Top Female Sockets (`KH-2FH-2X10P-H4.3-SMT` `C2938449` & `HC-PM200-4.3H-2x6PS` `C22373874`): insulator height **`4.3 mm`**.
- Bottom Male Pin Headers (`X4621WVS-2x10I-C40D64` `C917615` & `X4621WVS-2x06I-C40D64` `C917611`): insulator height **`2.0 mm`**, mating pin length **`4.0 mm`**.
- **Recommended Standoffs**: Standard **M2.5 × 7.0 mm** Nylon (or Brass) Male-Female hex standoffs (`4 pcs` per layer):
  - Inter-housing clearance: `7.0 - (4.3 + 2.0) = 0.70 mm` (zero compressive stress on SMD pads).
  - Contact engagement wipe: `4.0 - 0.7 = 3.30 mm` inside the `4.3 mm` socket (`1.0 mm` bottom clearance).
  - Standalone 8-channel (`cheapBCI-Base8` alone, 0 layers stacked): total height **`~5.0 mm`**!
  - Total 64-channel height: `Base8 + 7× AFE8 = 8 × 1.6 + 7 × 7.0 = 61.8 mm` (`Base + 8× AFE8 = 70.4 mm`).
- **Poka-Yoke Reverse Insertion Prevention**: `J_ANA` is `2×6` at `X = 13.0 mm` while `J_DIG` is `2×10` at `X = 52.0 mm` — physically impossible to mate rotated 180°.

---

## 3. Inter-Board Bus Pinouts & Hardware Auto-Addressing

### 3.1 Analog Stacking Bus `J_ANA` (`2×6`, 2.00 mm SMD)
Every high-impedance analog line is guarded by adjacent `AGND` pins. Identical pass-through on every AFE8 layer (`J_ANA_BOT.Pin[k] ↔ J_ANA_TOP.Pin[k]`):

| Odd Pin (`+X`) | Net | Even Pin (`-X`) | Net |
|---:|---|---:|---|
| 1 | `AVDD_5V` | 2 | `AVDD_5V` |
| 3 | `AGND` | 4 | `AGND` |
| 5 | `REF_BUS` | 6 | `AGND` |
| 7 | `BIAS_INV` | 8 | `AGND` |
| 9 | `BIAS_OUT` | 10 | `BIAS_DRV` |
| 11 | `SHD_DRV` | 12 | `AGND` |

- **Shared Single RLD / BIAS Topology**: Only `cheapBCI-Base` populates `R_BIAS_FB (1 MΩ)` || `C_BIAS_FB (1.5 nF)` between `BIAS_INV` and `BIAS_OUT`, `R_BIAS_LIM (100 kΩ)` to `BIAS_DRV`, and the `OPA333` (`C30878`) unity-gain shield driver (`1 kΩ` output isolation resistor to `SHD_DRV`). At boot, firmware enables the internal bias amplifier (`CONFIG3.PD_BIAS=1`, `BIASREF_INT=1`) **ONLY on Layer 1 (`CS0`)** and powers it down (`PD_BIAS=0`) on Layers 2–8, while optional electrode bias sensing (`BIAS_SENSP/N`) can contribute across all layers via `BIAS_INV`.

### 3.2 Digital Stacking Bus `J_DIG` (`2×10`, 2.00 mm SMD) — CS Pin-Shift & Layer-1 DRDY

| Odd Pin (`+X`) | Baseboard `J_DIG_TOP` | AFE8 `J_DIG_BOT` (In) | AFE8 Internal Routing | AFE8 `J_DIG_TOP` (Out to Next Layer) |
|---:|---|---|---|---|
| 1 | `3V3_DIG` | `3V3_DIG` | Pass-through + local decoupling | `3V3_DIG` |
| 2 | `3V3_DIG` | `3V3_DIG` | Pass-through | `3V3_DIG` |
| 3 | `DGND` | `DGND` | `In1.Cu` DGND plane | `DGND` |
| 4 | `CLK_2M` | `CLK_2M` | To `U1.CLK` (Pin 37) + Pass-through | `CLK_2M` |
| 5 | `DGND` | `DGND` | `In1.Cu` DGND plane | `DGND` |
| 6 | `SCLK` | `SCLK` | To `U1.SCLK` (Pin 40) + Pass-through | `SCLK` |
| 7 | `MOSI` | `MOSI` | To `U1.DIN` (Pin 34) + Pass-through | `MOSI` |
| 8 | `MISO` | `MISO` | `U1.DOUT` (Pin 43) via `33 Ω` + Pass-through | `MISO` |
| 9 | `START` | `START` | To `U1.START` (Pin 38) + Pass-through | `START` |
| 10 | `RESET_N` | `RESET_N` | To `U1.~RESET` (Pin 36) + Pass-through | `RESET_N` |
| 11 | `DGND` | `DGND` | `In1.Cu` DGND plane | `DGND` |
| 12 | `DRDY_L1` | `DRDY_LOCAL` | Driven by `U1.~DRDY` (Pin 47) | **NC** *(Prevents Layer 2–8 contention!)* |
| 13 | `CS0` | `CS_LOCAL` | To `U1.~CS` (Pin 39) + `10 kΩ` pull-up | `CS_SHIFT_0` *(from BOT Pin 14)* |
| 14 | `CS1` | `CS_SHIFT_0` | **Shift `-1`** → `TOP Pin 13` | `CS_SHIFT_1` *(from BOT Pin 15)* |
| 15 | `CS2` | `CS_SHIFT_1` | **Shift `-1`** → `TOP Pin 14` | `CS_SHIFT_2` *(from BOT Pin 16)* |
| 16 | `CS3` | `CS_SHIFT_2` | **Shift `-1`** → `TOP Pin 15` | `CS_SHIFT_3` *(from BOT Pin 17)* |
| 17 | `CS4` | `CS_SHIFT_3` | **Shift `-1`** → `TOP Pin 16` | `CS_SHIFT_4` *(from BOT Pin 18)* |
| 18 | `CS5` | `CS_SHIFT_4` | **Shift `-1`** → `TOP Pin 17` | `CS_SHIFT_5` *(from BOT Pin 19)* |
| 19 | `CS6` | `CS_SHIFT_5` | **Shift `-1`** → `TOP Pin 18` | `CS_SHIFT_6` *(from BOT Pin 20)* |
| 20 | `CS7` | `CS_SHIFT_6` | **Shift `-1`** → `TOP Pin 19` | `CS_HIGH` *(`10 kΩ` pull-up to `3V3_DIG`)* |

**Result**: Baseboard `CS[k]` (`k = 0..7`) uniquely selects Layer `k+1`. At boot, firmware probes `CS0..CS7` by reading ADS1299 register `ID (0x00)` (expected lower nibble / device bits `0x3E` / `(id & 0x1F) == 0x1E`), automatically enumerating 1 to 8 installed layers (`8..64` channels) with zero user configuration.

### 3.3 Electrode Interface `J_ELEC` (`1×12`, 2.54 mm Right-Angle)
100% pin-compatible with `RT-BCI` 12-pin harnesses and standard 2.54 mm EEG touch-proof breakout leads:
`1: AGND | 2: REF | 3: CH1 | 4: CH2 | 5: CH3 | 6: CH4 | 7: CH5 | 8: CH6 | 9: CH7 | 10: CH8 | 11: BIAS_DRV | 12: SHD_DRV`

---

## 4. ESP32-S3-WROOM-1-N16R8 GPIO Map

Strictly avoids strapping pins (`GPIO0` boot-button only; `GPIO3, 45, 46` unused) and Octal PSRAM pins (`GPIO35–37` unused):

| Signal | GPIO | WROOM Pin | Direction | Subsystem |
|---|---:|---:|---|---|
| `VBAT_ADC` | `GPIO1` | 39 | Analog In | `ADC1_CH0` (100k/100k divider, Wi-Fi compatible) |
| `CS0..CS3` | `GPIO4..7` | 4..7 | Out | Slots 0–3 (Ch 1–32) |
| `CS4..CS7` | `GPIO15..18` | 8..11 | Out | Slots 4–7 (Ch 33–64) |
| `DRDY_L1` | `GPIO10` | 18 | In (IRQ) | Layer 1 ADS1299 `/DRDY` falling-edge trigger |
| `ESP_MOSI` | `GPIO11` | 19 | Out | FSPI MOSI → `SN74LVC244` → `33 Ω` → `MOSI` |
| `ESP_SCLK` | `GPIO12` | 20 | Out | FSPI SCLK → `SN74LVC244` → `33 Ω` → `SCLK` |
| `MISO` | `GPIO13` | 21 | In | FSPI MISO ← `J_DIG.Pin8` |
| `ESP_START` | `GPIO14` | 22 | Out | Sync START → `SN74LVC244` → `33 Ω` → `START` |
| `ESP_RESET_N` | `GPIO21` | 23 | Out | Hardware Reset → `SN74LVC244` → `33 Ω` → `RESET_N` |
| `USB_DN` / `USB_DP` | `GPIO19` / `20` | 13 / 14 | I/O | Native USB-C via `USBLC6-2SC6` ESD |
| `LED_STAT` | `GPIO48` | 25 | Out | Blue status LED (active HIGH via `1 kΩ`) |
| `BOOT_BTN` | `GPIO0` | 27 | In | Tactile switch `SW_BOOT` to `DGND` |

---

## 5. Power & Bandwidth Budget (1 to 8 Layers)

### 5.1 Current & Thermal Budget
- **Analog Rail (`AVDD_5V`, `ME6211C50M5G-N`, 500 mA max)**:
  - Each ADS1299 draws `~7.2 mA` typ (`10 mA` max) on `AVDD = 5.0 V`.
  - 8 layers (64 ch) = `58 mA` typ (`80 mA` max) + `OPA333` (`0.02 mA`) → **< 16% of 500 mA rating**.
  - LDO dissipation: `(5.52 V - 5.00 V) × 80 mA = 41.6 mW` (ΔT < 10 °C — cool and ultra-quiet!).
  - `MT3608` input current from 3.7 V LiPo at 85% efficiency: `5.52 V × 80 mA / (3.7 V × 0.85) ≈ 140 mA`.
- **Digital Rail (`3V3_DIG`, `TLV75733PDBVR`, 1000 mA max)**:
  - ESP32-S3 active BLE: `~95 mA` avg (`~180 mA` TX bursts); active Wi-Fi UDP: `~140 mA` avg (`~355 mA` TX peak).
  - 8× ADS1299 `DVDD` (`~1.5 mA` each) + `1553H` osc (`10 mA`) + `SN74LVC244` (`5 mA`) + LEDs (`5 mA`) = `~32 mA`.
  - Worst-case peak total = `~390 mA` (**< 39% of 1000 mA LDO rating**, ample headroom for `22 µF` transient bulk).
- **Battery Runtime (1000 mAh 1S LiPo)**:
  - 8 ch (BLE): `~145 mA` → **~6.8 hours**
  - 64 ch (Wi-Fi UDP): `~320 mA` → **~3.1 hours**

### 5.2 SPI & Wireless Telemetry Bandwidth
- **SPI Bus (`8 MHz` SCLK)**: 27 bytes/chip → `~35 µs`/layer → **280 µs total for 8 layers (64 ch)** (7% bus load at 250 SPS, 14% at 500 SPS, 28% at 1000 SPS).
- **Wireless Transport**:
  - **BLE 5.0 GATT Notification (247-byte MTU)**: sustains `~35–60 KB/s` → effortless for **8–16 ch @ 250–500 SPS** (`12 KB/s` for 16ch@250SPS) and **32 ch @ 250 SPS** (`24 KB/s`).
  - **Wi-Fi 2.4 GHz UDP / Native USB-C CDC**: sustains `> 500 KB/s` → effortless for **64 ch @ 250 / 500 / 1000 SPS** (`~200 KB/s` at 64ch@1000SPS with framed headers + CRC16).

---

## 6. Verified JLCPCB / LCSC Master BOM Summary

Every part below has a verified JLCPCB/LCSC part number and exact KiCad 7 footprint:

| Component | Value / MPN | Package / Footprint | LCSC # | Board |
|---|---|---|---|---|
| 8ch 24-bit EEG AFE | `ADS1299IPAGR` | `Package_QFP:TQFP-64_10x10mm_P0.5mm` | `C476817` | AFE8 |
| MCU + BLE/Wi-Fi | `ESP32-S3-WROOM-1-N16R8` | `RF_Module:ESP32-S3-WROOM-1` | `C2913202` | Base |
| Octal Bus Buffer | `SN74LVC244APWR` | `Package_SO:TSSOP-20_4.4x6.5mm_P0.65mm` | `C7668` | Base |
| Zero-Drift Shield Op-Amp | `OPA333AIDBVR` | `Package_TO_SOT_SMD:SOT-23-5` | `C30878` | Base |
| 1 A 3.3 V Digital LDO | `TLV75733PDBVR` | `Package_TO_SOT_SMD:SOT-23-5` | `C485517` | Base |
| 5.0 V Low-Noise Analog LDO | `ME6211C50M5G-N` | `Package_TO_SOT_SMD:SOT-23-5` | `C236670` | Base |
| 1.2 MHz Step-Up Boost | `MT3608` | `Package_TO_SOT_SMD:SOT-23-6` | `C84817` | Base |
| 10 µH Shielded Power Inductor | `MWSA0503S-100MT` | `Inductor_SMD:L_Sunlord_MWSA0503S` | `C408412` | Base |
| 1 A LiPo Charger | `TP4056` | `Package_SO:SOIC-8-1EP_3.9x4.9mm_P1.27mm_EP2.29x3mm` | `C382139` | Base |
| Power-Path P-MOSFET | `AO3401A` | `Package_TO_SOT_SMD:SOT-23` | `C15127` | Base |
| Schottky Diode (3 A 40 V) | `SS34` | `Diode_SMD:D_SMA` | `C8678` | Base |
| USB ESD Protection | `USBLC6-2SC6` | `Package_TO_SOT_SMD:SOT-23-6` | `C7519` | Base |
| USB-C Receptacle (16P) | `TYPE-C-31-M-12` | `Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12` | `C165948` | Base |
| 2.048 MHz ±10 ppm Osc | `1553H-2.048JWVDTS` | `Oscillator:Oscillator_SMD_EuroQuartz_XO53-4Pin_5.0x3.2mm` | `C51822813` | Base |
| Battery Header (JST-PH 2P) | `S2B-PH-SM4-TB(LF)(SN)` | `Connector_JST:JST_PH_S2B-PH-SM4-TB_1x02-1MP_P2.00mm_Horizontal` | `C295747` | Base |
| Edge Power Slide Switch | `JS102011SAQN` | `Button_Switch_SMD:SW_SPDT_CK_JS102011SAQN` | `C221660` | Base |
| Tactile Switches (RST/BOOT) | `B3U-1000P` | `Button_Switch_SMD:SW_SPST_B3U-1000P` | `C231329` | Base |
| Ferrite Bead (600 Ω @ 100 MHz) | `GZ1608D601TF` | `Inductor_SMD:L_0603_1608Metric` | `C1002` | Base |
| Stacking Female `2×10` (H=4.3) | `KH-2FH-2X10P-H4.3-SMT` | `Connector_PinSocket_2.00mm:PinSocket_2x10_P2.00mm_Vertical_SMD` | `C2938449` | Base + AFE8 |
| Stacking Male `2×10` (H=2+4) | `X4621WVS-2x10I-C40D64` | `Connector_PinHeader_2.00mm:PinHeader_2x10_P2.00mm_Vertical_SMD` | `C917615` | AFE8 |
| Stacking Female `2×6` (H=4.3) | `HC-PM200-4.3H-2x6PS` | `Connector_PinSocket_2.00mm:PinSocket_2x06_P2.00mm_Vertical_SMD` | `C22373874` | Base + AFE8 |
| Stacking Male `2×6` (H=2+4) | `X4621WVS-2x06I-C40D64` | `Connector_PinHeader_2.00mm:PinHeader_2x06_P2.00mm_Vertical_SMD` | `C917611` | AFE8 |
| Electrode Header `1×12` R/A | `2.54-1*12P R/A` | `Connector_PinHeader_2.54mm:PinHeader_1x12_P2.54mm_Horizontal` | `C725243` | AFE8 |
| VCAP1 Tantalum 100 µF 6.3 V | `TAJB107K006RNJ` | `Capacitor_Tantalum_SMD:CP_EIA-3528-21_Kemet-B` | `C16133` | AFE8 |
| Passives (MLCC & Thick Film) | 0402 / 0805 Basic | `C_0402/C_0805/R_0402` | `C1525, C52923, C1546, C424827, C15850, C45783, C17168, C25105, C11702, C25879, C25900, C25905, C25744, C4142, C25741, C26087` | Both |
| Status LEDs (R/G/B) | `KT-0603R`, `19-217/GHC`, `19-217/BHC` | `LED_SMD:LED_0603_1608Metric` | `C2286, C72043, C72041` | Base |
