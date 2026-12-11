/* Host unit tests for the plant and HMI SWCs in 06_src, driven through the real RTE and Com buffer.
 * Requirements: SW-SC-001, SW-SC-002, SW-SC-003, SW-SC-004, SW-SC-005, SW-BCM-001, SW-BCM-002, SW-BCM-003, SW-BCM-004, SW-HU-001, SW-HU-002, SW-HU-003, SW-IC-001, SW-IC-002, SW-IC-003, SW-IC-004, SW-IC-005.
 * Exits 0 when every check passes. */
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include "Can_Com.h"
#include "BodyControl.h"
#include "SteeringController.h"
#include "HeadUnit.h"
#include "InstrumentCluster.h"

static int fails;
#define CHECK(c) do { if (!(c)) { printf("FAIL line %d: %s\n", __LINE__, #c); fails++; } } while (0)

static void steering_tests(void)
{
    g_can_bus.vehicle_speed = 500; g_can_bus.brake_pedal = 0; g_can_bus.cc_active = 0; g_can_bus.cc_set_speed = 0;
    SteeringController_Init();
    CHECK(SteeringController_GetActualSpeed() > 49.0f && SteeringController_GetActualSpeed() < 51.0f);   /* SW-SC-005 seed 50 km/h */

    g_can_bus.cc_active = 1; g_can_bus.cc_set_speed = 120;                /* SW-SC-001: reads CC_Command */
    float prev = SteeringController_GetActualSpeed(), first = 0.0f;
    int monotonic = 1, i;
    for (i = 0; i < 300; i++) {
        SteeringController_Run();
        float v = SteeringController_GetActualSpeed();
        if (i == 0) first = v - prev;
        if (v < prev) monotonic = 0;
        prev = v;
    }
    CHECK(monotonic && prev > 52.0f);                                     /* SW-SC-004 throttle accelerates the vehicle model */
    CHECK(first > 0.0f && first < 0.05f);                                 /* SW-SC-002 first-order lag: no instantaneous throttle step */
    CHECK(g_can_bus.actual_speed > 520);                                  /* SW-SC-003 ActualSpeed (km/h * 10) published on the bus */

    uint16 before = g_can_bus.actual_speed;
    g_can_bus.cc_active = 0; g_can_bus.brake_pedal = 1;
    for (i = 0; i < 100; i++) SteeringController_Run();
    CHECK(g_can_bus.actual_speed < before);                               /* SW-SC-004 braking decelerates; SW-SC-003 re-published each cycle */
    g_can_bus.brake_pedal = 0;
}

static void body_tests(void)
{
    int i;
    BodyControl_Init();
    for (i = 0; i < 400; i++) BodyControl_Run();
    CHECK(g_can_bus.vehicle_speed == 400);                                /* SW-BCM-001 published; SW-BCM-003 ramp half-way = 40.0 km/h */
    for (i = 400; i < 800; i++) BodyControl_Run();
    CHECK(g_can_bus.vehicle_speed == 800);                                /* SW-BCM-003 0 -> 80 km/h at tick 800 */
    CHECK(g_can_bus.brake_pedal == 0);                                    /* SW-BCM-002 BrakePedal published, released */
    g_can_bus.actual_speed = 800;
    for (i = 800; i < 1499; i++) BodyControl_Run();                   /* ticks 801..1499 */
    CHECK(g_can_bus.brake_pedal == 0);
    BodyControl_Run();                                                    /* tick 1500: brake window opens */
    CHECK(g_can_bus.brake_pedal == 1);                                    /* SW-BCM-004 brake event inside t = 15 s window */
    for (i = 0; i < 120; i++) BodyControl_Run();
    CHECK(g_can_bus.brake_pedal == 0);                                    /* released after the window */
}

static void headunit_tests(void)
{
    int i, seen_set = 0, seen_accel = 0, seen_decel = 0, seen_cancel = 0;
    HeadUnit_Init();
    CHECK(g_can_bus.hmi_command == CC_HMI_NOP);                           /* SW-HU-001 idle command is NOP */
    for (i = 1; i <= 200; i++) {
        HeadUnit_Run();
        if (i == 50)  { seen_set = g_can_bus.hmi_command == CC_HMI_SET && g_can_bus.hmi_set_speed == 80; }
        if (i == 100) { seen_accel = g_can_bus.hmi_command == CC_HMI_ACCEL; }
        if (i == 120) { seen_decel = g_can_bus.hmi_command == CC_HMI_DECEL; }
        if (i == 180) { seen_cancel = g_can_bus.hmi_command == CC_HMI_CANCEL; }
        if (i == 51)  CHECK(g_can_bus.hmi_command == CC_HMI_NOP);         /* SW-HU-001 command asserted for one tick only */
    }
    CHECK(seen_set);                                                      /* SW-HU-003 scripted table: SET 80 at tick 50 */
    CHECK(seen_accel && seen_decel && seen_cancel);                       /* SW-HU-002 ACCEL / DECEL / CANCEL commands */
}

static void cluster_tests(void)
{
    char buf[4096]; int n; FILE *tmp;
    g_can_bus.ic_cc_state = CC_STATE_ACTIVE; g_can_bus.ic_set_speed = 88; g_can_bus.ic_actual_speed = 170; g_can_bus.ic_warning = 0;
    InstrumentCluster_Init();
    fflush(stdout);
    int saved = dup(1); tmp = tmpfile(); dup2(fileno(tmp), 1);
    InstrumentCluster_Run();                                              /* SW-IC-001, SW-IC-002: reads IC_Display and actual speed */
    fflush(stdout); dup2(saved, 1); close(saved);
    rewind(tmp); n = (int)fread(buf, 1, sizeof buf - 1, tmp); buf[n > 0 ? n : 0] = 0; fclose(tmp);
    CHECK(strstr(buf, "ACTIVE") != NULL);                                 /* SW-IC-003 renders the CC state */
    CHECK(strstr(buf, "88") != NULL && strstr(buf, "85.0") != NULL);      /* SW-IC-004 set speed 88 and actual 170 * 0.5 = 85.0 */
    CHECK(strstr(buf, "VIRTUAL INSTRUMENT CLUSTER") != NULL);             /* SW-IC-005 structured display frame */
}

int main(void)
{
    steering_tests(); body_tests(); headunit_tests(); cluster_tests();
    printf(fails ? "plant_unit_test: %d FAILED\n" : "plant_unit_test: all checks passed\n", fails);
    return fails ? 1 : 0;
}
