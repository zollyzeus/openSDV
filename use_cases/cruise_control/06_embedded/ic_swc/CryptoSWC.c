/* Traceability: IC_SWC_Composition.arxml::CryptoSWC_IB::RE_CryptoSWC_10ms
 * Requirements: ic_vf_requirements_extended.csv VFs: N/A
 * Step 3 of pipeline: use_cases/cruise_control/tools/02_generate_mbd.py
 */
/**
 * CryptoSWC.c — AUTOSAR Application SWC: Cryptographic MAC Management
 * ASIL-B
 *
 * Responsibilities:
 *   - Generate CMAC-AES-128 over PDU payloads for SecOC freshness
 *   - Verify inbound MACs and report verdict to SecOC_SWC via port If_CryptoMAC
 *   - Maintain key-slot rotation counter (NvM-backed)
 *   - Expose DID 0xDA12 (key rotation counter) to UDS diagnostic layer
 *
 * Runnables:
 *   RE_Crypto_10ms — 10 ms: process pending MAC requests from SecOC_SWC
 *   RE_Crypto_KeyRotate — event-driven: triggered by PowerState IGN_ON
 *
 * Interfaces:
 *   RpCryptoRequest  — reads MAC compute/verify requests (If_CryptoMAC)
 *   PpCryptoResult   — writes MAC result + verdict (If_CryptoMAC)
 *   RpNvM_CryptoKey  — NvM block for AES-128 key slot
 *   RpDiag_DID_DA12  — UDS ReadDataByIdentifier 0xDA12
 */

#include "Rte_CryptoSWC.h"
#include "IC_Types.h"

/* ── Crypto request types ────────────────────────────────────────────────── */
#define CRYPTO_REQ_COMPUTE  0x01U   /* compute MAC over input buffer */
#define CRYPTO_REQ_VERIFY   0x02U   /* verify MAC against reference */
#define CRYPTO_REQ_NONE     0x00U

/* ── Result codes ────────────────────────────────────────────────────────── */
#define CRYPTO_RESULT_OK            0x00U
#define CRYPTO_RESULT_FAIL          0x01U   /* MAC mismatch */
#define CRYPTO_RESULT_PENDING       0x02U   /* not yet processed */
#define CRYPTO_RESULT_ERR_KEY       0x03U   /* key-slot invalid */
#define CRYPTO_RESULT_ERR_BUSY      0x04U   /* engine busy */

/* Key slot: AES-128 = 16 bytes */
#define CRYPTO_KEY_LEN_BYTES  16U
#define CRYPTO_MAC_LEN_BYTES   8U   /* truncated CMAC per AUTOSAR SecOC spec */

/* Key-rotation trigger: rotate every 1000 IGN cycles */
#define CRYPTO_KEY_ROTATION_INTERVAL  1000U

/* Module state */
static uint8  s_key[CRYPTO_KEY_LEN_BYTES] = {
    0xDE, 0xAD, 0xBE, 0xEF,  0xCA, 0xFE, 0xBA, 0xBE,
    0x01, 0x23, 0x45, 0x67,  0x89, 0xAB, 0xCD, 0xEF
};  /* placeholder — overwritten from NvM on init */

static uint32 s_key_rotation_counter = 0U;
static uint8  s_busy                 = 0U;

/* ── CMAC-AES-128 stub (links to platform crypto driver in production) ───── */
static void _cmac_compute(const uint8 *key, const uint8 *data, uint16 data_len,
                           uint8 mac_out[CRYPTO_MAC_LEN_BYTES])
{
    /* Production: replaced by Csm_MacGenerate() / HW crypto driver.
     * Stub: XOR-fold over data, mixed with key — not cryptographically strong. */
    uint8 acc[CRYPTO_KEY_LEN_BYTES];
    uint8 i;
    for (i = 0U; i < CRYPTO_KEY_LEN_BYTES; i++) acc[i] = key[i];
    for (i = 0U; i < data_len; i++) {
        acc[i % CRYPTO_KEY_LEN_BYTES] ^= data[i];
        acc[(i + 1U) % CRYPTO_KEY_LEN_BYTES] = (uint8)
            ((acc[(i + 1U) % CRYPTO_KEY_LEN_BYTES] + acc[i % CRYPTO_KEY_LEN_BYTES]) & 0xFFU);
    }
    for (i = 0U; i < CRYPTO_MAC_LEN_BYTES; i++) {
        mac_out[i] = (uint8)(acc[i] ^ acc[CRYPTO_KEY_LEN_BYTES - 1U - i]);
    }
}

/* ── 10 ms runnable ──────────────────────────────────────────────────────── */
FUNC(void, CryptoSWC_CODE) RE_Crypto_10ms(void)
{
    if (s_busy) return;   /* one request per tick */

    uint8 req_type = CRYPTO_REQ_NONE;
    if (Rte_Read_RpCryptoRequest_Type(&req_type) != RTE_E_OK) return;
    if (req_type == CRYPTO_REQ_NONE) return;

    s_busy = 1U;

    uint8  pdu_buf[64]                = {0};
    uint16 pdu_len                    = 0U;
    uint8  ref_mac[CRYPTO_MAC_LEN_BYTES] = {0};
    uint8  computed[CRYPTO_MAC_LEN_BYTES];
    uint8  result = CRYPTO_RESULT_PENDING;

    (void)Rte_Read_RpCryptoRequest_PDU(pdu_buf);
    (void)Rte_Read_RpCryptoRequest_PDU_Len(&pdu_len);

    _cmac_compute(s_key, pdu_buf, pdu_len, computed);

    if (req_type == CRYPTO_REQ_COMPUTE)
    {
        (void)Rte_Write_PpCryptoResult_MAC(computed);
        result = CRYPTO_RESULT_OK;
    }
    else if (req_type == CRYPTO_REQ_VERIFY)
    {
        (void)Rte_Read_RpCryptoRequest_RefMAC(ref_mac);
        uint8 match = 1U;
        uint8 i;
        for (i = 0U; i < CRYPTO_MAC_LEN_BYTES; i++) {
            /* constant-time compare to prevent timing side-channel */
            match &= (uint8)((computed[i] ^ ref_mac[i]) == 0U ? 1U : 0U);
        }
        result = match ? CRYPTO_RESULT_OK : CRYPTO_RESULT_FAIL;
    }

    (void)Rte_Write_PpCryptoResult_Verdict(result);
    (void)Rte_Write_PpCryptoResult_Type(req_type);
    s_busy = 0U;
}

/* ── Key rotation on IGN_ON ──────────────────────────────────────────────── */
FUNC(void, CryptoSWC_CODE) RE_Crypto_KeyRotate(void)
{
    s_key_rotation_counter++;

    if ((s_key_rotation_counter % CRYPTO_KEY_ROTATION_INTERVAL) == 0U)
    {
        /* Derive new key: rotate bytes left by 1 and XOR counter byte */
        uint8 carry = s_key[0];
        uint8 i;
        for (i = 0U; i < CRYPTO_KEY_LEN_BYTES - 1U; i++) {
            s_key[i] = s_key[i + 1U];
        }
        s_key[CRYPTO_KEY_LEN_BYTES - 1U] = (uint8)(carry ^ (s_key_rotation_counter & 0xFFU));

        /* Persist to NvM */
        (void)Rte_Call_RpNvM_CryptoKey_WriteBlock(s_key);
    }

    /* UDS DID 0xDA12: expose rotation counter (4 bytes, big-endian) */
    uint8 did_buf[4];
    did_buf[0] = (uint8)((s_key_rotation_counter >> 24U) & 0xFFU);
    did_buf[1] = (uint8)((s_key_rotation_counter >> 16U) & 0xFFU);
    did_buf[2] = (uint8)((s_key_rotation_counter >>  8U) & 0xFFU);
    did_buf[3] = (uint8)( s_key_rotation_counter         & 0xFFU);
    (void)Rte_Write_PpDiag_DID_DA12(did_buf);
}
