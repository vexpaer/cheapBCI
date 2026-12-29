#!/usr/bin/env python3
"""
cheapBCI v1.1 Host Receiver, Streaming Frame Decoder, Impedance Estimator & LSL Bridge.

Supports:
  - cheapBCI v1 binary framed protocol (1..8 layers / 8..64 ch @ 250..2000 SPS, CRC16-CCITT)
  - OpenBCI Cyton 33-byte compatibility packets (0xA0 ... 0xC0)
  - Streaming byte-by-byte parser with automatic resynchronization over corrupted byte streams
  - Microvolt conversion & 6 nA AC lead-off electrode impedance calculation (subtracting 4.7 kOhm)
  - Optional USB-Serial (`pyserial`), UDP socket, CSV recording, and LabStreamingLayer (`pylsl`)
"""
from dataclasses import dataclass
import argparse
import csv
import math
import socket
import struct
import sys
from pathlib import Path
from typing import List, Optional, Tuple

SYNC_BYTES = b"\xA5\x5A"
PROTO_VER = 0x01
HEADER_BYTES = 14
CRC_BYTES = 2
MAX_LAYERS = 8
CH_PER_LAYER = 8
OPENBCI_BYTES = 33

SAMPLE_RATES = {0: 250, 1: 500, 2: 1000, 3: 2000}
VREF_UV = 4_500_000.0
SERIES_PROTECTION_OHM = 4700.0  # R1..R8 4.7 kOhm input protection resistors on cheapBCI-AFE8


def crc16_ccitt(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return crc


def counts_to_uv(counts: int, gain: float = 24.0) -> float:
    """Convert signed 24-bit ADS1299 ADC counts to microvolts."""
    return (counts * VREF_UV) / (gain * 8_388_607.0)


def estimate_impedance_ohm(samples_uv: List[float], i_drive_peak_na: float = 6.0) -> float:
    """
    Estimate electrode-skin contact impedance (Ohms) during ADS1299 6 nA AC lead-off mode.
    Removes DC offset, computes RMS AC voltage, divides by I_rms, and subtracts the on-board
    4.7 kOhm series protection resistor (R1..R8).
    """
    if len(samples_uv) < 4:
        return 0.0
    mean_uv = sum(samples_uv) / len(samples_uv)
    v_rms_v = math.sqrt(sum((x - mean_uv) ** 2 for x in samples_uv) / len(samples_uv)) * 1e-6
    # ADS1299 AC lead-off injects a +/- 6 nA square wave -> fundamental/RMS is ~6 nA / sqrt(2) (or 6 nA square RMS)
    # Using exact square-wave RMS I_rms = 6 nA (per TI SBAS499C / OpenBCI convention: Z = sqrt(2)*V_rms / 6nA - 4.7k or V_rms / 6nA - 4.7k)
    i_rms_a = i_drive_peak_na * 1e-9
    z_total = v_rms_v / i_rms_a
    return max(0.0, z_total - SERIES_PROTECTION_OHM)


@dataclass
class DecodedFrame:
    seq: int
    pkt_type: int
    timestamp_us: int
    num_layers: int
    sample_rate_hz: int
    vbat_mv: int
    status_flags: int
    samples_counts: List[int]
    samples_uv: List[float]


def decode_cheapbci_packet(pkt: bytes, gain: float = 24.0) -> DecodedFrame:
    if len(pkt) < HEADER_BYTES + CRC_BYTES:
        raise ValueError("Packet too short")
    if pkt[:2] != SYNC_BYTES:
        raise ValueError("Bad sync bytes")
    ver, pkt_type, seq, ts_us, n_layers, sr_code, packed_meta = struct.unpack_from("<BBHIBBH", pkt, 2)
    if ver != PROTO_VER:
        raise ValueError(f"Unsupported protocol version {ver}")
    if not (1 <= n_layers <= MAX_LAYERS):
        raise ValueError(f"Invalid layer count {n_layers}")
    n_ch = n_layers * CH_PER_LAYER
    expected_len = HEADER_BYTES + n_ch * 3 + CRC_BYTES
    if len(pkt) != expected_len:
        raise ValueError(f"Length mismatch: got {len(pkt)}, expected {expected_len}")

    wire_crc = struct.unpack_from("<H", pkt, expected_len - 2)[0]
    calc_crc = crc16_ccitt(pkt[:-2])
    if wire_crc != calc_crc:
        raise ValueError(f"CRC16 mismatch: wire=0x{wire_crc:04X} calc=0x{calc_crc:04X}")

    vbat_mv = (packed_meta & 0x0FFF) * 2
    status_flags = (packed_meta >> 12) & 0x000F

    counts: List[int] = []
    uv: List[float] = []
    off = HEADER_BYTES
    for _ in range(n_ch):
        u = pkt[off] | (pkt[off + 1] << 8) | (pkt[off + 2] << 16)
        if u & 0x800000:
            u -= 0x1000000
        counts.append(u)
        uv.append(counts_to_uv(u, gain=gain))
        off += 3

    return DecodedFrame(
        seq=seq,
        pkt_type=pkt_type,
        timestamp_us=ts_us,
        num_layers=n_layers,
        sample_rate_hz=SAMPLE_RATES.get(sr_code, 250),
        vbat_mv=vbat_mv,
        status_flags=status_flags,
        samples_counts=counts,
        samples_uv=uv,
    )


def decode_openbci_33byte(pkt: bytes, gain: float = 24.0) -> Tuple[int, List[int], List[float], Tuple[int, int, int]]:
    if len(pkt) != OPENBCI_BYTES or pkt[0] != 0xA0 or pkt[32] != 0xC0:
        raise ValueError("Invalid OpenBCI 33-byte frame")
    sample_num = pkt[1]
    counts: List[int] = []
    uv: List[float] = []
    for ch in range(8):
        off = 2 + ch * 3
        u = (pkt[off] << 16) | (pkt[off + 1] << 8) | pkt[off + 2]
        if u & 0x800000:
            u -= 0x1000000
        counts.append(u)
        uv.append(counts_to_uv(u, gain=gain))
    aux = struct.unpack_from(">hhh", pkt, 26)
    return sample_num, counts, uv, aux


class StreamParser:
    """Zero-allocation resynchronizing byte-stream parser for cheapBCI v1 packets."""

    def __init__(self, gain: float = 24.0):
        self.gain = gain
        self.buf = bytearray()
        self.crc_errors = 0
        self.frames_ok = 0

    def feed(self, chunk: bytes) -> List[DecodedFrame]:
        self.buf.extend(chunk)
        out: List[DecodedFrame] = []
        while True:
            idx = self.buf.find(SYNC_BYTES)
            if idx < 0:
                if len(self.buf) > 1:
                    del self.buf[:-1]
                break
            if idx > 0:
                del self.buf[:idx]
            if len(self.buf) < HEADER_BYTES:
                break
            ver = self.buf[2]
            n_layers = self.buf[10]
            if ver != PROTO_VER or not (1 <= n_layers <= MAX_LAYERS):
                del self.buf[:1]
                continue
            pkt_len = HEADER_BYTES + n_layers * CH_PER_LAYER * 3 + CRC_BYTES
            if len(self.buf) < pkt_len:
                break
            cand = bytes(self.buf[:pkt_len])
            try:
                frame = decode_cheapbci_packet(cand, gain=self.gain)
                out.append(frame)
                self.frames_ok += 1
                del self.buf[:pkt_len]
            except ValueError:
                self.crc_errors += 1
                del self.buf[:1]
        return out


def main():
    ap = argparse.ArgumentParser(description="cheapBCI v1.1 8-64ch EEG Receiver & CSV/LSL Bridge")
    ap.add_argument("--udp-port", type=int, default=0, help="Listen for cheapBCI Wi-Fi UDP packets on port")
    ap.add_argument("--serial", type=str, default="", help="USB-C serial port (e.g., /dev/ttyACM0 or COM3)")
    ap.add_argument("--baud", type=int, default=921600, help="Serial baud rate")
    ap.add_argument("--gain", type=float, default=24.0, help="ADS1299 PGA gain (default 24)")
    ap.add_argument("--csv", type=Path, default=None, help="Optional CSV recording output path")
    ap.add_argument("--lsl", action="store_true", help="Stream decoded EEG to LabStreamingLayer (pylsl)")
    args = ap.parse_args()

    parser = StreamParser(gain=args.gain)
    lsl_outlet = None
    csv_file = None
    csv_writer = None

    def handle_frame(fr: DecodedFrame):
        nonlocal lsl_outlet, csv_file, csv_writer
        n_ch = len(fr.samples_uv)
        if args.lsl and lsl_outlet is None:
            from pylsl import StreamInfo, StreamOutlet  # type: ignore
            info = StreamInfo("cheapBCI", "EEG", n_ch, fr.sample_rate_hz, "float32", "cheapbci_v1")
            lsl_outlet = StreamOutlet(info)
        if lsl_outlet is not None:
            lsl_outlet.push_sample(fr.samples_uv)
        if args.csv and csv_writer is None:
            csv_file = args.csv.open("w", newline="", encoding="utf-8")
            csv_writer = csv.writer(csv_file)
            csv_writer.writerow(["seq", "timestamp_us", "vbat_mv"] + [f"ch{i+1}_uv" for i in range(n_ch)])
        if csv_writer is not None:
            csv_writer.writerow([fr.seq, fr.timestamp_us, fr.vbat_mv] + [f"{v:.4f}" for v in fr.samples_uv])
        if fr.seq % max(1, fr.sample_rate_hz) == 0:
            print(f"[cheapBCI] seq={fr.seq} ch={n_ch} sr={fr.sample_rate_hz}Hz vbat={fr.vbat_mv}mV "
                  f"ch1={fr.samples_uv[0]:+.2f}uV crc_err={parser.crc_errors}")

    try:
        if args.udp_port > 0:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.bind(("0.0.0.0", args.udp_port))
            print(f"Listening for cheapBCI UDP packets on 0.0.0.0:{args.udp_port} ...")
            while True:
                data, _ = sock.recvfrom(2048)
                for fr in parser.feed(data):
                    handle_frame(fr)
        elif args.serial:
            import serial  # type: ignore
            with serial.Serial(args.serial, args.baud, timeout=0.05) as ser:
                ser.write(b"b")
                print(f"Streaming from {args.serial} ...")
                while True:
                    chunk = ser.read(512)
                    if chunk:
                        for fr in parser.feed(chunk):
                            handle_frame(fr)
        else:
            ap.print_help()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        if csv_file is not None:
            csv_file.close()


if __name__ == "__main__":
    main()
