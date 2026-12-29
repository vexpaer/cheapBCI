/**
 * @file cheapbci_protocol.c
 * @brief CRC16-CCITT binary packet framing (cheapBCI v1 8..64ch + OpenBCI 33-byte mode).
 */
#include "cheapbci_protocol.h"

#include <string.h>

uint16_t cheapbci_crc16_ccitt(const uint8_t *data, size_t len) {
    uint16_t crc = 0xFFFFu;
    for (size_t i = 0; i < len; i++) {
        crc ^= (uint16_t)data[i] << 8;
        for (int b = 0; b < 8; b++) {
            if (crc & 0x8000u) {
                crc = (uint16_t)((crc << 1) ^ 0x1021u);
            } else {
                crc = (uint16_t)(crc << 1);
            }
        }
    }
    return crc;
}

static void put_u16_le(uint8_t *p, uint16_t v) {
    p[0] = (uint8_t)(v & 0xFFu);
    p[1] = (uint8_t)((v >> 8) & 0xFFu);
}

static void put_u32_le(uint8_t *p, uint32_t v) {
    p[0] = (uint8_t)(v & 0xFFu);
    p[1] = (uint8_t)((v >> 8) & 0xFFu);
    p[2] = (uint8_t)((v >> 16) & 0xFFu);
    p[3] = (uint8_t)((v >> 24) & 0xFFu);
}

static uint16_t get_u16_le(const uint8_t *p) {
    return (uint16_t)((uint16_t)p[0] | ((uint16_t)p[1] << 8));
}

static uint32_t get_u32_le(const uint8_t *p) {
    return (uint32_t)p[0] |
           ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) |
           ((uint32_t)p[3] << 24);
}

size_t cheapbci_encode_frame(const cheapbci_frame_t *frame,
                             uint16_t seq,
                             uint8_t pkt_type,
                             uint8_t *out_buf,
                             size_t out_cap) {
    if (!frame || !out_buf) return 0;
    if (frame->num_layers < 1 || frame->num_layers > CHEAPBCI_MAX_LAYERS) return 0;

    size_t n_ch = (size_t)frame->num_layers * CHEAPBCI_CH_PER_LAYER;
    size_t total = CHEAPBCI_HEADER_BYTES + n_ch * 3u + CHEAPBCI_CRC_BYTES;
    if (out_cap < total) return 0;

    out_buf[0] = CHEAPBCI_SYNC0;
    out_buf[1] = CHEAPBCI_SYNC1;
    out_buf[2] = CHEAPBCI_PROTO_VER;
    out_buf[3] = pkt_type;
    put_u16_le(&out_buf[4], seq);
    put_u32_le(&out_buf[6], frame->timestamp_us);
    out_buf[10] = frame->num_layers;
    out_buf[11] = frame->sample_rate_code;
    /* Pack vbat_mv (12-bit, 0..4095 mV? No, 10..5000 mV -> store vbat_mv directly?
     * Header layout: [12..13] = (vbat_mv_div2 in 12 bits) | (status_flags low 4 bits << 12)
     * Exact resolution: 2 mV steps up to 8190 mV + 4 real-time status flags in compact 14B header!) */
    uint16_t vbat_half = (uint16_t)((frame->vbat_mv + 1u) / 2u);
    if (vbat_half > 0x0FFFu) vbat_half = 0x0FFFu;
    uint16_t packed_meta = (uint16_t)((vbat_half & 0x0FFFu) | ((frame->status_flags & 0x000Fu) << 12));
    put_u16_le(&out_buf[12], packed_meta);

    uint8_t *dst = &out_buf[CHEAPBCI_HEADER_BYTES];
    for (size_t i = 0; i < n_ch; i++) {
        int32_t s = frame->samples[i];
        /* Clamp cleanly to signed 24-bit range [-8388608, +8388607] */
        if (s > 8388607)  s = 8388607;
        if (s < -8388608) s = -8388608;
        uint32_t u = (uint32_t)s & 0x00FFFFFFu;
        dst[0] = (uint8_t)(u & 0xFFu);
        dst[1] = (uint8_t)((u >> 8) & 0xFFu);
        dst[2] = (uint8_t)((u >> 16) & 0xFFu);
        dst += 3;
    }

    uint16_t crc = cheapbci_crc16_ccitt(out_buf, total - CHEAPBCI_CRC_BYTES);
    put_u16_le(&out_buf[total - CHEAPBCI_CRC_BYTES], crc);
    return total;
}

int cheapbci_decode_frame(const uint8_t *buf,
                          size_t len,
                          cheapbci_frame_t *out_frame,
                          uint16_t *out_seq,
                          uint8_t *out_pkt_type) {
    if (!buf || !out_frame || len < CHEAPBCI_HEADER_BYTES + CHEAPBCI_CRC_BYTES) return -1;
    if (buf[0] != CHEAPBCI_SYNC0 || buf[1] != CHEAPBCI_SYNC1) return -2;
    if (buf[2] != CHEAPBCI_PROTO_VER) return -3;

    uint8_t num_layers = buf[10];
    if (num_layers < 1 || num_layers > CHEAPBCI_MAX_LAYERS) return -4;

    size_t n_ch = (size_t)num_layers * CHEAPBCI_CH_PER_LAYER;
    size_t expected = CHEAPBCI_HEADER_BYTES + n_ch * 3u + CHEAPBCI_CRC_BYTES;
    if (len != expected) return -5;

    uint16_t calc_crc = cheapbci_crc16_ccitt(buf, expected - CHEAPBCI_CRC_BYTES);
    uint16_t wire_crc = get_u16_le(&buf[expected - CHEAPBCI_CRC_BYTES]);
    if (calc_crc != wire_crc) return -6;

    memset(out_frame, 0, sizeof(*out_frame));
    if (out_pkt_type) *out_pkt_type = buf[3];
    if (out_seq)      *out_seq = get_u16_le(&buf[4]);

    out_frame->timestamp_us = get_u32_le(&buf[6]);
    out_frame->num_layers = num_layers;
    out_frame->sample_rate_code = buf[11];
    uint16_t packed_meta = get_u16_le(&buf[12]);
    out_frame->vbat_mv = (uint16_t)((packed_meta & 0x0FFFu) * 2u);
    out_frame->status_flags = (uint16_t)((packed_meta >> 12) & 0x000Fu);

    const uint8_t *src = &buf[CHEAPBCI_HEADER_BYTES];
    for (size_t i = 0; i < n_ch; i++) {
        uint32_t u = (uint32_t)src[0] | ((uint32_t)src[1] << 8) | ((uint32_t)src[2] << 16);
        if (u & 0x00800000u) u |= 0xFF000000u;
        out_frame->samples[i] = (int32_t)u;
        src += 3;
    }
    return 0;
}

size_t cheapbci_pack_openbci_33byte(const cheapbci_frame_t *frame,
                                    uint8_t sample_num,
                                    uint8_t layer_idx,
                                    const int16_t aux3[3],
                                    uint8_t out_buf[OPENBCI_PACKET_BYTES]) {
    if (!frame || !out_buf || layer_idx >= frame->num_layers) return 0;

    out_buf[0] = OPENBCI_START_BYTE;
    out_buf[1] = sample_num;
    for (uint8_t ch = 0; ch < CHEAPBCI_CH_PER_LAYER; ch++) {
        int32_t s = frame->samples[layer_idx * CHEAPBCI_CH_PER_LAYER + ch];
        if (s > 8388607)  s = 8388607;
        if (s < -8388608) s = -8388608;
        uint32_t u = (uint32_t)s & 0x00FFFFFFu;
        /* OpenBCI Cyton wire order is 24-bit Big-Endian */
        out_buf[2 + ch * 3 + 0] = (uint8_t)((u >> 16) & 0xFFu);
        out_buf[2 + ch * 3 + 1] = (uint8_t)((u >> 8) & 0xFFu);
        out_buf[2 + ch * 3 + 2] = (uint8_t)(u & 0xFFu);
    }
    for (int a = 0; a < 3; a++) {
        int16_t v = aux3 ? aux3[a] : 0;
        out_buf[26 + a * 2 + 0] = (uint8_t)(((uint16_t)v >> 8) & 0xFFu);
        out_buf[26 + a * 2 + 1] = (uint8_t)((uint16_t)v & 0xFFu);
    }
    out_buf[32] = OPENBCI_STOP_BYTE;
    return OPENBCI_PACKET_BYTES;
}
