#include "SteeringController.h"
#include "Rte_Steering_Actuator.h"

/* Vehicle dynamics: simple first-order model
 * acceleration = (throttle_pct - drag) / mass_equivalent
 * DT = 10 ms */
#define SC_DT            0.01f
#define SC_MASS_EQ       1500.0f   /* kg equivalent */
#define SC_DRAG_COEFF    0.03f     /* rolling resistance * v */
#define SC_LAG_TAU       0.05f     /* throttle lag time constant */
#define SC_MAX_ACCEL     3.0f      /* m/s^2 max acceleration */
#define SC_MAX_DECEL    -6.0f      /* m/s^2 max braking */

static float32 s_speed_mps    = 0.0f;   /* m/s */
static float32 s_throttle_pct = 0.0f;   /* 0–100% filtered */

void SteeringController_Init(void)
{
    /* SW-SC-005: seed the initial speed from the VehicleSpeed signal */
    Speed_T v_raw;
    Rte_Steering_Actuator_Read_RPort_VehicleSpeed_VehicleSpeed(&v_raw);
    float32 v_seed = (float32)v_raw * 0.1f;
    s_speed_mps    = v_seed / 3.6f;
    s_throttle_pct = 0.0f;
}

void SteeringController_Run(void)
{
    /* SW-SC-001: read CC_Command (active flag + set speed) */
    uint8   cc_active, cc_setspeed, brake;
    Rte_Steering_Actuator_Read_RPort_CC_Command_CCActive(&cc_active);
    Rte_Steering_Actuator_Read_RPort_CC_Command_CC_SetSpeed(&cc_setspeed);   /* km/h */
    Rte_Steering_Actuator_Read_RPort_BrakePedal_BrakePedal(&brake);

    /* Compute desired throttle from CC PID output (use pid_output mapped 0-100%)
     * We repurpose cc_set_speed as a throttle delta proxy for SiL simplicity.
     * When CC is active: throttle = proportional to (setSpeed - actualSpeed).
     * When CC inactive: coasting (slight deceleration from drag). */
    float32 target_throttle = 0.0f;

    if (brake) {
        /* Full brake: target deceleration */
        target_throttle = -80.0f;
    } else if (cc_active) {
        float32 v_kmh    = s_speed_mps * 3.6f;
        float32 err      = (float32)cc_setspeed - v_kmh;
        target_throttle  = err * 2.0f;  /* proportional mapping */
        if (target_throttle >  100.0f) target_throttle =  100.0f;
        if (target_throttle < -100.0f) target_throttle = -100.0f;
    }

    /* First-order lag on throttle (SW-SC-002, τ=50ms) */
    float32 alpha = SC_DT / (SC_LAG_TAU + SC_DT);
    s_throttle_pct = s_throttle_pct + alpha * (target_throttle - s_throttle_pct);

    /* Vehicle dynamics: a = F/m - drag (SW-SC-004) */
    float32 drag   = SC_DRAG_COEFF * s_speed_mps;
    float32 force  = s_throttle_pct * 0.01f * SC_MASS_EQ * SC_MAX_ACCEL;
    float32 accel  = (force / SC_MASS_EQ) - drag;

    if (accel >  SC_MAX_ACCEL) accel =  SC_MAX_ACCEL;
    if (accel <  SC_MAX_DECEL) accel =  SC_MAX_DECEL;

    s_speed_mps += accel * SC_DT;
    if (s_speed_mps < 0.0f) s_speed_mps = 0.0f;

    /* SW-SC-003: publish ActualSpeed (km/h * 10) once per 10 ms task cycle (SC_DT) */
    Speed_T actual_raw = (Speed_T)(s_speed_mps * 3.6f * 10.0f);
    Rte_Steering_Actuator_Write_PPort_ActualSpeed_ActualSpeed(actual_raw);
}

float32 SteeringController_GetActualSpeed(void)
{
    return s_speed_mps * 3.6f; /* km/h */
}
