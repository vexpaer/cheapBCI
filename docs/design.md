# cheapBCI v2.2 设计依据

[电路图](../manufacturing/schematic.pdf) · [PCB](../hardware/cheapBCI.kicad_pcb) · [装配与极性](../manufacturing/Assembly.pdf) · [连接表与时序](protocol.md) · [首件验证](validation.md)

## 设计取舍

每板同一块 CBM24AD99Q、ESP32-S3-MINI-1U-N8 和本地电源，8 路有符号 24 bit。根板在最上方。单板到八板共用 PCB、料表和镜像。只有根板开无线。相邻板经通孔 J3 / J2 直接连接，交替旋转后，输入座在左右两侧交错。通孔手焊件每板 3 个，SMT 仅元件面。

| 项目 | v2.0 | v2.1 | v2.2 |
|---|---:|---:|---:|
| 板框 mm | 46 × 42 | 50 × 49 | 50 × 49 |
| 面积 mm² | 1932 | 2450 | 2450 |
| SMT 位号 | 79 | 94 | 94 |
| J4 电池座成品孔径 | 0.75 mm | 0.75 mm | 0.88 mm（JST FR-4 建议 0.85–0.90 mm） |
| 充电电流（R50） | 100 mA（10 kΩ） | 100 mA（10 kΩ） | ~196 mA（5.1 kΩ，复用 C23186） |
| USB-C VBUS 距外壳槽 | — | 0.215 mm | 0.915 mm（全正面 0 过孔） |
| UART 冷启动同步 | 定长读取 | 定长读取 | 带超时/CRC-16/256 B 上限滑窗重同步 |
| ESP-NOW 接收器 | 独立同款板 | 独立同款板 | 支持通用 ≥8 MB ESP32-S3 开发板（亦兼容同款板） |

相对 v2.0，v2.1/v2.2 板面积增加 26.8%，取消了全部级间线束并加入原生 USB-C；v2.2 保持外形与机械互锁完全兼容，集中修复了打样前复核发现的 J4 孔径偏小、冷启动 UART 毛刺、J5 外壳槽邻近走线、CPL 绝对原点审计、慢充及接收板成本问题。成本最高的是 AFE，其次是射频模块及两颗电感。采购表列实际阶梯价。进一步替换电感应同时验证饱和电流、DCR、温升和带内噪声。

## 模拟与电源

- J1 八个输入及 R 各经 2 × 120 kΩ。R17、R18 后接 U7 TLV9061S，R38 以 100 Ω 隔开八个负输入的并联电容。每层接自己的模拟器参考线。板间无并联有源 REF，也不从相邻板给掉电的模拟输入送参考。B 经 2 × 499 kΩ 接 BIAS，只有根板线束配 B 触点。R21 / C1 为 1 MΩ 并联 1.5 nF 的反馈。串联电阻会带来热噪声，禁止把它当成患者隔离。
- U4 TPS63001 由 VBAT 产生 3.3 V。C18 输入，C19/C20 输出，R35/C21 滤除控制电源纹波。U5 TPS61040 配 L2、D1、C23/C24 和 R36/R37，名义 BOOST 为 5.717 V。U6 LP2985-50 配 C25/C26 产生 AV5。C10 是 100 µF 参考旁路，C12 是 VCAP1。必须在偏压下检查有效电容，测轻载到峰值的纹波和 LDO 压差。
- F.Cu 放器件、局部快速回路及输入扇出，In1 是连续 GND，In2 是连续 V33，B.Cu 放电池主干和部分数字线。B 面信号参考 V33，换层回流依赖邻近旁路。分区依靠位置和走线。两平面都没有人为切缝。
- [布线源](../tools/router.cpp) 先固定 U4/U5 热回路、反馈、VBAT、地焊盘、USB（含 VBUS）和局部时钟，再优先布模拟网，最后找一般数字线的可用路径。[检查程序](../tools/audit.py) 对层、长度、过孔、最小宽度、J4 孔径（0.88 mm）、R50（5.1 kΩ）、VBUS 全正面布线和指定地孔断言。[平面检查](../tools/return_paths.py) 读取实际填充多边形。

| 网络 | 已布线几何 | 目的 |
|---|---|---|
| U4 的 L1 / L2 | 各 1.79 mm，宽 0.32 mm，正面 | 缩短电感端到芯片的路径 |
| U5 的 SW / FB | 5.20 / 6.11 mm，宽 0.55 / 0.22 mm，正面 | 收紧高频节点，反馈从另一方向接入 |
| U4 裸焊盘及 U2 中心地 | 2 个侧孔，九焊盘铜网加 4 孔 | 直接回地并避免开孔吸锡 |
| VBAT | 背面主干 0.94 mm，至 U4 支路 0.62 mm、双过孔，最短焊盘引入段 0.34 mm | 主干承载下游，细段仅供本地 |
| VBUS | 全正面 0.33 mm，0 过孔，距 J5 四外壳槽 ≥0.915 mm | 便于安全补焊 J5 外壳固定脚 |
| VREF / BIASINV / SCLK | 2.41 / 4.05 / 11.92 mm | 减小高阻环路和高速边沿耦合 |

## USB、充电与互锁

![电池开关和根板 PH4 引脚](img/architecture.svg)

J5 两个 CC 分别用 5.1 kΩ 下拉。USB 2.0 D− / D+ 经 R46/R47 各 22 Ω 接 GPIO19/20，全程正面走线。仅用 5 V，未配置 PD。USB_N 和 USB_P 的支路合计分别 10.73 和 7.50 mm，不能用这个总数推算差分时延。未加独立 TVS，需防静电操作和 USB 电气实测。J5 四个外壳槽为金属化通孔且顶层无锡膏开窗，收货首次插线前需确认并补焊。

J5 的 VBUS 仅接本板 U9 与 C29，U9 的 BAT 仅接本板 C30 和 J4.4。U9 MCP73831T-2ACI/OT 配 5.1 kΩ PROG（R50，复用已有基础库 C23186），名义充电电流约 196 mA（相对 v2.1 提速约一倍，2000 mAh 电芯充电时间由 ≥20 h 降至约 11 h），4.20 V 终止电压，5.25 V 输入、3.0 V 电芯最坏耗散 0.441 W（典型 3.7 V 时约 0.255 W）。J4 采用 0.88 mm 成品孔径与 1.36 × 1.80 mm 焊盘，符合 JST PH 系列 FR-4 金属化通孔 0.85–0.90 mm 建议。单根带中心断开的电池线选择负载或充电器。只有这个插头将 KEY_N 接地。下层充电器无电池连接。各 USB 共地，禁止多主机。主电源没有反接保护。单节电池需带独立过充、过放、短路和过流保护，充电器没有电芯温度探头。

| 状态 | 电源选择 | 滑板位置 | 可用接口 |
|---|---|---|---|
| 无线采集 | RUN | 信号端 | J1 仅限浮地模拟器 |
| 切换 | OFF | 两端之间 | 拔掉 J1、J5 |
| 烧录 / 调试 | RUN | 维护端 | 根板 J5，电池供电 |
| 充电 | CHARGE | 维护端 | 根板 J5，系统负载断开 |

[机械滑板](../mechanical/interlock.scad) 须留在整栈，移动 18 mm 一次遮住所有 J1，只有最上板可露出 J5。J1 线束尾套和 USB 外壳卡住滑板。裸板不具备这道互锁。外部模式再检查 USB SOF，纯充电线、暂停的主机或损坏的防护件必须靠机械阻挡及上机前检查。**整机无电气隔离，禁止连接人体。**

## 同步和故障边界

R26 上拉 ROOT，R32 上拉 CHILD_N，R43 上拉 KEY_N，固件同时开启三者内部上拉，使通用 ESP32-S3 开发板无需外接跳线即可在独立 `bridge` 模式下运行（所有采集模式仍强制要求 `KEY_N` 接地并通过 `link_valid` 后才使能 `START` 与 AFE）。R29 使复位默认有效，R27 拉低 START，R40–42 在 CLK 及接收端建立确定电位。根板由 U1 内部时钟供本地并向下输出。U8 的两个 OE 与 CLKSEL 共用 ROOT。ROOT 变高时 U8 隔开上层，避免上层与本层推挽争用。下层逐级缓冲时钟和启动信号。U3 和 U8 选有 Ioff 规格的器件，R44/R45 定义 UART 断线电平。冷启动阶段 `ARM` / `READY` 控制帧经带超时、CRC-16 和 256 B 上限的滑窗重同步（`ctrl_feed`）吸收上电毛刺，采样流保持定长校验。插头钥匙和层间检测不一致即停机。电源瞬态、地线先断和 AFE 局部失电仍需测量。

CBM 数据手册的参考建立时间为典型值。固件在使能参考后每层等 1 s，并丢弃启动四行。时钟和 START 均有传播延迟，START 由根板 GPIO 异步置位。各级建立保持余量和首个 DRDY 的相位必须台架确认。连续性由逐级 CRC、配置和序号检查保证到协议层。

## 器件与外部依据

- [CBM24AD99Q 中文手册](https://corebai.com/Data/corebai/upload/file/20240614/CBM24AD99Q%E6%95%B0%E6%8D%AE%E6%89%8B%E5%86%8C-%E4%B8%AD%E6%96%87%E7%89%88.pdf)，引脚、表 7.5、寄存器和 SPI。
- [Espressif MINI-1 / 1U](https://www.espressif.com/sites/default/files/documentation/esp32-s3-mini-1_mini-1u_datasheet_en.pdf) 及 [C2980299](https://www.lcsc.com/product-detail/C2980299.html)，核对 1U 焊盘和天线座。
- [TPS63001](https://www.ti.com/lit/ds/symlink/tps63001.pdf)、[TPS61040](https://www.ti.com/lit/ds/symlink/tps61040.pdf)、[LP2985](https://www.ti.com/lit/ds/symlink/lp2985.pdf)、[MCP73831](https://ww1.microchip.com/downloads/en/DeviceDoc/MCP73831-Family-Data-Sheet-DS20001984H.pdf)。
- [TLV9061S](https://www.ti.com/lit/ds/symlink/tlv9061.pdf)、[SN74LVC2G125](https://www.ti.com/lit/ds/symlink/sn74lvc2g125.pdf)、[SN74LVC2G17](https://www.ti.com/lit/ds/symlink/sn74lvc2g17.pdf)。
- [J2](https://www.lcsc.com/product-detail/C2897407.html)、[J3](https://www.lcsc.com/product-detail/C124388.html)、[JST PH 技术说明](https://jsttac.blogspot.com/search/label/PH%20series)、[SH 系列](https://storage.googleapis.com/media.amperka.com/products/connector-jst-sh-4-pin/media/jst-connector-sh_datasheet.pdf)、[SW1 候选](https://www.nkkswitches.com/wp-content/themes/impress-blank/search/inc/part.php?part_no=M2013SS1W01-CA)。料号及几何对照见 [Cost.csv](../manufacturing/Cost.csv) 和 [land-audit.csv](../validation/land-audit.csv)。
