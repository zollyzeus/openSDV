#include "BodyControl.h"
#include "Rte_BCM_Sensors.h"

/* Scenario (SW-BCM-003: ramp 0->80 km/h over 8 s; SW-BCM-004: brake event at t=15 s):
 * 0–80 s: speed ramps 0→80 km/h over 8 s (ticks 0–800 at 10ms)
 * 8–15 s: hold 80 km/h (or let CC drive SteeringController)
 * 15 s:   brake event for 1 s (ticks 1500–1600)
 * After:  release brake, stay at whatever SteeringController output is */

#define RAMP_END_TICK    800u    /* tick at which ramp reaches 80 km/h */
#define RAMP_SPEED_MAX   80u    /* km/h at end of ramp */
#define BRAKE_START_TICK 1500u
#define BRAKE_END_TICK   1600u

static uint32 s_tick = 0u;
static float32 s_sim_speed = 0.0f;  /* simulated sensor speed (km/h) */

void BodyControl_Init(void)
{
    s_tick      = 0u;
    s_sim_speed = 0.0f;
}

void BodyControl_Run(void)
{
    s_tick++;

    /* Brake scenario */
    uint8 brake = 0u;
    if (s_tick >= BRAKE_START_TICK && s_tick < BRAKE_END_TICK)
        brake = 1u;

    /* Speed ramp (simulates VSS during initial acceleration) */
    if (s_tick <= RAMP_END_TICK) {
        s_sim_speed = (float32)RAMP_SPEED_MAX *
                      ((float32)s_tick / (float32)RAMP_END_TICK);
    } else {
        /* After ramp: reflect actual_speed from SteeringController so VSS
         * tracks the closed-loop response */
        Speed_T actual_raw;
        Rte_BCM_Sensors_Read_RPort_ActualSpeed_ActualSpeed(&actual_raw);
        s_sim_speed = (float32)actual_raw * 0.1f;
    }

    /* Brake overrides speed during braking event */
    if (brake) {
        s_sim_speed -= 5.0f; /* 5 km/h per tick = fast decel */
        if (s_sim_speed < 0.0f) s_sim_speed = 0.0f;
    }

    /* SW-BCM-001 (VehicleSpeed) and SW-BCM-002 (BrakePedal) published every 10 ms task cycle */
    Rte_BCM_Sensors_Write_PPort_VehicleSpeed_VehicleSpeed((Speed_T)(s_sim_speed * 10.0f));
    Rte_BCM_Sensors_Write_PPort_BrakePedal_BrakePedal(brake);
}

float32 BodyControl_GetSimSpeed(void) { return s_sim_speed; }
