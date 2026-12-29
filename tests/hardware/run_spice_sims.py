#!/usr/bin/env python3
"""
Genuine ngspice-42 Analog, RF-EMI, RLD Stability & Power-Path Simulation Suite for cheapBCI v1.0.
Verifies all critical analog and power circuits mathematically and saves a structured report.
"""
import json
import math
import re
import subprocess
import tempfile
from pathlib import Path

REPORT_PATH = Path(__file__).resolve().parent / "spice_report.json"


def run_ngspice(netlist: str) -> str:
    with tempfile.NamedTemporaryFile("w", suffix=".cir", delete=False) as f:
        f.write(netlist)
        cir_path = f.name
    try:
        res = subprocess.run(
            ["ngspice", "-b", cir_path],
            capture_output=True, text=True, timeout=30, check=True,
        )
        return res.stdout + "\n" + res.stderr
    finally:
        Path(cir_path).unlink(missing_ok=True)


def parse_meas(output: str, name: str) -> float:
    # ngspice prints: `name = 1.2345e+00 ...`
    m = re.search(rf"^\s*{re.escape(name)}\s*=\s*([+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)", output, re.M | re.I)
    if not m:
        raise RuntimeError(f"Failed to parse ngspice measure '{name}' from:\n{output}")
    return float(m.group(1))


def sim_1_eeg_input_and_ref_filter():
    """Verify EEG channel RC filter (4.7k + 100pF) and 8-layer stacked REF_BUS loading."""
    cir = """* cheapBCI EEG Input & 8-Layer Stacked REF_BUS Filter
Vin src 0 AC 1
* Single EEG channel: 10k skin-electrode + 4.7k series + 100pF C0G + 20pF ADS1299 Cin
Rskin1 src e1 10k
Rfilt1 e1 in1 4.7k
Cfilt1 in1 0 100p
Cin1 in1 0 20p

* 8-Layer Stacked REF_BUS: 10k ref electrode + 4.7k series + 8x(100pF + 20pF) parallel stack load
RskinR src er 10k
RfiltR er refbus 4.7k
CfiltR refbus 0 800p
CinR refbus 0 160p

.control
ac dec 40 0.1 5G
meas ac ch_gain_250hz find vdb(in1) at=250
meas ac ch_f3db when vdb(in1)=-3
meas ac ch_atten_2g4 find vdb(in1) at=2.4G
meas ac ref8_gain_250hz find vdb(refbus) at=250
meas ac ref8_f3db when vdb(refbus)=-3
meas ac ref8_atten_2g4 find vdb(refbus) at=2.4G
quit
.endc
.end
"""
    out = run_ngspice(cir)
    res = {
        "ch_gain_250hz_dB": parse_meas(out, "ch_gain_250hz"),
        "ch_f3db_Hz": parse_meas(out, "ch_f3db"),
        "ch_atten_2g4_dB": parse_meas(out, "ch_atten_2g4"),
        "ref8_gain_250hz_dB": parse_meas(out, "ref8_gain_250hz"),
        "ref8_f3db_Hz": parse_meas(out, "ref8_f3db"),
        "ref8_atten_2g4_dB": parse_meas(out, "ref8_atten_2g4"),
    }
    assert res["ch_gain_250hz_dB"] > -0.01, f"EEG passband droop too high: {res}"
    assert res["ch_atten_2g4_dB"] < -80.0, f"2.4GHz RF attenuation insufficient: {res}"
    assert res["ref8_gain_250hz_dB"] > -0.05, f"8-layer REF_BUS droop at 250Hz too high: {res}"
    assert res["ref8_f3db_Hz"] > 5000.0, f"8-layer REF_BUS bandwidth too low: {res}"
    return res


def sim_2_rld_stability_and_safety():
    """Verify RLD loop gain, phase margin across 8-layer parasitic loading, and IEC 60601 fault limit."""
    cir = """* cheapBCI Shared RLD Loop Stability (Baseboard 1M||1.5nF + 100k + 8-Layer Stack Parasitics)
* Model ADS1299 BIAS op-amp: Aol=100dB (1e5), GBW=1MHz (pole at 10Hz), Rout=50 Ohm
Vtest v_in 0 AC 1
* 8-layer summing resistor network (64ch avg ~ 150k/64 = 2.34k effective, worst case single ch 150k)
Rsense v_in bias_inv 20k
* 8-layer connector & board parasitic capacitance on BIAS_INV (~120pF worst case)
Cpar_inv bias_inv 0 120p
* Feedback compensation on Baseboard: 1M || 1.5nF
Rfb bias_inv bias_out 1Meg
Cfb bias_inv bias_out 1.5n
* Inverting op-amp behavioral macro (Aol=1e5, fp=10Hz)
Gamp 0 amp_i 0 bias_inv 1e-1
Ramp amp_i 0 1Meg
Camp amp_i 0 15.915n
Eout bias_out 0 amp_i 0 1.0
* Patient current-limiting resistor 100k + body impedance (10k + 200pF)
Rlim bias_out bias_drv 100k
Rbody bias_drv body 10k
Cbody body 0 200p

* DC Fault test: 5.0V rail shorted directly to BIAS_OUT -> patient grounded
Vfault f_src 0 DC 5.0
Rlim_f f_src f_pat 100k
Rpat_f f_pat 0 1k

.control
op
let fault_ua = (v(f_src) - v(f_pat)) / 100e3 * 1e6
print fault_ua
ac dec 40 0.1 10Meg
meas ac rld_gain_50hz find vdb(bias_out) at=50
meas ac rld_gain_60hz find vdb(bias_out) at=60
meas ac rld_bw_hz when vdb(bias_out)=0 fall=1
meas ac rld_phase_at_0db find vp(bias_out) at=rld_bw_hz
quit
.endc
.end
"""
    out = run_ngspice(cir)
    m_f = re.search(r"fault_ua\s*=\s*([+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)", out)
    fault_ua = float(m_f.group(1))
    gain_50 = parse_meas(out, "rld_gain_50hz")
    gain_60 = parse_meas(out, "rld_gain_60hz")
    bw = parse_meas(out, "rld_bw_hz")
    ph_rad = parse_meas(out, "rld_phase_at_0db")
    # Convert phase (radians in ngspice vp()!) to degrees and compute phase margin
    ph_deg = math.degrees(ph_rad) % 360.0
    # Inverting feedback loop has 180 deg nominal inversion; margin to 0/360 deg instability:
    pm_deg = min(ph_deg, 360.0 - ph_deg)
    res = {
        "iec60601_fault_current_uA": round(fault_ua, 3),
        "rld_gain_50hz_dB": round(gain_50, 2),
        "rld_gain_60hz_dB": round(gain_60, 2),
        "rld_unity_bw_Hz": round(bw, 1),
        "rld_phase_margin_deg": round(pm_deg, 1),
    }
    assert fault_ua <= 50.0, f"Fault current exceeds 50 uA limit: {fault_ua} uA"
    assert gain_50 > 20.0 and gain_60 > 20.0, f"RLD 50/60Hz rejection too low: {res}"
    assert pm_deg > 45.0, f"RLD phase margin unstable: {pm_deg} deg"
    return res


def sim_3_opa333_shield_driver():
    """Verify OPA333 unity-gain shield driver stability with 1k isolation into 2nF shielded cable."""
    cir = """* OPA333 Unity-Gain Shield Driver with 1k Output Isolation Resistor into 2nF Cable
Vin inp 0 PULSE(2.4 2.6 10u 1u 1u 200u 500u) AC 1
* OPA333 macromodel: GBW=350kHz, Aol=130dB, Rout=200 Ohm
Gop 0 n1 inp out_int 1e-1
Rop n1 0 31.6Meg
Cop n1 0 14.4n
Ebuf out_drv 0 n1 0 1.0
Rout out_drv out_int 200
* 1k isolation resistor isolates capacitive shield load from op-amp feedback node!
Riso out_int shd_drv 1k
Ccable shd_drv 0 2n

.control
tran 1u 150u
meas tran shd_peak max v(shd_drv)
meas tran shd_final find v(shd_drv) at=140u
ac dec 40 1 10Meg
meas ac shd_peak_db max vdb(shd_drv)
meas ac shd_bw_hz when vdb(shd_drv)=-3
quit
.endc
.end
"""
    out = run_ngspice(cir)
    peak_v = parse_meas(out, "shd_peak")
    final_v = parse_meas(out, "shd_final")
    peak_db = parse_meas(out, "shd_peak_db")
    bw = parse_meas(out, "shd_bw_hz")
    overshoot_pct = max(0.0, (peak_v - final_v) / 0.2 * 100.0)
    res = {
        "cable_cap_nF": 2.0,
        "ac_peaking_dB": round(peak_db, 3),
        "step_overshoot_pct": round(overshoot_pct, 2),
        "bandwidth_Hz": round(bw, 1),
    }
    assert peak_db < 0.5, f"OPA333 shield driver peaking too high: {res}"
    assert overshoot_pct < 5.0, f"OPA333 step ringing too high: {res}"
    return res


def sim_4_power_tree_and_ripple():
    """Verify MT3608 5.52V feedback divider, Pi-filter 1.2MHz switching ripple rejection, and Battery ADC divider."""
    cir = """* Power Tree Verification: MT3608 FB Divider + Ferrite Pi Filter + Battery ADC Divider
* 1. MT3608 Feedback (Vref = 0.6V, Rtop = 82k, Rbot = 10k)
Vboost v_boost_dc 0 DC 5.52
Rfb_top v_boost_dc v_fb 82k
Rfb_bot v_fb 0 10k

* 2. Ferrite Pi Filter (22uF -> GZ1608D601TF ~ 600R@100MHz, ~20R+2uH@1.2MHz -> 10uF) at 1.2MHz boost ripple
Vrip v_b_ac 0 AC 1
Lfb v_b_ac n_fb 1.5u
Rfb_ac n_fb v_ldo_in 20
Cldo_in v_ldo_in 0 10u
Rload_a v_ldo_in 0 62.5

* 3. Battery ADC Divider (VBAT = 4.2V & 3.0V -> 100k/100k + 100nF)
Vbat_hi bat_hi 0 DC 4.2
Rb1h bat_hi adc_hi 100k
Rb2h adc_hi 0 100k
Vbat_lo bat_lo 0 DC 3.0
Rb1l bat_lo adc_lo 100k
Rb2l adc_lo 0 100k

.control
op
print v(v_fb) v(adc_hi) v(adc_lo)
ac dec 40 1k 100Meg
meas ac pi_atten_1m2 find vdb(v_ldo_in) at=1.2Meg
quit
.endc
.end
"""
    out = run_ngspice(cir)
    vfb = float(re.search(r"v\(v_fb\)\s*=\s*([0-9.eE+-]+)", out).group(1))
    adc_hi = float(re.search(r"v\(adc_hi\)\s*=\s*([0-9.eE+-]+)", out).group(1))
    adc_lo = float(re.search(r"v\(adc_lo\)\s*=\s*([0-9.eE+-]+)", out).group(1))
    pi_atten = parse_meas(out, "pi_atten_1m2")
    # Effective boost voltage when Vfb = 0.600V
    v_boost_exact = 0.6 * (1.0 + 82.0 / 10.0)
    res = {
        "mt3608_vout_V": round(v_boost_exact, 4),
        "mt3608_vfb_at_5v52_V": round(vfb, 4),
        "ldo5_headroom_V": round(v_boost_exact - 5.0, 4),
        "pi_filter_atten_1p2MHz_dB": round(pi_atten, 2),
        "bat_adc_at_4v2_V": round(adc_hi, 3),
        "bat_adc_at_3v0_V": round(adc_lo, 3),
        "bat_divider_quiescent_uA": round(4.2 / 200e3 * 1e6, 2),
    }
    assert abs(vfb - 0.600) < 0.002, f"MT3608 Vfb mismatch: {vfb}"
    assert res["ldo5_headroom_V"] >= 0.45, "Insufficient LDO headroom!"
    assert pi_atten < -40.0, f"Pi filter 1.2MHz attenuation too weak: {pi_atten}"
    assert 0.1 < adc_lo < adc_hi < 2.5, "Battery ADC out of ESP32-S3 ADC1 linear range!"
    return res


def sim_5_power_path_oring():
    """Verify AO3401A P-MOSFET + SS34 Schottky seamless USB/LiPo power-path ORing (0 reverse battery current)."""
    cir = """* AO3401A + SS34 Seamless USB/Battery Power-Path ORing
.model D_SS34 D(IS=2e-5 N=1.05 RS=0.06 BV=40)
.model PMOS_AO3401 PMOS(LEVEL=1 VTO=-0.9 KP=12 W=1 L=1 RD=0.025 RS=0.025)

* LiPo Battery 3.7V with 80mOhm internal R
Vbat bat_src 0 DC 3.7
Rbat bat_src vbat 0.08

* USB VBUS pulses OFF (0..1ms) -> ON 5.0V (1..2ms) -> OFF (2..3ms)
Vbus vbus 0 PULSE(0 5.0 1m 20u 20u 1m 4m)
Rgpd vbus 0 100k

* SS34 Schottky: Anode=VBUS, Cathode=V_SYS
D1 vbus vsys D_SS34

* AO3401A P-MOSFET: Drain=VBAT, Gate=VBUS, Source=V_SYS, Bulk=Source (body diode D->S!)
M1 vbat vbus vsys vsys PMOS_AO3401
Dbody vbat vsys D_SS34

* System load: 350mA equivalent + 44uF bulk capacitance
Csys vsys 0 44u
Rload vsys 0 12

.control
tran 5u 3m uic
meas tran vsys_bat_mode find v(vsys) at=0.8m
meas tran vsys_usb_mode find v(vsys) at=1.8m
meas tran ibat_bat_mode find i(Vbat) at=0.8m
meas tran ibat_usb_mode find i(Vbat) at=1.8m
meas tran vsys_min_dip min v(vsys) from=0.5m to=2.8m
quit
.endc
.end
"""
    out = run_ngspice(cir)
    v_bat_m = parse_meas(out, "vsys_bat_mode")
    v_usb_m = parse_meas(out, "vsys_usb_mode")
    # Note: in SPICE i(Vbat) is negative when sourcing current out of Vbat+, positive if reverse-charging!
    i_bat_m = -parse_meas(out, "ibat_bat_mode") * 1e3  # mA sourced
    i_usb_rev = parse_meas(out, "ibat_usb_mode") * 1e6  # uA reverse into battery
    v_dip = parse_meas(out, "vsys_min_dip")
    res = {
        "vsys_battery_mode_V": round(v_bat_m, 3),
        "vsys_usb_mode_V": round(v_usb_m, 3),
        "ibat_battery_mode_mA": round(i_bat_m, 1),
        "ibat_usb_reverse_leak_uA": round(i_usb_rev, 3),
        "vsys_min_switchover_V": round(v_dip, 3),
    }
    assert v_bat_m > 3.55, f"Excessive battery-mode drop across AO3401A: {res}"
    assert v_usb_m > 4.50, f"USB mode V_SYS too low: {res}"
    assert abs(i_usb_rev) < 50.0, f"Reverse leakage into LiPo during USB mode!: {res}"
    assert v_dip > 3.40, f"Switchover brownout dip below 3.4V: {res}"
    return res


def main():
    print("=== Running ngspice-42 Analog & Power Verification Suite ===")
    report = {
        "eeg_and_ref8_filter": sim_1_eeg_input_and_ref_filter(),
        "rld_stability_and_iec60601": sim_2_rld_stability_and_safety(),
        "opa333_shield_driver": sim_3_opa333_shield_driver(),
        "power_tree_and_pi_filter": sim_4_power_tree_and_ripple(),
        "power_path_oring": sim_5_power_path_oring(),
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    print("\n[PASS] ALL 5 ngspice-42 SIMULATIONS PASSED!")


if __name__ == "__main__":
    main()
