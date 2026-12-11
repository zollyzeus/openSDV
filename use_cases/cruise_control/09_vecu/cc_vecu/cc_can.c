/*
 * cc_can.c — DBC-based CAN encode/decode for the CruiseControl vECU.
 *
 * All signals use Intel (little-endian) byte order.
 *
 * RX DBC signals (decoded into g_can_bus):
 *   BO_ 200 VehicleSpeed:  VehicleSpeed[0|16@1+](0.1,0)
 *   BO_ 201 ActualSpeed:   ActualSpeed[0|16@1+](0.1,0)
 *   BO_ 300 BrakePedal:    BrakePedal[0|1@1+](1,0)
 *   BO_ 500 CC_HMI:        CC_HMI_Command[0|4@1+](1,0), CC_HMI_SetSpeed[4|8@1+](1,0)
 *
 * TX DBC signals (encoded from g_can_bus):
 *   BO_ 100 CC_Command:    CCActive[0|1], CC_SetSpeed[1|8], CC_State[9|4], CC_WarningLevel[13|2]
 *   BO_ 512 IC_Display:    IC_CC_State[0|4], IC_SetSpeed[4|8],
 *                          IC_ActualSpeed[12|8](0.5), IC_Warning[20|2]
 */
#include "cc_can.h"
#include <string.h>

static inline uint32_t le16_u(const uint8_t *d, uint8_t start_bit)
{
    uint8_t b = start_bit / 8u;
    return (uint32_t)d[b] | ((uint32_t)d[b + 1u] << 8u);
}

static inline uint32_t bits_le(const uint8_t *d, uint8_t start_bit, uint8_t len)
{
    uint32_t raw = 0;
    uint8_t  b   = start_bit / 8u;
    uint8_t  off = start_bit % 8u;
    uint8_t  nb  = (uint8_t)((off + len + 7u) / 8u);
    for (uint8_t i = 0; i < nb && (b + i) < 8u; i++)
        raw |= (uint32_t)d[b + i] << (i * 8u);
    raw >>= off;
    if (len < 32u) raw &= (1u << len) - 1u;
    return raw;
}

int Cc_Can_Decode(const CanFrameType *fr)
{
    if (!fr) return 0;
    const uint8_t *d = fr->data;

    switch (fr->id) {
    case 200u: /* VehicleSpeed — VehicleSpeed[0|16] factor=0.1 */
        if (fr->dlc >= 2u) {
            g_can_bus.vehicle_speed = (uint16)(le16_u(d, 0));
            /* stored as raw uint16 × 0.1 = km/h; CruiseControl reads vehicle_speed / 10.0 */
        }
        return 1;

    case 201u: /* ActualSpeed — ActualSpeed[0|16] factor=0.1 */
        if (fr->dlc >= 2u)
            g_can_bus.actual_speed = (uint16)(le16_u(d, 0));
        return 1;

    case 300u: /* BrakePedal — BrakePedal[0|1] */
        if (fr->dlc >= 1u)
            g_can_bus.brake_pedal = (uint8)bits_le(d, 0, 1);
        return 1;

    case 500u: /* CC_HMI — CC_HMI_Command[0|4], CC_HMI_SetSpeed[4|8] */
        if (fr->dlc >= 2u) {
            g_can_bus.hmi_command   = (uint8)bits_le(d, 0, 4);
            g_can_bus.hmi_set_speed = (uint8)bits_le(d, 4, 8);
        }
        return 1;

    default:
        return 0;
    }
}

void Cc_Can_EncodeCcCommand(CanFrameType *fr)
{
    /*
     * CC_Command (ID 100, DLC 4; 14 bits used, rest zero):
     *   CCActive[0|1], CC_SetSpeed[1|8], CC_State[9|4], CC_WarningLevel[13|2]
     *
     * byte 0: CCActive at bit0, CC_SetSpeed[6:0] at bits 7:1
     * byte 1: CC_SetSpeed[7] at bit0, CC_State[3:0] at bits 4:1, CC_WarningLevel[1:0] at bits 6:5
     */
    fr->id       = 100u;
    fr->extended = 0;
    fr->dlc      = 4u;       /* DBC DLC 4; bytes 2-3 are zero padding */
    uint8_t ss   = g_can_bus.cc_set_speed;
    fr->data[0]  = (uint8_t)((g_can_bus.cc_active & 0x01u) | ((ss & 0x7Fu) << 1u));
    fr->data[1]  = (uint8_t)((ss >> 7u) & 0x01u)
                 | (uint8_t)((g_can_bus.cc_state   & 0x0Fu) << 1u)
                 | (uint8_t)((g_can_bus.cc_warning  & 0x03u) << 5u);
}

void Cc_Can_EncodeIcDisplay(CanFrameType *fr, float actual_speed_kmh)
{
    /*
     * IC_Display (ID 512, 4 bytes per DBC):
     *   IC_CC_State[0|4], IC_SetSpeed[4|8], IC_ActualSpeed[12|8](factor 0.5), IC_Warning[20|2]
     *
     * byte 0: IC_CC_State[3:0] at bits 3:0, IC_SetSpeed[3:0] at bits 7:4
     * byte 1: IC_SetSpeed[7:4] at bits 3:0, IC_ActualSpeed[3:0] at bits 7:4
     * byte 2: IC_ActualSpeed[7:4] at bits 3:0, IC_Warning[1:0] at bits 5:4
     * byte 3: reserved (0x00)
     *
     * IC_ActualSpeed raw = physical_km/h / 0.5 = physical_km/h × 2
     */
    fr->id       = 512u;
    fr->extended = 0;
    fr->dlc      = 4u;

    uint8_t act_raw = (actual_speed_kmh > 127.5f) ? 0xFFu
                    : (uint8_t)(actual_speed_kmh * 2.0f + 0.5f);
    uint8_t iset = g_can_bus.ic_set_speed;
    uint8_t ist  = g_can_bus.ic_cc_state & 0x0Fu;
    uint8_t iwrn = g_can_bus.ic_warning  & 0x03u;

    fr->data[0] = (uint8_t)(ist | ((iset & 0x0Fu) << 4u));
    fr->data[1] = (uint8_t)((iset >> 4u) | ((act_raw & 0x0Fu) << 4u));
    fr->data[2] = (uint8_t)((act_raw >> 4u) | (iwrn << 4u));
    fr->data[3] = 0x00u;
}
