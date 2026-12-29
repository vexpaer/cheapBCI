#!/usr/bin/env python3
"""
Unit & Cross-Language Binary Integration Tests for `software/cheapbci_receiver.py`.
Validates exact wire compatibility against the C firmware binary golden packets!
"""
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "software"))

from cheapbci_receiver import (  # noqa: E402
    StreamParser,
    counts_to_uv,
    decode_cheapbci_packet,
    decode_openbci_33byte,
    estimate_impedance_ohm,
)

GOLDEN_BIN = ROOT / "firmware" / "tests" / "build" / "golden_packets.bin"


def test_cross_language_c_to_python_golden_packets():
    assert GOLDEN_BIN.exists(), f"Run C firmware tests first to generate {GOLDEN_BIN}"
    raw = GOLDEN_BIN.read_bytes()
    assert len(raw) == 208 + 33

    # 1. Decode C-encoded 64-channel cheapBCI v1 frame (208 bytes)
    fr = decode_cheapbci_packet(raw[:208], gain=24.0)
    assert fr.seq == 0xBEEF
    assert fr.pkt_type == 0x01
    assert fr.timestamp_us == 0x12345678
    assert fr.num_layers == 8
    assert fr.sample_rate_hz == 250
    assert fr.vbat_mv == 3920
    assert fr.status_flags == 0x08
    assert len(fr.samples_counts) == 64
    for i in range(64):
        expected = (i * 1000 + 7) if (i % 2 == 0) else -(i * 1000 + 13)
        assert fr.samples_counts[i] == expected
        assert abs(fr.samples_uv[i] - counts_to_uv(expected, 24.0)) < 1e-9

    # 2. Decode C-encoded 33-byte OpenBCI Cyton compatibility frame
    snum, counts, uv, aux = decode_openbci_33byte(raw[208:208 + 33], gain=24.0)
    assert snum == 0x77
    assert aux == (3920, 8, -42)
    assert counts == fr.samples_counts[:8]


def test_stream_parser_resync_and_fragmentation():
    raw = GOLDEN_BIN.read_bytes()[:208]
    # Inject garbage prefix + fake sync header + valid packet split into tiny chunks + corrupted packet + valid packet
    corrupted = bytearray(raw)
    corrupted[100] ^= 0x80
    stream = b"\x00\xFF\xA5\x5A\x99\x00" + raw + bytes(corrupted) + b"\x11\x22" + raw

    parser = StreamParser(gain=24.0)
    decoded = []
    # Feed 7 bytes at a time to stress-test arbitrary USB/BLE packet fragmentation
    for i in range(0, len(stream), 7):
        decoded.extend(parser.feed(stream[i:i + 7]))

    assert len(decoded) == 2
    assert parser.frames_ok == 2
    assert parser.crc_errors >= 1
    assert decoded[0].samples_counts == decoded[1].samples_counts


def test_impedance_estimator_subtracts_4k7_protection_resistor():
    # Simulate 6 nA RMS AC current through (10 kOhm electrode + 4.7 kOhm R_prot) = 14.7 kOhm
    # Expected V_rms = 6e-9 A * 14700 Ohm = 88.2 uV -> square wave amplitude = +/- 88.2 uV + 500 uV DC offset
    samples_uv = [500.0 + (88.2 if (i % 2 == 0) else -88.2) for i in range(64)]
    z_est = estimate_impedance_ohm(samples_uv, i_drive_peak_na=6.0)
    assert abs(z_est - 10_000.0) < 1.0, f"Expected 10000 Ohm, got {z_est}"


if __name__ == "__main__":
    test_cross_language_c_to_python_golden_packets()
    test_stream_parser_resync_and_fragmentation()
    test_impedance_estimator_subtracts_4k7_protection_resistor()
    print("ALL PYTHON HOST RECEIVER & CROSS-LANGUAGE TESTS PASSED 100%!")
