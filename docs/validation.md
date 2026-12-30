# 验证记录和台架验收

工程版本 2.0，2026-12-30。状态为台架首件候选。下表区分已执行的检查和只能通过实物或工厂确认的项目。完整源文件在 [GitHub](https://github.com/vexpaer/cheapBCI)。离线下单包内含制造、固件和上位机。重新编译 PCB 请使用完整仓库。

## 已执行

| 范围 | 方法与结果 | 记录 |
|---|---|---|
| KiCad 10.0.8 | ERC 零错误、零警告，DRC 零违规、零未连接、零封装错误，含原理图一致性 | [ERC](../validation/erc.rpt) · [DRC](../validation/drc.rpt) |
| 网络与贴装 | KiCad XML、PCB 与参数表 91 个对象、341 个电气引脚键逐一比较。80 个采购件位置和角度均与导出 POS 一致 | [网表](../validation/netlist.txt) |
| CAM | 读取四层铜、双面阻焊和丝印、顶层锡膏、外形及钻孔。检查 353 个锡膏开窗和 141 个钻孔的位置，钻孔还核直径。最近过孔钻孔边至顶层焊盘包围盒 0.175 mm | [生产检查](../validation/production.txt) |
| 库与方向 | 27 种公开封装坐标逐一套用 CPL。极性件按编号，非极性两端件按轴，SH 两个固定脚按最近匹配。平移对齐焊盘组重心后，所有公开焊盘中心均落在对应 PCB 焊盘内 | [逐件表](../validation/land-audit.csv) · [坐标](../validation/land-centers.json) |
| 采购 | 27 种物料按编号查询国际站在库量、装配方式和阶梯价格，覆盖 8 块净用量。79 SMT 对 79 CPL，手焊 J4 单列 | [原始字段](../validation/catalog.json) · [BOM](../manufacturing/BOM.csv) · [CPL](../manufacturing/CPL.csv) |
| 模型 | ngspice 44.2 扫描四种规模和不同电容，另按公式交叉检查无缓冲解。计算串阻噪声、故障支路、预升压、电源和链路负载 | [计算结果](../validation/bench.txt) · [假设](design.md) |
| 固件 | ESP-IDF v5.4.2 本地干净构建和 [GitHub Actions](https://github.com/vexpaer/cheapBCI/actions/runs/52716476398) 编译成功。二进制合并后逐字节比对引导、分区、应用与填充，核验两个映像校验和及哈希 | [固件记录](../validation/firmware.txt) |
| 主机 | 1–8 板 × 3 速率、CRC 错误、错序、回绕、板数及 BLE 限制、绘图、LSL、CSV、BDF 通过。64 路 1000 SPS，UDP 10,000 行，1.5631 Mbit/s，无丢行，BDF 逐通道逐样本回读相符 | [主机日志](../validation/host.log) · [CI](https://github.com/vexpaer/cheapBCI/actions/runs/52718605021) |
| 接收程序 | 实际 Python 接收器读取定时合成帧，分别走本地 UDP 及 Linux PTY，约 12 s，1.56395 和 1.56432 Mbit/s，丢行 0。另检查 10 Hz 与 60 Hz 合成波的带内功率 | [传输日志](../validation/transport.log) |

**检查边界。** 未设置项目规则忽略项或排除项。KiCad 报告的 Ignored checks 列出软件默认未启用的项目，原文保留。Gerbonara 对两份 KiCad Excellon 中 G90 出现在头部之后发出解析提示；读取到的绝对坐标和孔径已逐个对比。LSL 在当前沙箱报告网卡枚举、组播加入失败，本机收发断言通过，跨主机发现没有验证。测试故意插入的两行丢失用于验证 BDF 分段。首轮重复运行的 PTY 发送器曾在读端退出后阻塞，改为非阻塞短写、关闭多余句柄并设定超时后重测通过。ESP-IDF 使用发行压缩包，版本探测有 Git 元数据缺失提示，构建使用 v5.4.2，固件版本来自实际源文件摘要。

公共 CAD 比较以焊盘中心、轴向和孔位为依据，不验证厂方料带零度、焊料体积或工厂实际吸取中心。非极性件相差 180° 等效。L1/L2 与目录焊盘中心差 0.265 mm，PCB 采用 WE-MAPI 推荐图形 1，单焊盘 0.98 × 3.70 mm、间隙 1.39 mm。U2 73 个焊盘最大中心差 0.0002 mm，目录文字冲突仍需工厂核准。U4 采用 TI DRC0010J，中心焊盘接地。工厂 DFM、备料和贴片预览未执行。

## 复现

使用 Linux、KiCad 10.0.8 及对应 pcbnew 系统 Python、g++、ngspice 44.2、Poppler 和 ImageMagick。在干净仓库根目录执行。生成过程会覆盖同名工程和报告，时间戳、UUID 及渲染像素不要求逐字节一致。使用已提交的 KiCad 项目检查时无需重跑布线。

```bash
python -m pip install gerbonara==1.6.3 reportlab pyedflib -r software/requirements.txt
bash tools/fabricate.sh
/usr/bin/python3 tools/footprints.py
python tools/bench.py
bash tests/run.sh
(cd dist && sha256sum -c SHA256SUMS)
```

在另一个工作副本中重生成源图、布线及所有视图。仓库已含本地库和 3D 模型，避免系统库更新改变结果。

```bash
mkdir -p .cache
g++ -O3 -std=c++17 tools/router.cpp -o .cache/router
/usr/bin/python3 tools/board.py route
bash tools/fabricate.sh
/usr/bin/python3 tools/footprints.py
python tools/render.py
```

用 ESP-IDF v5.4.2 导出环境后运行 `bash tools/flash_image.sh`。项目目录的 `sdkconfig.defaults` 是构建输入。用 `python tools/release.py` 重打包，它要求固件源摘要和已存验证记录匹配，不能替代前述测试。离线包解压目录执行 `sha256sum -c CHECKSUMS.sha256`。

实时价格另存于 `stock.json`。公开 CAD 若限流，重复同一命令补取缺项。审核变化后再更新快照，切勿用空记录代替缺货或请求失败。

```bash
python tools/stock.py tools/candidates.txt
python tools/lands.py tools/candidates.txt .cache/lands.json
/usr/bin/python3 tools/footprints.py .cache/lands.json
```

## 必须实测的项目

| 顺序 | 接法与操作 | 记录与停机条件 |
|---|---|---|
| 1 断电 | 检查焊桥、阻值、极性、SH 同号连通及不同号绝缘。检查全部 J4，确认只接一块电池。叠装 8 层验证 PH 剪脚、弯线、插拔空间、天线和绝缘支柱 | 极性、间隙、接触或绝缘异常即停止 |
| 2 供电 | 不接电极，用限流电池模拟器在 J4 从单板开始。分别测 4.2/3.7/3.0 V 下启动、稳态、发射及复位。记录首尾线损、两路正极分流、地偏移、浪涌、温升及纹波频谱 | AV5 超出 4.75–5.25 V、S3 供电超出 3.0–3.6 V、触点过流、反灌、反复欠压或异常发热即停止。实测运行时间直到受保护电池截止 |
| 3 单板 | 记录 U1 ID 和配置回读，测 VREF、VCAP。MUX 1 每档先录 60 s 内短，MUX 5 核极性、码序和增益。外部浮地模拟器等势短接和已知 10 Hz 输入再测一遍 | 报告原码、0.5–45 Hz RMS、50/60 Hz 谱线、丢帧、饱和及通道间差异。比较无线开关和虚拟电极阻抗失配 |
| 4 堆叠 | 每次断电增板，1 到 8 板逐级发现。实测所有 U7.5，仅根板外部模式可高。测每板 CLK、START、DRDY、BIASOUT，核对根板唯一驱动。用断电改线的故障夹具注入检测脚、时钟、数据断路 | 读回板数必须一致，无相反驱动。检测脚开路可能将链分裂成多个根，必须实测复位、部分掉电和 REF 反灌，软件停机不构成独立安全保护 |
| 5 同步与无线 | 所有板同时注入同一浮地正弦，逻辑分析仪测首尾时钟与启动沿时差，统计跨板互相关、长时间样本相位和 DRDY 计数。ESP-NOW 与 Wi-Fi 分别测八板三档速率，每档至少 600 s，改变距离、方向和干扰。BLE 在支持范围内单测 | 记录平均及最坏延时、丢行和重复、接收率、时钟偏差、重启与温度。1000 SPS 的目标连续负载为 1.564 Mbit/s，无丢行、错序或错板。不得用 PC 回环代替 |
| 6 安全 | 仅假负载，由独立机构进行风险审查、故障与漏电、应用部分、保护电池、连接器误用和 EMC 验证 | 通过独立安全验证前严禁连接人体，无人体测试或认证结论 |

`software/measure.py` 按首末接收时刻计速，首包字节不计入分子。丢行、过期帧、削顶或速率偏离标称超过 3% 时返回非零。带内数值以无缺口的 2 s 窗去均值、加 Hann 窗、积分单边功率得到，按标称速率与参考电压计算。MUX 5 显示的是测试信号功率。只有内部短路或已知等势输入记录适合评估底噪。首包之前和最后一包之后的丢失无法从序号计算。
