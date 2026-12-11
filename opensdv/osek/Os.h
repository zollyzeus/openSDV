#pragma once
/*
 * Minimal OSEK OS API — cooperative, non-preemptive, Trampoline-compatible names.
 *
 * Application code uses TASK()/ActivateTask()/TerminateTask() exactly as it
 * would with real Trampoline.  When ready to switch, replace this shim with
 * Trampoline's generated code and the application task bodies need no changes.
 *
 * Task registration (not in real OSEK — required because we have no OIL/goil):
 *   Call Os_AddTask() and Os_AddAlarm() before StartOS().
 */
#include <stdint.h>

/* ---- Standard types ---- */
typedef uint8_t  StatusType;
typedef uint8_t  TaskType;
typedef uint8_t  TaskStateType;
typedef uint8_t  AlarmType;
typedef uint8_t  AppModeType;
typedef uint32_t TickType;

#define E_OK        ((StatusType)0)
#define E_OS_LIMIT  ((StatusType)1)
#define E_OS_NOFUNC ((StatusType)2)
#define E_OS_ID     ((StatusType)3)

#define INVALID_TASK  ((TaskType)0xFF)
#define INVALID_ALARM ((AlarmType)0xFF)

/* Task states (AUTOSAR / OSEK) */
#define SUSPENDED ((TaskStateType)0)
#define READY     ((TaskStateType)1)
#define RUNNING   ((TaskStateType)2)

#define OSDEFAULTAPPMODE ((AppModeType)0)

/* ---- Task body macro ---- */
/*
 * Declare a task body function.  The body must end by calling TerminateTask().
 * Example:
 *   TASK(MyTask) {
 *       do_work();
 *       TerminateTask();
 *   }
 */
#define TASK(name)  void Os_TaskBody_##name(void)

/* ---- OSEK API ---- */
StatusType ActivateTask(TaskType task_id);
StatusType TerminateTask(void);
StatusType GetTaskState(TaskType task_id, TaskStateType *state);
TaskType   Os_GetCurrentTask(void);

/* ---- Counter / alarm API ---- */
void Os_IncrementCounter(void);   /* advance one system tick; fires due alarms */

/* ---- Registration (shim-only — not in real OSEK) ---- */
#define OSEK_MAX_TASKS  8
#define OSEK_MAX_ALARMS 8

/*
 * Register a task.  Returns the TaskType id to pass to alarms / ActivateTask.
 * autostart=1: task starts READY when StartOS() is called.
 * priority: higher number = higher priority (runs first).
 */
TaskType  Os_AddTask(void (*body)(void), uint8_t priority, uint8_t autostart);

/*
 * Register a periodic alarm that activates `task_id` every `period` counter ticks.
 */
AlarmType Os_AddAlarm(TaskType task_id, TickType period);

/* ---- OS entry ---- */
void StartOS(AppModeType mode);  /* never returns */
