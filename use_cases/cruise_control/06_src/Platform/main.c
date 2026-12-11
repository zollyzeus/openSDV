#include "FreeRTOS.h"
#include "task.h"
#include "Can_Com.h"
#include "CruiseControl.h"
#include "SteeringController.h"
#include "InstrumentCluster.h"
#include "HeadUnit.h"
#include "BodyControl.h"

/* Task periods in RTOS ticks (1 tick = 1 ms assumed) */
#define TASK_PERIOD_10MS   10u
#define TASK_PERIOD_20MS   20u
#define TASK_PERIOD_100MS  100u

/* ── 10 ms task: BCM, SteeringController, CruiseControl ─────────────────── */
static void task_10ms(void *param)
{
    (void)param;
    BodyControl_Init();
    SteeringController_Init();
    CruiseControl_Init();

    TickType_t last = xTaskGetTickCount();
    for (;;) {
        BodyControl_Run();
        SteeringController_Run();
        CruiseControl_Run();
        vTaskDelayUntil(&last, TASK_PERIOD_10MS);
    }
}

/* ── 20 ms task: InstrumentCluster ──────────────────────────────────────── */
static void task_20ms(void *param)
{
    (void)param;
    InstrumentCluster_Init();

    TickType_t last = xTaskGetTickCount();
    for (;;) {
        InstrumentCluster_Run();
        vTaskDelayUntil(&last, TASK_PERIOD_20MS);
    }
}

/* ── 100 ms task: HeadUnit ──────────────────────────────────────────────── */
static void task_100ms(void *param)
{
    (void)param;
    HeadUnit_Init();

    TickType_t last = xTaskGetTickCount();
    for (;;) {
        HeadUnit_Run();
        vTaskDelayUntil(&last, TASK_PERIOD_100MS);
    }
}

int main(void)
{
    CanCom_Init();

    xTaskCreate(task_10ms,  "10ms",  256, NULL, 3, NULL);
    xTaskCreate(task_20ms,  "20ms",  256, NULL, 2, NULL);
    xTaskCreate(task_100ms, "100ms", 256, NULL, 1, NULL);

    vTaskStartScheduler();
    for (;;);
    return 0;
}
