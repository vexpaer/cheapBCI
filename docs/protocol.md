# CB2 传输协议与接口

同一份固件运行于所有板。下面的数字均为十进制，十六进制用 0x 标注。对应 [frame.h](../firmware/main/frame.h)、[node.c](../firmware/main/node.c)、[radio.c](../firmware/main/radio.c) 与 [cheapbci.py](../software/cheapbci.py)。

## 信号和时序

板间只用 J3 对 J2。同一块板 J2 在元件面，J3 在背面。下层板在平面内转 180° 后同号相接，参考[装配方向和防呆](../manufacturing/ORDER.zh-CN.md)。J1 的模拟 REF 按板接入，不在板间总线上传输。

| 脚 | 上层 J3 | 下层 J2 | 作用 |
|---|---|---|---|
| 1、2 | VBAT | VBAT | 电池主干，两触点并联 |
| 3、4、7 | GND | GND | 电源及信号回流 |
| 5 | FCLK | CLK_IN | 向下，标称 2.048 MHz |
| 6 | FSTART | ST_IN | 向下，同步启动 |
| 8 | GND | ROOT | 置低下层 GPIO11、CLKSEL 及 U8 两路低有效 OE |
| 9 | CTX / GPIO15 | PR_IN → GPIO14 | 向下传 ARM |
| 10 | CR_IN → GPIO16 | PTX / GPIO13 | 向上传 READY 和 SAMPLE |
| 11 | CHILD_N | GND | 置低上层 GPIO12 |
| 12 | 缺针 | 封孔 | 两板均无该孔 |

1. 固件对 ROOT、CHILD_N、KEY_N 同时开启内部上拉（cheapBCI 板上另配有 100 kΩ 外上拉）。所有采集模式均要求 ROOT 上拉且 J4 的 KEY_N 接地才认作 0 号；其他板必须同时检测到 ROOT 低、KEY_N 高。CHILD_N 由下一层拉低。独立 `bridge` 接收模式不驱动 AFE 与 START，允许无钥匙单板或通用 ESP32-S3 开发板在未接入堆叠时运行（`bridge_link_valid`）。U8 在根板禁用，其余层接收 CLK 和 START，经本层 R33/R34 各 22 Ω 送下一层。U3 接收 UART。RESET_N、START 和 REFEN 都有下拉。
2. 根板读 NVS，接收配置，再逐级初始化。每层释放复位等 200 ms，读 ID、写入及回读寄存器，启用基准后另等 1 s，向下送下一编号。最后一层返回总数。冷启动阶段的 14 B 控制帧（`ARM` / `READY`）采用带超时和 256 B 丢弃上限的滑窗 CRC-16 重同步（`ctrl_feed`），可跳过上电瞬间 UART 线上的毛刺字节；进入采样流后的 `SAMPLE` 行仍执行严格定长与序号校验。各板进入连续读模式，挂接 DRDY 后才向上送 READY。根板核对预期层数，在所有级就绪后拉高 START。0 板配置只允许内部源自动发现。外部模式下每层单独开本地 REF 跟随器，仅根板配置 BIAS。设置成功后 8 板冷启动可能超过 14 s。
3. 每次 DRDY 读出 3 字节状态和 24 字节数据，状态高半字节须为 0xC。逐跳 4 Mbaud，8N1，3.3 V，无流控。每板校验子帧及序号，再将本板数据放在子链前。子板每行转发，根板跳过头四行，空中首行序号为 4。序号一致无法排除相差整周期，示波器和同源模拟输入验收见[验证记录](validation.md)。
4. 第九板、板数不符、链路失步、超时、采样队列溢出或拓扑采样变化都停止本节点。已激活的根板拉低 START，各故障节点关闭本地 REFEN 并复位 AFE。上游通过超时发现子板停机。断电排查后重启，不支持热插拔。无线发送走独立队列，满时丢整批。首次提交失败且积压少于两批时等一 tick 重试一次，之后继续处理新帧。ESP-NOW 回调最多等 6 ms，用于节流。广播收包结果以接收端连续性为准。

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

- ESP-NOW v2 在信道 6 以 802.11g 24 Mbit/s 广播。最大帧 782 B，接收器也要支持 v2。普通电脑可用任意带原生 USB-C（GPIO19/20）且 ≥8 MB Flash 的通用 ESP32-S3 开发板（无需外接跳线或购买第二颗 AFE），或另一块独立 cheapBCI 单板，刷入同一固件并切换到 `bridge` 模式。它锁定上电后首个通过检查的发送 MAC，再从原生 USB Serial/JTAG 的 CDC 接口逐帧输出，主机设置的 3 Mbaud 是串口兼容参数。广播没有对端交付确认和加密，锁定 MAC 无法认证来源。
- Wi-Fi 使用 `cheapBCI-LAB` 单客户端 AP、WPA2、默认口令 `CB2-bench-only`。客户端每两秒向 192.168.4.1 的 UDP 9270 发送四字节 `CB2?`，根板把每帧发回该源地址和端口。口令公开，只限隔离的台架网络。
- BLE 设备名 `cheapBCI`，服务 0xFFE0，通知特征 0xFFE1，均使用 Bluetooth 基础 UUID。单板 250 或 500 SPS 每包 4 行，双板 250 SPS 每包 2 行。通知 110 B，需协商 ATT MTU ≥113 并订阅。实际速率取决于主机连接参数。收不到通知时检查 MTU。BLE 不能覆盖 64 路满速。
- 根板（或用作接收器的通用 ESP32-S3 开发板）在 J1 全拔状态下连接原生 USB CDC（115200）。启动后 4 秒内每隔约 250 ms 提示 `CB2 READY`，窗口内发 `SET 500 12 1 1 2\n`，依次为速率、增益、MUX、模式、预期板数。模式 0/1/2/3 对应 now/wifi/ble/bridge。成功返回 `OK` 并写 NVS。设置保留到下次修改或重刷整包。若配置为采集模式而缺少钥匙（KEY_N 未接地），窗口结束后会立即输出 `STOP` 且不驱动 AFE 与 START。子节点忽略本地设置。外部输入模式检测到 USB SOF 会停止，充电线可能无 SOF，必须安装机械互锁。根板开机发 `ARM N nodes S SPS`，故障输出 `STOP` 及条件。先为目标根板写入多板配置再断电装配，孤板发现板数不符而停止符合预期。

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
