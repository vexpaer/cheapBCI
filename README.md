# cheapBCI v1.1 · 8–64 通道 EEG 台架原型

Base8 集成一颗 ADS1299 和 ESP32-S3。单板提供 8 路输入，每加一块 AFE8 增加 8 路，最多叠加 7 块。当前固件通过 USB Serial/JTAG 传输，BLE 和 Wi-Fi 发送端尚未实现。

**仅用于信号源和电气模型测试。USB 未隔离，尚无人体电气安全验证，请勿连接人体。** v1.1 更改了安装孔和堆叠座位置，不能和 [v1.0 板卡](https://github.com/vexpaer/cheapBCI/tree/9895deab7e013262a598233ac2b96e3b26d71546) 混插。

| 板卡 | v1.0 板框 | v1.1 板框 | 面积减少 | 设计资料 |
|---|---|---|---:|---|
| [Base8](hardware/cheapBCI-Base8) | 118 × 46 mm | 70 × 40 mm | 48.4% | [原理图](docs/pdf/cheapBCI-Base8_Schematic.pdf) · [分层图](docs/pdf/cheapBCI-Base8_PCB_Layers.pdf) · [制造包](manufacturing/cheapBCI-Base8) |
| [AFE8](hardware/cheapBCI-AFE8) | 60 × 46 mm | 40 × 40 mm | 42.0% | [原理图](docs/pdf/cheapBCI-AFE8_Schematic.pdf) · [分层图](docs/pdf/cheapBCI-AFE8_PCB_Layers.pdf) · [制造包](manufacturing/cheapBCI-AFE8) |

| Base8 正面裸板 | AFE8 正面裸板 |
|---|---|
| ![Base8](docs/renders/cheapBCI-Base8_pcb.png) | ![AFE8](docs/renders/cheapBCI-AFE8_pcb.png) |

板框尺寸不含伸出的天线和连接器。Base8 保留单面装件，默认装配从 115 件减到 106 件。独立八通道版可省去两只堆叠座。主动屏蔽为选配，普通配置的 SHD 引脚无驱动。

## 设计与验证

- [架构、尺寸及变更清单](docs/ARCHITECTURE.md) 给出接口定义、器件取舍和成本变化的计算方式。
- [制造与台架检查](docs/JLCPCB_ORDER_GUIDE.md) 给出 BOM、CPL 版本选择与装配注意事项。
- [自动检查结果](tests/hardware/hardware_verification_report.json) 涵盖原理图与 PCB 引脚网表、ERC、DRC、堆叠对位、片选、Gerber 板框和 BOM/CPL。两板共 4 条库封装差异警告，详情见 [Base8](hardware/cheapBCI-Base8/cheapBCI-Base8_drc.json) 和 [AFE8](hardware/cheapBCI-AFE8/cheapBCI-AFE8_drc.json)。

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
