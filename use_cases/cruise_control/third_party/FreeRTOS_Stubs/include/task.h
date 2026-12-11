#ifndef TASK_H
#define TASK_H
#include "FreeRTOS.h"
BaseType_t   xTaskCreate(TaskFunction_t, const char*, configSTACK_DEPTH_TYPE, void*, UBaseType_t, TaskHandle_t*);
void         vTaskStartScheduler(void);
void         vTaskDelay(TickType_t);
void         vTaskDelayUntil(TickType_t*, TickType_t);
TickType_t   xTaskGetTickCount(void);
void         taskENTER_CRITICAL(void);
void         taskEXIT_CRITICAL(void);
#endif
