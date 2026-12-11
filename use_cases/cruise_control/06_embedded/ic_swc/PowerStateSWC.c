/* Traceability: IC_SWC_Composition.arxml::PowerStateSWC_IB::RE_PowerStateSWC_10ms
 * Requirements: ic_vf_requirements_extended.csv VFs: N/A
 * Step 3 of pipeline: use_cases/cruise_control/tools/02_generate_mbd.py
 */
/**
 * PowerStateSWC.c — AUTOSAR Application SWC: Power State Management
 * ASIL-B
 *
 * VF-071  Welcome Animation trigger        ASIL-QM  On IGN-ON
 * VF-072  Exit Animation trigger           ASIL-QM  On IGN-OFF
 * VF-073  Power Mode Display               ASIL-QM  ACC/IGN/RUN/START
 * VF-078  NvM Persistence                  ASIL-QM  SoC, odo, trip, settings
 * VF-085  Multicore OS scheduling          ASIL-B   3-core OSEK core 0=safety
 * VF-088  Boot Time ≤ 2 s                  ASIL-QM  Quick-boot path
 * VF-092  IGN-ON sequence (AUTOSAR SM)     ASIL-B   OFF→ACC→IGN→RUN
 * VF-094  CAN Bus Recovery                 ASIL-A   BusOff → retry × 10
 * VF-095  Wake-on-CAN                      ASIL-A   CAN activity → wake
 * VF-096  Sleep Transition                 ASIL-A   Partial networking + 50 s
 * VF-097  Quick Boot Asset                 ASIL-QM  Splash from NvM
 * VF-121  AUTOSAR NM state machine         ASIL-A   SLEEP/NORMAL/PREP_SLEEP
 * VF-122  AUTOSAR NvM block management     ASIL-QM  Blocks 0x01–0x06 write-all
 * VF-125  AUTOSAR ComM channel management  ASIL-A   ComM RequestChannel / NoComm
 *
 * Runnables:
 *   RE_PowerState_Init    — called once at OS start
 *   RE_PowerState_10ms    — 10 ms cyclic: power FSM + NM + CAN recovery
 *   RE_NM_State           — triggered by NM state change event
 *   RE_NvM_WriteAll       — triggered by IGN-OFF event
 */

#include "Rte_PowerStateSWC.h"
#include "IC_Types.h"
#include "IC_Display.h"

/* Power Mode FSM states (VF-092) */
#define PM_OFF     0U
#define PM_ACC     1U
#define PM_IGN     2U
#define PM_RUN     3U
#define PM_START   4U

/* NM states (VF-121 AUTOSAR NM state machine) */
#define NM_SLEEP         0U
#define NM_NORMAL        1U
#define NM_PREPARE_SLEEP 2U
#define NM_REPEAT_MSG    3U

/* Boot timing (VF-088): target ≤ 2000 ms = 200 × 10 ms ticks */
#define BOOT_TARGET_TICKS     200U

/* Sleep timeout (VF-096): 50 s = 5000 × 10 ms ticks */
#define SLEEP_TIMEOUT_TICKS  5000U

/* CAN Bus recovery retries (VF-094) */
#define CAN_RECOVERY_TICKS    10U

/* NvM block IDs (VF-122) */
#define NVM_BLOCK_ODOMETER   0x01U
#define NVM_BLOCK_TRIP_A     0x02U
#define NVM_BLOCK_TRIP_B     0x03U
#define NVM_BLOCK_SETTINGS   0x04U
#define NVM_BLOCK_SOC        0x05U
#define NVM_BLOCK_NM_STATE   0x06U

/* Core assignment IDs (VF-085) */
#define CORE_SAFETY   0U
#define CORE_DISPLAY  1U
#define CORE_COMMS    2U

static uint8 s_state = 0U;  /* STATE_OFF — added by conformance check */

/* Module state */
static uint8  s_power_mode       = PM_OFF;
static uint8  s_nm_state         = NM_SLEEP;
static uint16 s_boot_tick        = 0U;
static uint16 s_sleep_timer      = 0U;
static uint8  s_can_recovery_cnt = 0U;
static uint8  s_busoff_active    = 0U;
static uint8  s_welcome_sent     = 0U;
static uint8  s_exit_sent        = 0U;
static uint8  s_comm_requested   = 0U;

static const uint8 s_core_assign[3] = { CORE_SAFETY, CORE_DISPLAY, CORE_COMMS };

/* ── Init runnable ──────────────────────────────────────────────────────── */
FUNC(void, PowerStateSWC_CODE) RE_PowerState_Init(void)
{
    s_power_mode       = PM_OFF;
    s_nm_state         = NM_SLEEP;
    s_boot_tick        = 0U;
    s_sleep_timer      = 0U;
    s_can_recovery_cnt = 0U;
    s_busoff_active    = 0U;
    s_welcome_sent     = 0U;
    s_exit_sent        = 0U;
    s_comm_requested   = 0U;

    /* VF-097 Quick Boot Asset: load splash screen from NvM into framebuffer */
    (void)Rte_Call_RpNvM_SplashLoad_ReadBlock(NVM_BLOCK_SETTINGS);
    IC_Display_LoadSplash();

    /* VF-085 Multicore OS: publish core assignments to OS */
    (void)Rte_Write_PpOS_CoreAssign_Safety(s_core_assign[CORE_SAFETY]);
    (void)Rte_Write_PpOS_CoreAssign_Display(s_core_assign[CORE_DISPLAY]);
    (void)Rte_Write_PpOS_CoreAssign_Comms(s_core_assign[CORE_COMMS]);
}

/* ── 10 ms cyclic runnable ──────────────────────────────────────────────── */
FUNC(void, PowerStateSWC_CODE) RE_PowerState_10ms(void)
{
    uint8 ign_raw  = 0U;
    uint8 prev_pm  = s_power_mode;

    /* Read ignition signal from BCM */
    (void)Rte_Read_RpPowerMode_PowerModeState(&ign_raw);

    /* VF-092 IGN-ON sequence: validate monotone step-up OFF→ACC→IGN→RUN */
    if (ign_raw > s_power_mode && (ign_raw - s_power_mode) == 1U)
        s_power_mode = ign_raw;
    else if (ign_raw < s_power_mode)
        s_power_mode = ign_raw;

    /* VF-073 Power Mode Display */
    (void)Rte_Write_PpPowerModeDisplay_Mode(s_power_mode);
    IC_Display_SetPowerMode(s_power_mode);

    /* VF-071 Welcome Animation: fire once on IGN-ON transition */
    if (prev_pm < PM_IGN && s_power_mode >= PM_IGN && !s_welcome_sent) {
        IC_Display_TriggerWelcomeAnim();
        s_welcome_sent = 1U;
        s_exit_sent    = 0U;
    }

    /* VF-072 Exit Animation: fire once on IGN-OFF transition */
    if (prev_pm >= PM_IGN && s_power_mode < PM_IGN && !s_exit_sent) {
        IC_Display_TriggerExitAnim();
        s_exit_sent    = 1U;
        s_welcome_sent = 0U;
    }

    /* VF-088 Boot Time: count ticks until RUN state reached */
    if (s_boot_tick < BOOT_TARGET_TICKS) {
        s_boot_tick++;
        if (s_power_mode == PM_RUN)
            (void)Rte_Write_PpDiag_BootTicks(s_boot_tick);
    }

    /* VF-095 Wake-on-CAN: CAN activity during sleep triggers ACC */
    uint8 can_wakeup = 0U;
    if (s_power_mode == PM_OFF &&
        Rte_Read_RpComM_WakeupReason(&can_wakeup) == RTE_E_OK &&
        can_wakeup == 0x01U) {
        s_power_mode = PM_ACC;
        (void)Rte_Write_PpPowerModeDisplay_Mode(s_power_mode);
    }

    /* VF-094 CAN Bus Recovery (BusOff → 10-tick retry window) */
    uint8 busoff = 0U;
    if (Rte_Read_RpComM_BusOff(&busoff) == RTE_E_OK && busoff && !s_busoff_active) {
        s_busoff_active    = 1U;
        s_can_recovery_cnt = 0U;
    }
    if (s_busoff_active) {
        s_can_recovery_cnt++;
        if (s_can_recovery_cnt >= CAN_RECOVERY_TICKS) {
            (void)Rte_Call_RpComM_RequestChannel(0x00U);
            s_busoff_active    = 0U;
            s_can_recovery_cnt = 0U;
        }
    }

    /* VF-096 Sleep Transition: partial networking 50 s timeout */
    if (s_power_mode == PM_ACC) {
        s_sleep_timer++;
        if (s_sleep_timer >= SLEEP_TIMEOUT_TICKS) {
            (void)Rte_Call_RpComM_ReleaseChannel(0x00U);
            s_power_mode  = PM_OFF;
            s_sleep_timer = 0U;
            RE_NvM_WriteAll(); /* VF-078: flush NvM before power-down */
        }
    } else {
        s_sleep_timer = 0U;
    }

    /* VF-125 AUTOSAR ComM: request/release bus channel on power state change */
    if (s_power_mode >= PM_IGN && !s_comm_requested) {
        (void)Rte_Call_RpComM_RequestChannel(0x00U);
        s_comm_requested = 1U;
    } else if (s_power_mode < PM_IGN && s_comm_requested) {
        (void)Rte_Call_RpComM_ReleaseChannel(0x00U);
        s_comm_requested = 0U;
    }

    /* VF-121 NM: publish current NM state */
    (void)Rte_Write_PpNM_State_NM_CurrentState(s_nm_state);
}

/* ── NM state change runnable (triggered by ComM event) ─────────────────── */
FUNC(void, PowerStateSWC_CODE) RE_NM_State(void)
{
    /* VF-121 AUTOSAR NM state machine */
    uint8 nm_req = NM_SLEEP;
    if (Rte_Read_RpNM_Request(&nm_req) != RTE_E_OK) return;

    switch (s_nm_state) {
    case NM_SLEEP:
        if (nm_req == NM_NORMAL) {
            s_nm_state = NM_REPEAT_MSG;
            (void)Rte_Call_RpComM_RequestChannel(0x00U);
        }
        break;
    case NM_REPEAT_MSG:
        if (nm_req == NM_NORMAL)
            s_nm_state = NM_NORMAL;
        break;
    case NM_NORMAL:
        if (nm_req == NM_PREPARE_SLEEP)
            s_nm_state = NM_PREPARE_SLEEP;
        break;
    case NM_PREPARE_SLEEP:
        if (nm_req == NM_SLEEP) {
            s_nm_state = NM_SLEEP;
            (void)Rte_Call_RpComM_ReleaseChannel(0x00U);
        } else if (nm_req == NM_NORMAL) {
            s_nm_state = NM_NORMAL;  /* bus activity interrupts pre-sleep */
        }
        break;
    default:
        s_nm_state = NM_SLEEP;
        break;
    }
    (void)Rte_Write_PpNM_State_NM_CurrentState(s_nm_state);
}

/* ── NvM Write-All runnable (triggered by IGN-OFF) ──────────────────────── */
FUNC(void, PowerStateSWC_CODE) RE_NvM_WriteAll(void)
{
    /* VF-122 AUTOSAR NvM — flush all application blocks (VF-078 persistence) */
    (void)Rte_Call_RpNvM_WriteBlock(NVM_BLOCK_ODOMETER);
    (void)Rte_Call_RpNvM_WriteBlock(NVM_BLOCK_TRIP_A);
    (void)Rte_Call_RpNvM_WriteBlock(NVM_BLOCK_TRIP_B);
    (void)Rte_Call_RpNvM_WriteBlock(NVM_BLOCK_SETTINGS);
    (void)Rte_Call_RpNvM_WriteBlock(NVM_BLOCK_SOC);
    (void)Rte_Call_RpNvM_WriteBlock(NVM_BLOCK_NM_STATE);
}
