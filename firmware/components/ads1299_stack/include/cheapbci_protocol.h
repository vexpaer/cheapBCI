/**
 * @file cheapbci_protocol.h
 * @brief Binary framing (cheapBCI v1 8..64ch + OpenBCI 33-byte Cyton/Daisy compatibility)
 *        with CRC16-CCITT integrity verification.
 */
#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "ads1299_stack.h"

#ifdef __cplusplus
extern "C" {
#endif

#define CHEAPBCI_SYNC0             0xA5
#define CHEAPBCI_SYNC1             0x5A
#define CHEAPBCI_PROTO_VER         0x01
#define CHEAPBCI_PKT_EEG_DATA      0x01
#define CHEAPBCI_PKT_IMPEDANCE     0x02
#define CHEAPBCI_PKT_STACK_INFO    0x03

#define CHEAPBCI_HEADER_BYTES      14
#define CHEAPBCI_CRC_BYTES         2
#define CHEAPBCI_MAX_PACKET_BYTES  (CHEAPBCI_HEADER_BYTES + CHEAPBCI_MAX_CHANNELS * 3 + CHEAPBCI_CRC_BYTES) /* 208 B */

#define OPENBCI_PACKET_BYTES       33
#define OPENBCI_START_BYTE         0xA0
#define OPENBCI_STOP_BYTE          0xC0

/* Status flag bits */
#define CHEAPBCI_FLAG_IMPEDANCE    (1u << 0)
#define CHEAPBCI_FLAG_TEST_SIG     (1u << 1)
#define CHEAPBCI_FLAG_LOW_BAT      (1u << 2)
#define CHEAPBCI_FLAG_LEAD_OFF_ANY (1u << 3)

uint16_t cheapbci_crc16_ccitt(const uint8_t *data, size_t len);

/**
 * Encode a 1..8 layer (8..64 ch) cheapBCI_frame_t into a compact wire packet (<= 208 bytes).
 * Returns encoded byte length, or 0 on error.
 */
size_t cheapbci_encode_frame(const cheapbci_frame_t *frame,
                             uint16_t seq,
                             uint8_t pkt_type,
                             uint8_t *out_buf,
                             size_t out_cap);

/**
 * Decode & CRC-verify a cheapBCI v1 wire packet into `out_frame` and `*out_seq`.
 * Returns 0 on success, negative error code on sync/version/length/CRC failure.
 */
int cheapbci_decode_frame(const uint8_t *buf,
                          size_t len,
                          cheapbci_frame_t *out_frame,
                          uint16_t *out_seq,
                          uint8_t *out_pkt_type);

/**
 * Pack 8 channels (from layer_idx = 0 for Cyton or alternating 0/1 for Daisy 16ch)
 * into a standard 33-byte OpenBCI Cyton binary packet (0xA0 ... 0xC0).
 */
size_t cheapbci_pack_openbci_33byte(const cheapbci_frame_t *frame,
                                    uint8_t sample_num,
                                    uint8_t layer_idx,
                                    const int16_t aux3[3],
                                    uint8_t out_buf[OPENBCI_PACKET_BYTES]);

#ifdef __cplusplus
}
#endif
