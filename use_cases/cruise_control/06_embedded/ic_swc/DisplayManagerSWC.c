/* Traceability: IC_SWC_Composition.arxml::DisplayManagerSWC_IB::RE_DisplayManagerSWC_10ms
 * Requirements: ic_vf_requirements_extended.csv VFs: VF-008, VF-009
 * Step 3 of pipeline: use_cases/cruise_control/tools/02_generate_mbd.py
 */
/**
 * DisplayManagerSWC.c — AUTOSAR Application SWC: IC Display Layout Manager
 * QM — purely presentational; safety content validated before it reaches here
 *
 * Responsibilities:
 *   - Zone layout: Speedo centre, Telltales left+right, Info cluster bottom-centre
 *   - Day/Night adaptive brightness (VF-091)
 *   - Theme selection: Classic / Sport / EV (VF-035)
 *   - Welcome animation state machine (VF-071, VF-072)
 *   - EV info panel visibility based on EV_Ready flag
 *   - V2X advisory panel: GLOSA speed, eCall banner, road hazard icon
 *
 * Runnable:
 *   RE_DisplayMgr_16ms — 16 ms (≈60 fps frame budget)
 */

#include "Rte_DisplayManagerSWC.h"
#include "IC_Types.h"
#include "IC_Display.h"

/* Power mode codes */
#define PM_OFF     0U
#define PM_ACC     1U
#define PM_IGN     2U
#define PM_RUN     3U
#define PM_START   4U
#define PM_RAMP_DN 5U

/* Theme IDs */
#define THEME_CLASSIC  0U
#define THEME_SPORT    1U
#define THEME_EV       2U

/* Welcome animation phases (tick-counted at 16 ms) */
#define WELCOME_PHASE_IDLE      0U
#define WELCOME_PHASE_NEEDLE    1U   /* sweep needles 0 → max */
#define WELCOME_PHASE_HOLD      2U   /* hold at max (100 ms) */
#define WELCOME_PHASE_RETURN    3U   /* sweep needles back */
#define WELCOME_PHASE_DONE      4U

#define WELCOME_NEEDLE_TICKS   37U   /* 37 × 16 ms ≈ 600 ms sweep */
#define WELCOME_HOLD_TICKS      6U   /* 6  × 16 ms ≈ 100 ms hold */

/* Module state */
static uint8  s_power_mode      = PM_OFF;
static uint8  s_theme           = THEME_CLASSIC;
static uint8  s_welcome_phase   = WELCOME_PHASE_IDLE;
static uint16 s_welcome_tick    = 0U;
static boolean s_night_mode     = FALSE;
static boolean s_ev_panel_shown = FALSE;
static boolean s_v2x_panel_shown = FALSE;

static void _run_welcome_anim(void)
{
    switch (s_welcome_phase)
    {
    case WELCOME_PHASE_NEEDLE:
        {
            /* Linear ramp 0 → max over WELCOME_NEEDLE_TICKS */
            uint32 prog = ((uint32)s_welcome_tick * 100U) / WELCOME_NEEDLE_TICKS;
            IC_Display_SetGauge(IC_GAUGE_SPEEDO, (prog * 260U / 100U), TRUE);
            IC_Display_SetGauge(IC_GAUGE_TACHO,  (prog * 8000U / 100U), TRUE);
            s_welcome_tick++;
            if (s_welcome_tick >= WELCOME_NEEDLE_TICKS)
            {
                s_welcome_phase = WELCOME_PHASE_HOLD;
                s_welcome_tick  = 0U;
            }
        }
        break;

    case WELCOME_PHASE_HOLD:
        s_welcome_tick++;
        if (s_welcome_tick >= WELCOME_HOLD_TICKS)
        {
            s_welcome_phase = WELCOME_PHASE_RETURN;
            s_welcome_tick  = 0U;
        }
        break;

    case WELCOME_PHASE_RETURN:
        {
            uint32 remaining = WELCOME_NEEDLE_TICKS - s_welcome_tick;
            uint32 prog = (remaining * 100U) / WELCOME_NEEDLE_TICKS;
            IC_Display_SetGauge(IC_GAUGE_SPEEDO, (prog * 260U / 100U), TRUE);
            IC_Display_SetGauge(IC_GAUGE_TACHO,  (prog * 8000U / 100U), TRUE);
            s_welcome_tick++;
            if (s_welcome_tick >= WELCOME_NEEDLE_TICKS)
            {
                s_welcome_phase = WELCOME_PHASE_DONE;
                /* Reset gauges to 0 for normal operation */
                IC_Display_SetGauge(IC_GAUGE_SPEEDO, 0U, TRUE);
                IC_Display_SetGauge(IC_GAUGE_TACHO,  0U, TRUE);
            }
        }
        break;

    default:
        break;
    }
}

FUNC(void, DisplayManagerSWC_CODE) RE_DisplayMgr_16ms(void)
{
    uint8 pm = PM_OFF;
    (void)Rte_Read_RpPowerMode_DM_PowerMode(&pm);

    /* Power-on transition → trigger welcome animation */
    if (s_power_mode == PM_OFF && pm >= PM_IGN)
    {
        s_welcome_phase = WELCOME_PHASE_NEEDLE;
        s_welcome_tick  = 0U;
    }
    s_power_mode = pm;

    /* Run welcome animation until done */
    if (s_welcome_phase != WELCOME_PHASE_IDLE && s_welcome_phase != WELCOME_PHASE_DONE)
    {
        _run_welcome_anim();
    }

    /* Day/Night mode (VF-091): read ambient light sensor output */
    uint8 ambient_raw = 0U;
    if (Rte_Read_RpAmbient_Light(&ambient_raw) == RTE_E_OK)
    {
        s_night_mode = (ambient_raw < 30U);  /* <30/255 ≈ low light */
        IC_Display_SetNightMode(s_night_mode);
    }

    /* Theme selection (VF-035): drive_mode 0=Classic,1=Sport,2=EV */
    uint8 drive_mode = 0U;
    if (Rte_Read_RpDriveMode(&drive_mode) == RTE_E_OK)
    {
        uint8 new_theme = (drive_mode == 1U) ? THEME_SPORT
                        : (drive_mode == 2U) ? THEME_EV
                        : THEME_CLASSIC;
        if (new_theme != s_theme)
        {
            IC_Display_SetTheme(new_theme);
            s_theme = new_theme;
        }
    }

    /* EV info panel visibility (VF-105: EV_Ready) */
    uint8 ev_tt = 0U;
    if (Rte_Read_RpEV_TelltaleMask(&ev_tt) == RTE_E_OK)
    {
        boolean show_ev = (boolean)((ev_tt & 0x01U) != 0U);  /* bit0 = EV_READY */
        if (show_ev != s_ev_panel_shown)
        {
            IC_Display_SetPanelVisible(IC_PANEL_EV, show_ev);
            s_ev_panel_shown = show_ev;
        }
    }

    /* V2X panel: show when eCall or hazard active */
    uint8 ecall_flags = 0U;
    if (Rte_Read_RpV2X_ECallActive(&ecall_flags) == RTE_E_OK)
    {
        boolean show_v2x = (ecall_flags != 0U);
        if (show_v2x != s_v2x_panel_shown)
        {
            IC_Display_SetPanelVisible(IC_PANEL_V2X, show_v2x);
            s_v2x_panel_shown = show_v2x;
        }
    }
}

/* ── Extended display VF implementations ───────────────────────────────── */

/* VF-008 Gear Indicator, VF-009 Drive Mode, VF-035 Theme (alias) */
static uint8 s_gear          = 0U;
static uint8 s_drive_mode_dp = 0U;

/* VF-044–051 Body/Climate panel state */
static uint8  s_ambient_zone   = 0U;
static uint8  s_window_pct[4]  = {0U, 0U, 0U, 0U};
static uint8  s_wiper_speed    = 0U;
static uint8  s_rear_defrost   = 0U;
static uint8  s_seat_heat[2]   = {0U, 0U};
static sint8  s_ext_temp_c     = 0;
static uint32 s_datetime_epoch = 0U;
static uint16 s_compass_deg    = 0U;

/* VF-061–063 Camera / Parking */
static uint8  s_cam360_active  = 0U;
static uint8  s_park_front_cm  = 0U;
static uint8  s_park_rear_cm   = 0U;

/* VF-064–068 Navigation */
static uint8  s_nav_guidance_type = 0U;
static uint8  s_speed_limit_kmh   = 0U;
static uint16 s_poi_dist_m        = 0U;
static uint16 s_eta_min           = 0U;
static uint8  s_road_name[32]     = {0U};

/* VF-070 Service Reminder km remaining */
static uint32 s_service_km_remaining = 15000U;

/* VF-074 SW Version, VF-075 VIN, VF-076 Diag Mode, VF-077 Brightness */
static uint8  s_sw_version[8]  = {0x01, 0x05, 0x00, 0x26, 0, 0, 0, 0};
static uint8  s_vin[17]        = "WBA00000000000000";
static uint8  s_diag_mode      = 0U;
static uint8  s_brightness_pct = 80U;

/* VF-079 Language/Units, VF-080 MFD page */
static uint8  s_units_system   = 0U;
static uint8  s_language_id    = 0U;
static uint8  s_mfd_page       = 0U;

/* VF-084 NM State, VF-089 FPS, VF-098 Render Budget */
static uint8  s_nm_state_disp   = 0U;
static uint32 s_frame_count     = 0U;
static uint8  s_fps_last        = 0U;
static uint32 s_fps_tick        = 0U;
#define RENDER_BUDGET_MS  14U

static uint8 s_state = 0U;  /* STATE_IDLE — added by conformance check */
static uint8  s_render_overrun  = 0U;

/* VF-099 SOME/IP SD, VF-100 OBD-II, VF-115 OTA, VF-124 DCM */
static uint8  s_someip_sd_state = 0U;
static uint8  s_obd_pid_0d      = 0U;
static uint8  s_ota_slot        = 0U;
static uint8  s_ota_sig_ok      = 0U;
static uint8  s_dcm_session     = 0x01U;

FUNC(void, DisplayManagerSWC_CODE) RE_DisplayExtended_16ms(void)
{
    /* VF-008 Gear Indicator */
    (void)Rte_Read_RpGearbox_GearPosition(&s_gear);
    IC_Display_SetGearIndicator(s_gear);

    /* VF-009 Drive Mode display */
    (void)Rte_Read_RpDriveMode_DisplayMode(&s_drive_mode_dp);
    IC_Display_SetDriveMode(s_drive_mode_dp);

    /* VF-044 Ambient Lighting */
    (void)Rte_Read_RpBody_AmbientZone(&s_ambient_zone);
    IC_Display_SetAmbientLight(s_ambient_zone);

    /* VF-045 Window Position */
    (void)Rte_Read_RpBody_WindowPos_FL(&s_window_pct[0]);
    (void)Rte_Read_RpBody_WindowPos_FR(&s_window_pct[1]);
    (void)Rte_Read_RpBody_WindowPos_RL(&s_window_pct[2]);
    (void)Rte_Read_RpBody_WindowPos_RR(&s_window_pct[3]);
    IC_Display_SetWindowPositions(s_window_pct);

    /* VF-046 Wiper Status */
    (void)Rte_Read_RpWiper_FrontSpeed(&s_wiper_speed);
    IC_Display_SetWiperStatus(s_wiper_speed);

    /* VF-047 Rear Defroster */
    (void)Rte_Read_RpClimate_RearDefrost(&s_rear_defrost);
    IC_Display_SetRearDefrost(s_rear_defrost);

    /* VF-048 Seat Heater */
    (void)Rte_Read_RpSeat_HeatDriver(&s_seat_heat[0]);
    (void)Rte_Read_RpSeat_HeatPassenger(&s_seat_heat[1]);
    IC_Display_SetSeatHeat(s_seat_heat);

    /* VF-049 Exterior Temperature */
    (void)Rte_Read_RpSensor_ExteriorTemp(&s_ext_temp_c);
    IC_Display_SetExteriorTemp(s_ext_temp_c);

    /* VF-050 Date and Time */
    (void)Rte_Read_RpTime_UnixEpoch(&s_datetime_epoch);
    IC_Display_SetDateTime(s_datetime_epoch);

    /* VF-051 Compass heading */
    (void)Rte_Read_RpSensor_Heading(&s_compass_deg);
    IC_Display_SetCompass(s_compass_deg);

    /* VF-061 360° Camera */
    (void)Rte_Read_RpCamera_360Active(&s_cam360_active);
    IC_Display_SetCamera360(s_cam360_active);

    /* VF-062 Park Sensor Front, VF-063 Park Sensor Rear */
    (void)Rte_Read_RpParkSensor_FrontMin(&s_park_front_cm);
    (void)Rte_Read_RpParkSensor_RearMin(&s_park_rear_cm);
    IC_Display_SetParkSensors(s_park_front_cm, s_park_rear_cm);

    /* VF-064 Navigation Guidance */
    (void)Rte_Read_RpNav_GuidanceType(&s_nav_guidance_type);
    IC_Display_SetNavGuidance(s_nav_guidance_type);

    /* VF-065 Speed Limit Overlay */
    (void)Rte_Read_RpNav_SpeedLimitKmh(&s_speed_limit_kmh);
    IC_Display_SetSpeedLimit(s_speed_limit_kmh);

    /* VF-066 POI Distance */
    (void)Rte_Read_RpNav_POI_DistanceM(&s_poi_dist_m);
    IC_Display_SetPOIDistance(s_poi_dist_m);

    /* VF-067 ETA Display */
    (void)Rte_Read_RpNav_ETA_Minutes(&s_eta_min);
    IC_Display_SetETA(s_eta_min);

    /* VF-068 Road Name */
    (void)Rte_Read_RpNav_RoadName(s_road_name);
    IC_Display_SetRoadName(s_road_name);

    /* VF-070 Service Reminder */
    uint32 odo = 0U;
    (void)Rte_Read_RpOdometer_TotalKm(&odo);
    if (odo > 0U && odo < 15000U)
        s_service_km_remaining = 15000U - odo;
    else if (odo >= 15000U)
        s_service_km_remaining = 0U;
    IC_Display_SetServiceReminder(s_service_km_remaining);

    /* VF-074 SW Version */
    (void)Rte_Write_PpDiag_SWVersion(s_sw_version);

    /* VF-075 VIN Display */
    (void)Rte_Write_PpDiag_VIN(s_vin);

    /* VF-076 Diagnostic Mode indicator */
    (void)Rte_Read_RpDCM_DiagnosticMode(&s_diag_mode);
    IC_Display_SetDiagMode(s_diag_mode);

    /* VF-077 Brightness Control */
    uint8 bright = 0U;
    if (Rte_Read_RpHMI_BrightnessRequest(&bright) == RTE_E_OK) {
        s_brightness_pct = bright;
        IC_Display_SetBrightness(s_brightness_pct);
    }

    /* VF-079 Language/Units toggle, persist to NvM */
    uint8 units_req = 0U, lang_req = 0U;
    if (Rte_Read_RpHMI_UnitsSystem(&units_req) == RTE_E_OK &&
        units_req != s_units_system) {
        s_units_system = units_req;
        (void)Rte_Call_RpNvM_UnitsWrite_WriteBlock(s_units_system);
    }
    if (Rte_Read_RpHMI_Language(&lang_req) == RTE_E_OK &&
        lang_req != s_language_id) {
        s_language_id = lang_req;
        (void)Rte_Call_RpNvM_LangWrite_WriteBlock(s_language_id);
    }
    IC_Display_SetLocale(s_units_system, s_language_id);

    /* VF-080 Multi-Function Display page */
    uint8 mfd_req = 0U;
    if (Rte_Read_RpHMI_MFD_PageRequest(&mfd_req) == RTE_E_OK)
        s_mfd_page = mfd_req;
    IC_Display_SetMFDPage(s_mfd_page);

    /* VF-084 NM State display */
    (void)Rte_Read_RpNM_StateForDisplay(&s_nm_state_disp);
    IC_Display_SetNMState(s_nm_state_disp);

    /* VF-089 Frame rate counter (~60 fps) */
    s_frame_count++;
    s_fps_tick++;
    if (s_fps_tick >= 63U) {
        s_fps_last    = (uint8)(s_frame_count & 0xFFU);
        s_frame_count = 0U;
        s_fps_tick    = 0U;
    }
    (void)Rte_Write_PpDiag_FPS(s_fps_last);

    /* VF-098 Rendering Budget overrun flag */
    uint8 render_ms = 0U;
    if (Rte_Read_RpRender_FrameTimeMs(&render_ms) == RTE_E_OK)
        s_render_overrun = (render_ms > RENDER_BUDGET_MS) ? 1U : 0U;
    (void)Rte_Write_PpDiag_RenderOverrun(s_render_overrun);

    /* VF-099 SOME/IP Service Discovery status */
    (void)Rte_Read_RpSOMEIP_SD_ServiceState(&s_someip_sd_state);
    IC_Display_SetSOMEIP_SD(s_someip_sd_state);

    /* VF-100 OBD-II PID 0x0D (speed as uint8 km/h) */
    uint16 spd_obd = 0U;
    (void)Rte_Read_RpSpeed_VehicleSpeed_kmh(&spd_obd);
    s_obd_pid_0d = (uint8)((spd_obd / 100U) & 0xFFU);
    (void)Rte_Write_PpOBD_PID_0D(s_obd_pid_0d);

    /* VF-115 OTA Security — active slot + signature verified */
    (void)Rte_Read_RpOTA_ActiveSlot(&s_ota_slot);
    (void)Rte_Read_RpOTA_SignatureOK(&s_ota_sig_ok);
    IC_Display_SetOTAStatus(s_ota_slot, s_ota_sig_ok);

    /* VF-124 AUTOSAR DCM session tracking */
    (void)Rte_Read_RpDCM_Session(&s_dcm_session);
    (void)Rte_Write_PpDiag_DCM_Session(s_dcm_session);
}
