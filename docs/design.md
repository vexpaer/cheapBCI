# cheapBCI v2.3 电源设计

[原理图](../manufacturing/schematic.pdf) · [PCB](../hardware/cheapBCI.kicad_pcb) · [验收](validation.md) · [计算输出](../validation/bench.txt)

**台架工程预发布。禁止接人体。** 50 × 49 mm，四层，107 个顶面 SMT 位号，3 个手焊连接器。系统由最上板供电。保留既有 3.3 V 和 5 V 变换器，J2.7 功能已变，不与旧板混堆。

## 电源路径

| 输入 | 硬件动作 | 系统状态 |
|---|---|---|
| 均无 | 储能电容放电 | 关机 |
| 只有根板 J4 | 正向电池使 Q1 导通，U9 BAT → OUT，U10 → VBAT | 整栈上电，允许无线台架模式 |
| 只有根板 J5 | 5 V VBUS → U9 IN → OUT → U10 → VBAT | 不依赖电池启动，原生 USB Serial/JTAG 接 GPIO19/20，可烧录、调试 |
| 两者都有 | U9 优先系统负载，余量给电池，达到限流或温升条件时减充 | 可调试，负载过大时电池补流，不能保证净充电 |
| 下层插 USB | 上层 J3.7 接地，令下层 TOP 低、Q4 关、R57 拉高 EN1，EN2 接 VBUS，进入 suspend | 不向主干提供 USB 功率，仍有共地及检测电流 |
| 电池反接 | Q2 的源极比栅极高，拉高 REV，Q3 把 Q1 栅极钳低 | 预期阻断 BATN 回路，反向热插拔瞬态仍须验证 |

J4 为 JST S2B-PH-K-S，1 脚 CELL，2 脚 BATN。Q1 源极接系统地、漏极接 BATN。正确极性初始由体二极管建立回路，R55 使 Q1 导通，允许双向充放电。Q2 检测插头两端相对极性，R54 给 REV 放电。参考 [ADI AN-171](https://www.analog.com/en/resources/app-notes/an-171.html) 的有源关断思路，用 NMOS 作下拉。BATN 不能另接地，否则绕过保护。反接且充电器已运行时，Q1 关断延迟、BAT 负尖峰与器件脉冲应力未验证。禁止用真电芯试错。

根板 J2.7 悬空，USB 接入时 R56 开启 Q4，EN1 低、EN2 高，启用 ILIM。每层 CELL 和 LOCAL 独立，只有 U10 后的系统网沿用 VBAT 名称。U10 的 CE 接 VOUT 实现反向阻断。没有将各层充电器 BAT 或 VBUS 短接。若 J2.7 失接，下层会误认根板，U10 只能抑制逆流，无法保证只一个电源供电。禁止多电池、多主机和带电堆叠。

## 充电、输入和热预算

按 [BQ24074 SLUS810N](https://www.ti.com/lit/ds/symlink/bq24074.pdf) 表 7-2、8 节及 9.3 节，电阻按 ±1% 计算。以下是稳态估算。

- R50 为 3.3 kΩ，890 / 3300 得 270 mA，因子与电阻极限给出 239–298 mA。4.20 V 恒压，ITERM 开路默认约 27 mA。负载在 OUT，不计入 BAT 终止电流。DPPM 或热调节期间终止判据受限。R52 为 68 kΩ，快充计时约 9.07 h，范围 6.73–11.45 h。大容量或低余量时可能超时。
- R51 为 1.5 kΩ，1610 / 1500 得 1.073 A，范围 0.990–1.158 A。CC1、CC2 各 5.1 kΩ 下拉，无 PD、无可用电流识别。选明确支持 5 V / 1.5 A 或以上的数据口。普通限流 500 mA 端口可能复位，未验证 USB 取电合规。C29 标称 1 µF，C30/C31 各 10 µF，检查直流偏压和温度下有效容量。
- R53 固定 10 kΩ，未测电芯温度。仅使用带独立保护、充电规格匹配的电池。芯片热调节无法代替电芯温度保护。
- U9 损耗近似 (Vin−Vcell)×Icharge + (Vin−Vout)×Isys。5 V、3.7 V 电芯、4.4 V 输出、200 mA 负载约 0.47 W。5.25 V、2.9 V 快充边界、4.3 V 输出、860 mA 负载约 1.52 W。无电池、5.25 V、4.3 V 输出、1.158 A 约 1.10 W。按参考板 44.5 K/W、环境 40°C 对应约 61、108、89°C。实际 PCB 散热、DPPM 压降、壳内积热和启动浪涌会改变结果。测 U9 EP 接地焊接、热稳态和降额后再确定连续工况。
- [LM66100](https://www.ti.com/lit/ds/symlink/lm66100.pdf) 连续额定 1.5 A，按 125 mΩ 估算满载 0.28 W。此阻值取 3.6 V 条件，不覆盖所有电压温度。该器件不提供 1.5 A 过流关断。

## 八板使用范围

[计算脚本](../tools/bench.py) 假设电池总串阻 300 mΩ，USB 从 OUT 起算 150 mΩ，每层回路 100 mΩ，数字和模拟变换效率 90% 与 80%。脚本的 2.5 V 末端筛查值用于预留裕量，非硬件欠压阈值。功率部分为直流迭代，ngspice 仅用于参考网络。

| 场景 | 根板 / 单从板 MCU 假设 | 总电流 | 末端 | 判断 |
|---|---|---:|---:|---|
| 3.7 V 电池 | 120 / 40 mA | 0.571 A | 3.357 V | 模型内 |
| 3.4 V 电池 | 355 / 80 mA | 1.369 A | 2.619 V | 裕量小 |
| 3.0 V 电池 | 355 / 80 mA | 1.707 A | 2.012 V | 超限，禁止按此负载运行 |
| USB，OUT 4.3 V | 355 / 80 mA | 0.953 A | 3.906 V | 接近限流下界，未计启动浪涌 |

八板先用 3.7 V 以上限流电池模拟器逐级加负载。禁止在未确认峰值和欠压停机策略前无人看护运行至电池耗尽。单板支持 USB 独立启动是设计目标，满栈实测前不能保证全电压、全负载可用。

## 采集互锁与故障

整栈必须装绝缘底座、匹配层数的机械滑板和刚性 J1 尾套。信号位挡住全部 J5，维护位挡住全部 J1 并只露根板 J5。已插入的插头必须锁住滑板。裸板没有患者隔离，USB 地始终与板地相通。PGOOD 与 USB SOF 是额外的软件停采条件。滑板损坏、半插可绕过或屏蔽失效时停用。

短路需依赖合规电池保护与受限电源。Q1 短路会丧失反接保护，U10 短路会丧失反灌隔离，Q4 短路可能允许子板供电。USB 掉电且无电池时系统掉电，有电池时应由 BAT 接管。空电池座可能出现探测电压，不可短接。保护板已切断的深放电池不保证能恢复。

## 模拟与电源

- J1 八个输入及 R 各经 2 × 120 kΩ。R17、R18 后接 U7 TLV9061S，R38 以 100 Ω 隔开八个负输入的并联电容。每层接自己的模拟器参考线。板间无并联有源 REF，也不从相邻板给掉电的模拟输入送参考。B 经 2 × 499 kΩ 接 BIAS，只有根板线束配 B 触点。R21 / C1 为 1 MΩ 并联 1.5 nF 的反馈。串联电阻会带来热噪声，禁止把它当成患者隔离。
- U4 TPS63001 由 VBAT 产生 3.3 V。C18 输入，C19/C20 输出，R35/C21 滤除控制电源纹波。U5 TPS61040 配 L2、D1、C23/C24 和 R36/R37，名义 BOOST 为 5.717 V。U6 LP2985-50 配 C25/C26 产生 AV5。C10 是 100 µF 参考旁路，C12 是 VCAP1。必须在偏压下检查有效电容，测轻载到峰值的纹波和 LDO 压差。
- F.Cu 放器件、局部快速回路及输入扇出，In1 是连续 GND，In2 是连续 V33，B.Cu 放电池主干和部分数字线。B 面信号参考 V33，换层回流依赖邻近旁路。分区依靠位置和走线。两平面都没有人为切缝。

| 网络 | 已布线几何 | 目的 |
|---|---|---|
| U4 的 L1 / L2 | 各 1.79 mm，宽 0.32 mm，正面 | 缩短电感端到芯片的路径 |
| U5 的 SW / FB | 5.20 / 6.11 mm，宽 0.55 / 0.22 mm，正面 | 收紧高频节点，反馈从另一方向接入 |
| U4 裸焊盘及 U2 中心地 | 2 个侧孔，九焊盘铜网加 4 孔 | 直接回地并避免开孔吸锡 |
| VREF / BIASINV / SCLK | 2.41 / 4.05 / 9.24 mm | 减小高阻环路和高速边沿耦合 |

## 同步和故障边界

R26、R32、R43 分别上拉 ROOT、CHILD_N、PGOOD_N。R29 使复位默认有效，R27 拉低 START，R40–42 在 CLK 及接收端建立确定电位。根板由 U1 内部时钟供本地并向下输出。U8 的两个 OE 与 CLKSEL 共用 ROOT。ROOT 变高时 U8 隔开上层，避免上层与本层推挽争用。下层逐级缓冲时钟和启动信号。U3 和 U8 选有 Ioff 规格的器件，R44/R45 定义 UART 断线电平。冷启动阶段 `ARM` / `READY` 控制帧经带超时、CRC-16 和 256 B 上限的滑窗重同步（`ctrl_feed`）吸收上电毛刺，采样流保持定长校验。层间检测发生变化即停机。电源瞬态、地线先断和 AFE 局部失电仍需测量。

CBM 数据手册的参考建立时间为典型值。固件在使能参考后每层等 1 s，并丢弃启动四行。时钟和 START 均有传播延迟，START 由根板 GPIO 异步置位。各级建立保持余量和首个 DRDY 的相位必须台架确认。连续性由逐级 CRC、配置和序号检查保证到协议层。

## 器件与外部依据

- [CBM24AD99Q 中文手册](https://corebai.com/Data/corebai/upload/file/20240614/CBM24AD99Q%E6%95%B0%E6%8D%AE%E6%89%8B%E5%86%8C-%E4%B8%AD%E6%96%87%E7%89%88.pdf)，引脚、表 7.5、寄存器和 SPI。
- [Espressif MINI-1 / 1U](https://www.espressif.com/sites/default/files/documentation/esp32-s3-mini-1_mini-1u_datasheet_en.pdf) 及 [C2980299](https://www.lcsc.com/product-detail/C2980299.html)，核对 1U 焊盘和天线座。
- [TPS63001](https://www.ti.com/lit/ds/symlink/tps63001.pdf)、[TPS61040](https://www.ti.com/lit/ds/symlink/tps61040.pdf)、[LP2985](https://www.ti.com/lit/ds/symlink/lp2985.pdf)。
- [TLV9061S](https://www.ti.com/lit/ds/symlink/tlv9061.pdf)、[SN74LVC2G125](https://www.ti.com/lit/ds/symlink/sn74lvc2g125.pdf)、[SN74LVC2G17](https://www.ti.com/lit/ds/symlink/sn74lvc2g17.pdf)。
- [J2](https://www.lcsc.com/product-detail/C2897407.html)、[J3](https://www.lcsc.com/product-detail/C124388.html)、[JST PH 技术说明](https://jsttac.blogspot.com/search/label/PH%20series)、[SH 系列](https://storage.googleapis.com/media.amperka.com/products/connector-jst-sh-4-pin/media/jst-connector-sh_datasheet.pdf)。料号及几何对照见 [Cost.csv](../manufacturing/Cost.csv) 和 [land-audit.csv](../validation/land-audit.csv)。
