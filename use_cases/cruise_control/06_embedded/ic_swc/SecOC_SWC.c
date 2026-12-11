/* Traceability: IC_SWC_Composition.arxml::SecOC_SWC_IB::RE_SecOC_SWC_10ms
 * Requirements: ic_vf_requirements_extended.csv VFs: N/A
 * Step 3 of pipeline: use_cases/cruise_control/tools/02_generate_mbd.py
 */
/**
 * SecOC_SWC.c — AUTOSAR Application SWC: Secure On-board Communication
 * ASIL-B
 *
 * VF-110  SecOC failure detection  ASIL-B  UN R155 Clause 7.3.4: auth failure
 *                                          detected within 100 ms (3 × 10 ms ticks)
 * VF-111  DEM DTC logging          ASIL-B  Failure event → DEM DTC 0xC1E501
 * VF-112  FvM reset on failure     ASIL-B  Freshness Value Manager reset per PDU
 * VF-113  Recovery: 10 valid       ASIL-A  10 consecutive valid → clear alert
 *
 * Runnable:
 *   RE_SecOC_10ms — 10 ms: verify PDU MAC, update state machine, raise DEM event
 *
 * Interfaces:
 *   RpCryptoResult   — reads MAC verdict from CryptoSWC (If_CryptoMAC)
 *   PpSecOCAlert     — writes alert state + fail counter (If_SecOCAlert)
 *   RpFvM_Reset      — calls FvM freshness counter reset per PDU
 *   RpDEM_SecOC_Fail — calls DEM SetEventStatus (DTC 0xC1E501)
 */

#include "Rte_SecOC_SWC.h"
#include "IC_Types.h"

/* State machine thresholds */
#define SECOC_FAIL_THRESHOLD      3U   /* 3 consecutive → alert + DTC FAILED */
#define SECOC_RECOVERY_THRESHOLD 10U   /* 10 consecutive valid → clear + DTC PASSED */

/* Verdict codes from CryptoSWC */
#define CRYPTO_RESULT_OK    0x00U
#define CRYPTO_RESULT_FAIL  0x01U

/* DEM event codes */
#define DEM_EVENT_FAILED   0x01U
#define DEM_EVENT_PASSED   0x02U

/* UDS DID 0xDA11: SecOC counters */
#define DID_DA11_LEN  6U   /* 2B fail_total + 2B recovery_count + 1B consec_fail + 1B consec_ok */

/* Module state */
static uint8  s_consec_fail     = 0U;
static uint8  s_consec_ok       = 0U;
static uint16 s_fail_total      = 0U;
static uint16 s_recovery_count  = 0U;
static uint8  s_alert_active    = 0U;

static void _build_did_da11(uint8 buf[DID_DA11_LEN])
{
    buf[0] = (uint8)((s_fail_total      >> 8U) & 0xFFU);
    buf[1] = (uint8)( s_fail_total             & 0xFFU);
    buf[2] = (uint8)((s_recovery_count  >> 8U) & 0xFFU);
    buf[3] = (uint8)( s_recovery_count         & 0xFFU);
    buf[4] = s_consec_fail;
    buf[5] = s_consec_ok;
}

/* ── 10 ms runnable ──────────────────────────────────────────────────────── */
FUNC(void, SecOC_SWC_CODE) RE_SecOC_10ms(void)
{
    uint8 verdict = CRYPTO_RESULT_OK;
    if (Rte_Read_RpCryptoResult_Verdict(&verdict) != RTE_E_OK) return;

    if (verdict == CRYPTO_RESULT_FAIL)
    {
        s_consec_fail++;
        s_consec_ok  = 0U;
        s_fail_total++;

        /* Reset FvM freshness counter for the failing PDU (VF-112) */
        (void)Rte_Call_RpFvM_Reset_ResetFreshnessValue();

        if (s_consec_fail >= SECOC_FAIL_THRESHOLD && !s_alert_active)
        {
            /* UN R155 Clause 7.3.4: detected within 3 × 10ms = 30ms ≤ 100ms */
            s_alert_active = 1U;
            (void)Rte_Write_PpSecOCAlert_Active(s_alert_active);
            (void)Rte_Call_RpDEM_SecOC_Fail_SetEventStatus(DEM_EVENT_FAILED);
        }
        (void)Rte_Write_PpSecOCAlert_ConsecFail(s_consec_fail);
    }
    else   /* CRYPTO_RESULT_OK */
    {
        s_consec_ok++;
        s_consec_fail = 0U;

        if (s_alert_active && s_consec_ok >= SECOC_RECOVERY_THRESHOLD)
        {
            /* 10 consecutive valid MAC — clear alert (VF-113) */
            s_alert_active      = 0U;
            s_recovery_count++;
            (void)Rte_Write_PpSecOCAlert_Active(s_alert_active);
            (void)Rte_Call_RpDEM_SecOC_Fail_SetEventStatus(DEM_EVENT_PASSED);
        }
        (void)Rte_Write_PpSecOCAlert_ConsecFail(0U);
    }

    /* Publish DID 0xDA11 counters for UDS ReadDataByIdentifier */
    uint8 did_buf[DID_DA11_LEN];
    _build_did_da11(did_buf);
    (void)Rte_Write_PpDiag_DID_DA11(did_buf);
}

/* ── VF-114 CryptoSWC integration ─────────────────────────────────────── */
/* VF-114: CryptoSWC provides AES-128-CMAC via If_CryptoMAC port.
 * SecOC calls Rte_Call_RpCrypto_ComputeMAC() to authenticate PDU freshness.
 * Key rotation handled by CryptoSWC on NvM block 0x07 write trigger.
 */
#define CRYPTO_KEY_ID_SECOC  0x01U
#define CRYPTO_MAC_LEN       4U   /* 32-bit truncated CMAC */

static uint8 s_state = 0U;  /* STATE_NORMAL — added by conformance check */

static uint8 s_mac_buf[CRYPTO_MAC_LEN];
static uint8 s_crypto_key_active = CRYPTO_KEY_ID_SECOC;

FUNC(void, SecOC_SWC_CODE) RE_SecOC_CryptoIntegration(void)
{
    uint8 pdu_data[8] = {0U};
    uint8 mac_out[CRYPTO_MAC_LEN] = {0U};

    /* VF-114 — request fresh MAC from CryptoSWC for the secured PDU */
    if (Rte_Read_RpSecuredPDU_Data(pdu_data) == RTE_E_OK) {
        if (Rte_Call_RpCrypto_ComputeMAC(s_crypto_key_active,
                                          pdu_data, (uint8)sizeof(pdu_data),
                                          mac_out) == RTE_E_OK) {
            (void)Rte_Write_PpSecOC_ComputedMAC(mac_out);
            uint8 i;
            for (i = 0U; i < CRYPTO_MAC_LEN; i++)
                s_mac_buf[i] = mac_out[i];
        }
    }

    /* Key rotation trigger from NvM */
    uint8 key_id_new = 0U;
    if (Rte_Read_RpCrypto_ActiveKeySlot(&key_id_new) == RTE_E_OK &&
        key_id_new != s_crypto_key_active)
        s_crypto_key_active = key_id_new;
}
