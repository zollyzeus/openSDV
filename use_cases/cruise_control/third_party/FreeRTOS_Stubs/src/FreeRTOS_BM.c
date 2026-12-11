/* FreeRTOS_BM.c — bare-metal FreeRTOS stub for QEMU Cortex-M4
 *
 * Implements the same API as FreeRTOS_SiL.c but without pthreads/POSIX.
 * Tasks are stored and run cooperatively by vTaskStartScheduler().
 * Tick counter incremented inside vTaskDelay() busy-loop using SysTick.
 * Queues are simple statically-allocated ring buffers (malloc-free).
 * This is sufficient for the cruise control QEMU simulation loop.
 */
#include "FreeRTOS.h"
#include "task.h"
#include "queue.h"
#include "semphr.h"
#include <string.h>
#include <stdlib.h>

/* ── Tick counter (bumped in vTaskDelay) ──────────────────────────────── */
static volatile TickType_t s_tick = 0u;

TickType_t xTaskGetTickCount(void) { return s_tick; }

/* ── Task registry (sequential cooperative scheduler) ────────────────── */
#define MAX_TASKS 8
typedef struct { TaskFunction_t fn; void *param; } TaskEntry_t;
static TaskEntry_t s_tasks[MAX_TASKS];
static uint8_t     s_ntasks = 0u;

BaseType_t xTaskCreate(TaskFunction_t fn, const char *name,
                       configSTACK_DEPTH_TYPE stack,
                       void *param, UBaseType_t prio, TaskHandle_t *out)
{
    (void)name; (void)stack; (void)prio;
    if (s_ntasks >= MAX_TASKS) return pdFALSE;
    s_tasks[s_ntasks].fn    = fn;
    s_tasks[s_ntasks].param = param;
    s_ntasks++;
    if (out) *out = (TaskHandle_t)(uintptr_t)s_ntasks;
    return pdTRUE;
}

/* Run all registered tasks in a round-robin loop forever. */
void vTaskStartScheduler(void)
{
    if (s_ntasks == 0u) return;
    /* Prime each task with one call to let it initialise, then loop. */
    for (;;) {
        for (uint8_t i = 0u; i < s_ntasks; i++) {
            s_tasks[i].fn(s_tasks[i].param);
        }
    }
}

/* ── Delay: busy-loop, increment tick counter ────────────────────────── */
void vTaskDelay(TickType_t ticks)
{
    /* At 168 MHz Cortex-M4 in QEMU each "tick" is approximated by a
     * short busy loop.  Exact timing is not needed for simulation. */
    volatile uint32_t i;
    for (TickType_t t = 0u; t < ticks; t++) {
        for (i = 0u; i < 1000u; i++) { __asm__("nop"); }
        s_tick++;
    }
}

void vTaskDelayUntil(TickType_t *prev, TickType_t period)
{
    TickType_t now = xTaskGetTickCount();
    TickType_t elapsed = now - *prev;
    if (elapsed < period) vTaskDelay(period - elapsed);
    *prev = xTaskGetTickCount();
}

void taskENTER_CRITICAL(void) {}
void taskEXIT_CRITICAL(void)  {}

/* ── Queue: simple fixed-size ring buffer ────────────────────────────── */
#define MAX_QUEUES   8
#define MAX_QITEMS   16
#define MAX_ITEMSIZE 64

typedef struct {
    uint8_t  buf[MAX_QITEMS][MAX_ITEMSIZE];
    uint8_t  head, tail, count, item_size;
} Queue_t;

static Queue_t s_queues[MAX_QUEUES];
static uint8_t s_nqueues = 0u;

QueueHandle_t xQueueCreate(UBaseType_t length, UBaseType_t item_size)
{
    (void)length;
    if (s_nqueues >= MAX_QUEUES || item_size > MAX_ITEMSIZE) return NULL;
    Queue_t *q = &s_queues[s_nqueues++];
    memset(q, 0, sizeof(*q));
    q->item_size = (uint8_t)item_size;
    return (QueueHandle_t)q;
}

BaseType_t xQueueSend(QueueHandle_t xq, const void *item, TickType_t wait)
{
    (void)wait;
    Queue_t *q = (Queue_t *)xq;
    if (!q || q->count >= MAX_QITEMS) return pdFALSE;
    memcpy(q->buf[q->tail], item, q->item_size);
    q->tail = (q->tail + 1u) % MAX_QITEMS;
    q->count++;
    return pdTRUE;
}

BaseType_t xQueueReceive(QueueHandle_t xq, void *item, TickType_t wait)
{
    (void)wait;
    Queue_t *q = (Queue_t *)xq;
    if (!q || q->count == 0u) return pdFALSE;
    memcpy(item, q->buf[q->head], q->item_size);
    q->head = (q->head + 1u) % MAX_QITEMS;
    q->count--;
    return pdTRUE;
}

/* ── Semaphore: binary flag ───────────────────────────────────────────── */
#define MAX_SEMS 8
static uint8_t s_sems[MAX_SEMS];
static uint8_t s_nsems = 0u;

SemaphoreHandle_t xSemaphoreCreateMutex(void)
{
    if (s_nsems >= MAX_SEMS) return NULL;
    s_sems[s_nsems] = 1u; /* unlocked */
    return (SemaphoreHandle_t)&s_sems[s_nsems++];
}

BaseType_t xSemaphoreTake(SemaphoreHandle_t sem, TickType_t wait)
{
    (void)wait;
    uint8_t *s = (uint8_t *)sem;
    if (!s || *s == 0u) return pdFALSE;
    *s = 0u;
    return pdTRUE;
}

BaseType_t xSemaphoreGive(SemaphoreHandle_t sem)
{
    uint8_t *s = (uint8_t *)sem;
    if (!s) return pdFALSE;
    *s = 1u;
    return pdTRUE;
}

/* Application hooks are defined in src/BSW/OS/Os_FreeRTOS.c */
