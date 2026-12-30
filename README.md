# cheapBCI v2.1

一块板采集 8 路，最多 8 块组成 64 路。每层使用同一份 PCB、BOM 和固件。CBM24AD99Q 输出 24 bit 数据，ESP32-S3-MINI-1U 逐级汇总，最上层通过 Wi-Fi、ESP-NOW 或小规模 BLE 发送。

**仅限浮地模拟器台架，禁止连接人体。** USB 与板上共地。必须安装整栈机械互锁和带开关的电池线束。已完成设计文件复核和软件测试，首件电气、机械、同步和射频性能待实测。

[下载完整台架首件包](https://github.com/vexpaer/cheapBCI/raw/refs/heads/main/dist/cheapBCI-v2.1-JLC.zip) · [SHA-256](https://github.com/vexpaer/cheapBCI/blob/main/dist/cheapBCI-v2.1-JLC.zip.sha256) · [下单、装配和烧录](manufacturing/ORDER.zh-CN.md) · [验证记录](docs/validation.md)

![一板、两板、四板和八板堆叠](docs/img/stack.jpg)

[单板 8 路](docs/img/n1.png)　[双板 16 路](docs/img/n2.png)　[四板 32 路](docs/img/n4.png)　[八板 64 路](docs/img/n8.png)

## 板卡和装配

| 元件面 | 背面 |
|---|---|
| ![正面，J2 排母向上，J1 向左](docs/img/top.png) | ![背面，J3 排针向下，J1 逐脚标识](docs/img/back.png) |

| 单板斜视 | 三层爆炸装配 |
|---|---|
| ![单板斜视](docs/img/iso.png) | ![相邻板转 180 度，排针、排母、四角绝缘柱](docs/img/exploded.png) |

图由 [KiCad 板文件](hardware/cheapBCI.kicad_pcb) 和[装配脚本](tools/render.py)生成。器件采用标称尺寸模型。堆叠图保留实际板距，爆炸图拉开层间距离。为看清插接结构，图中省略外部线束、天线、底座和滑板。[互锁打印件](manufacturing/Interlock-STL.zip) 含底座、1–8 层滑板和 J1 线束尾套。

- 板框 50 × 49 × 1.6 mm，四层，94 个顶面 SMT 位号，3 个手焊通孔连接器。相比 v2.0 面积增加 26.8%，增加 15 个 SMT 位号，取消全部板间线束和外置烧录转换器。
- 上板 J3 朝下插入下一板 J2。相邻板在平面内转 180°，四角 M2 绝缘柱高 12 mm，板距 13.6 mm，标称插深 5 mm。两端第 12 位做机械键，须按装配说明改针。
- 只在最上板接带钥匙的电池插头。RUN 为全栈供电，CHARGE 仅充电。原生 USB-C 烧录时选 RUN。机械滑板在采集端遮住全部 USB，在维护端遮住全部 J1。
- 250 / 500 / 1000 SPS，逐级自动编号，硬件 CLK 和 START，4 Mbaud 双向逐跳通信。每板本地缓冲 REF，只有根板使用 BIAS。外部模式必须指定预期板数。

## 从首件到采样

1. 下载后解压，PCB 入口只上传 [Gerber.zip](manufacturing/Gerber.zip)。顶面贴片使用 [BOM](manufacturing/BOM.csv) 和 [CPL](manufacturing/CPL.csv)。对照 [Assembly.pdf](manufacturing/Assembly.pdf) 复核厂商预览，特别是 U2 必须显示 MINI-1U 模组。另购 [通孔件](manufacturing/Manual.csv) 和 [整栈配件](manufacturing/Harness.csv)。
2. 按[操作说明](manufacturing/ORDER.zh-CN.md)完成功率检查、互锁验收、逐块烧录和根板配置。首次选单板 Wi-Fi、250 SPS、内部短路。验证内测波后再接浮地模拟器。
3. 电脑连接 `cheapBCI-LAB`，台架口令 `CB2-bench-only`。从项目根目录运行。

```sh
python -m pip install -r software/requirements.txt
python software/cheapbci.py --wifi 192.168.4.1 --boards 1 --plot --csv bench.csv --bdf bench.bdf
```

[协议与 Python 接口](docs/protocol.md)涵盖原始数据、LSL、BLE 限制和独立 ESP-NOW 接收板。[measure.py](software/measure.py) 检查速率、丢帧和带内噪声。[phase.py](software/phase.py) 用各层同源输入检查相位。

## 成本和验证

2026-12-30 的 [JLC 国际站快照](manufacturing/Cost.csv) 中，32 个板上料号均有库存。单板材料 $45.39，八板合计 $362.18。U1 单价 $29.27，快照库存 21 颗。价格不含 PCB、贴装、损耗和整机附件。[分档预算](manufacturing/Budget.csv) 给出 1/2/4/8 板用量和已报价的线束项。

KiCad 10.0.8 ERC、DRC、未接焊盘和原理图一致性检查均为零问题。独立目录重建与交付 CAM 几何一致。ESP-IDF 5.4.2 编译和合并镜像校验通过。64 路 × 1000 SPS 合成数据经 UDP 回环和 Linux 伪串口分别达到约 1.56 Mbit/s，测试期间均无缺行。实际无线吞吐、跨板相位、模拟噪声、充电温升和机械配合见[待测清单](docs/validation.md)。

[设计依据](docs/design.md) · [KiCad 工程](hardware/cheapBCI.kicad_pro) · [原理图](manufacturing/schematic.pdf) · [装配位号图](docs/img/assembly.png) · [固件源码](firmware/main/node.c) · [烧录镜像](dist/cheapBCI-S3.bin)
