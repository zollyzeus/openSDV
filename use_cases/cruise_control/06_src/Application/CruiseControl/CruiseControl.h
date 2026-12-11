#ifndef CRUISE_CONTROL_H
#define CRUISE_CONTROL_H

#include "cc_types.h"

void CruiseControl_Init(void);
void CruiseControl_Run(void);    /* Call every 10 ms */

/* Accessors for unit tests */
CcState_T CruiseControl_GetState(void);
uint8     CruiseControl_GetSetSpeed(void);
float32   CruiseControl_GetPidOutput(void);

#endif /* CRUISE_CONTROL_H */
