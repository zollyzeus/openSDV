#ifndef CAN_COM_H
#define CAN_COM_H

#include "cc_types.h"

/* Shared CAN communication buffer (inter-task via shared memory in SiL/QEMU) */

typedef struct {
    uint16 vehicle_speed;   /* km/h * 10 */
    uint8  brake_pedal;     /* 0=released, 1=pressed */
    /* CC Command (from CruiseControl ECU) */
    uint8  cc_active;
    uint8  cc_set_speed;    /* km/h */
    uint8  cc_state;        /* CcState_T */
    uint8  cc_warning;      /* CcWarnLevel_T */
    /* HMI (from HeadUnit ECU) */
    uint8  hmi_command;     /* CcHmiCmd_T */
    uint8  hmi_set_speed;   /* km/h */
    /* Actual speed (from SteeringController ECU) */
    uint16 actual_speed;    /* km/h * 10 */
    /* IC Display (from CruiseControl ECU) */
    uint8  ic_cc_state;
    uint8  ic_set_speed;
    uint8  ic_actual_speed; /* km/h * 2 */
    uint8  ic_warning;
    /* ---- Added from ARXML (feature signals); appended so earlier byte offsets are unchanged ---- */
    /* SRI_TelltalePack2 */
    uint8  abs_fault;   /* ABSFault */
    uint8  esc_active;   /* ESCActive */
    uint8  tpms_fault;   /* TPMSFault */
    uint8  hsa_active;   /* HSAActive */
    uint8  rear_fog;   /* RearFog */
    uint8  front_fog;   /* FrontFog */
    /* SRI_NavExtended */
    uint8  nav_mode2;   /* NavMode2 */
    uint8  speed_limit;   /* SpeedLimit */
    uint16 eta_seconds;   /* ETASeconds */
    uint16 nav_distance_m;   /* NavDistance_m */
    /* SRI_EVStatus */
    uint16 e_range_km;   /* ERange_km */
    uint8  ev_ready;   /* EVReady */
    uint8  regen_power_k_w;   /* RegenPower_kW */
    /* SRI_HVACStatus */
    uint8  hvac_setpoint_c;   /* HvacSetpoint_C */
    uint8  hvac_fan_speed;   /* HvacFanSpeed */
    uint8  hvac_ac_on;   /* HvacAcOn */
    uint8  ambient_temp_c;   /* AmbientTemp_C */
    /* SRI_GearPRNDL */
    uint8  gear_pos;   /* GearPos */
    /* SRI_LaneStatus */
    uint8  ldw_left;   /* LDW_Left */
    uint8  ldw_right;   /* LDW_Right */
    uint8  lka_active;   /* LKA_Active */
    uint8  lka_override;   /* LKA_Override */
    uint8  lane_offset_cm;   /* LaneOffset_cm */
    uint8  lane_conf_pct;   /* LaneConf_pct */
    /* SRI_MediaStatus */
    uint8  media_source;   /* MediaSource */
    uint8  media_play_state;   /* MediaPlayState */
    uint8  media_volume;   /* MediaVolume */
    uint16 media_track_id;   /* MediaTrackID */
    /* SRI_WarningPack */
    uint8  warn_active;   /* WarnActive */
    uint8  warn_priority;   /* WarnPriority */
    uint8  warn_code;   /* WarnCode */
    uint8  warn_ack_req;   /* WarnAckReq */
    uint8  warn_blink;   /* WarnBlink */
    uint8  warn_category;   /* WarnCategory */
    uint8  warn_count;   /* WarnCount */
    uint8  warn_index;   /* WarnIndex */
    /* SRI_TripData */
    uint16 trip_dist_m;   /* TripDist_m */
    uint8  avg_speed_kph;   /* AvgSpeed_kph */
    uint8  fuel_econ_d_l100;   /* FuelEcon_dL100 */
    uint16 trip_time_s;   /* TripTime_s */
    /* SRI_MaintenanceStatus */
    uint16 service_due_km;   /* ServiceDue_km */
    uint8  oil_life_pct;   /* OilLife_pct */
    uint8  next_svc_type;   /* NextSvcType */
    /* SRI_SafetyPack */
    uint8  seatbelt_driver;   /* SeatbeltDriver */
    uint8  seatbelt_pass;   /* SeatbeltPass */
    uint8  door_fl;   /* DoorFL */
    uint8  door_fr;   /* DoorFR */
    uint8  door_rl;   /* DoorRL */
    uint8  door_rr;   /* DoorRR */
    uint8  trunk_open;   /* TrunkOpen */
    uint8  airbag_fault;   /* AirbagFault */
    /* SRI_VehicleInfo */
    uint16 odometer_km;   /* Odometer_km */
    uint16 heading_deg;   /* Heading_deg */
    uint8  power_mode;   /* PowerMode (SRI_PowerMode) */
    uint8  power_mode_display;   /* PowerModeDisplay (SRI_PowerModeDisplay) */
    uint8  nm_state;   /* NM_State (SRI_NM_State) */
} CanComBuffer_T;

/* Global shared CAN bus buffer */
extern volatile CanComBuffer_T g_can_bus;

void CanCom_Init(void);

#endif /* CAN_COM_H */
