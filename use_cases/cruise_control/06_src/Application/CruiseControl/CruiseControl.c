#include "CruiseControl.h"
#include "Rte_CC_Controller.h"

/* PID gains (SW-CC-001) */
#define KP   0.8f
#define KI   0.05f
#define KD   0.10f
#define DT   0.01f   /* 10 ms */

/* Anti-windup clamp on integral (SW-CC-009) */
#define INTEGRAL_MAX   50.0f
#define INTEGRAL_MIN  -50.0f

/* PID saturation warning threshold: 20 ticks = 200 ms (SW-CC-010) */
#define SAT_WARN_TICKS 20u

static CcState_T s_state        = CC_STATE_INACTIVE;
static uint8     s_set_speed    = 0u;
static float32   s_integral     = 0.0f;
static float32   s_prev_error   = 0.0f;
static float32   s_pid_output   = 0.0f;
static uint16    s_sat_ticks    = 0u;
static uint8     s_last_hmi     = CC_HMI_NOP;

static float32 pid_step(float32 setpoint, float32 measured)
{
    float32 error = setpoint - measured;
    float32 deriv = (error - s_prev_error) / DT;

    s_integral += error * DT;
    if (s_integral > INTEGRAL_MAX) s_integral = INTEGRAL_MAX;
    if (s_integral < INTEGRAL_MIN) s_integral = INTEGRAL_MIN;

    s_prev_error = error;
    return KP * error + KI * s_integral + KD * deriv;
}

void CruiseControl_Init(void)
{
    s_state      = CC_STATE_INACTIVE;
    s_set_speed  = 0u;
    s_integral   = 0.0f;
    s_prev_error = 0.0f;
    s_pid_output = 0.0f;
    s_sat_ticks  = 0u;
    s_last_hmi   = CC_HMI_NOP;
}

/* Runs from the 10 ms task (100 Hz): SW-CC-002 (see Platform/main.c task_10ms).
 * State machine (SW-CC-003): INACTIVE -> ACTIVE -> OVERRIDE, and FAULT while a dependent-ECU fault is
 * present (SW-CC-014 / SYS-REQ-009). Low speed and brake move ACTIVE -> OVERRIDE (SW-CC-012 / SYS-REQ-003),
 * RESUME returns OVERRIDE -> ACTIVE (SW-CC-013 / SYS-REQ-005). */
void CruiseControl_Run(void)
{
    /* Read inputs via RTE port access */
    Speed_T    v_raw;
    uint8      brake, hmi_spd, abs_fault = 0u;
    CcHmiCmd_T hmi_cmd;
    Rte_CC_Controller_Read_RPort_VehicleSpeed_VehicleSpeed(&v_raw);   /* SW-CC-004: VehicleSpeed (0x0C8), km/h * 10 */
    float32 v_kmh = (float32)v_raw * 0.1f;
    Rte_CC_Controller_Read_RPort_BrakePedal_BrakePedal(&brake);       /* SW-CC-005: BrakePedal (0x12C) */
    Rte_CC_Controller_Read_RPort_CC_HMI_CC_HMI_Command(&hmi_cmd);     /* SW-CC-006: CC_HMI (0x1F4) */
    Rte_CC_Controller_Read_RPort_CC_HMI_CC_HMI_SetSpeed(&hmi_spd);
    Rte_CC_Controller_Read_RPort_TelltalePack2_ABSFault(&abs_fault);  /* SW-CC-014: dependent-ECU fault input */

    /* Fault handling (SW-CC-014, SYS-REQ-009): FAULT while the fault is present, back to INACTIVE once it
     * clears — the driver must SET again, the set speed is not resumed after a fault. */
    if (abs_fault) {
        if (s_state != CC_STATE_FAULT) { s_state = CC_STATE_FAULT; s_integral = 0.0f; }
    } else if (s_state == CC_STATE_FAULT) {
        s_state = CC_STATE_INACTIVE;
        s_set_speed = 0u;
    }

    /* ── State transitions ──────────────────────────────────────────────── */

    /* Deactivation: brake or low speed (SW-CC-012, SYS-REQ-003 / SYS-REQ-002) */
    if (s_state == CC_STATE_ACTIVE) {
        if (brake || v_kmh < (float32)CC_SPEED_DEACT_KMH) {
            s_state = CC_STATE_OVERRIDE;
            s_integral = 0.0f;
        }
    }
    if (s_state == CC_STATE_OVERRIDE && !brake &&
        v_kmh >= (float32)CC_SPEED_MIN_KMH) {
        /* Stay in OVERRIDE until driver explicitly resumes */
    }

    /* HMI commands (edge-detect) */
    if (hmi_cmd != s_last_hmi) {
        s_last_hmi = hmi_cmd;
        switch ((CcHmiCmd_T)hmi_cmd) {
            case CC_HMI_SET:
                if (!abs_fault && v_kmh >= (float32)CC_SPEED_MIN_KMH &&
                    v_kmh <= (float32)CC_SPEED_MAX_KMH) {
                    s_set_speed = (hmi_spd > 0u) ? hmi_spd : (uint8)v_kmh;
                    s_state     = CC_STATE_ACTIVE;
                    s_integral  = 0.0f;
                    s_prev_error = 0.0f;
                }
                break;
            case CC_HMI_RESUME:
                if (!abs_fault && s_state == CC_STATE_OVERRIDE && s_set_speed > 0u &&
                    v_kmh >= (float32)CC_SPEED_MIN_KMH) {
                    s_state    = CC_STATE_ACTIVE;
                    s_integral = 0.0f;
                }
                break;
            case CC_HMI_CANCEL:
                s_state    = CC_STATE_INACTIVE;
                s_integral = 0.0f;
                break;
            case CC_HMI_ACCEL:
                if (s_state == CC_STATE_ACTIVE && s_set_speed < CC_SPEED_MAX_KMH)
                    s_set_speed += 5u;
                break;
            case CC_HMI_DECEL:
                if (s_state == CC_STATE_ACTIVE && s_set_speed > CC_SPEED_MIN_KMH)
                    s_set_speed -= 5u;
                break;
            default:
                break;
        }
    }

    /* ── PID control (only when ACTIVE) ────────────────────────────────── */
    uint8        cc_active  = 0u;
    CcWarnLevel_T warn      = CC_WARN_NONE;

    if (s_state == CC_STATE_ACTIVE) {
        cc_active = 1u;
        s_pid_output = pid_step((float32)s_set_speed, v_kmh);

        /* Saturation warning */
        if (s_pid_output > 100.0f || s_pid_output < -100.0f) {
            s_sat_ticks++;
            if (s_sat_ticks >= SAT_WARN_TICKS)
                warn = CC_WARN_SATURATION;
        } else {
            s_sat_ticks = 0u;
        }
    } else {
        s_pid_output = 0.0f;
        s_sat_ticks  = 0u;
    }

    /* ── Write outputs via RTE port access ──────────────────────────────── */
    /* SW-CC-007: CC_Command (0x064) */
    Rte_CC_Controller_Write_PPort_CC_Command_CCActive(cc_active);
    Rte_CC_Controller_Write_PPort_CC_Command_CC_SetSpeed(s_set_speed);
    Rte_CC_Controller_Write_PPort_CC_Command_CC_State(s_state);
    Rte_CC_Controller_Write_PPort_CC_Command_CC_WarningLevel((uint8)warn);

    /* IC Display frame: SW-CC-008, IC_Display (0x200) carries state + set speed */
    Speed_T actual_raw;
    Rte_CC_Controller_Read_RPort_ActualSpeed_ActualSpeed(&actual_raw);
    Rte_CC_Controller_Write_PPort_IC_Display_IC_CC_State(s_state);
    Rte_CC_Controller_Write_PPort_IC_Display_IC_SetSpeed(s_set_speed);
    Rte_CC_Controller_Write_PPort_IC_Display_IC_ActualSpeed((uint8)((float32)actual_raw * 0.1f * 2.0f));
    Rte_CC_Controller_Write_PPort_IC_Display_IC_Warning((uint8)warn);
}

CcState_T CruiseControl_GetState(void)    { return s_state; }
uint8     CruiseControl_GetSetSpeed(void) { return s_set_speed; }
float32   CruiseControl_GetPidOutput(void){ return s_pid_output; }
