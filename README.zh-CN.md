<div align="center">

# cheapBCI v2.3.1

**可堆叠 8–64 通道、24 位同步生物电采集台架系统**

[English](README.md) | **中文**

[下载首件交付包](https://github.com/vexpaer/cheapBCI/releases/download/v2.3.1/cheapBCI-v2.3.1-JLC.zip) · [SHA-256](https://github.com/vexpaer/cheapBCI/releases/download/v2.3.1/cheapBCI-v2.3.1-JLC.zip.sha256) · [下单、装配与烧录](manufacturing/ORDER.zh-CN.md) · [设计依据](docs/design.md) · [协议与接口](docs/protocol.md) · [验证记录](docs/validation.md)

**工程预发布，仅限浮地模拟器，禁止接人体。** 无电池可用根板 USB-C 冷启动。选 5 V、至少 1.5 A 的数据口。低电量可能无法冷启动，先看[电源范围](docs/design.md)。已下单的 [v2.2](https://github.com/vexpaer/cheapBCI/tree/39ff49a1e4d57aff734c6f9e10e5e3688335525c) 使用原配文件，禁止混堆、混刷。

<br>

![一板、两板、四板和八板堆叠](docs/img/stack.jpg)

[单板 8 路](docs/img/n1.png) · [双板 16 路](docs/img/n2.png) · [四板 32 路](docs/img/n4.png) · [八板 64 路](docs/img/n8.png)

</div>

## 简介

单块板采用 **CBM24AD99Q** 模拟前端与 **ESP32-S3-MINI-1U** 无线模组，采集 8 路 24 位差分通道；最多可将 **8 块完全相同的单板**直接板对板堆叠，扩展为 **64 路同步采集系统**。每一层共用同一份 PCB、同一份 BOM 与同一份固件镜像，仅最上层（根板）开启无线发射，通过 **Wi-Fi UDP**、**ESP-NOW v2** 或小规模 **BLE** 向主机传输数据。

### 核心规格

| 项目 | 规格说明 |
|---|---|
| **通道规模** | 单板 8 路，支持 1–8 板堆叠（8–64 路），全栈共用同一份 PCB、BOM 与固件 |
| **模拟前端** | CBM24AD99Q（24 bit，250 / 500 / 1000 SPS，PGA 增益 1–24×，每板本地 TLV9061S 缓冲 `REF`，仅根板驱动 `BIAS`） |
| **主控与无线** | ESP32-S3-MINI-1U-N8（外接 2.4 GHz 天线）；支持 Wi-Fi UDP、ESP-NOW v2（24 Mbit/s）、BLE（≤500 ch·SPS） |
| **ESP-NOW 接收端** | 支持任意 ≥8 MB Flash、带原生 USB-C 的通用 ESP32-S3 开发板作 `bridge` 接收器（无需跳线或额外 AFE），亦兼容同款单板 |
| **板间互联** | 2×6 2.54 mm 板对板直插（`J3` 向下插 `J2`，第 12 位机械防反呆，相邻板水平转 180°），硬件 `CLK` / `START` + 4 Mbaud 逐跳串口 |
| **板卡与工艺** | 50 × 49 × 1.6 mm，四层 FR-4，111 个顶面 SMT 位号 + 3 个手焊通孔连接器（`J2`、`J3`、`J4`） |
| **供电与充电** | 根板 J4 直插带保护 1S 锂电池，JST PH 2.0 mm，1 正 2 负。USB-C 独立供电、烧录、调试，有电池时自动充电，标称 270 mA |
| **上位机工具** | Python 命令行与异步 API，支持实时波形、CSV、BDF+、LSL 输出、速率/丢帧测量与跨板相位校验 |

## 板卡与装配图

| 元件面 | 背面 |
|---|---|
| ![正面：J2 排母向上，J1 向左，J5 USB-C 向右](docs/img/top.png) | ![背面：J3 排针向下，J1 逐脚标识，J4 极性丝印](docs/img/back.png) |

| 单板斜视 | 三层爆炸装配 |
|---|---|
| ![单板斜视渲染](docs/img/iso.png) | ![相邻板转 180 度，排针、排母、四角绝缘柱](docs/img/exploded.png) |

渲染图由 [KiCad 板文件](hardware/cheapBCI.kicad_pcb) 与 [render.py](tools/render.py) 按器件标称尺寸直接生成。为清晰展示插接结构，图中省略了线束、天线、底座和滑板；[互锁打印件](manufacturing/Interlock-STL.zip) 内含绝缘底座、1–8 层滑板和 `J1` 线束尾套。

### 架构亮点

- **零板间线束堆叠**：上板 `J3` 朝下直插下板 `J2`，相邻板水平旋转 180°，四角配 12.00 mm M2 绝缘柱（层距 13.6 mm）；按立创商城 `C2897407` / `C124388` 实查规格，理论插深 5.04 mm、肩隙 0.96 mm，两端第 12 位去针封孔防反插。
- **电源与互锁**　根板 BQ24074 将负载和充电分开。下层 USB 输入由硬件置于挂起态，LM73100 提供反灌阻断、软启动及欠压关断，根板 LOCAL 典型启动 / 关断为 3.46 / 3.15 V。必装的整栈滑板只允许开放所有 J1 或根板 J5。
- **硬件同步与故障保护**：根板经带 `Ioff` 隔离特性的缓冲器（`U8`、`U3`）逐级分发 `CLK` 与 `START`。冷启动阶段的 `ARM`/`READY` 控制帧采用带超时、CRC-16 和 256 B 丢弃上限的滑窗重同步以吸收上电毛刺，进入采样流后逐跳严格校验定长、配置、序号与 CRC。

## 快速上手

### 1. 打样与装配

1. 解压[首件交付包](https://github.com/vexpaer/cheapBCI/releases/download/v2.3.1/cheapBCI-v2.3.1-JLC.zip)，在根目录执行 `sha256sum -c CHECKSUMS.sha256` 校验完整性。
2. **PCB**：仅上传 [Gerber.zip](manufacturing/Gerber.zip)（四层 1.6 mm、绿油白字、**强烈建议沉金（ENIG）**，嘉立创标准贴片请勾选由板厂自动加 **≥5 mm 工艺边**）。
3. **顶面贴片**：上传 [BOM.csv](manufacturing/BOM.csv) 与 [CPL.csv](manufacturing/CPL.csv)（共 111 个顶面位号）。付款前对照 [Assembly.pdf](manufacturing/Assembly.pdf) 核对 3D 预览：确认 **`U2` 为 15.4 mm 的 MINI-1U 模组**（非裸芯片 QFN）、复核 `J1`/`J5` 位置方向，并在**收货首次插 USB-C 线前检查并补焊 `J5` 四个金属化外壳槽**。
4. **手焊与打印件**：另购[通孔件](manufacturing/Manual.csv)与[整栈配件](manufacturing/Harness.csv)，并打印 [Interlock-STL.zip](manufacturing/Interlock-STL.zip) 中的底座、对应层数滑板和尾套。

### 2. 烧录与采数

按[下单、装配与烧录指南](manufacturing/ORDER.zh-CN.md)依次完成电源核查、互锁验收、逐块烧录与根板配置，所有板共用同一份 8 MB 合并镜像 [cheapBCI-S3.bin](dist/cheapBCI-S3.bin)。

首次建议先从单板 Wi-Fi 模式（250 SPS、内部短路）开始，验证内测波后再接入浮地模拟器：

```sh
python -m pip install -r software/requirements.txt
# 电脑连接台架热点 cheapBCI-LAB（口令：CB2-bench-only）
python software/cheapbci.py --wifi 192.168.4.1 --boards 1 --plot --csv bench.csv --bdf bench.bdf
```

若使用 ESP-NOW 进行 64 路满速采集，可将同一份 `cheapBCI-S3.bin` 刷入任意带原生 USB-C（≥8 MB Flash）的通用 ESP32-S3 开发板并设为 `bridge` 模式，直接通过 USB 串口收数：

```sh
python software/cheapbci.py --set COM8 --radio bridge
python software/measure.py --serial COM8 --boards 8 --sps 1000 --timeout 30 --seconds 600
```

原始帧解码、LSL 推流、BLE 限制与配置指令详见[协议与 Python 接口](docs/protocol.md)；[measure.py](software/measure.py) 用于统计速率、丢帧和带内噪声，[phase.py](software/phase.py) 用于同源输入下的跨板相位筛查。

## 成本与验证状态

2027-01-02 嘉立创国际站快照含 40 个板上料号，单板净料约 US$48.18。见[采购明细](manufacturing/Cost.csv)。ERC、DRC、生产文件重建和固件构建通过。未上电实测，详见[验收表](docs/validation.md)。
