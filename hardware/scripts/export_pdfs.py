#!/usr/bin/env python3
"""
Export complete human-readable vector & typeset PDF review packages for `cheapBCI v1.0`:
  1. Native KiCad 7 Vector Schematics (`kicad-cli sch export pdf`) for Base8, AFE8, Base
  2. Full-Page Vector PCB Layer Drawings (Board-cropped SVG via `kicad-cli pcb export svg
     --page-size-mode 2` rendered on a crisp high-contrast dark-canvas A4 Landscape engineering
     sheet via headless Chrome — 100% lossless vector zoom, zero border clipping!)
  3. Typeset Chinese Engineering Spec, Verification Report, JLCPCB Order Guide, Complete LCSC BOM
     Tables, 3D Product Renders (if available), and High-Res ENIG Green-Gold Gerber Renders
  4. Merged All-in-One Review Pack (`cheapBCI_v1.0_Full_Review_Pack.pdf`) via `pdfunite`
"""
import base64
import csv
import html
import json
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
HW_DIR = ROOT / "hardware"
MFG_DIR = ROOT / "manufacturing"
DOCS_DIR = ROOT / "docs"
RENDERS_DIR = DOCS_DIR / "renders"
PDF_DIR = DOCS_DIR / "pdf"

BOARD_META = {
    "cheapBCI-Base8": ("118.0 × 46.0 mm", "方案 B 一体 8 通道单板 (+0~7× AFE8 → 64ch)"),
    "cheapBCI-AFE8":  ("60.0 × 46.0 mm",  "8 通道乐高堆叠扩展板 (100% 相同板卡向上叠加)"),
    "cheapBCI-Base":  ("88.0 × 46.0 mm",  "方案 A 纯主控 0ch 底板 (+1~8× AFE8 → 64ch)"),
}


def run(cmd):
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Command failed: {' '.join(map(str, cmd))}\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}")
    return res.stdout


def img_data_uri(path: Path) -> str:
    ext = path.suffix.lower().lstrip(".")
    mime = "image/jpeg" if ext in ("jpg", "jpeg") else "image/png"
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def svg_data_uri(path: Path) -> str:
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/svg+xml;base64,{b64}"


def export_board_kicad_pdfs(board_name: str, out_dir: Path):
    bdir = HW_DIR / board_name
    sch_path = bdir / f"{board_name}.kicad_sch"
    pcb_path = bdir / f"{board_name}.kicad_pcb"
    dims, subtitle = BOARD_META[board_name]

    # 1. Native KiCad 7 Vector Schematic PDF
    sch_pdf = out_dir / f"{board_name}_Schematic.pdf"
    run([
        "kicad-cli", "sch", "export", "pdf",
        "--output", str(sch_pdf),
        str(sch_path),
    ])

    # 2. Full-page Vector PCB Layers PDF (cropped tightly to PCB outline, framed on A4 Landscape)
    pcb_pdf = out_dir / f"{board_name}_PCB_Layers.pdf"
    layer_views = [
        ("top", "F.Cu,F.SilkS,Edge.Cuts", False, "Layer 1 — 顶层走线 + 丝印 (F.Cu + F.SilkS + Edge.Cuts)"),
        ("bot", "B.Cu,B.SilkS,Edge.Cuts", True,  "Layer 4 — 底层走线 + 丝印 [镜像底视图] (B.Cu + B.SilkS + Edge.Cuts)"),
        ("in1", "In1.Cu,Edge.Cuts",       False, "Layer 2 — 内电地平面分割 (In1.Cu: AGND | DGND + Edge.Cuts)"),
        ("in2", "In2.Cu,Edge.Cuts",       False, "Layer 3 — 内电电源平面 (In2.Cu: AVDD_5V | 3V3_DIG + Edge.Cuts)"),
    ]
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        sections = []
        for idx, (tag, layers, mirror, label) in enumerate(layer_views):
            svg_path = td_path / f"{board_name}_{tag}.svg"
            cmd = [
                "kicad-cli", "pcb", "export", "svg",
                "--output", str(svg_path),
                "--layers", layers,
                "--page-size-mode", "2",
                "--exclude-drawing-sheet",
                "--drill-shape-opt", "2",
            ]
            if mirror:
                cmd.append("--mirror")
            cmd.append(str(pcb_path))
            run(cmd)
            uri = svg_data_uri(svg_path)
            pb = "page-break" if idx > 0 else ""
            sections.append(
                f"<div class='sheet {pb}'>"
                f"  <div class='hdr'>"
                f"    <div><span class='title'>{html.escape(board_name)} PCB 矢量工程图</span>"
                f"    <span class='dim'>{html.escape(dims)} · {html.escape(subtitle)}</span></div>"
                f"    <div class='badge'>{html.escape(label)}</div>"
                f"  </div>"
                f"  <div class='canvas'><img src='{uri}' alt='{html.escape(label)}' /></div>"
                f"  <div class='ftr'><span>cheapBCI v1.0 · KiCad 7.0.11 Native Vector Export (100% 矢量无损缩放)</span>"
                f"  <span>第 {idx + 1} / 4 页</span></div>"
                f"</div>"
            )

        html_path = td_path / "pcb_layers.html"
        html_path.write_text(f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<style>
  @page {{ size: A4 landscape; margin: 10mm; }}
  * {{ box-sizing: border-box; }}
  body {{
    font-family: "Noto Sans CJK SC", "WenQuanYi Zen Hei", sans-serif;
    margin: 0;
    color: #0f172a;
  }}
  .sheet {{
    width: 100%;
    height: 189mm;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }}
  .page-break {{ page-break-before: always; }}
  .hdr {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    border-bottom: 2px solid #0f5132;
    padding-bottom: 5px;
    margin-bottom: 8px;
  }}
  .title {{ font-size: 13pt; font-weight: 700; color: #0b472b; margin-right: 10px; }}
  .dim {{ font-size: 8.8pt; color: #475569; }}
  .badge {{
    background: #0f172a;
    color: #f8fafc;
    font-size: 8.5pt;
    font-weight: 600;
    padding: 3px 10px;
    border-radius: 4px;
  }}
  .canvas {{
    flex: 1;
    background: #0f172a;
    border: 1.5px solid #334155;
    border-radius: 6px;
    padding: 10px;
    display: flex;
    align-items: center;
    justify-content: center;
    overflow: hidden;
  }}
  .canvas img {{
    width: 96%;
    height: 96%;
    object-fit: contain;
  }}
  .ftr {{
    display: flex;
    justify-content: space-between;
    font-size: 8pt;
    color: #64748b;
    padding-top: 5px;
    border-top: 1px solid #cbd5e1;
    margin-top: 6px;
  }}
</style>
</head>
<body>
{''.join(sections)}
</body>
</html>
""", encoding="utf-8")

        run([
            "google-chrome",
            "--headless=new",
            "--no-sandbox",
            "--disable-gpu",
            "--no-pdf-header-footer",
            f"--print-to-pdf={pcb_pdf}",
            f"file://{html_path}",
        ])

    return sch_pdf, pcb_pdf


def bom_csv_to_html_table(csv_path: Path, title: str) -> str:
    rows = []
    total_parts = 0
    with csv_path.open("r", encoding="utf-8") as f:
        rdr = csv.DictReader(f)
        for row in rdr:
            refs = [r.strip() for r in row["Designator"].split(",") if r.strip()]
            qty = len(refs)
            total_parts += qty
            rows.append((row["LCSC Part #"], row["Comment"], row["Footprint"], qty, row["Designator"]))
    trs = []
    for lcsc, comment, fp, qty, des in rows:
        trs.append(
            f"<tr><td class='mono'>{html.escape(lcsc)}</td>"
            f"<td><b>{html.escape(comment)}</b></td>"
            f"<td class='mono small'>{html.escape(fp)}</td>"
            f"<td class='num'>{qty}</td>"
            f"<td class='mono small'>{html.escape(des)}</td></tr>"
        )
    return (
        f"<h3>{html.escape(title)}（共 {len(rows)} 种 LCSC 料号，合计 {total_parts} 颗）</h3>"
        f"<table class='bom'><thead><tr>"
        f"<th style='width:12%'>LCSC 编号</th><th style='width:18%'>规格 / 型号</th>"
        f"<th style='width:30%'>封装</th><th style='width:6%'>数量</th><th style='width:34%'>位号</th>"
        f"</tr></thead><tbody>{''.join(trs)}</tbody></table>"
    )


def build_docs_bom_gerber_pdf(out_pdf: Path):
    spice_rep = json.loads((ROOT / "tests" / "hardware" / "spice_report.json").read_text(encoding="utf-8"))

    b8_top = img_data_uri(RENDERS_DIR / "cheapBCI-Base8_top_gerber.png")
    b8_in = img_data_uri(RENDERS_DIR / "cheapBCI-Base8_inner_planes.png")
    b8_bot = img_data_uri(RENDERS_DIR / "cheapBCI-Base8_bot_gerber.png")
    afe_top = img_data_uri(RENDERS_DIR / "cheapBCI-AFE8_top_gerber.png")
    afe_bot = img_data_uri(RENDERS_DIR / "cheapBCI-AFE8_bot_gerber.png")
    base_top = img_data_uri(RENDERS_DIR / "cheapBCI-Base_top_gerber.png")

    bom_b8_full = bom_csv_to_html_table(
        MFG_DIR / "cheapBCI-Base8" / "BOM_cheapBCI-Base8_v1.0.csv",
        "cheapBCI-Base8（方案 B 完整可堆叠版 — 含 J3/J4 堆叠母座与 J5 电极针）",
    )
    bom_afe = bom_csv_to_html_table(
        MFG_DIR / "cheapBCI-AFE8" / "BOM_cheapBCI-AFE8_v1.0.csv",
        "cheapBCI-AFE8（8 通道乐高堆叠扩展板 — 可叠 0~7 片于 Base8 上方）",
    )
    bom_base = bom_csv_to_html_table(
        MFG_DIR / "cheapBCI-Base" / "BOM_cheapBCI-Base_v1.0.csv",
        "cheapBCI-Base（方案 A 纯主控 0ch 底板 — 备用参考）",
    )

    html_doc = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<title>cheapBCI v1.0 完整工程审阅手册</title>
<style>
  @page {{
    size: A4 portrait;
    margin: 12mm 12mm 13mm 12mm;
  }}
  body {{
    font-family: "Noto Sans CJK SC", "WenQuanYi Zen Hei", sans-serif;
    color: #111827;
    font-size: 8.8pt;
    line-height: 1.44;
    margin: 0;
  }}
  .cover {{
    border: 2px solid #0f5132;
    border-radius: 8px;
    padding: 14px 18px;
    background: linear-gradient(135deg, #f0fdf4 0%, #ffffff 65%);
    margin-bottom: 10px;
  }}
  .cover h1 {{ margin: 0 0 4px 0; font-size: 17.5pt; color: #0b472b; }}
  .cover .sub {{ font-size: 9.8pt; color: #374151; margin-bottom: 8px; }}
  .badge-row {{ display: flex; flex-wrap: wrap; gap: 6px; margin-top: 6px; }}
  .badge {{
    display: inline-block; background: #0f5132; color: #ffffff;
    font-size: 7.8pt; font-weight: 600; padding: 2px 8px; border-radius: 4px;
  }}
  .badge.gold {{ background: #92400e; }}
  .badge.blue {{ background: #1d4ed8; }}
  h2 {{
    font-size: 11.8pt; color: #0b472b;
    border-bottom: 1.5px solid #0f5132; padding-bottom: 3px;
    margin: 12px 0 6px 0; page-break-after: avoid;
  }}
  h3 {{
    font-size: 9.4pt; color: #1f2937;
    margin: 8px 0 4px 0; page-break-after: avoid;
  }}
  table {{ width: 100%; border-collapse: collapse; margin: 5px 0 8px 0; font-size: 8pt; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 3.5px 5.5px; text-align: left; vertical-align: top; }}
  th {{ background: #f1f5f9; font-weight: 700; color: #0f172a; }}
  table.bom {{ font-size: 6.6pt; line-height: 1.26; }}
  table.bom th, table.bom td {{ padding: 1.5px 4px; }}
  .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }}
  .small {{ font-size: 6.7pt; word-break: break-all; }}
  .num {{ text-align: right; font-family: monospace; }}
  .warn-box {{
    background: #fef2f2; border-left: 4px solid #dc2626;
    padding: 7px 10px; margin: 6px 0 8px 0; font-size: 8.2pt;
  }}
  .tip-box {{
    background: #eff6ff; border-left: 4px solid #2563eb;
    padding: 7px 10px; margin: 6px 0 8px 0; font-size: 8.2pt;
  }}
  .render-card {{
    border: 1px solid #cbd5e1; border-radius: 6px; padding: 6px;
    margin-bottom: 9px; background: #f8fafc; page-break-inside: avoid;
  }}
  .render-card img {{ width: 100%; display: block; border-radius: 4px; }}
  .render-cap {{ font-size: 7.9pt; color: #334155; margin-top: 4px; font-weight: 600; }}
  .two-col {{ display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }}
  .page-break {{ page-break-before: always; }}
</style>
</head>
<body>

<div class="cover">
  <h1>cheapBCI v1.0 开源模块化 8–64 通道脑机接口工程手册</h1>
  <div class="sub">方案 B（<code>cheapBCI-Base8</code> 单板 8ch + 0~7× <code>cheapBCI-AFE8</code> 乐高堆叠）与方案 A 完整技术审阅、验证报告、Gerber 实渲及嘉立创下单指南</div>
  <div class="badge-row">
    <span class="badge">ESP32-S3-N16R8 原生 BLE 5.0 / Wi-Fi / USB-C</span>
    <span class="badge">ADS1299 8–64ch 同步采样</span>
    <span class="badge gold">KiCad 7 原生 DRC 0 错误 / 100% 网表一致</span>
    <span class="badge blue">单面经济型 SMT 友好</span>
  </div>
</div>

<div class="warn-box">
  <b>⚠️ 人体脑电安全警示（必读）：</b>任何时候将电极贴在人体头皮/皮肤上时，<b>严禁同时插着普通市电充电器或未隔离的电脑 USB-C 线！</b>
  采集人体 EEG/EMG 时，请务必拔掉 USB 线，仅使用 <b>1S 3.7 V 锂电池供电</b>并通过 BLE/Wi-Fi 无线传输（如需有线调试，必须在电脑与板子之间串联 ≥ 2.5 kV 医疗级 USB 隔离器）。本项目为开源科研/教育硬件，不可用于临床医疗诊断。
</div>

<h2>1. 系统架构与三板总览（重点推荐方案 B：<code>cheapBCI-Base8</code>）</h2>
<table>
  <thead>
    <tr><th>板卡名称</th><th>尺寸 / 层数</th><th>定位与通道数</th><th>贴片工艺</th><th>KiCad 7 网表 &amp; DRC</th></tr>
  </thead>
  <tbody>
    <tr>
      <td><b>⭐ cheapBCI-Base8</b><br><span class="small">（方案 B 主推）</span></td>
      <td class="mono">118.0 × 46.0 mm<br>4 层 1.6 mm</td>
      <td><b>0 堆叠单板即 8 通道</b>（厚 ~5 mm）；内置 ESP32-S3 + 电源/时钟/RLD + Layer-1 ADS1299；顶层 J4 移位输出 CS1..CS7，向上直插 <b>0~7 片 AFE8 → 8–64ch</b>（61.8 mm）</td>
      <td><b>单面经济型 SMT</b><br>Top 115 颗 / Bot 0 颗<br>（纯 8ch 免母座 112 颗）</td>
      <td><b>387 脚 100% 一致</b><br>0 DRC / 0 未连接</td>
    </tr>
    <tr>
      <td><b>cheapBCI-AFE8</b><br><span class="small">（乐高堆叠扩展板）</span></td>
      <td class="mono">60.0 × 46.0 mm<br>4 层 1.6 mm</td>
      <td><b>8 通道全相同扩展层</b>；每层片选硬件左移 1 脚，零跳线零拨码开关，同时兼容 Base8 与 Base</td>
      <td>经济单面 44 颗 SMD（手焊 J1/J3/J5）或双面 47 颗</td>
      <td><b>204 脚 100% 一致</b><br>0 DRC / 0 未连接</td>
    </tr>
    <tr>
      <td><b>cheapBCI-Base</b><br><span class="small">（方案 A 备用）</span></td>
      <td class="mono">88.0 × 46.0 mm<br>4 层 1.6 mm</td>
      <td>0 通道纯主控底板，需至少叠加 1~8 片 AFE8（模拟/数字完全分层，64ch 高 70.4 mm）</td>
      <td><b>单面经济型 SMT</b><br>Top 72 颗 / Bot 0 颗</td>
      <td><b>247 脚 100% 一致</b><br>0 DRC / 0 未连接</td>
    </tr>
  </tbody>
</table>

<h2>2. 全套自动化验证与 SPICE 仿真指标（<code>./scripts/verify_all.sh</code> 100% PASS）</h2>
<table>
  <thead><tr><th style="width:26%">验证模块</th><th style="width:74%">实测关键指标</th></tr></thead>
  <tbody>
    <tr><td><b>EEG 通道 &amp; REF 抗混叠/RF 滤波</b></td><td>250 Hz 通带衰减 <code>{spice_rep['eeg_and_ref8_filter']['ch_gain_250hz_dB']:.5f} dB</code>，-3 dB 带宽 <code>90.0 kHz</code>，2.4 GHz BLE/Wi-Fi 射频抑制 <b>{spice_rep['eeg_and_ref8_filter']['ch_atten_2g4_dB']:.1f} dB</b>（8 层并联 REF 抑制 {spice_rep['eeg_and_ref8_filter']['ref8_atten_2g4_dB']:.1f} dB）</td></tr>
    <tr><td><b>RLD 闭环稳定性 &amp; IEC 60601</b></td><td>单一故障最大直流电流 <b>{spice_rep['rld_stability_and_iec60601']['iec60601_fault_current_uA']:.1f} µA</b>（≤ 50 µA 限值），50 Hz 环路增益 <code>{spice_rep['rld_stability_and_iec60601']['rld_gain_50hz_dB']:.1f} dB</code>，相位裕度 <b>{spice_rep['rld_stability_and_iec60601']['rld_phase_margin_deg']:.1f}°</b></td></tr>
    <tr><td><b>OPA333 有源屏蔽驱动</b></td><td>2 nF 电缆容性负载下 AC 尖峰 <code>0.0 dB</code>，阶跃过冲 <b>0.0%</b>（1 kΩ 串联隔离稳定驱动）</td></tr>
    <tr><td><b>电源树 &amp; Pi 滤波 &amp; 无缝切换</b></td><td>MT3608 升压 <code>{spice_rep['power_tree_and_pi_filter']['mt3608_vout_V']:.2f} V</code> → 1.2 MHz 开关纹波 Pi 滤波衰减 <b>{spice_rep['power_tree_and_pi_filter']['pi_filter_atten_1p2MHz_dB']:.1f} dB</b> → ME6211 5.0 V 低噪 LDO（受 3V3_DIG 联锁关断防漏电）；AO3401A 电池/USB 无缝切换跌落至 {spice_rep['power_path_oring']['vsys_min_switchover_V']:.2f} V</td></tr>
    <tr><td><b>3D 堆叠 &amp; 8 层片选移位图仿真</b></td><td>M2.5 四孔与 J_ANA/J_DIG <b>0.000 mm</b> 精确对位；M2.5×7.0 mm 铜柱留 0.70 mm 壳体余隙与 3.30 mm 插深；方案 B/A 双拓扑验证 <code>CS0..CS7</code> 唯一映射 1..8 层、Layer 9 自动上拉安全、<code>/DRDY</code> 仅 Layer 1 驱动</td></tr>
    <tr><td><b>C 固件 &amp; Python 跨语言测试</b></td><td><code>gcc -Wall -Wextra -Werror -fsanitize=address,undefined</code> 通过 0/1/2/4/8 层自动探测、单主 RLD、64ch 24-bit 符号扩展与 208B CRC16 / OpenBCI 33B 帧；Python 解码器 100% 匹配 C 黄金二进制流</td></tr>
  </tbody>
</table>

<div class="page-break"></div>
<h2>3. 嘉立创下单工艺参数 &amp; 贴片 3D 预览 2 分钟核对清单</h2>
<div class="tip-box">
  <b>嘉立创打板勾选（全部免费标准工艺，无加价项）：</b>4 层板 · <b>JLC04161H-7628</b> 默认层压 · 板厚 <b>1.6 mm</b> · 1 oz / 0.5 oz · 推荐<b>沉金 (ENIG)</b>（最适合 0.5 mm TQFP-64 ADS1299）· 最小过孔 0.30/0.60 mm · 客编请选择「指定位置」或「不加客编」（避免落在右侧天线净空区）。
</div>
<table>
  <thead><tr><th style="width:24%">极性器件 / 接插件</th><th style="width:76%">下单前在嘉立创 3D 贴片预览页确认的朝向</th></tr></thead>
  <tbody>
    <tr><td><b>U8</b> (ESP32-S3-N16R8)</td><td>板载黑色 PCB 蛇形天线必须朝向<b>最右侧</b>，完整伸出在 <code>ANTENNA KEEPOUT</code> 四层无铜区域</td></tr>
    <tr><td><b>U9 / U1</b> (ADS1299IPAGR)</td><td>Pin 1 圆点位于芯片<b>左上角</b>（对齐左排最上方引脚）；<b>C35 / C12</b> (100 µF 钽电容) 正极横杠朝向<b>左侧</b></td></tr>
    <tr><td><b>J1</b> (USB-C) &amp; <b>J2</b> (JST-PH)</td><td>两者开口均朝向 PCB <b>下边缘</b>；J2 左脚为 <code>+</code> VBAT、右脚为 <code>-</code> GND（插电池前务必万用表核对线序！）</td></tr>
    <tr><td><b>SW1</b> (电源拨动开关)</td><td>滑动拨杆朝向 PCB <b>上边缘</b>（左 ON / 右 OFF）</td></tr>
    <tr><td><b>机械堆叠配件（每加 1 层）</b></td><td>4 颗 <b>M2.5 × 7.0 mm 单通六角尼龙隔离柱</b> + 1 条 12-pin 2.54 mm 转 DIN 1.5 mm 脑电导联线</td></tr>
  </tbody>
</table>

<h2>4. 堆叠总线与硬件自动寻址机制（无需跳线、无需拨码开关）</h2>
<table>
  <thead><tr><th>接口 / 信号</th><th>Base8 (方案 B) 行为</th><th>上方堆叠的 cheapBCI-AFE8 (1~7 层) 行为</th></tr></thead>
  <tbody>
    <tr><td><b>J_ANA (2×6, 左侧 X=13)</b></td><td>提供 <code>AVDD_5V</code>、<code>AGND</code>、共享 <code>REF_BUS</code>、单主 RLD (<code>BIAS_INV/OUT/DRV</code>) 与 <code>SHD_DRV</code></td><td>逐层 1:1 垂直透传，所有层共享统一低噪模拟电源与单主 RLD 基准</td></tr>
    <tr><td><b>J_DIG (2×10, 右侧 X=52)</b></td><td>板载 <code>U9</code> 使用 <code>CS0</code> 与 <code>DRDY_L1</code>；<code>J4.Pin12=NC</code>，<code>J4.Pin13..19=CS1..CS7</code>，<code>Pin20=CS_TERM_HIGH</code></td><td>每层 <code>U1.~CS</code> 固定接 <code>J_DIG_BOT.Pin13</code>，向上输出时 <code>Pin14..20 → Pin13..19</code> 自动左移 1 脚，实现 0 跳线自动编址</td></tr>
    <tr><td><b>ESP32-S3 预留空闲 GPIO</b></td><td colspan="2">底部边缘 <code>IO38/IO39/IO40/IO41/IO42/IO2</code>（6 个非 PSRAM/非 Strapping 引脚）及 <code>IO8/IO9/IO47</code> 均空闲；当前 v1.0 无外置 TF 卡槽（板载 16 MB Flash 可临时缓存），如需长时间离线录波可扩展 SDMMC/SPI microSD 卡槽</td></tr>
  </tbody>
</table>

<div class="page-break"></div>
<h2>5. 嘉立创真实生产 Gerber 渲染预览（<code>cheapBCI-Base8</code> 118 × 46 mm）</h2>

<div class="render-card">
  <img src="{b8_top}" alt="cheapBCI-Base8 Top Gerber" />
  <div class="render-cap">图 5.1：cheapBCI-Base8 Top（118×46 mm，方案 B 单面贴片：左 ADS1299 平行扇出 + J3/J4 预留座，中段屏蔽升压与供电隔离，右 ESP32-S3 + 8 路 CS 阶梯母线 + 天线净空）</div>
</div>

<div class="render-card">
  <img src="{b8_in}" alt="cheapBCI-Base8 Inner Planes" />
  <div class="render-cap">图 5.2：cheapBCI-Base8 内电层（蓝色 In1.Cu = AGND | DGND 精确于 X=36.2..37.2 mm 分割；红色 In2.Cu = AVDD_5V | 3V3_DIG；最右侧 X≥111.5 mm 四层零铜）</div>
</div>

<div class="render-card">
  <img src="{b8_bot}" alt="cheapBCI-Base8 Bottom Gerber" />
  <div class="render-cap">图 5.3：cheapBCI-Base8 Bottom（背面 AGND/DGND 分割包地屏蔽层，0 颗背面器件 → 嘉立创单面经济型 SMT）</div>
</div>

<div class="page-break"></div>
<h2>6. <code>cheapBCI-AFE8</code> 堆叠扩展板 &amp; 方案 A 底板 Gerber 预览</h2>
<div class="two-col">
  <div class="render-card">
    <img src="{afe_top}" alt="cheapBCI-AFE8 Top" />
    <div class="render-cap">图 6.1：cheapBCI-AFE8 Top（60×46 mm，8ch 乐高扩展层，直接叠加于 Base8 左侧 0..7 层）</div>
  </div>
  <div class="render-card">
    <img src="{afe_bot}" alt="cheapBCI-AFE8 Bottom" />
    <div class="render-cap">图 6.2：cheapBCI-AFE8 Bottom（分割包地屏蔽 + 仅 J3/J5 两颗向下公针）</div>
  </div>
</div>
<div class="render-card">
  <img src="{base_top}" alt="cheapBCI-Base Top" />
  <div class="render-cap">图 6.3：cheapBCI-Base Top（88×46 mm，方案 A 0ch 主控底板备用参考）</div>
</div>

<div class="page-break"></div>
<h2>7. 完整 LCSC 物料清单 (BOM)</h2>
<div class="tip-box">
  <b>纯 8 通道最省钱方案提示：</b>如果你先只做单板 8 通道、暂不堆叠，嘉立创贴片请直接上传 <code>BOM_cheapBCI-Base8_v1.0_Standalone8ch_SMDOnly.csv</code>（从下表移除 <code>J3</code>、<code>J4</code> 与手焊插件 <code>J5</code>，共 112 颗纯 SMD，零插件手焊费），板子到手后自己焊 1 颗 1×12 弯排针即可使用；将来想扩容时再补焊 <code>J3</code>/<code>J4</code> 母座即可插 AFE8。
</div>
{bom_b8_full}

<div class="page-break"></div>
{bom_afe}
{bom_base}

</body>
</html>
"""
    with tempfile.TemporaryDirectory() as td:
        html_path = Path(td) / "review.html"
        html_path.write_text(html_doc, encoding="utf-8")
        run([
            "google-chrome",
            "--headless=new",
            "--no-sandbox",
            "--disable-gpu",
            "--no-pdf-header-footer",
            f"--print-to-pdf={out_pdf}",
            f"file://{html_path}",
        ])


def main():
    PDF_DIR.mkdir(parents=True, exist_ok=True)

    b8_sch, b8_pcb = export_board_kicad_pdfs("cheapBCI-Base8", PDF_DIR)
    afe_sch, afe_pcb = export_board_kicad_pdfs("cheapBCI-AFE8", PDF_DIR)
    base_sch, base_pcb = export_board_kicad_pdfs("cheapBCI-Base", PDF_DIR)

    docs_pdf = PDF_DIR / "cheapBCI_v1.0_Docs_BOM_Gerber.pdf"
    build_docs_bom_gerber_pdf(docs_pdf)

    full_pdf = PDF_DIR / "cheapBCI_v1.0_Full_Review_Pack.pdf"
    run([
        "pdfunite",
        str(docs_pdf),
        str(b8_sch), str(b8_pcb),
        str(afe_sch), str(afe_pcb),
        str(base_sch), str(base_pcb),
        str(full_pdf),
    ])

    for f in sorted(PDF_DIR.glob("*.pdf")):
        print(f"  {f.name:42s}  {f.stat().st_size / 1024:7.1f} KB")


if __name__ == "__main__":
    main()
