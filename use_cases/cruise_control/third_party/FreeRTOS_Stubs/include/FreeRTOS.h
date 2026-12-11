#ifndef FREERTOS_H
#define FREERTOS_H
/* Minimal FreeRTOS stub — pthread-backed for SiL */
#include <stdint.h>
#include <stddef.h>

#define configTICK_RATE_HZ       ((uint32_t)100u)
#define configMAX_PRIORITIES     5u
#define configMINIMAL_STACK_SIZE 512u

typedef uint32_t TickType_t;
typedef uint32_t UBaseType_t;
typedef int32_t  BaseType_t;
typedef uint16_t configSTACK_DEPTH_TYPE;
typedef void*    TaskHandle_t;
typedef void*    QueueHandle_t;
typedef void*    SemaphoreHandle_t;
typedef void (*TaskFunction_t)(void *);

#define pdTRUE          ((BaseType_t)1)
#define pdFALSE         ((BaseType_t)0)
#define pdPASS          pdTRUE
#define pdFAIL          pdFALSE
#define errQUEUE_FULL   ((BaseType_t)0)
#define portMAX_DELAY   ((TickType_t)0xFFFFFFFFu)

#endif /* FREERTOS_H */
