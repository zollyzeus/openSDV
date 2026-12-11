#pragma once
/*
 * AUTOSAR Std_Types.h — platform-independent standard types (AUTOSAR SWS_Std_00014).
 * On real hardware this would come from the OEM's MCAL vendor; here we provide
 * the full set so upper-layer SWC code compiles unchanged.
 */
#include <stdint.h>
#include <stddef.h>

typedef uint8_t  uint8;
typedef uint16_t uint16;
typedef uint32_t uint32;
typedef uint64_t uint64;
typedef int8_t   sint8;
typedef int16_t  sint16;
typedef int32_t  sint32;
typedef int64_t  sint64;
typedef float    float32;
typedef double   float64;

typedef uint8_t  boolean;
#define TRUE  ((boolean)1)
#define FALSE ((boolean)0)

typedef uint8_t  Std_ReturnType;
#define E_OK     ((Std_ReturnType)0x00U)
#define E_NOT_OK ((Std_ReturnType)0x01U)

/* Std_VersionInfoType */
typedef struct {
    uint16 vendorID;
    uint16 moduleID;
    uint8  sw_major_version;
    uint8  sw_minor_version;
    uint8  sw_patch_version;
} Std_VersionInfoType;
