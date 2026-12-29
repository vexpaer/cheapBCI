# cheapBCI v1.1 硬件设计记录

## 机械尺寸

从正面看，左上角为原点，X 向右，Y 向下，单位 mm。两板共用 [compact.py](../hardware/scripts/compact.py) 的几何定义。板框按 Edge.Cuts 中心线计量。

| 项目 | 位置或约束 |
|---|---|
| Base8 / AFE8 | 70 × 40 / 40 × 40，四层，标称板厚 1.6 |
| H1、H2、H3、H4 | (6.45, 2.6)、(37.4, 3)、(6.45, 37.4)、(37, 37)，孔径 2.2，M2 |
| 模拟堆叠座 | (15.55, 5.5)，2 × 6，2.00 间距，沿 X 排列 |
| 数字堆叠座 | (34.5, 20)，2 × 10，2.00 间距，沿 Y 排列 |
| ADS1299 中心 | (19.75, 21.75) |
| 电极排针 / 电阻 / 电容 | X 分别为 2、6.85、9.65，排针至串阻横向间隔为 4.85 |
| ESP32-S3-WROOM-1 | 中心 (63.5, 17.9)，旋转 270°，天线伸出右板边约 6 mm |

制作外壳时按模组和插头的外形留量。连接器上下层焊脚长度不同，检查沿排针方向的间距和引脚所在行。7 mm 柱高是样件配合假设，实物需核对插合深度及上下层净空。

## 装配配置

| 位号 | v1.1 处理 | 原因 |
|---|---|---|
| D6、R24 | 保留，U8 第 38 脚 GPIO2 驱动 | 与固件状态灯定义一致 |
| U6、C18、R15 | 默认不装，WithShield 三件一起装 | 普通导线无需主动屏蔽输出，选装后需实测容性负载下的稳定性 |
| J3、J4 | 默认保留，独立八通道版不装 | 保留 12 + 20 针、参考回路和地线，改变方向及布局 |
| Y1、U7、R17–R21 | 保留 | 共用 2.048 MHz 时钟，用缓冲器和串阻驱动多层负载。未实测整栈边沿前不取消 |
| U2–U5、Q1、D1、D2、L1、FB1 | 保留既有电源拓扑，移动位置 | 更换升压和充电芯片需要重新核算电流、纹波、散热和关断泄漏 |
| 输入 RC、参考滤波、RLD、VCAP、去耦、USB ESD | 保留 | 不以牺牲输入滤波和供电为代价缩板 |

标准装配为 Base8 每板 106 件、AFE8 每板 47 件。以[下单包](JLCPCB_ORDER_GUIDE.md)为准。

## 信号走向

Base8 J5 和 AFE8 J1 的 1 至 12 脚依次是 AGND、REF、CH1–CH8、BIAS_DRV、SHD_DRV。每路为 4.7 kΩ 串阻和 100 pF 对 AGND 电容。滤波输出到 ADC 使用正面铜层，禁止换层。参考经 SRB1 接入。Base8 U9 负责偏置反馈，扩展板的偏置放大器关闭。

| 接口 | 针号 | 信号 |
|---|---|---|
| 模拟，Base8 J3 或 AFE8 J2 向上，AFE8 J3 向下 | 1–6 | AVDD、AVDD、AGND、AGND、REF_BUS、AGND |
| 同上 | 7–12 | BIAS_INV、AGND、BIAS_OUT、BIAS_DRV、SHD_DRV、AGND |
| 数字，Base8 / AFE8 J4 向上，AFE8 J5 向下 | 1–6 | 3V3、3V3、DGND、CLK、DGND、SCLK |
| 同上 | 7–12 | MOSI、MISO、START、RESET_N、DGND、本层 DRDY 仅向下输出，上座 12 脚不连接 |
| 同上 | 13–20 | 下座 13 脚选中本层，14–20 对应上座 13–19，上座 20 经 10 kΩ 上拉 |

CS0 直连 U9。CS1–CS7 从 Base8 J4 的 13–19 脚送出。每层消耗一根片选，主控只接收 U9 的 DRDY。可用通道数依次为 8、16、24、32、40、48、56、64。多层实际同步误差仍需测试。

## 控制与布线

[GPIO 定义](../firmware/components/ads1299_stack/include/cheapbci_pins.h) 与 [ADS1299 寄存器定义](../firmware/components/ads1299_stack/include/ads1299_regs.h) 对应当前板卡。寄存器操作采用 2 MHz SPI，每字节 4 µs，覆盖 2.048 MHz 主时钟下的四周期解码时间。RDATA 继续采用 8 MHz。芯片用独立片选，CONFIG1 的 bit 6 置一，LOFF 低两位取 11。参见 [TI ADS1299 数据手册](https://www.ti.com/lit/ds/symlink/ads1299.pdf) 和 [乐鑫模组布局指南](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/pcb-layout-design.html)。

[route.cpp](../hardware/scripts/route.cpp) 以 0.125 mm 栅格在正反面布线，对冲突网络增加局部代价再重布。内层分配给地与供电。主板 R12 连接 AGND 和 DGND。USB 路由提高换层代价，实际差分阻抗、回流路径、升压环路干扰及多板供电能力仍需独立复核。
