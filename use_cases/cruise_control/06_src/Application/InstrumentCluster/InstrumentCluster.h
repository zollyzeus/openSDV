#ifndef INSTRUMENT_CLUSTER_H
#define INSTRUMENT_CLUSTER_H

#include "cc_types.h"

void InstrumentCluster_Init(void);
void InstrumentCluster_Run(void);    /* Call every 20 ms */

#endif /* INSTRUMENT_CLUSTER_H */
