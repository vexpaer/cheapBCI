# v2.3.1 验证与台架验收

**工程预发布，未对实物通电。仅限浮地模拟器，禁止接人体。**

## 已执行

| 检查 | 结果与证据 |
|---|---|
| KiCad 10.0.8 | [ERC](../validation/erc.rpt) 0 错误、0 警告。[DRC](../validation/drc.rpt) 0 违规、0 未接、0 封装差异，启用原理图一致性检查。规则范围见报告。 |
| 生产数据 | [网表](../validation/netlist.txt) 核对 449 个引脚键、4 层、111 顶面 SMT。 [CAM](../validation/production.txt) 核对 211 圆孔、4 金属槽、439 顶部锡膏开窗。[封装](../validation/land-audit.csv) 核对 114 个采购位号及旋转。[重建](../validation/rebuild.txt) 对比 13 个 CAM 条目与 33 个源文件、模型、表格或报告。 |
| 滑板 | [OpenSCAD 导出与射线检查](../validation/mechanical.txt) 覆盖 1–8 层。实际外壳刚度、尺寸、插头锁止和防绕过未验证。 |
| 固件 | [ESP-IDF 5.4.2 构建](https://github.com/vexpaer/cheapBCI/actions/runs/53275492958)，已校验合并镜像和版本字段。[记录](../validation/firmware.txt) |
| 主机 | [C 与 Python](../validation/host.log) 通过拓扑、SOF 与 PGOOD 组合、控制帧恢复、序号及 8 项 Python 测试。[本机 UDP 与 PTY](../validation/transport.log) 64 通道 1000 SPS 模拟零丢行。未测 RF。 |
| USB 组合 | [静态逻辑](../validation/power-states.txt) 在 J2.7 完好假设下枚举 1–8 板共 510 种插线组合，仅根板可用 USB 输入。接触开路会破坏挂起条件。 |
| 电源 | [电流、热与异常状态](design.md) 为计算和静态分析。见[八板负载与欠压公差计算](../validation/bench.txt)。 |

## 以下全部待实测

1. 断电查 J4 极性、Q1–Q4、U9 EP、U10、USB 壳脚焊接与各电源对地阻抗。两板逐脚查通断，特别核对 J2.7。检查互锁两端、中段、半插、侧向受力及尾套失效情形。任一位置能同时接触 J1 和 USB 即停用。
2. J4 空置，J1 拔除。用有保护的 5 V 数据口冷启动，记录浪涌、LOCAL、VBAT、3.3 V、AV5 和复位。重复枚举、下载、回读校验、串口与 JTAG 断点、重新插拔和内部测试波。单独接限流电池模拟器验证电池启动，再验证 USB 插拔和移除电池时不中断。逐层扩展，监测最末板电压与 U10 电流。用模拟器从 4.2 V 降到 3.0 V 再升回，记录 LOCAL 关断和重启门限、C32 斜率及振荡。八板按设计表分档加载，末板低于 2.5 V、J4 超额定值、反复重启、复位或超温均不通过。
3. 用隔离限流、可吸收电流的模拟器查预充、恒流、4.20 V 恒压、终止、复充、过载补流及安全计时。分开测 BAT 与 OUT。测 U9、U10、Q1、接头与电池温升。故障夹具上先限能，评估无 USB 和带 USB 反接、短路、输入欠压、下层误插 USB、TOP 断开及反灌。记录 BAT 最低瞬态、电流峰值、Q1 关断时间、掉电板回流和各 VBUS 电位。禁止用真实锂电池做故障注入。确认额定值和热裕度前不放行。
4. **信号质量。** 依次跑内部短路、内测波、浮地模拟器，逐路做通道映射和极性测试。对比根板无线发射前后、近端和末端、三档速率的 0.5–45 Hz RMS、50/60 Hz、开关纹波、满量程和串扰。检查 REF、BIAS 稳定性和各层偏置。禁止将接地示波器或 USB 与已接 J1 的系统共地。
5. **同步。** J1 断开时用独立隔离探测方案同时观察各级 CLK、START 和 DRDY。检查过冲、时序余量、冷启动首边沿以及长时间漂移。移除有线仪器后，用同一个浮地 25 Hz 正弦源送各层 CH1，并分送参考，按 [烧录说明](../manufacturing/ORDER.zh-CN.md) 设置外部模式。分别在 1/2/4/8 板、三档采样率做多次冷启动。两板以上导出连续 CSV，运行下列相位筛查。
6. **满速和失效。** 每种组合至少记录 600 s，保存 JSON 和测试距离、信道、电池电压。检查缺行、过期帧、削顶、SPS 和带内噪声。断开再连接接收器，核实新帧继续到达（包括验证通用 ESP32-S3 开发板作 `bridge` 接收器）。断电后插入故障夹具模拟 TOP、ROOT、CHILD_N 断线和单层电源丢失，量失电端回灌及驱动冲突，确认异常时无持续 START / BIAS。逐层加负载，测电池主干和触点的峰值压降、温升、掉电复位与电池保护。禁止带电插拔。

```sh
python software/measure.py --wifi 192.168.4.1 --boards 8 --sps 1000 --seconds 600 --timeout 30 > wifi-64.json
python software/measure.py --serial COM8 --boards 8 --sps 1000 --seconds 600 --timeout 30 > now-64.json
python software/cheapbci.py --wifi 192.168.4.1 --boards 8 --samples 30000 --csv tone.csv
python software/phase.py tone.csv --hz 25 --limit 0.25
```

在相应模式分别执行。`measure.py` 对缺行、过期、削顶或速率误差超过 3% 返回失败。`phase.py` 估计各板相对根板的滞后，正数表示落后。默认 0.25 样点用于初筛，含模拟通道相位误差，结果存在整周期歧义。换另一频率并结合边沿测量确认。以上门限是台架筛查值。

## 复现

仓库根目录或解压根目录运行。Linux 需 KiCad 10.0.8 与系统 Python 的 pcbnew、g++、cc、Poppler、OpenSCAD、ImageMagick、ngspice 44.2。`tools/reproduce.py` 在临时目录生成文件。`fabricate.sh` 和 `guard.py` 会覆盖对应交付物，建议在工作副本中运行。

```sh
python -m pip install -r software/requirements.txt pyedflib gerbonara==1.6.3 reportlab==4.4.10
bash tests/run.sh
python tools/reproduce.py
bash tools/fabricate.sh
python tools/guard.py
python tools/bench.py
python tools/power_states.py
python tools/render.py
# 在另一个已加载 ESP-IDF 5.4.2 export.sh 的 shell 中
bash tools/flash_image.sh
```

刷新报价用 `python tools/stock.py tools/candidates.txt`，输出 `stock.json`。将完整结果与存档比较，确认品牌、规格、工艺和余量后才更新快照。更换型号还须更新焊盘数据。组包前更新验证记录并运行 `python tools/release.py`。
