#include "FreeRTOS.h"
#include "task.h"

void vApplicationIdleHook(void)         {}
void vApplicationTickHook(void)         {}
void vApplicationMallocFailedHook(void) { for(;;); }
void vApplicationStackOverflowHook(TaskHandle_t t, char *name)
{ (void)t; (void)name; for(;;); }
