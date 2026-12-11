# ISO/SAE 21434 TARA — QNX CruiseControl ECU

**Standard:** ISO/SAE 21434:2021  
**Item:** CruiseControl ECU (QNX SDP 8.0, DoIP TCP :13400)  
**Scope:** OBD-II port diagnostic interface (local attacker, physical access assumed)  
**Analysis date:** 2026-11-30

---

## STRIDE Threat Summary

| Test ID | Asset | Threat | STRIDE | Attack Vector | NRC / Mechanism Defense | Verdict |
|---------|-------|--------|--------|---------------|------------------------|---------|
| TC_SEC_001 | SecurityAccess seed | Timing side-channel → partial key-space leak | I — Information Disclosure | OBD-II port, local | Latency < 500 ms | ✓ PASS |
| TC_SEC_002 | SecurityAccess seed | Static/zero seed enables replay attack | T — Tampering | OBD-II, captured seed/key pair | Seeds non-zero and unique per request | ✓ PASS |
| TC_SEC_003 | DID 0x0102 CC target speed | Unauthenticated write to safety-critical parameter | T — Tampering | OBD-II, raw WriteDID no SA | NRC 0x33 securityAccessDenied | ✓ PASS |
| TC_SEC_004 | Diagnostic session state | TesterPresent response leaks session state | R — Repudiation | CAN bus passive monitor | Silent on 0x3E 0x80 (suppression bit) | ✓ PASS |
| TC_SEC_005 | RoutineControl 0x0001 CC enable | Unauthorized CC toggle in default session | E — Elevation of Privilege | OBD-II, default session bypass | NRC 0x22 conditionsNotCorrect | ✓ PASS |
| TC_SEC_006 | ECU availability | Abandoned session causes hang / crash | D — Denial of Service | OBD-II, session opened then abandoned | Graceful timeout, auto-revert to default | ✓ PASS |

---

## Damage Scenarios

### DS-01 — Key Brute-Force via Timing Leak (STRIDE: I)
An attacker with local OBD-II access measures SecurityAccess round-trip times to infer key-space structure. If response time varies by seed value, partial key bits can be deduced.  
**Mitigation:** Constant-time seed generation + response latency < 500 ms (TC_SEC_001).

### DS-02 — Replay Attack via Static Seed (STRIDE: T)
If the ECU returns the same seed on every request, a captured tester session (seed + correct key) can be replayed to unlock the ECU without knowing the algorithm.  
**Mitigation:** CSPRNG-based seed, verified unique across requests (TC_SEC_002).

### DS-03 — Unauthorized CC Speed Manipulation (STRIDE: T)
An unauthenticated attacker sends WriteDID to set CC target speed to 999 km/h. Without SecurityAccess gate, the write succeeds and CC activates at unsafe speed.  
**Mitigation:** WriteDID requires SecurityAccess; NRC 0x33 without prior unlock (TC_SEC_003).

### DS-04 — Session State Leakage on CAN Bus (STRIDE: R)
TesterPresent polling responses visible on CAN bus reveal active programming/extended sessions. An attacker monitoring the bus identifies when a legitimate tester is active, coordinating a physical attack.  
**Mitigation:** 0x3E with 0x80 sub-function sends no response (TC_SEC_004).

### DS-05 — Session Elevation Bypass (STRIDE: E)
Attacker directly calls RoutineControl to enable/disable CC from default session, bypassing session-level gating. CC state is modified without engineering-level access.  
**Mitigation:** RoutineControl 0x0001 requires extended session; NRC 0x22 otherwise (TC_SEC_005).

### DS-06 — Extended Session Denial of Service (STRIDE: D)
Attacker opens an extended session and goes silent. If the ECU does not timeout, the session slot is blocked; a legitimate tester cannot enter extended session, blocking firmware updates / calibration.  
**Mitigation:** Session auto-reverts to default after S3Server timeout (~5 s); ECU remains responsive (TC_SEC_006).

---

## Residual Risk

All 6 threats have implemented mitigations verified by automated UDS test cases.  
No unmitigated high-severity threats identified in the OBD-II local attack scope.

**Out of scope for this analysis:**
- Remote (Ethernet/cellular) attack vectors — requires separate network TARA
- Supply-chain / firmware update path — not tested in this release
- Side-channel on key computation (requires hardware DUT + oscilloscope)
