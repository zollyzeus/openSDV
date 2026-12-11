#include "Can_Com.h"

volatile CanComBuffer_T g_can_bus = {0};

void CanCom_Init(void)
{
    /* Zero-init already done by BSS; explicit clear for hosted/SiL reset */
    g_can_bus.vehicle_speed = 0u;
    g_can_bus.brake_pedal   = 0u;
    g_can_bus.cc_active     = 0u;
    g_can_bus.cc_set_speed  = 0u;
    g_can_bus.cc_state      = (uint8)CC_STATE_INACTIVE;
    g_can_bus.cc_warning    = (uint8)CC_WARN_NONE;
    g_can_bus.hmi_command   = (uint8)CC_HMI_NOP;
    g_can_bus.hmi_set_speed = 0u;
    g_can_bus.actual_speed  = 0u;
    g_can_bus.ic_cc_state   = (uint8)CC_STATE_INACTIVE;
    g_can_bus.ic_set_speed  = 0u;
    g_can_bus.ic_actual_speed = 0u;
    g_can_bus.ic_warning    = 0u;
    g_can_bus.abs_fault = 0u;
    g_can_bus.esc_active = 0u;
    g_can_bus.tpms_fault = 0u;
    g_can_bus.hsa_active = 0u;
    g_can_bus.rear_fog = 0u;
    g_can_bus.front_fog = 0u;
    g_can_bus.nav_mode2 = 0u;
    g_can_bus.speed_limit = 0u;
    g_can_bus.eta_seconds = 0u;
    g_can_bus.nav_distance_m = 0u;
    g_can_bus.e_range_km = 0u;
    g_can_bus.ev_ready = 0u;
    g_can_bus.regen_power_k_w = 0u;
    g_can_bus.hvac_setpoint_c = 0u;
    g_can_bus.hvac_fan_speed = 0u;
    g_can_bus.hvac_ac_on = 0u;
    g_can_bus.ambient_temp_c = 0u;
    g_can_bus.gear_pos = 0u;
    g_can_bus.ldw_left = 0u;
    g_can_bus.ldw_right = 0u;
    g_can_bus.lka_active = 0u;
    g_can_bus.lka_override = 0u;
    g_can_bus.lane_offset_cm = 0u;
    g_can_bus.lane_conf_pct = 0u;
    g_can_bus.media_source = 0u;
    g_can_bus.media_play_state = 0u;
    g_can_bus.media_volume = 0u;
    g_can_bus.media_track_id = 0u;
    g_can_bus.warn_active = 0u;
    g_can_bus.warn_priority = 0u;
    g_can_bus.warn_code = 0u;
    g_can_bus.warn_ack_req = 0u;
    g_can_bus.warn_blink = 0u;
    g_can_bus.warn_category = 0u;
    g_can_bus.warn_count = 0u;
    g_can_bus.warn_index = 0u;
    g_can_bus.trip_dist_m = 0u;
    g_can_bus.avg_speed_kph = 0u;
    g_can_bus.fuel_econ_d_l100 = 0u;
    g_can_bus.trip_time_s = 0u;
    g_can_bus.service_due_km = 0u;
    g_can_bus.oil_life_pct = 0u;
    g_can_bus.next_svc_type = 0u;
    g_can_bus.seatbelt_driver = 0u;
    g_can_bus.seatbelt_pass = 0u;
    g_can_bus.door_fl = 0u;
    g_can_bus.door_fr = 0u;
    g_can_bus.door_rl = 0u;
    g_can_bus.door_rr = 0u;
    g_can_bus.trunk_open = 0u;
    g_can_bus.airbag_fault = 0u;
    g_can_bus.odometer_km = 0u;
    g_can_bus.heading_deg = 0u;
    g_can_bus.power_mode = 0u;
    g_can_bus.power_mode_display = 0u;
    g_can_bus.nm_state = 0u;
}
