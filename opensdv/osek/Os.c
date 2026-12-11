#include "Os.h"
#include <stddef.h>

/* ---- Internal task descriptor ---- */
typedef struct {
    void     (*body)(void);
    uint8_t    state;      /* SUSPENDED / READY / RUNNING */
    uint8_t    priority;
    uint8_t    autostart;
} OsTask;

/* ---- Internal alarm descriptor ---- */
typedef struct {
    TaskType  task_id;
    TickType  period;
    TickType  counter;
} OsAlarm;

static OsTask  s_tasks[OSEK_MAX_TASKS];
static OsAlarm s_alarms[OSEK_MAX_ALARMS];
static int     s_task_count  = 0;
static int     s_alarm_count = 0;
static int     s_current     = -1;   /* index of running task, -1 = idle */

/* ---- Registration ---- */

TaskType Os_AddTask(void (*body)(void), uint8_t priority, uint8_t autostart)
{
    if (s_task_count >= OSEK_MAX_TASKS) return INVALID_TASK;
    int id = s_task_count++;
    s_tasks[id].body      = body;
    s_tasks[id].state     = SUSPENDED;
    s_tasks[id].priority  = priority;
    s_tasks[id].autostart = autostart;
    return (TaskType)id;
}

AlarmType Os_AddAlarm(TaskType task_id, TickType period)
{
    if (s_alarm_count >= OSEK_MAX_ALARMS) return INVALID_ALARM;
    if (task_id >= s_task_count) return INVALID_ALARM;
    int id = s_alarm_count++;
    s_alarms[id].task_id = task_id;
    s_alarms[id].period  = period;
    s_alarms[id].counter = 0;
    return (AlarmType)id;
}

/* ---- OSEK API ---- */

StatusType ActivateTask(TaskType task_id)
{
    if (task_id >= (TaskType)s_task_count) return E_OS_ID;
    /* OSEK: a SUSPENDED task goes READY; a READY task queues one extra activation
     * (basic tasks: at most one queued).  We skip queue for simplicity. */
    if (s_tasks[task_id].state == SUSPENDED)
        s_tasks[task_id].state = READY;
    return E_OK;
}

StatusType TerminateTask(void)
{
    if (s_current >= 0)
        s_tasks[s_current].state = SUSPENDED;
    return E_OK;
}

StatusType GetTaskState(TaskType task_id, TaskStateType *state)
{
    if (task_id >= (TaskType)s_task_count || !state) return E_OS_ID;
    *state = s_tasks[task_id].state;
    return E_OK;
}

TaskType Os_GetCurrentTask(void)
{
    return (s_current >= 0) ? (TaskType)s_current : INVALID_TASK;
}

/* ---- Counter / alarm ---- */

void Os_IncrementCounter(void)
{
    for (int i = 0; i < s_alarm_count; i++) {
        s_alarms[i].counter++;
        if (s_alarms[i].counter >= s_alarms[i].period) {
            s_alarms[i].counter = 0;
            ActivateTask(s_alarms[i].task_id);
        }
    }
}

/* ---- OS entry ---- */

void StartOS(AppModeType mode)
{
    (void)mode;

    /* Autostart tasks */
    for (int i = 0; i < s_task_count; i++)
        if (s_tasks[i].autostart)
            s_tasks[i].state = READY;

    for (;;) {
        Os_IncrementCounter();

        /* Run ALL ready tasks this tick (highest priority first) so that
         * low-period tasks (e.g. Task_Uart period=1) cannot starve higher-
         * period tasks (e.g. Task_Render period=50) that became ready in the
         * same tick. */
        for (;;) {
            int best = -1;
            for (int i = 0; i < s_task_count; i++) {
                if (s_tasks[i].state == READY) {
                    if (best < 0 || s_tasks[i].priority > s_tasks[best].priority)
                        best = i;
                }
            }
            if (best < 0) break;

            s_tasks[best].state = RUNNING;
            s_current = best;
            s_tasks[best].body();
            if (s_tasks[best].state == RUNNING)
                s_tasks[best].state = SUSPENDED;
            s_current = -1;
        }

        /* Idle spin — roughly 1 ms at QEMU's emulated Cortex-A15 clock */
        for (volatile int i = 0; i < 20000; i++) {}
    }
}
