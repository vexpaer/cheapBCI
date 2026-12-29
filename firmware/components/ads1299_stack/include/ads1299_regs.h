/**
 * @file ads1299_regs.h
 * @brief TI ADS1299-8 (SBAS499C) SPI commands, register addresses, and bitfields.
 */
#pragma once

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* SPI System & Read Commands */
#define ADS_CMD_WAKEUP     0x02
#define ADS_CMD_STANDBY    0x04
#define ADS_CMD_RESET      0x06
#define ADS_CMD_START      0x08
#define ADS_CMD_STOP       0x0A
#define ADS_CMD_RDATAC     0x10
#define ADS_CMD_SDATAC     0x11
#define ADS_CMD_RDATA      0x12
#define ADS_CMD_RREG       0x20  /* OR with starting reg address (0x00..0x17) */
#define ADS_CMD_WREG       0x40  /* OR with starting reg address (0x00..0x17) */

/* Register Map (24 registers: 0x00 .. 0x17) */
#define ADS_REG_ID          0x00
#define ADS_REG_CONFIG1     0x01
#define ADS_REG_CONFIG2     0x02
#define ADS_REG_CONFIG3     0x03
#define ADS_REG_LOFF        0x04
#define ADS_REG_CH1SET      0x05
#define ADS_REG_CH2SET      0x06
#define ADS_REG_CH3SET      0x07
#define ADS_REG_CH4SET      0x08
#define ADS_REG_CH5SET      0x09
#define ADS_REG_CH6SET      0x0A
#define ADS_REG_CH7SET      0x0B
#define ADS_REG_CH8SET      0x0C
#define ADS_REG_BIAS_SENSP  0x0D
#define ADS_REG_BIAS_SENSN  0x0E
#define ADS_REG_LOFF_SENSP  0x0F
#define ADS_REG_LOFF_SENSN  0x10
#define ADS_REG_LOFF_FLIP   0x11
#define ADS_REG_LOFF_STATP  0x12
#define ADS_REG_LOFF_STATN  0x13
#define ADS_REG_GPIO        0x14
#define ADS_REG_MISC1       0x15
#define ADS_REG_MISC2       0x16
#define ADS_REG_CONFIG4     0x17
#define ADS_NUM_REGS        24

/* Expected ADS1299-8 ID bits: DEV_ID[3:2]=11 (ADS1299), NU_CH[1:0]=10 (8 channels) -> 0x1E in low 5 bits, 0x3E typical */
#define ADS_ID_MASK_8CH     0x1F
#define ADS_ID_VAL_8CH      0x1E
#define ADS_ID_TYPICAL_8CH  0x3E

/* CONFIG1 (0x01): [7]=1, [6]=DAISY_EN(1=disabled), [5]=CLK_EN(0=ext 2.048MHz), [4:3]=10, [2:0]=DR */
#define ADS_CONFIG1_BASE    0x90  /* DAISY_EN=1 (non-daisy parallel CS), CLK_EN=0 (external master osc) */
#define ADS_DR_250SPS       0x06
#define ADS_DR_500SPS       0x05
#define ADS_DR_1000SPS      0x04
#define ADS_DR_2000SPS      0x03

/* CONFIG2 (0x02): internal test signal settings */
#define ADS_CONFIG2_NORMAL  0xC0  /* INT_CAL=0 */
#define ADS_CONFIG2_TEST    0xD0  /* INT_CAL=1, 1x-(VREFP-VREFN)/2400, fCLK/2^21 (~0.98 Hz square wave) */

/* CONFIG3 (0x03): [7]=PD_REFBUF(1), [6:5]=11, [4]=BIAS_MEAS, [3]=BIASREF_INT, [2]=PD_BIAS, [1]=BIAS_LOFF_SENS, [0]=BIAS_STAT */
#define ADS_CONFIG3_RLD_MASTER  0xEC  /* Layer 0 ONLY: Internal 4.5V ref ON + BIASREF_INT=1 + PD_BIAS=1 */
#define ADS_CONFIG3_RLD_SLAVE   0xE0  /* Layers 1..7:  Internal 4.5V ref ON + PD_BIAS=0 (no bus contention!) */

/* LOFF (0x04): 6 nA AC lead-off at fDR/4 for continuous/on-demand impedance check */
#define ADS_LOFF_OFF            0x00
#define ADS_LOFF_AC_6NA         0x02  /* COMP_TH=95%, ILEAD_OFF=6 nA, FLEAD_OFF=10 (AC fDR/4) */
#define ADS_LOFF_DC_6NA         0x00  /* COMP_TH=95%, ILEAD_OFF=6 nA, DC */

/* CHnSET (0x05..0x0C): [7]=PD, [6:4]=GAIN, [3]=SRB2, [2:0]=MUX */
#define ADS_GAIN_1          (0x00 << 4)
#define ADS_GAIN_2          (0x01 << 4)
#define ADS_GAIN_4          (0x02 << 4)
#define ADS_GAIN_6          (0x03 << 4)
#define ADS_GAIN_8          (0x04 << 4)
#define ADS_GAIN_12         (0x05 << 4)
#define ADS_GAIN_24         (0x06 << 4)

#define ADS_MUX_NORMAL      0x00
#define ADS_MUX_SHORTED     0x01  /* Input shorted for internal noise-floor measurement */
#define ADS_MUX_BIAS_MEAS   0x02
#define ADS_MUX_MVDD        0x03
#define ADS_MUX_TEMP        0x04
#define ADS_MUX_TEST_SIG    0x05

/* MISC1 (0x15): [5]=SRB1 -> routes shared REF_BUS (Pin 17) to all 8 negative inputs INxN */
#define ADS_MISC1_SRB1_ON   0x20
#define ADS_MISC1_SRB1_OFF  0x00

/* Frame sizes */
#define ADS_RAW_FRAME_BYTES 27  /* 3 status bytes + 8 * 3 channel bytes */

#ifdef __cplusplus
}
#endif
