# cheapBCI 2.0

**One PCB. One BOM. One Firmware. One Battery. 8–64 Channels.**

八路 CBM24AD99Q 与 ESP32-S3-MINI-1U-N8 组成相同节点。1–8 块沿侧边直通线串接，顶层负责无线传输。每层使用独立 SPI、相同的四层 PCB 和同一份固件。

> **台架首件候选。禁止连接人体。** 已完成电路设计检查、固件构建和主机回环。工厂 DFM、首件上电、八板同步、射频吞吐和独立电气安全验证尚未完成。

[下载嘉立创打样包](https://github.com/vexpaer/cheapBCI/raw/refs/heads/main/dist/cheapBCI-v2-JLC.zip) · [校验和](dist/cheapBCI-v2-JLC.zip.sha256) · [中文下单与烧录](manufacturing/ORDER.zh-CN.md) · [合并固件](https://github.com/vexpaer/cheapBCI/raw/refs/heads/main/dist/cheapBCI-S3.bin) · [KiCad 工程](hardware) · [原理图 PDF](manufacturing/schematic.pdf)

![从左到右为 8、16、32、64 通道堆叠](docs/img/stack.jpg)

从左至右为 8、16、32、64 通道。视图由实际 KiCad 板图与本地简化封装模型生成，省略线束、电池、天线和外部接收器。

| 正面 | 背面 | 斜视 |
|---|---|---|
| ![正面](docs/img/top.png) | ![背面](docs/img/back.png) | ![斜视](docs/img/iso.png) |

## 设计和预算

| 项目 | 数值与条件 |
|---|---|
| 单板 | 46 × 42 × 1.6 mm，4 层，79 颗顶面 SMT，1 个手焊电池座，27 种物料 |
| 堆叠 | M2 绝缘柱，板间净距 10 mm，8 板板体高 82.8 mm |
| 采样 | 每板 8 路 24 bit，250 / 500 / 1000 SPS，共用 2.048 MHz 标称时钟和 START |
| 无线 | 默认 ESP-NOW v2，另有 Wi-Fi UDP。BLE 支持单板 250/500 或双板 250 SPS |
| 64 路满速 | 目标应用层 1.564 Mbit/s，实跑本地 UDP 1.56395、Linux 虚拟串口 1.56432 Mbit/s，均零丢行 |
| 功率估算 | 3.7 V，单板 0.508 W，八板 1.989 W。2 Ah、可用 85% 时分别约 12.38 h 和 3.16 h |
| 材料快照 | 国际站 2026-12-30，单板 US$45.00，八板合计 US$357.19。板外采购另计 |
| 装配估算 | 两片均摊 US$79.79，八片均摊 US$54.59。含材料和示例贴片费用，未含裸板、备料损耗、税运和附件 |

[逐项成本](manufacturing/Cost.csv) · [预算假设](manufacturing/Budget.csv) · [线束物料](manufacturing/Harness.csv) · [设计计算与 EEG16 比较](docs/design.md)

![模拟输入、时钟、数据流和电源树](docs/img/architecture.svg)

每个节点根据 J2/J3 检测脚确定位置。根板向下分配地址、配置与时钟，各层按同一采样序号向上合并。仅根板接保护电池和外接天线。外部模拟器模式下，仅根板启用共享 REF 跟随器和 BIAS，子板的 BIAS 不并联。

## 台架快速启动

1. 解压打样包。PCB 上传 `manufacturing/Gerber.zip`，顶面贴片上传 `BOM.csv` 和 `CPL.csv`，手焊 J4。按 [装配与极性图](manufacturing/Assembly.pdf) 确认 U2 为完整 MINI-1U 模组，目录封装文字有冲突。
2. 逐板断开 J1 和堆叠线，用 J4 独立供电。通过 TP1–5 和 3.3 V UART 手动进入 ROM 下载。按 [烧录说明](manufacturing/ORDER.zh-CN.md) 以偏移 0 写入同一份镜像。切勿连接夹具电源。
3. 首次用单板 Wi-Fi，内部短路。以下命令在仓库或解压根目录运行，按实际串口替换路径。收到设置提示后手动复位。设置存入 NVS 后断电并移除夹具。

```bash
python -m pip install -r software/requirements.txt
python software/cheapbci.py --set /dev/ttyUSB0 --radio wifi --boards 1 --sps 250 --gain 12 --mux 1
```

4. 接好根板天线后上电，电脑连接 `cheapBCI-LAB`，口令 `CB2-bench-only`。实时查看并记录。录制结束用 Ctrl+C 正常关闭文件。

```bash
python software/cheapbci.py --wifi 192.168.4.1 --boards 1 --plot --csv bench.csv --bdf bench.bdf --lsl cb2
```

5. 多板断电组装，上层 J3 接下一层 J2，SH-12 同号直通，根板 J2 与末板 J3 留空。根板设置 `--boards` 为实际板数。ESP-NOW 使用独立 S3 桥接器接电脑，八板测试用 `python software/measure.py --serial /dev/ttyUSB1 --boards 8 --sps 1000 --seconds 600`。

[公开协议与 Python API](docs/protocol.md) · [复现、日志和实物验收](docs/validation.md) · [ESP-IDF 源码](firmware) · [上位机](software)

## 顶层装配

![按 PCB 坐标绘制的顶层装配位置图](docs/img/assembly.png)

KiCad 10.0.8 检出 0 个 ERC 错误和警告、0 个 DRC 违规、0 个未连接焊盘和 0 个原理图一致性问题。79 个贴片位号、353 个锡膏开窗及 141 个钻孔均经逐项核对。[原始报告](validation)
