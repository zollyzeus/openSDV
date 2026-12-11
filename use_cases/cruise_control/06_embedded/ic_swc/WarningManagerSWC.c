/* Traceability: IC_SWC_Composition.arxml::WarningManagerSWC_IB::RE_WarningManagerSWC_100ms
 * Requirements: ic_vf_requirements_extended.csv VFs: VF-005, VF-006, VF-007
 * Step 3 of pipeline: use_cases/cruise_control/tools/02_generate_mbd.py
 */
/**
 * WarningManagerSWC.c — AUTOSAR Application SWC: Warning Priority Arbitration
 * VF-086  ASIL-B  Runnable: RE_WarnPrio_10ms
 *
 * Priority table (highest wins):
 *   PRIO 4 (CRITICAL): ABS, Brake Fault, Airbag Fault, Engine Temp High2
 *   PRIO 3 (WARNING):  Oil Low/Min, Battery Warn, Engine Temp High1, MIL, Seatbelt
 *   PRIO 2 (CAUTION):  Low Fuel, Water-in-Fuel, Fuel Cap, ESC Active
 *   PRIO 1 (INFO):     High Beam, Left/Right Turn, Hazard, Low Beam, Park Brake
 *   PRIO 0 (IDLE):     No active warnings
 *
 * Chime arbitration: only highest-priority chime plays at any time.
 * Chime type enum: 0=none, 1=blinker, 2=engine_check, 3=low_fuel, 4=seatbelt
 */

#include "Rte_WarningManagerSWC.h"
#include "IC_Types.h"

/* Re-use bitmask definitions from TelltalesSWC */
#define TT_BIT_ABS_FAULT    (1UL << 19)
#define TT_BIT_BRAKE_FAULT  (1UL << 22)
#define TT_BIT_AIRBAG_FAULT (1UL <<  3)
#define TT_BIT_ENG_TEMP_H2  (1UL << 18)
#define TT_BIT_OIL_MIN      (1UL <<  1)
#define TT_BIT_OIL_LOW      (1UL <<  0)
#define TT_BIT_BATT_WARN2   (1UL <<  5)
#define TT_BIT_BATT_WARN1   (1UL <<  4)
#define TT_BIT_ENG_TEMP_H1  (1UL << 17)
#define TT_BIT_MIL          (1UL << 23)
#define TT_BIT_SEATBELT_D   (1UL <<  7)
#define TT_BIT_FUEL_LOW     (1UL <<  9)
#define TT_BIT_WATER_FUEL   (1UL << 10)
#define TT_BIT_FUEL_CAP     (1UL << 11)
#define TT_BIT_ESC_ACTIVE   (1UL << 20)
#define TT_BIT_HAZARD       (1UL <<  6)
#define TT_BIT_HIGHBEAM     (1UL << 13)
#define TT_BIT_LEFT_TURN    (1UL << 14)
#define TT_BIT_RIGHT_TURN   (1UL << 15)
#define TT_BIT_PARK_BRAKE   (1UL << 21)

typedef enum {
    CHIME_NONE         = 0,
    CHIME_BLINKER      = 1,
    CHIME_ENGINE_CHECK = 2,
    CHIME_LOW_FUEL     = 3,
    CHIME_SEATBELT     = 4,
    CHIME_BRAKE        = 5,
    CHIME_DOOR         = 6,
    CHIME_TIRE         = 7,
} IC_ChimeType;

typedef struct {
    uint32        bit_mask;
    uint8         priority;
    IC_ChimeType  chime;
} WarningRule_t;

static const WarningRule_t WARN_TABLE[] = {
    /* PRIO 4 — CRITICAL */
    { TT_BIT_ABS_FAULT,    4, CHIME_BRAKE        },
    { TT_BIT_BRAKE_FAULT,  4, CHIME_BRAKE        },
    { TT_BIT_AIRBAG_FAULT, 4, CHIME_ENGINE_CHECK },
    { TT_BIT_ENG_TEMP_H2,  4, CHIME_ENGINE_CHECK },
    /* PRIO 3 — WARNING */
    { TT_BIT_OIL_MIN,      3, CHIME_ENGINE_CHECK },
    { TT_BIT_OIL_LOW,      3, CHIME_ENGINE_CHECK },
    { TT_BIT_BATT_WARN2,   3, CHIME_ENGINE_CHECK },
    { TT_BIT_BATT_WARN1,   3, CHIME_ENGINE_CHECK },
    { TT_BIT_ENG_TEMP_H1,  3, CHIME_ENGINE_CHECK },
    { TT_BIT_MIL,          3, CHIME_ENGINE_CHECK },
    { TT_BIT_SEATBELT_D,   3, CHIME_SEATBELT     },
    /* PRIO 2 — CAUTION */
    { TT_BIT_FUEL_LOW,     2, CHIME_LOW_FUEL     },
    { TT_BIT_WATER_FUEL,   2, CHIME_ENGINE_CHECK },
    { TT_BIT_FUEL_CAP,     2, CHIME_ENGINE_CHECK },
    { TT_BIT_ESC_ACTIVE,   2, CHIME_NONE         },
    /* PRIO 1 — INFO */
    { TT_BIT_HAZARD,       1, CHIME_BLINKER      },
    { TT_BIT_HIGHBEAM,     1, CHIME_NONE         },
    { TT_BIT_LEFT_TURN,    1, CHIME_BLINKER      },
    { TT_BIT_RIGHT_TURN,   1, CHIME_BLINKER      },
    { TT_BIT_PARK_BRAKE,   1, CHIME_NONE         },
};
#define WARN_TABLE_SIZE  (sizeof(WARN_TABLE) / sizeof(WARN_TABLE[0]))

FUNC(void, WarningManagerSWC_CODE) RE_WarnPrio_10ms(void)
{
    uint32 mask = 0UL;
    uint8  best_prio  = 0U;
    uint8  best_chime = (uint8)CHIME_NONE;
    uint8  i;

    (void)Rte_Read_RpAllTelltales_TelltaleBitmask(&mask);

    for (i = 0U; i < (uint8)WARN_TABLE_SIZE; i++)
    {
        if ((mask & WARN_TABLE[i].bit_mask) != 0UL)
        {
            if (WARN_TABLE[i].priority > best_prio)
            {
                best_prio  = WARN_TABLE[i].priority;
                best_chime = (uint8)WARN_TABLE[i].chime;
            }
        }
    }

    (void)Rte_Write_PpActiveWarning_ActiveWarningPriority(best_prio);
    (void)Rte_Write_PpActiveWarning_ChimeRequest(best_chime);
}

/* ── Extended Warning VFs ───────────────────────────────────────────────── */

/* VF-006 Oil Pressure warning thresholds (kPa) */
#define OIL_PRESS_LOW_KPA    150U
#define OIL_PRESS_CRIT_KPA    80U

/* VF-007 Battery Voltage extended thresholds (mV) */
#define BATT_EXT_WARN_MV    11800U
#define BATT_EXT_CRIT_MV    11000U

/* VF-081 Total active warning count */
static uint8 s_total_active_warnings = 0U;

/* VF-082 / VF-123 DEM event status codes */
#define DEM_EV_PASSED  0x01U
#define DEM_EV_FAILED  0x02U

static uint8 s_state = 0U;  /* STATE_NORMAL — added by conformance check */

FUNC(void, WarningManagerSWC_CODE) RE_WarnExtended_10ms(void)
{
    uint8 active_count = 0U;

    /* VF-006 Oil Pressure */
    uint16 oil_press = 0U;
    if (Rte_Read_RpEngine_OilPressure_kPa(&oil_press) == RTE_E_OK) {
        if (oil_press < OIL_PRESS_CRIT_KPA) {
            (void)Rte_Call_RpDEM_OilPressLow_SetEventStatus(DEM_EV_FAILED); /* VF-082, VF-123 */
            IC_Display_SetWarning(IC_WARN_OIL_PRESSURE_CRIT, 1U);
            active_count++;
        } else if (oil_press < OIL_PRESS_LOW_KPA) {
            (void)Rte_Call_RpDEM_OilPressLow_SetEventStatus(DEM_EV_FAILED);
            IC_Display_SetWarning(IC_WARN_OIL_PRESSURE_LOW, 1U);
            active_count++;
        } else {
            (void)Rte_Call_RpDEM_OilPressLow_SetEventStatus(DEM_EV_PASSED);
            IC_Display_SetWarning(IC_WARN_OIL_PRESSURE_LOW,  0U);
            IC_Display_SetWarning(IC_WARN_OIL_PRESSURE_CRIT, 0U);
        }
    }

    /* VF-007 Battery Voltage low warning */
    uint16 batt_mv2 = 0U;
    if (Rte_Read_RpBattery_BatteryVoltage(&batt_mv2) == RTE_E_OK) {
        if (batt_mv2 < BATT_EXT_CRIT_MV) {
            (void)Rte_Call_RpDEM_BattVolt_SetEventStatus(DEM_EV_FAILED); /* VF-082 */
            IC_Display_SetWarning(IC_WARN_BATT_CRIT, 1U);
            active_count++;
        } else if (batt_mv2 < BATT_EXT_WARN_MV) {
            (void)Rte_Call_RpDEM_BattVolt_SetEventStatus(DEM_EV_FAILED);
            IC_Display_SetWarning(IC_WARN_BATT_LOW, 1U);
            active_count++;
        } else {
            (void)Rte_Call_RpDEM_BattVolt_SetEventStatus(DEM_EV_PASSED);
            IC_Display_SetWarning(IC_WARN_BATT_LOW,  0U);
            IC_Display_SetWarning(IC_WARN_BATT_CRIT, 0U);
        }
    }

    /* VF-081 Publish total active warning count */
    s_total_active_warnings = active_count;
    (void)Rte_Write_PpActiveWarning_TotalCount(s_total_active_warnings);

    /* VF-123 AUTOSAR DEM — periodic DTC snapshot update */
    uint32 dtc_snap[2] = {0xC0A001U, 0xC0B001U};
    (void)Rte_Call_RpDEM_GetDTCSnapshot(dtc_snap, 2U);
}
