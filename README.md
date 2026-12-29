# cheapBCI v1.0 — Open-Source Modular 8–64 Channel ESP32-S3 + ADS1299 Stackable BCI

**开源、低成本、嘉立创可直接下单制造的乐高式可堆叠 8–64 通道 EEG/EMG/EOG 脑机接口系统。**

`cheapBCI` 由 **1 块主控底板 (`cheapBCI-Base`)** 与 **1~8 块完全相同的 8 通道堆叠采集板 (`cheapBCI-AFE8`)** 组成：
- **零跳线、零拨码开关**：通过硬件片选移位总线（`CS0..CS7` 每层左移 1 脚）与仅 Layer 1 接通的 `/DRDY` 总线，像拼乐高一样直接垂直叠加 1~8 层，固件上电自动识别通道数（8 / 16 / 24 / … / 64 通道）。
- **原生无线 + 高速有线**：采用 **ESP32-S3-WROOM-1-N16R8**（双核 240 MHz、16 MB Flash、8 MB Octal PSRAM），原生支持 **BLE 5.0 (2M PHY, 247B MTU)**、**Wi-Fi 2.4 GHz UDP（64 通道无压力）** 与 **原生 USB-C**，彻底摆脱老式 STM32 + 外挂串口蓝牙模块带宽瓶颈。
- **低噪声 4 层模拟架构**：底板双电源轨独立供电（`TLV75733` 1 A 3.3 V 数字 LDO + `MT3608` 屏蔽电感升压 5.52 V → Pi 滤波 → `ME6211C50` 5.0 V 低噪声模拟 LDO），单点星型地桥接（`R12`），全系统共享单一 `2.048 MHz ±10 ppm` 主时钟经 `SN74LVC244` 缓冲分发实现跨 8 层 ±1 ns 同步采样；单主 RLD 负反馈 + `OPA333` 有源屏蔽驱动；每通道内置 `4.7 kΩ + 100 pF C0G` 抗混叠与 2.4 GHz RF 滤波。
- **嘉立创友好**：全部 LCSC 编号均为真实在售型号，底板单面贴片可走**经济型 SMT**，已生成完整 Gerber / 钻孔 / BOM / 旋转角校正 CPL 文件包。

> ⚠️ **人体安全警告**：进行人体脑电采集时，**必须拔掉未隔离的 USB-C 线、仅使用 1S 锂电池供电并通过 BLE/Wi-Fi 无线传输**（或使用 ≥ 2.5 kV 医疗级 USB 隔离器）。详见 [嘉立创下单与安全指南](docs/JLCPCB_ORDER_GUIDE.md)。

---

## Gerber 制造文件预览 (Rendered via `gerbv`)

| `cheapBCI-Base` Top (88 × 46 mm, 1-sided PCBA) | `cheapBCI-AFE8` Top (60 × 46 mm, 8-ch Lego Stack) |
|---|---|
| ![cheapBCI-Base Top](docs/renders/cheapBCI-Base_top_gerber.png) | ![cheapBCI-AFE8 Top](docs/renders/cheapBCI-AFE8_top_gerber.png) |

| `cheapBCI-Base` Split Inner Planes (`In1.Cu` GND + `In2.Cu` PWR) | `cheapBCI-AFE8` Bottom (Split Shield + `J3`/`J5` Stacking Headers) |
|---|---|
| ![cheapBCI-Base Inner](docs/renders/cheapBCI-Base_inner_planes.png) | ![cheapBCI-AFE8 Bot](docs/renders/cheapBCI-AFE8_bot_gerber.png) |

---

## 验证测试总览 (All Checks Automated & Passing 100%)

一键复现全部验证：`./scripts/verify_all.sh`

| 验证维度 | 工具 / 测试套件 | 结果 |
|---|---|---|
| **KiCad 7 原理图–PCB 网表一致性** | `kicad-cli sch export netlist` vs `pcbnew` (`verify_hardware.py`) | **100.0% 精确一致**（Base 247 脚 + AFE8 204 脚，0 差异） |
| **KiCad 7 原生 DRC** | `pcbnew.WriteDRCReport()` (`verify_hardware.py`) | **Base: 0 错误 / 0 未连接**；**AFE8: 0 错误 / 0 未连接** |
| **数据手册与安全规则审计** | `verify_hardware.py` | ADS1299 64 脚（含 VCAP1=100 µF、Pin64=NC）、ESP32-S3 天线净空区 4 层无铜、USB-C 双 5.1 kΩ、ME6211 关断联锁、单点星型地 **全部 PASS** |
| **3D 乐高对位 & 8 层片选移位图仿真** | `verify_hardware.py` | 4 个 M2.5 孔与 `J_ANA`/`J_DIG` **0.000 mm** 对位、7.0 mm 铜柱 Z 轴间隙 0.70 mm、`CS0..CS7` 唯一映射 Layer 1..8、Layer 9 自动上拉安全、`/DRDY` 仅 Layer 1 驱动 **全部 PASS** |
| **5 项 SPICE 电路仿真** | `ngspice-42` (`tests/hardware/run_spice_sims.py`) | EEG 滤波（2.4 GHz 抑制 -88.5 dB）、RLD 环路（故障电流 49.5 µA ≤ 50 µA，相位裕度 90.8°）、OPA333 驱动（0% 过冲）、MT3608+Pi 滤波（5.52 V，1.2 MHz 抑制 -64.8 dB）、AO3401A 无缝切换 **5/5 PASS** |
| **JLCPCB 制造文件审计 & 目检** | `verify_hardware.py` + `gerbv` | 双板 14 文件 Gerber ZIP（独立 PTH/NPTH 钻孔）、BOM/CPL 1:1 匹配、坐标/旋转角合法 **全部 PASS** |
| **C 固件 + 8 层虚拟硬件仿真测试** | `gcc -Wall -Wextra -Werror -fsanitize=address,undefined` | 0/1/2/4/8 层自动探测、单主 RLD 寄存器校验、64 通道 24-bit 符号扩展与阻抗模式、208 B CRC16 帧与 OpenBCI 33 B 兼容 **全部 PASS** |
| **Python 上位机跨语言二进制集成测试** | `tests/software/test_receiver.py` | C 编码黄金二进制帧 → Python 解码 100% 一致、分片流同步与坏包丢弃、6 nA 阻抗估算（扣除 4.7 kΩ） **全部 PASS** |

---

## 目录结构

```text
cheapBCI/
├── docs/
│   ├── ARCHITECTURE.md           # 系统架构、引脚定义、4 层堆叠与全部 LCSC 物料清单
│   ├── JLCPCB_ORDER_GUIDE.md     # 嘉立创/JLCPCB 下单、3D 预览核对、机械装配与安全指南
│   └── renders/                  # gerbv 渲染的顶层/底层/内电层 Gerber 预览图
├── hardware/
│   ├── lib/cheapBCI.kicad_sym    # 自包含 KiCad 7 原理图符号库 (35 个器件)
│   ├── cheapBCI-Base/            # 底板 KiCad 7 工程 (.kicad_pro/.kicad_sch/.kicad_pcb)
│   ├── cheapBCI-AFE8/            # 8 通道堆叠板 KiCad 7 工程 (.kicad_pro/.kicad_sch/.kicad_pcb)
│   └── scripts/                  # 全可复现原理图/PCB/JLCPCB 生成脚本
├── manufacturing/
│   ├── cheapBCI-Base/            # 可直接上传嘉立创的 Gerber ZIP + BOM + CPL
│   └── cheapBCI-AFE8/            # 可直接上传嘉立创的 Gerber ZIP + 双面/单面经济型 BOM + CPL
├── firmware/                     # ESP-IDF v5.x ESP32-S3 固件 + 主机端 C 虚拟硬件测试套件
│   ├── components/ads1299_stack/ # 硬件无关 1..8 层 ADS1299 驱动 + 64 通道 CRC16 / OpenBCI 协议
│   ├── main/main.c               # 双核 FreeRTOS 采集 (Core 1) + 传输/命令解析 (Core 0)
│   └── tests/                    # gcc ASan/UBSan 8 层虚拟 SPI 总线仿真单元测试
├── software/
│   └── cheapbci_receiver.py      # Python 接收解码器、阻抗估算、CSV 录制与 LSL (pylsl) 桥接
├── tests/
│   ├── hardware/                 # ngspice 仿真脚本、硬件/DRC/堆叠/Gerber 全量审计脚本与报告
│   └── software/                 # Python 跨语言二进制协议与流式解析测试
└── scripts/
    └── verify_all.sh             # 一键运行全部 SPICE + 硬件 + C 固件 + Python 回归测试
```

---

## 快速开始

### 1. 直接去嘉立创下单打板
阅读 [docs/JLCPCB_ORDER_GUIDE.md](docs/JLCPCB_ORDER_GUIDE.md)，直接上传 `manufacturing/cheapBCI-Base/` 与 `manufacturing/cheapBCI-AFE8/` 中的 ZIP、BOM 和 CPL 即可。

### 2. 编译与烧录 ESP32-S3 固件 (ESP-IDF v5.x)
```bash
cd firmware
idf.py set-target esp32s3
idf.py build
idf.py -p /dev/ttyACM0 flash monitor
```

### 3. 上位机接收 EEG 数据（支持 8~64 通道与 LSL）
```bash
# USB-C 串口采集并保存 CSV（或加 --lsl 推送至 LabStreamingLayer）
python3 software/cheapbci_receiver.py --serial /dev/ttyACM0 --csv session.csv

# 或通过 Wi-Fi UDP 无线接收（人体实验推荐：仅电池供电！）
python3 software/cheapbci_receiver.py --udp-port 12345 --lsl
```

### 4. 一键运行全部自动化验证
```bash
./scripts/verify_all.sh
```
