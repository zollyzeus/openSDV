/* FreeRTOS_SiL.c — pthread-backed FreeRTOS stub for SiL */
#include "FreeRTOS.h"
#include "task.h"
#include "queue.h"
#include "semphr.h"
#include <pthread.h>
#include <time.h>
#include <unistd.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>

BaseType_t xTaskCreate(TaskFunction_t fn, const char *name,
                       configSTACK_DEPTH_TYPE stack,
                       void *param, UBaseType_t prio, TaskHandle_t *out)
{
    pthread_t tid;
    pthread_attr_t attr;
    pthread_attr_init(&attr);
    pthread_attr_setstacksize(&attr, (size_t)stack * 4u);
    int rc = pthread_create(&tid, &attr, (void*(*)(void*))fn, param);
    pthread_attr_destroy(&attr);
    (void)name; (void)prio;
    if (out) *out = (TaskHandle_t)(uintptr_t)tid;
    return (rc == 0) ? pdPASS : pdFAIL;
}

void vTaskStartScheduler(void)
{
    /* Tasks already running as pthreads */
    while (1) sleep(1);
}

void vTaskDelay(TickType_t ticks)
{
    usleep((useconds_t)(ticks * (1000000u / configTICK_RATE_HZ)));
}

void vTaskDelayUntil(TickType_t *prev, TickType_t inc)
{
    (void)prev;
    vTaskDelay(inc);
}

TickType_t xTaskGetTickCount(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (TickType_t)((uint64_t)ts.tv_sec * configTICK_RATE_HZ
                      + (uint64_t)ts.tv_nsec / (1000000000u / configTICK_RATE_HZ));
}

void taskENTER_CRITICAL(void) {}
void taskEXIT_CRITICAL(void)  {}

/* ── Queue ─────────────────────────────────────────────────────────────── */
typedef struct {
    pthread_mutex_t mtx;
    pthread_cond_t  cv;
    uint8_t        *buf;
    size_t          sz, cap, head, tail, cnt;
} Q_t;

QueueHandle_t xQueueCreate(UBaseType_t len, UBaseType_t item_sz)
{
    Q_t *q = calloc(1, sizeof(*q));
    q->buf = calloc(len, item_sz);
    q->sz  = item_sz;
    q->cap = len;
    pthread_mutex_init(&q->mtx, NULL);
    pthread_cond_init(&q->cv, NULL);
    return (QueueHandle_t)q;
}

BaseType_t xQueueSend(QueueHandle_t xq, const void *item, TickType_t wait)
{
    Q_t *q = (Q_t*)xq; (void)wait;
    pthread_mutex_lock(&q->mtx);
    BaseType_t r = pdFALSE;
    if (q->cnt < q->cap) {
        memcpy(q->buf + q->tail * q->sz, item, q->sz);
        q->tail = (q->tail + 1) % q->cap;
        q->cnt++;
        pthread_cond_signal(&q->cv);
        r = pdTRUE;
    }
    pthread_mutex_unlock(&q->mtx);
    return r;
}

BaseType_t xQueueReceive(QueueHandle_t xq, void *buf, TickType_t wait)
{
    Q_t *q = (Q_t*)xq;
    pthread_mutex_lock(&q->mtx);
    if (q->cnt == 0 && wait > 0) {
        struct timespec ts;
        clock_gettime(CLOCK_REALTIME, &ts);
        long ns = (long)(wait * (1000000000u / configTICK_RATE_HZ));
        ts.tv_sec  += ns / 1000000000L;
        ts.tv_nsec += ns % 1000000000L;
        if (ts.tv_nsec >= 1000000000L) { ts.tv_sec++; ts.tv_nsec -= 1000000000L; }
        pthread_cond_timedwait(&q->cv, &q->mtx, &ts);
    }
    BaseType_t r = pdFALSE;
    if (q->cnt > 0) {
        memcpy(buf, q->buf + q->head * q->sz, q->sz);
        q->head = (q->head + 1) % q->cap;
        q->cnt--;
        r = pdTRUE;
    }
    pthread_mutex_unlock(&q->mtx);
    return r;
}

/* ── Semaphore (mutex wrapper) ─────────────────────────────────────────── */
SemaphoreHandle_t xSemaphoreCreateMutex(void)
{
    pthread_mutex_t *m = malloc(sizeof(*m));
    pthread_mutex_init(m, NULL);
    return (SemaphoreHandle_t)m;
}

BaseType_t xSemaphoreTake(SemaphoreHandle_t s, TickType_t t)
{
    (void)t;
    return (pthread_mutex_lock((pthread_mutex_t*)s) == 0) ? pdTRUE : pdFALSE;
}

BaseType_t xSemaphoreGive(SemaphoreHandle_t s)
{
    return (pthread_mutex_unlock((pthread_mutex_t*)s) == 0) ? pdTRUE : pdFALSE;
}

/* ── Heap ──────────────────────────────────────────────────────────────── */
void *pvPortMalloc(size_t sz) { return malloc(sz); }
void  vPortFree(void *p)      { free(p); }
