/* Host unit test for the production CruiseControl.c (06_src), driven through the real RTE and Com buffer.
 * Exits 0 when every check passes, 1 otherwise, so gcov data is flushed. Requirements: SW-CC-001, SW-CC-003, SW-CC-004, SW-CC-005, SW-CC-006, SW-CC-007, SW-CC-008, SW-CC-009, SW-CC-010,
 * SW-CC-012 (low-speed deactivation), SW-CC-013 (resume), SW-CC-014 (dependent-ECU fault -> FAULT). */
#include <stdio.h>
#include "Can_Com.h"
#include "CruiseControl.h"

static int fails;
#define CHECK(c) do { if (!(c)) { printf("FAIL line %d: %s\n", __LINE__, #c); fails++; } } while (0)

static void run(int n) { while (n-- > 0) CruiseControl_Run(); }
static void speed(float kmh) { g_can_bus.vehicle_speed = (uint16)(kmh * 10.0f); g_can_bus.actual_speed = g_can_bus.vehicle_speed; }
static void hmi(uint8 cmd, uint8 spd) { g_can_bus.hmi_command = cmd; g_can_bus.hmi_set_speed = spd; }

int main(void)
{
    CruiseControl_Init();
    run(1);
    CHECK(g_can_bus.cc_state == CC_STATE_INACTIVE);                       /* SW-CC-003 initial state */

    speed(10.0f); hmi(CC_HMI_SET, 60); run(2);
    CHECK(g_can_bus.cc_state == CC_STATE_INACTIVE);                       /* below minimum speed: refused */

    hmi(CC_HMI_NOP, 0); run(1);
    speed(60.0f); hmi(CC_HMI_SET, 60); run(2);
    CHECK(g_can_bus.cc_state == CC_STATE_ACTIVE && g_can_bus.cc_set_speed == 60);   /* SW-CC-003 */

    hmi(CC_HMI_ACCEL, 0); run(1); hmi(CC_HMI_NOP, 0); run(1);
    CHECK(g_can_bus.cc_set_speed > 60);
    hmi(CC_HMI_DECEL, 0); run(1); hmi(CC_HMI_NOP, 0); run(1);
    CHECK(g_can_bus.cc_set_speed == 60);

    hmi(CC_HMI_SET, 200); run(2); hmi(CC_HMI_NOP, 0);                     /* set 200, driving 60: error 140 saturates */
    run(300);                                                             /* integral clamps (SW-CC-009) */
    CHECK(g_can_bus.cc_warning >= 1);                                     /* SW-CC-010 saturation warning */
    hmi(CC_HMI_SET, 60); run(2); hmi(CC_HMI_NOP, 0); run(1);

    g_can_bus.brake_pedal = 1; run(2);
    CHECK(g_can_bus.cc_state == CC_STATE_OVERRIDE);                       /* brake -> override */
    g_can_bus.brake_pedal = 0; run(2);

    hmi(CC_HMI_RESUME, 0); run(2); hmi(CC_HMI_NOP, 0); run(1);
    CHECK(g_can_bus.cc_state == CC_STATE_ACTIVE);

    hmi(CC_HMI_CANCEL, 0); run(2); hmi(CC_HMI_NOP, 0); run(1);
    CHECK(g_can_bus.cc_state == CC_STATE_INACTIVE);

    speed(60.0f); hmi(CC_HMI_SET, 60); run(2); hmi(CC_HMI_NOP, 0);
    speed(10.0f); run(2);                                                 /* speed below deactivation threshold */
    CHECK(g_can_bus.cc_state != CC_STATE_ACTIVE);

    /* SW-CC-004, SW-CC-006, SW-CC-007, SW-CC-008: inputs are read from the Com buffer, outputs are written back to it. */
    CruiseControl_Init(); hmi(CC_HMI_NOP, 0); g_can_bus.brake_pedal = 0; speed(72.0f); run(2);
    hmi(CC_HMI_SET, 0); run(2); hmi(CC_HMI_NOP, 0); run(1);              /* SET with no target: takes the measured speed */
    CHECK(g_can_bus.cc_set_speed == 72);                                  /* SW-CC-004 VehicleSpeed read, SW-CC-006 HMI read */
    CHECK(g_can_bus.cc_active == 1 && g_can_bus.cc_state == CC_STATE_ACTIVE);   /* SW-CC-007 CC_Command written */
    CHECK(g_can_bus.ic_cc_state == CC_STATE_ACTIVE && g_can_bus.ic_set_speed == 72);   /* SW-CC-008 IC_Display state + set speed */
    CHECK(g_can_bus.ic_actual_speed == 144);                              /* SW-CC-008 actual speed encoded km/h * 2 */
    g_can_bus.brake_pedal = 1; run(1);                                    /* SW-CC-005 BrakePedal read */
    CHECK(g_can_bus.cc_active == 0 && g_can_bus.cc_state == CC_STATE_OVERRIDE);
    g_can_bus.brake_pedal = 0;

    /* SW-CC-012 / SYS-REQ-003: ACTIVE drops to OVERRIDE below 25 km/h and not at or above it. */
    CruiseControl_Init(); speed(60.0f); hmi(CC_HMI_NOP, 0); g_can_bus.brake_pedal = 0; g_can_bus.abs_fault = 0;
    run(2); hmi(CC_HMI_SET, 60); run(2); hmi(CC_HMI_NOP, 0); run(1);
    speed(25.0f); run(2);
    CHECK(g_can_bus.cc_state == CC_STATE_ACTIVE);                         /* exactly 25 km/h is not below the threshold */
    speed(24.9f); run(2);
    CHECK(g_can_bus.cc_state == CC_STATE_OVERRIDE);                       /* below 25 km/h it deactivates immediately */

    /* SW-CC-013 / SYS-REQ-005: RESUME restores the last set speed after a temporary deactivation. */
    speed(60.0f); hmi(CC_HMI_RESUME, 0); run(2); hmi(CC_HMI_NOP, 0); run(1);
    CHECK(g_can_bus.cc_state == CC_STATE_ACTIVE && g_can_bus.cc_set_speed == 60);

    /* SW-CC-014 / SYS-REQ-009: a dependent-ECU fault (ABSFault) forces FAULT, blocks SET/RESUME, and is
     * not resumed automatically after it clears. */
    g_can_bus.abs_fault = 1; run(2);
    CHECK(g_can_bus.cc_state == CC_STATE_FAULT && g_can_bus.cc_active == 0);   /* SW-CC-003 FAULT state */
    hmi(CC_HMI_SET, 70); run(1);
    CHECK(g_can_bus.cc_state == CC_STATE_FAULT && g_can_bus.cc_active == 0);   /* SET refused in the very tick it arrives */
    run(1); hmi(CC_HMI_NOP, 0); run(1);
    hmi(CC_HMI_RESUME, 0); run(1);
    CHECK(g_can_bus.cc_state == CC_STATE_FAULT && g_can_bus.cc_active == 0);   /* RESUME refused while faulted */
    run(1); hmi(CC_HMI_NOP, 0); run(1);
    g_can_bus.abs_fault = 0; run(2);
    CHECK(g_can_bus.cc_state == CC_STATE_INACTIVE && g_can_bus.cc_active == 0);   /* fault cleared: not re-activated */
    hmi(CC_HMI_SET, 70); run(2); hmi(CC_HMI_NOP, 0); run(1);
    CHECK(g_can_bus.cc_state == CC_STATE_ACTIVE && g_can_bus.cc_set_speed == 70); /* driver can SET again */

    printf(fails ? "cc_unit_test: %d FAILED\n" : "cc_unit_test: all checks passed\n", fails);
    return fails ? 1 : 0;
}
