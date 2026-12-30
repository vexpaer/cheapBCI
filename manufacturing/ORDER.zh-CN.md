# cheapBCI v2.0 · 嘉立创打样和烧录

本包供工程台架首件审核。仅可接浮地模拟器或假负载。禁止连接人体。先做单板电源和短路测试，再逐步扩到八板。没有提交订单、锁料或取得工厂工程确认。

## 上传和工艺

1. 解压外层 `cheapBCI-v2-JLC.zip`。下单只上传本目录的 **Gerber.zip**，其中已有 PTH、NPTH 钻孔。外置同名钻孔仅供复核。板框以 GM1 四段中心线为准，46.00 × 42.00 mm。KiCad 的 gbrjob 包含轮廓线宽，包围框会显示 46.05 × 42.05，禁止缩放。
2. 单款单板，四层 FR-4，1.6 mm，绿油白字，外层 1 oz、内层常规 0.5 oz，标准无铅喷锡。依次是 GTL 顶层、G1 地、G2 分区电源、GBL 底层。无阻抗控制、无盲埋孔、无盘中孔、无树脂塞孔。普通过孔盖油。最小实际线宽和设计间距 0.16 mm，136 个 Ø0.30/0.55 mm 通孔过孔，2 个电池座 PTH，3 个 Ø2.2 mm NPTH。选不加订单号或让厂方确认标记避开 TP、FID、焊盘与板边接口。需要工艺边或拼板时由厂方按单板资料生成并确认。
3. 仅选顶面 SMT，提交 **BOM.csv** 和 **CPL.csv**。应为 26 个 SMT 料号、79 个位号，9 种基础料和 17 种扩展料。禁止上传 Cost、Budget、Harness 或 Manual 作为贴片 BOM。单独开钢网才使用 Stencil-top.zip，其中只有顶面锡膏和外框。
4. 打开 **Assembly.pdf**，第一页是顶层位置，第二页是极性及旋转。对照 3 个基准点、U1 与 U2 的 1 脚、U4 裸露焊盘、D1 阴极和各插座开口。CPL 原点左下，毫米，顶视逆时针。U1/U3/U5 相对 KiCad 加 270°，U6/U7 加 180°，文件已处理。J1 向左，J2/J3 向下，J4 向右。其余对称无极性器件允许方向相差 180°。
5. **重点审核 C2980299。** 立创料号和型号为 ESP32-S3-MINI-1U-N8，国际站文字栏显示 VFQFN-56-EP。实际 EasyEDA 图形为 60 个边焊盘、4 个角焊盘和 9 个中心地焊盘，对应本板 65 个引脚编号。若工厂预览为裸芯片、天线型号不符或朝向不符，暂停下单并由工厂核实。U1 必须为八通道 CBM24AD99Q。不得自动替换成其他通道型号、ADS1299 或无关断的 TLV9061。
6. **J4 单独手焊**，见 Manual.csv。每板一只 JST S2B-PH-K-S(LF)(SN)，C173752。正面按板上 + / − 和 1 脚方焊盘核极性，先用万用表确认线束。完成后剪脚，检查相邻层间距和焊桥。其余器件在国际站快照均列为 SMT，未发现必须客供的板上料。国内站、备料损耗、最小采购量、贴片等级和实时报价需在工单核准。无法匹配时保留原料号询厂或预订，不能视为已备料。

[国际站工艺能力](https://jlcpcb.com/capabilities/pcb-assembly-capabilities) 和 [计费说明](https://jlcpcb.com/help/article/pcb-assembly-price)。Cost.csv 逐项记录型号、封装、厂牌、数量、库存、单价及链接。2026-12-30 16:56 北京时间开始查询，CBM 库存 21，S3 模组 756，U7 为 272。单板材料 44.9995 美元，含 J4。Budget.csv 按国际站经济型示例算 2 片约 159.59 美元、8 片约 436.73 美元。含材料、开机、钢网、17 个扩展料上料，按 353 个锡膏开窗估计焊点并假设 U2、U4 需要 X 光。工厂计点和 X 光数量可能不同。未计裸板、额外备料、工程边、手焊人工、税运、附件和测试。此表不能代表国内人民币成交价。

## 板外采购和接线

以 N 块相同的板组成一个系统。**Harness.csv** 有下列胶壳和端子的完整料号、数量及价格。压接件均由线束厂加工或另购，不能作为板上元件贴装。

| 数量 | 配件和装配 |
|---:|---|
| N | J1 插头 SHR-10V-S-B，端子 SSH-003T-P0.2-H。1–8 脚对应 CH8 到 CH1，根板再装 9 REF、10 BIAS。子板 9/10 不装端子 |
| N−1 | 约 50 mm 的双端 12 位 SH 直通线，SHR-12V-S-B(LF)(SN)，AWG28。12 脚全接，两端同号一一导通，不能按线色判断。先断电核对无短路 |
| 1 | 带保护的可拆 3.7 V 单节锂电池，满充 4.2 V。建议 2 Ah 或更高，电芯及保护板需满足至少 2 A 持续供电并核对实测启动浪涌。PHR-2 + SPH-002T-P0.5S，AWG24。J4.1 正，J4.2 负，其余板 J4 保持空置并遮盖。充电前拆下电池 |
| 1 | 根板外接 50 Ω、2.4 GHz 天线，W.FL / MHF III 配合座，乐鑫手册示例 TFPD08H10060011。断电压合，置于叠板外，避开电极和电池。子板不开发射 |
| 3(N−1) | M2 × 10 mm 绝缘支柱及配套上下螺钉、垫片。元件面统一朝上，根板在最上层，J3 DOWN → 下一层 J2 UP。单板两口均空 |
| 一套 | 3.3 V 逻辑 UART、1.6 mm 间距弹针夹具、浮地模拟器。ESP-NOW 另需一块 8 MB Flash 的 ESP32-S3 接收开发板和支持 3 Mbaud 的串口。Wi-Fi 直连不需要接收开发板 |

线材、天线、电池、夹具、紧固件及外置接收器未计入板上 BOM。电池与天线等没有取得配套整套采购报价。根板外接天线和 J4 的插头需在断电时安装。未接电池的 J4 仍与整栈电源连通。不可并联第二块电池，禁止热插拔线束。

## 烧录和启动

1. 每次只烧一板。移除所有 J1 和 J2/J3 线束。J4 独立电池供电。TP1 TXD → 夹具 RX，TP2 RXD ← 夹具 TX，TP3 → GND，TP4 GPIO0 和 TP5 EN 分别用开漏或按键拉地。**不接 VBUS、5 V 或夹具电源**。从顶向下为 TP1–5。先拉低 IO0，短暂拉低再释放 EN，最后释放 IO0，进入 ROM 下载。
2. 在解压根目录运行下列命令。Windows 可把串口路径换成 COM 号。镜像内含引导、分区和应用，目标为 8 MB Flash。写入从 0 开始，会覆盖旧应用和设置。对已有其它用途的开发板应先备份。每次运行 esptool 前均按上一步手动进入 ROM 下载。核验完成再以 IO0 高电平脉冲 EN 正常启动。

```bash
python -m pip install "esptool>=4.8,<5" -r software/requirements.txt
python -m esptool --chip esp32s3 --port /dev/ttyUSB0 --baud 460800 --before no_reset --after no_reset write_flash 0x0 dist/cheapBCI-S3.bin
python -m esptool --chip esp32s3 --port /dev/ttyUSB0 --before no_reset --after no_reset verify_flash 0x0 dist/cheapBCI-S3.bin
```

3. 所有板写入同一镜像。默认 250 SPS、增益 12、内部短路、ESP-NOW。先用 Wi-Fi 做单板短路测试。执行设置命令后按提示复位，串口输出 Stored 后断电、移走夹具，再单独接电池开机。

```bash
python software/cheapbci.py --set /dev/ttyUSB0 --radio wifi --boards 1 --sps 250 --gain 12 --mux 1
```

4. 电脑连接 `cheapBCI-LAB`，口令 `CB2-bench-only`。打开波形和记录。CSV、BDF 使用新文件名。多人共用网络不要运行公开配置的实验设备。

```bash
python software/cheapbci.py --wifi 192.168.4.1 --boards 1 --plot --csv short.csv --bdf short.bdf --lsl cb2-short
```

5. 扩展时先把脱离堆叠的目标根板设为实际板数，设置后立即断电。其他板维持同版镜像。按上表组装，检查 U3 输出、供电和首尾 DRDY 后再接收。ESP-NOW 接收器使用同一镜像和下列第二条设置，连电脑 UART0，独立供电，**与采集堆栈无导线连接**。接收器默认只绑定首次收到的有效发射源，换源须重启。

```bash
python software/cheapbci.py --set /dev/ttyUSB0 --radio now --boards 8 --sps 1000 --gain 12 --mux 5
python software/cheapbci.py --set /dev/ttyUSB1 --radio bridge
python software/measure.py --serial /dev/ttyUSB1 --boards 8 --sps 1000 --seconds 600
python software/cheapbci.py --serial /dev/ttyUSB1 --boards 8 --csv stack.csv --bdf stack.bdf
```

BLE 单板示例为设置时加 `--radio ble --boards 1 --sps 250 --mux 1`，接收时用 `--ble --plot`。MUX 5 为内部校准信号，MUX 0 只用于浮地电极模拟器，必须明确传 1–8 的板数。切换模式前断开模拟器。详见 [协议](../docs/protocol.md) 和 [台架验收](../docs/validation.md)。
