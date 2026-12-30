# v2.2 验证记录和台架验收

2026-12-30。所有硬件结果来自设计文件、模型及整包回读。未投板、未完成厂商 DFM、未测真人或实物。下表链接保留原始输出。

## 已执行

| 检查 | 结果与边界 |
|---|---|
| [ERC](../validation/erc.rpt) / [DRC](../validation/drc.rpt) | KiCad 10.0.9，重填铺铜并检查原理图一致性。0 警告、0 错误、0 未接、0 封装差异。 |
| [网表与走线](../validation/netlist.txt) | 107 个位号，393 个电气引脚键，86 个有效网。比对导出的原理图 XML、板文件、布局定义、POS、J1 背面文字位置、J2/J3 旋转配对、供电和接收端针序。v2.2 另行断言 J4 成品孔径 0.88 mm、R50 为 5.1 kΩ、VBUS 全正面 0 过孔且距 J5 四外壳槽 ≥0.915 mm。地孔和主干线宽另行断言。孔边到顶层焊盘外接框最小 0.175 mm。 |
| [相邻平面](../validation/returns.txt) | 内层各一个连续填充区。对 28 网沿中心线以 ≤0.05 mm 步距取样，剔除同网孔的局部避让，剩余 5511 点全部有参考铜。未求解阻抗、场分布或换层回流电感。 |
| [CAM](../validation/production.txt) / [装配方向与原点](../validation/land-audit.csv) | 回读 378 个顶层锡膏图元，底面无锡膏（J5 四个外壳槽无顶层锡膏开窗，已标明收货/补焊检查）。148 过孔 + 26 插针孔 + 6 非金属化孔，另 4 个金属化槽。Gerbonara 提示 G90 位于头部之后，已按绝对公制回读并逐孔比对。97 个采购位号按脚号或无极性轴与公开焊盘中心配准；**v2.2 新增绝对 CPL 原点审计**：92 颗对称 SMT 器件的 CPL 坐标与焊盘外接框中心偏差均为 0.0000 mm，仅非对称连接器 J1（−0.5125 mm X）和 J5（+1.4975 mm X）以塑壳中心为原点并标记为 JLC 3D 预览复核项。 |
| [独立目录重建](../validation/rebuild.txt) | 从工程库、布局及路由源码重建，比较各层几何、钻孔、作业文件及 30 份图纸源、库、报表和表格。忽略 CAM 时间戳及同极性绘图顺序。 |
| [机械](../validation/mechanical.txt) | OpenSCAD 导出底座、尾套及 8 个滑板。三角网格每条边使用两次。144 条端位射线通过。连续行程按三个高度切片、横向 ±0.5 mm 计算，J1 与 J5 中心可达区间相距 3.40 mm。另按立创商城 J2（8.50 mm）与 J3（6.00 / 2.54 / 3.00 mm）实查规格校核 12.00 mm 柱高对应理论插深 5.04 mm、肩隙 0.96 mm。 |
| [固件](../validation/firmware.txt) | ESP-IDF 5.4.2 真机目标编译（`Project 2.2-5618aa5b8bc1`），8 MB 分区设置。核对源码哈希、引导程序、分区、应用偏移及合并后的逐段内容。未在芯片上运行。 |
| [C 与 Python](../validation/host.log) | 1–8 板 × 250/500/1000 SPS，拓扑真值表（含 `bridge_link_valid` 16 态）、CRC、截断、序号回绕、USB 配置重连模拟、图形、LSL 本机、CSV、BDF 逐通道读回，共 8 项 Python 测试。另以 C 验证发送失败、队列积压后下一帧恢复，21000 行对齐数据被接受、两类各 21000 行错配均被拒绝；**v2.2 新增冷启动 UART `ARM`/`READY` 控制帧故障注入重同步测试**（干净帧、前置 `0x00` 毛刺、突发噪声、假 `C2` 前缀、坏 CRC、错帧类型、256 B 上限与溢出停机）。跨机 LSL 发现待测。 |
| [主机吞吐](../validation/transport.log) | 64 路 × 1000 SPS，合成流，UDP 回环 12004 行约 1.5637 Mbit/s，Linux 伪串口 12004 行约 1.5639 Mbit/s，均 0 缺行、0 过期。另 10000 行 UDP 同时写 CSV/BDF。 |
| [相位测试代码](../tests/client.py) | 用三档采样率、八板合成信号恢复 −1 至 +1 样点的已知错位，覆盖分数偏移、回绕、断流和错误频率。未测实际跨板同步。 |

## 模型估算

[ngspice 与电源、吞吐模型](../validation/bench.txt) 的参数在 [bench.py](../tools/bench.py)。50 Hz、1 V 共模下，正输入假设 20 pF，八个负端合计 160 pF。无额外杂散时，单极点跟随器模型的共模转差模比例为 0.120%，直接并联为 1.056%。这项估算不含实际电极阻抗、运放稳定性、失调或芯片 CMRR。0.5–45 Hz 电阻热噪声模型约 0.595 µVrms。

每间隙等效往返 100 mΩ。8 板 3.7 V、根 / 从 MCU 假设 120 / 40 mA，估计电池 0.543 A、末端 3.537 V。3.0 V、355 / 120 mA 的压力情形约 1.806 A，末端 2.446 V。供电线与电芯内阻还会增加压降，需在首件实测后确定最低工作电压。v2.2 充电电阻 R50 为 5.1 kΩ（名义约 196.1 mA），5.25 V 输入、3.0 V 电芯最坏估算 U9 芯片耗散 0.441 W（典型 3.7 V 时约 0.255 W），首件充电时须实测 SOT-23-5 封装温升。

64 路满速原始数据 1.536 Mbit/s，四行一包共 782 B，250 包/s 即 1.564 Mbit/s，不含链路开销。最忙一跳 182 B × 1000 × 10 / 4000000 = 45.5%。七跳逐级转发串行时间合计 1.925 ms，靠流水线并行，另有计算、调度、组包和无线延迟。

## 首件闸门，全部待测

1. **不通电验收。** 对照装配图和丝印查 D1、J1、J4、U1、U2、U4、U7–U9。检查 U2 中心阵列、U4 EP、USB 两面触点和外壳槽焊接（**首次插线前务必确认 J5 四个外壳槽已补焊吃锡**）。量各电源对地和彼此之间有无短路，检查 SW1 过渡全程先断后通。试插两板查全部 11 对触点，量插合深度、支柱公差、排针尾端、天线线缆和防反插。验证互锁在行程中、半插和侧向施力时都无法同时接入。任何失败先停用。
2. **单板电源。** 先无 J1、无 USB，用隔离限流台源替代电芯接 RUN 和 GND，插头内保留 KEY。检查浪涌、极性和静态电流，再检查 3.3 V、BOOST、5 V、各 VCAP、VREF。核对数据手册的电压及纹波限值。记录启动到基准稳定的时间随供电、温度的变化。若 1 s 仍未稳定，延长等待再测试。
3. **充电和 USB。** 先用可吸收电流的电芯模拟器，逐一接入单板 J5，记录约 196 mA 恒流、4.20 V 恒压、终止、拔线漏电、U9 温升。确认 CHARGE 时主干断电、RUN 时不向电池充电，其他 J5 VBUS 不得被抬升。用正反两个方向的数据线测试 ROM 进入、刷写、校验、枚举及 CDC。多板测试只从根板维护。
4. **信号质量。** 依次跑内部短路、内测波、浮地模拟器，逐路做通道映射和极性测试。对比根板无线发射前后、近端和末端、三档速率的 0.5–45 Hz RMS、50/60 Hz、开关纹波、满量程和串扰。检查 REF、BIAS 稳定性和各层偏置。禁止将接地示波器或 USB 与已接 J1 的系统共地。
5. **同步。** J1 断开时用独立隔离探测方案同时观察各级 CLK、START 和 DRDY。检查过冲、时序余量、冷启动首边沿以及长时间漂移。移除有线仪器后，用同一个浮地 25 Hz 正弦源送各层 CH1，并分送参考，按 [烧录说明](../manufacturing/ORDER.zh-CN.md) 设置外部模式。分别在 1/2/4/8 板、三档采样率做多次冷启动。两板以上导出连续 CSV，运行下列相位筛查。
6. **满速和失效。** 每种组合至少记录 600 s，保存 JSON 和测试距离、信道、电池电压。检查缺行、过期帧、削顶、SPS 和带内噪声。断开再连接接收器，核实新帧继续到达（包括验证通用 ESP32-S3 开发板作 `bridge` 接收器）。断电后插入故障夹具模拟 KEY、ROOT、CHILD_N 断线和单层电源丢失，量失电端回灌及驱动冲突，确认异常时无持续 START / BIAS。逐层加负载，测电池主干和触点的峰值压降、温升、掉电复位与电池保护。禁止带电插拔。

```sh
python software/measure.py --wifi 192.168.4.1 --boards 8 --sps 1000 --seconds 600 --timeout 30 > wifi-64.json
python software/measure.py --serial COM8 --boards 8 --sps 1000 --seconds 600 --timeout 30 > now-64.json
python software/cheapbci.py --wifi 192.168.4.1 --boards 8 --samples 30000 --csv tone.csv
python software/phase.py tone.csv --hz 25 --limit 0.25
```

在相应模式分别执行。`measure.py` 对缺行、过期、削顶或速率误差超过 3% 返回失败。`phase.py` 估计各板相对根板的滞后，正数表示落后。默认 0.25 样点用于初筛，含模拟通道相位误差，结果存在整周期歧义。换另一频率并结合边沿测量确认。以上门限是台架筛查值。

## 复现

仓库根目录或解压根目录运行。Linux 需 KiCad 10.0.9 与系统 Python 的 pcbnew、g++、cc、Poppler、OpenSCAD、ImageMagick、ngspice 42。`tools/reproduce.py` 在临时目录生成文件。`fabricate.sh` 和 `guard.py` 会覆盖对应交付物，建议在工作副本中运行。

```sh
python -m pip install -r software/requirements.txt pyedflib gerbonara==1.6.3 reportlab==4.4.10
bash tests/run.sh
python tools/reproduce.py
bash tools/fabricate.sh
python tools/guard.py
python tools/bench.py
python tools/render.py
# 在另一个已加载 ESP-IDF 5.4.2 export.sh 的 shell 中
bash tools/flash_image.sh
```

刷新报价用 `python tools/stock.py tools/candidates.txt`，输出 `stock.json`。将完整结果与存档比较，确认品牌、规格、工艺和余量后才更新快照。更换型号还须更新焊盘数据。组包前更新验证记录并运行 `python tools/release.py`。
