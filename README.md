# cheapBCI v1.1 · 8–64 通道 EEG 台架原型

Base8 集成一颗 ADS1299 和 ESP32-S3。单板提供 8 路输入，每加一块 AFE8 增加 8 路，最多叠加 7 块。当前固件通过 USB Serial/JTAG 传输，BLE 和 Wi-Fi 发送端尚未实现。

**仅用于信号源和电气模型测试。USB 未隔离，尚无人体电气安全验证，请勿连接人体。**

## 台架打样

首批建议做一块 **Base8**，四层、1.6 mm、正面装配。解压一次，依次上传内层 Gerber ZIP、BOM 和 CPL。默认包包含一只通孔排针，需确认代焊。另有[自焊排针版本、贴装方向图和付款前检查表](docs/JLCPCB_ORDER_GUIDE.md)。

| 板卡 | 板框 | 含排针下单包 | 设计资料 |
|---|---|---|---|
| [Base8](hardware/cheapBCI-Base8) | 70 × 40 mm | [106 件](manufacturing/order/cheapBCI-Base8_v1.1.zip) | [原理图](docs/pdf/cheapBCI-Base8_Schematic.pdf) · [分层图](docs/pdf/cheapBCI-Base8_PCB_Layers.pdf) |
| [AFE8](hardware/cheapBCI-AFE8) | 40 × 40 mm | [47 件](manufacturing/order/cheapBCI-AFE8_v1.1.zip) | [原理图](docs/pdf/cheapBCI-AFE8_Schematic.pdf) · [分层图](docs/pdf/cheapBCI-AFE8_PCB_Layers.pdf) |

| Base8 正面裸板 | AFE8 正面裸板 |
|---|---|
| ![Base8](docs/renders/cheapBCI-Base8_pcb.png) | ![AFE8](docs/renders/cheapBCI-AFE8_pcb.png) |

板框尺寸不含伸出的天线和连接器。独立八通道版可省去两只堆叠座。主动屏蔽为选配，普通配置的 SHD 引脚无驱动。

## 设计与验证

- [架构、尺寸及变更清单](docs/ARCHITECTURE.md) 给出接口定义、器件配置与布线约束。
- [制造与台架检查](docs/JLCPCB_ORDER_GUIDE.md) 给出 BOM、CPL 版本选择与装配注意事项。
- [自动检查结果](tests/hardware/hardware_verification_report.json) 涵盖原理图与 PCB 引脚网表、ERC、DRC、堆叠对位、片选、Gerber 板框和 BOM/CPL。两块板均通过 KiCad 原生原理图一致性检查，ERC 和 DRC 均为零错误、零警告。详见[项目封装库](hardware/lib/README.md)。
- [持续集成](https://github.com/vexpaer/cheapBCI/actions/workflows/bench.yml)运行 ESP-IDF 目标编译、主机驱动和接收器测试，以及五个简化电路模型。板厂审单及实物验证尚未完成。

在 Linux 上安装 KiCad 10、标准封装库、系统 Python 的 pcbnew 和 g++。本版用 KiCad 10.0.8 生成。以下命令分别检查现有工程和从脚本重建全部板卡。重建会覆盖本地生成文件。

```bash
/usr/bin/python3 tests/hardware/verify_hardware.py
./scripts/build_hardware.sh
```

驱动与协议可在主机上独立测试。完整脚本另需 ngspice。

```bash
make -C firmware/tests clean test
python3 tests/software/test_receiver.py
./scripts/verify_all.sh
```

## USB 台架调试

在 ESP-IDF 5.x 环境中进入 firmware 目录，按实际设备替换串口名。

```bash
cd firmware
idf.py set-target esp32s3
idf.py build
idf.py -p /dev/ttyACM0 flash
cd ..
python3 -m pip install pyserial
python3 software/cheapbci_receiver.py --serial /dev/ttyACM0 --csv session.csv
```

接收器打开串口后自动发送 `b`。默认增益 24，采样率 250 SPS。加装 pylsl 后可添加 `--lsl`。采样率、精度、同步和长时间无丢帧能力均待样机测试。
