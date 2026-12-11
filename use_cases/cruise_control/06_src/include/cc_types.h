#ifndef CC_TYPES_H
#define CC_TYPES_H

#include <stdint.h>
#include <stdbool.h>

typedef uint8_t  uint8;
typedef uint16_t uint16;
typedef uint32_t uint32;
typedef int16_t  sint16;
typedef int32_t  sint32;
typedef float    float32;

/* km/h * 10, as declared by 03_arxml/CruiseControl_System.arxml's DataTypes/Speed_T. Added in
 * Phase 4 alongside the RTE generator, which is what first needed a real C realization of the
 * ARXML-declared type instead of every call site just using uint16 directly. */
typedef uint16   Speed_T;

typedef enum {
    CC_STATE_INACTIVE = 0,
    CC_STATE_ACTIVE   = 1,
    CC_STATE_OVERRIDE = 2,
    CC_STATE_FAULT    = 3,
    CC_STATE_RESUME   = 4
} CcState_T;

typedef enum {
    CC_HMI_NOP    = 0,
    CC_HMI_SET    = 1,
    CC_HMI_RESUME = 2,
    CC_HMI_CANCEL = 3,
    CC_HMI_ACCEL  = 4,
    CC_HMI_DECEL  = 5
} CcHmiCmd_T;

typedef enum {
    CC_WARN_NONE        = 0,
    CC_WARN_SATURATION  = 1,
    CC_WARN_SPEED_ERROR = 2,
    CC_WARN_FAULT       = 3
} CcWarnLevel_T;

/* CAN frame IDs */
#define CAN_ID_VEHICLE_SPEED  0x0C8u
#define CAN_ID_BRAKE_PEDAL    0x12Cu
#define CAN_ID_CC_COMMAND     0x064u
#define CAN_ID_CC_HMI         0x1F4u
#define CAN_ID_ACTUAL_SPEED   0x0C9u
#define CAN_ID_IC_DISPLAY     0x200u

/* Speed limits */
#define CC_SPEED_MIN_KMH      30u
#define CC_SPEED_MAX_KMH      200u
#define CC_SPEED_DEACT_KMH    25u

#endif /* CC_TYPES_H */
