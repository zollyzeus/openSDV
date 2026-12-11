/*
 * can_decode.c — DBC-based CAN frame decoder for the Instrument Cluster vECU.
 *
 * Signal extraction uses Intel (little-endian) byte order throughout.
 * All signals are unsigned (bit indicated by @1+), factor/offset applied
 * where non-trivial (VehicleSpeed, ActualSpeed: factor 0.1).
 *
 * This is the firmware equivalent of BusMirror.get() in the Python bridge:
 * it maintains the same decoded values, just running inside QEMU on the
 * target core rather than in the Python host process.
 *
 * DBC source: use_cases/cruise_control/02_network_db/cruise_control.dbc
 *   BO_ 100  CC_Command    : CCActive[0|1@1+], CC_SetSpeed[1|8@1+], CC_State[9|4@1+], CC_WarningLevel[13|2@1+]
 *   BO_ 200  VehicleSpeed  : VehicleSpeed[0|16@1+](0.1,0)
 *   BO_ 201  ActualSpeed   : ActualSpeed[0|16@1+](0.1,0)
 *   BO_ 300  BrakePedal    : BrakePedal[0|1@1+](1,0)
 *   BO_ 500  CC_HMI        : CC_HMI_Command[0|4@1+](1,0), CC_HMI_SetSpeed[4|8@1+](1,0)
 *   BO_ 560  IC_HMI_Status : DoorOpen[0|1], FuelLow[1|1], LeftTurn[2|1],
 *                            RightTurn[3|1], HighBeam[4|1], MusicOn[5|1],
 *                            EcoOn[6|1], NavMode[8|4]
 *   BO_ 561  IC_Extended   : EngineRPM[0|16@1+](1,0), GearPos[16|4@1+](1,0),
 *                            TelltalesMask[20|11@1+](1,0)
 *   BO_ 700  LaneStatus   : LDW_Left[0|1], LDW_Right[1|1], LKA_Active[2|1],
 *                           LaneOffset_cm[8|8](1,-127), LaneConf_pct[16|7]
 *   BO_ 710  MediaStatus  : MediaSource[0|3], MediaPlayState[3|2],
 *                           MediaVolume[5|6], MediaTrackID[11|13]
 *   BO_ 720  WarningPack  : WarnActive[0|1], WarnPriority[1|2], WarnCode[3|8],
 *                           WarnBlink[12|1], WarnCategory[13|3], WarnCount[16|4], WarnIndex[20|4]
 *   BO_ 730  TripData     : TripDist_m[0|20], AvgSpeed_kph[20|8],
 *                           FuelEcon_dL100[28|8], TripTime_s[36|20]
 *   BO_ 740  MaintenanceStatus: ServiceDue_km[0|16], OilLife_pct[16|7], NextSvcType[23|3]
 *   BO_ 750  SafetyPack   : SeatbeltDriver[0|1], SeatbeltPass[1|1], DoorFL[2|1],
 *                           DoorFR[3|1], DoorRL[4|1], DoorRR[5|1], TrunkOpen[6|1], AirbagFault[7|1]
 *   BO_ 760  VehicleInfo  : Odometer_km[0|23], Heading_deg[23|9]
 */
#include "can_decode.h"
#include <string.h>

/* CC_HMI_Command numeric → label string (matches UART hu_label field) */
static const char *const HMI_LABELS[] = {
    "IDLE",    /* 0 */
    "SET",     /* 1 */
    "RESUME",  /* 2 */
    "CANCEL",  /* 3 */
    "ACCEL",   /* 4 */
    "DECEL",   /* 5 */
};
#define HMI_LABEL_COUNT ((int)(sizeof(HMI_LABELS)/sizeof(HMI_LABELS[0])))

/* Little-endian signal extraction helpers */
static inline uint32_t bits16(const uint8_t *d, uint8_t start_bit)
{
    /* 16-bit little-endian signal at byte (start_bit/8) */
    uint8_t byte_off = start_bit / 8u;
    return (uint32_t)d[byte_off] | ((uint32_t)d[byte_off + 1] << 8);
}

static inline uint32_t bits_le(const uint8_t *d, uint8_t start_bit, uint8_t len)
{
    /* General little-endian bit extraction up to 20 bits */
    uint32_t raw = 0;
    uint8_t  byte_start = start_bit / 8u;
    uint8_t  bit_off    = start_bit % 8u;
    uint8_t  bytes_needed = (uint8_t)((bit_off + len + 7u) / 8u);
    for (uint8_t i = 0; i < bytes_needed && (byte_start + i) < 8u; i++)
        raw |= ((uint32_t)d[byte_start + i]) << (i * 8u);
    raw >>= bit_off;
    if (len < 32u)
        raw &= (1u << len) - 1u;
    return raw;
}

int Can_DecodeFrame(const CanFrameType *frame, IcSignals *sig)
{
    if (!frame || !sig)
        return 0;

    const uint8_t *d = frame->data;

    switch (frame->id) {

    case 100u: /* CC_Command — CCActive[0|1], CC_SetSpeed[1|8], CC_State[9|4] (cruise_control.dbc) */
        if (frame->dlc >= 2u) {
            sig->cc_state  = (int)bits_le(d, 9, 4);
            sig->set_speed = (float)(int)bits_le(d, 1, 8);
            sig->dirty = 1;
        }
        return 1;

    case 200u: /* VehicleSpeed — VehicleSpeed[0|16] factor=0.1 */
        if (frame->dlc >= 2u) {
            sig->v_speed = (float)bits16(d, 0) * 0.1f;
            sig->dirty = 1;
        }
        return 1;

    case 201u: /* ActualSpeed — ActualSpeed[0|16] factor=0.1 */
        if (frame->dlc >= 2u) {
            sig->a_speed = (float)bits16(d, 0) * 0.1f;
            sig->dirty = 1;
        }
        return 1;

    case 300u: /* BrakePedal — BrakePedal[0|1] */
        if (frame->dlc >= 1u) {
            sig->brake = (int)bits_le(d, 0, 1);
            sig->dirty = 1;
        }
        return 1;

    case 500u: /* CC_HMI — CC_HMI_Command[0|4], CC_HMI_SetSpeed[4|8] */
        if (frame->dlc >= 2u) {
            int cmd = (int)bits_le(d, 0, 4);
            if (cmd >= 0 && cmd < HMI_LABEL_COUNT)
                strncpy(sig->hu_label, HMI_LABELS[cmd], sizeof(sig->hu_label) - 1);
            sig->hu_label[sizeof(sig->hu_label) - 1] = '\0';
            /* HMI_SetSpeed at bits 4..11 (straddles bytes 0/1) — only update set_speed when non-zero */
            uint32_t hmi_spd = bits_le(d, 4, 8);
            if (hmi_spd > 0u)
                sig->set_speed = (float)hmi_spd;
            sig->dirty = 1;
        }
        return 1;

    case 560u: /* IC_HMI_Status — 1-bit flags + NavMode[8|4] */
        if (frame->dlc >= 2u) {
            sig->door_open  = (int)bits_le(d, 0, 1);
            sig->fuel_low   = (int)bits_le(d, 1, 1);
            sig->left_turn  = (int)bits_le(d, 2, 1);
            sig->right_turn = (int)bits_le(d, 3, 1);
            sig->high_beam  = (int)bits_le(d, 4, 1);
            sig->music_on   = (int)bits_le(d, 5, 1);
            sig->eco_on     = (int)bits_le(d, 6, 1);
            uint32_t nav = bits_le(d, 8, 4);
            sig->nav_mode = (nav >= 15u) ? -1 : (int)nav;
            sig->dirty = 1;
        }
        return 1;

    case 561u: /* SW-IC-010 decode. IC_Extended — EngineRPM[0|16], GearPos[16|4], TelltalesMask[20|11] */
        if (frame->dlc >= 4u) {
            sig->rpm     = (float)bits16(d, 0);
            uint32_t gp  = bits_le(d, 16, 4);
            sig->gear    = (gp >= 15u) ? -1 : (int)gp;
            sig->tt_mask = (int)bits_le(d, 20, 11);
            /* DTC auto-sets bit 11 (CHECK-ENGINE) */
            if (sig->dtc_active) sig->tt_mask |= (1 << 11);
            else                  sig->tt_mask &= ~(1 << 11);
            sig->dirty = 1;
        }
        return 1;

    case 562u: /* SW-IC-006 decode. TelltaleMask2 — 6 single-bit flags (VF-016/017/024/026/041/042) */
        if (frame->dlc >= 1u) {
            sig->tt_mask2 = (int)bits_le(d, 0, 6);
            sig->dirty = 1;
        }
        return 1;

    case 570u: /* SW-IC-007 decode. NavExtended — NavMode2[0|4], SpeedLimit[4|8], ETASeconds[12|16],
                *               NavDistance_m[28|12] (DLC>=5) */
        if (frame->dlc >= 4u) {
            sig->nav_mode         = (int)bits_le(d, 0, 4);
            sig->nav_speed_limit  = (int)bits_le(d, 4, 8);
            sig->nav_eta_s        = (int)bits_le(d, 12, 16);
            if (frame->dlc >= 5u)
                sig->nav_distance_m = (int)bits_le(d, 28, 12);
            sig->dirty = 1;
        }
        return 1;

    case 580u: /* SW-IC-008 decode. EVStatus — ERange_km[0|12], EVReady[12|1], RegenPower_kW[13|7](1,-50) */
        if (frame->dlc >= 3u) {
            sig->ev_range_km = (int)bits_le(d, 0, 12);
            sig->ev_ready    = (int)bits_le(d, 12, 1);
            sig->ev_regen_kw = (int)bits_le(d, 13, 7) - 50;
            sig->dirty = 1;
        }
        return 1;

    case 590u: /* SW-IC-009 decode. HVACStatus — HvacSetpoint_C[0|8], HvacFanSpeed[8|4], HvacAcOn[12|1],
                *              AmbientTemp_C[16|8](1,-40) (DLC>=3) */
        if (frame->dlc >= 2u) {
            sig->hvac_setpoint_c = (int)bits_le(d, 0, 8);
            sig->hvac_fan_speed  = (int)bits_le(d, 8, 4);
            sig->hvac_ac_on      = (int)bits_le(d, 12, 1);
            if (frame->dlc >= 3u)
                sig->ambient_temp_c = (int)bits_le(d, 16, 8) - 40;
            sig->dirty = 1;
        }
        return 1;

    case 700u: /* SW-IC-012 decode. LaneStatus — LDW_Left[0|1], LDW_Right[1|1], LKA_Active[2|1],
                *              LKA_Override[3|1], LaneOffset_cm[8|8](1,-127),
                *              LaneConf_pct[16|7] */
        if (frame->dlc >= 3u) {
            sig->ldw_left       = (int)bits_le(d, 0, 1);
            sig->ldw_right      = (int)bits_le(d, 1, 1);
            sig->lka_active     = (int)bits_le(d, 2, 1);
            sig->lane_offset_cm = (int)bits_le(d, 8, 8) - 127;
            sig->lane_conf_pct  = (int)bits_le(d, 16, 7);
            sig->dirty = 1;
        }
        return 1;

    case 710u: /* SW-IC-013 decode. MediaStatus — MediaSource[0|3], MediaPlayState[3|2],
                *               MediaVolume[5|6], MediaTrackID[11|13] */
        if (frame->dlc >= 4u) {
            sig->media_source   = (int)bits_le(d, 0,  3);
            sig->media_play     = (int)bits_le(d, 3,  2);
            sig->media_volume   = (int)bits_le(d, 5,  6);
            sig->media_track_id = (int)bits_le(d, 11, 13);
            sig->dirty = 1;
        }
        return 1;

    case 720u: /* SW-IC-014 decode. WarningPack — WarnActive[0|1], WarnPriority[1|2], WarnCode[3|8],
                *               WarnAckReq[11|1], WarnBlink[12|1], WarnCategory[13|3],
                *               WarnCount[16|4], WarnIndex[20|4] */
        if (frame->dlc >= 4u) {
            sig->warn_active    = (int)bits_le(d, 0,  1);
            sig->warn_priority  = (int)bits_le(d, 1,  2);
            sig->warn_code      = (int)bits_le(d, 3,  8);
            sig->warn_blink     = (int)bits_le(d, 12, 1);
            sig->warn_category  = (int)bits_le(d, 13, 3);
            sig->warn_count     = (int)bits_le(d, 16, 4);
            sig->warn_index     = (int)bits_le(d, 20, 4);
            sig->dirty = 1;
        }
        return 1;

    case 730u: /* SW-IC-015 decode. TripData — TripDist_m[0|20], AvgSpeed_kph[20|8],
                *            FuelEcon_dL100[28|8], TripTime_s[36|20] */
        if (frame->dlc >= 8u) {
            sig->trip_dist_m   = (int)bits_le(d, 0,  20);
            sig->trip_avg_kph  = (int)bits_le(d, 20, 8);
            sig->trip_fuel_dL  = (int)bits_le(d, 28, 8);
            {
                uint32_t t = (uint32_t)d[4] | ((uint32_t)d[5] << 8) |
                             ((uint32_t)d[6] << 16) | ((uint32_t)d[7] << 24);
                sig->trip_time_s = (int)((t >> 4) & 0xFFFFFu);
            }
            sig->dirty = 1;
        }
        return 1;

    case 740u: /* SW-IC-016 decode. MaintenanceStatus — ServiceDue_km[0|16], OilLife_pct[16|7],
                *                     NextSvcType[23|3] */
        if (frame->dlc >= 4u) {
            sig->svc_due_km    = (int)bits_le(d, 0,  16);
            sig->oil_life_pct  = (int)bits_le(d, 16, 7);
            sig->next_svc_type = (int)bits_le(d, 23, 3);
            sig->dirty = 1;
        }
        return 1;

    case 750u: /* SW-IC-017 decode. SafetyPack — SeatbeltDriver[0|1], SeatbeltPass[1|1],
                *              DoorFL[2|1], DoorFR[3|1], DoorRL[4|1], DoorRR[5|1],
                *              TrunkOpen[6|1], AirbagFault[7|1] */
        if (frame->dlc >= 2u) {
            sig->sbelt_driver = (int)bits_le(d, 0, 1);
            sig->sbelt_pass   = (int)bits_le(d, 1, 1);
            sig->door_fl      = (int)bits_le(d, 2, 1);
            sig->door_fr      = (int)bits_le(d, 3, 1);
            sig->door_rl      = (int)bits_le(d, 4, 1);
            sig->door_rr      = (int)bits_le(d, 5, 1);
            sig->trunk_open   = (int)bits_le(d, 6, 1);
            sig->airbag_fault = (int)bits_le(d, 7, 1);
            sig->dirty = 1;
        }
        return 1;

    case 760u: /* SW-IC-018 decode. VehicleInfo — Odometer_km[0|23], Heading_deg[23|9] */
        if (frame->dlc >= 4u) {
            sig->odometer_km = (int)bits_le(d, 0,  23);
            sig->heading_deg = (int)bits_le(d, 23, 9);
            sig->dirty = 1;
        }
        return 1;

    default:
        return 0;  /* unknown message ID */
    }
}
