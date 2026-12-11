#ifndef BODY_CONTROL_H
#define BODY_CONTROL_H

#include "cc_types.h"

void BodyControl_Init(void);
void BodyControl_Run(void);    /* Call every 10 ms */

float32 BodyControl_GetSimSpeed(void);

#endif /* BODY_CONTROL_H */
