# CB2 传输协议与接口

同一份固件运行于所有板。下面的数字均为十进制，十六进制用 0x 标注。对应 [frame.h](../firmware/main/frame.h)、[node.c](../firmware/main/node.c)、[radio.c](../firmware/main/radio.c) 与 [cheapbci.py](../software/cheapbci.py)。

## 信号和时序

板间以同号脚直通，用断电通断表核线。未接 J2 的板为 0 号。末板 J3 空置。每个输出只驱动一个接收端，线束不分叉。

| 脚 | 父板 J3 | 子板 J2 | 方向 |
|---|---|---|---|
| 1 | REF | REF | 根板跟随器到各板 8 个 INnN |
| 2、4、12 | GND | GND | 电源与信号回流 |
| 3 | FCLK | CLK | 向下，标称 2.048 MHz |
| 5 | FSTART | START | 向下，转换使能 |
| 6 | GPIO15 TX | GPIO14 RX | 向下发送 ARM |
| 7 | GPIO16 RX | GPIO13 TX | 向上传 READY 和数据 |
| 8 | GND | ROOT | 拉低子板 GPIO11 和 U1 CLKSEL |
| 9 | CHILD_N | GND | 拉低父板 GPIO12 |
| 10、11 | VBAT | VBAT | 受保护单节电池，两个触点均要接 |

1. CLKSEL 和 CHILD_N 分别上拉。仅根板启用本地振荡器输出，同时拉低 START。所有板复位时 REFEN 由 R39 拉低。J2 来钟只驱动本层 AFE 和 U3 输入，U3 的两个输出各经 22 Ω 至 J3。CLK 和 START 不由 UART 生成。
2. 每层初始化 U1，完成 ID、配置回读和参考电源等待，再经 UART 向子板传下一层编号。尾端返回总板数。各层先打开连续读、挂接 DRDY 中断，再逐级返回 READY。第九层、帧错误、超时或指定板数不符会停止启动。板数 0 只允许内部测试时自动接受发现结果。
3. 根板在外部模拟器模式核对板数，启用 GPIO2 的 REF 门和本机 BIAS，等待建立，最后拉高 START。其余板不启动无线协议栈。每个 DRDY 产生 1 个序号，前四行仅在线上传递，空中首行序号为 4。序号相等是汇总条件，不能检测整周期相位差。
4. 本板读出 3 字节状态和 24 字节数据。先检查状态高半字节为 0xC，再将本板数据放在下游数据之前。每跳固定 4 Mbaud、8N1、3.3 V、无流控。子板逐行上传，根板通常每 4 行打包。超时、配置或序号错配、检测脚改变、采样队列溢出时停机，根板撤去 START 和 REFEN 并复位 AFE。断电查线后重启。不支持热插拔。

## 二进制帧

| 字节偏移 | 长度 | 含义 |
|---|---:|---|
| 0 | 2 | ASCII `C2`，即 0x43 0x32 |
| 2 | 1 | 1 ARM，2 READY，3 SAMPLE |
| 3 | 1 | ARM 为目标层编号 1–7，READY 为全栈板数，SAMPLE 为包内板数 N |
| 4 | 1 | 行数 K，控制帧为 0，数据帧为 1–4 |
| 5 | 1 | 每通道 SPS / 250，可取 1、2、4 |
| 6 | 1 | 实际 PGA 增益 1、2、4、6、8、12、24 |
| 7 | 1 | MUX 0 外部浮地模拟器，1 内部短路，5 内部测试波 |
| 8 | 4 | 首行序号，小端无符号，按 2³² 回绕 |
| 12 | 24NK | 行、板、CH1 到 CH8 顺序，每个数为大端 24 位二补码 |
| 12+24NK | 2 | 前面全部字节的 CRC-16/CCITT-FALSE，小端存储 |

CRC 初值 0xFFFF，多项式 0x1021，无反射，末异或 0。测试串 `123456789` 得 0x29B1。全长 14+24NK。控制帧序号为 0。状态、导联脱落和绝对时间未上送。电压换算使用标称 4.5 V 参考，微伏值为 `count × 4500000 / (gain × 8388608)`，实测参考及比例校准需在台架上完成。

## 传输与控制

- ESP-NOW v2 在信道 6 以 802.11g 24 Mbit/s 广播。最大帧 782 B，接收器也要支持 v2。普通电脑用独立 S3 接收器切换到 bridge 模式。它锁定上电后首个通过检查的发送 MAC，再从 UART0 以 3 Mbaud 逐帧输出。广播没有对端交付确认和加密，锁定 MAC 无法认证来源。
- Wi-Fi 使用 `cheapBCI-LAB` 单客户端 AP、WPA2、默认口令 `CB2-bench-only`。客户端每两秒向 192.168.4.1 的 UDP 9270 发送四字节 `CB2?`，根板把每帧发回该源地址和端口。口令公开，只限隔离的台架网络。
- BLE 设备名 `cheapBCI`，服务 0xFFE0，通知特征 0xFFE1，均使用 Bluetooth 基础 UUID。单板 250 或 500 SPS 每包 4 行，双板 250 SPS 每包 2 行。通知 110 B，需协商 ATT MTU ≥113 并订阅。实际速率取决于主机连接参数。收不到通知时检查 MTU。BLE 不能覆盖 64 路满速。
- 根板脱离堆叠，串口 115200 8N1。重启见 `CB2 READY` 后 1.8 秒内发 `SET 500 12 1 1 2\n`，依次为速率、增益、MUX、模式、预期板数。模式 0/1/2/3 对应 now/wifi/ble/bridge。成功返回 `OK` 并写 NVS。设置保留到下次修改或重刷整包。子节点忽略本地设置。根板开机发 `ARM N nodes S SPS`，故障输出 `STOP` 及条件。先为目标根板写入多板配置再断电装配，孤板发现板数不符而停止符合预期。

## Python API

在仓库根目录运行。单包调用 `decode(bytes)`，串口碎片传入 `Framer.feed(chunk)`，异步链路读取如下。

```python
import asyncio
from software import cheapbci as cb

async def main():
    args = cb.arguments(["--wifi", "192.168.4.1"])
    async for frame in cb.packets(args):
        print(frame.first, frame.rate, frame.gain, frame.counts.shape, frame.uv[0])
        break

asyncio.run(main())
```

CSV 每行记录序号、速率、增益、MUX、缺行数和各通道微伏。接收器忽略重复及过期帧。BDF 写原始码，4 ms 一个记录。缺行时另起分段，尾部不足一个记录会提示并舍去。LSL 以首包接收时间和名义采样率推算时间戳，丢行保留时间间隙。实时图显示最近三秒，按通道减中位数，文件数据保留直流分量。终止后查看 missing 与 stale_frames，禁止用重复值补齐缺失采样。
