#ifndef STEERING_CONTROLLER_H
#define STEERING_CONTROLLER_H

#include "cc_types.h"

void SteeringController_Init(void);
void SteeringController_Run(void);   /* Call every 10 ms */

float32 SteeringController_GetActualSpeed(void);

#endif /* STEERING_CONTROLLER_H */
