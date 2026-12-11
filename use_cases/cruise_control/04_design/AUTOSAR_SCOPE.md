# AUTOSAR scope and process alignment

This states what the repository implements, what it imitates, and what it does not cover. It is
meant to prevent claims of AUTOSAR or ASPICE compliance that the artefacts do not support.

## Classic vs Adaptive

| Area | Status |
|---|---|
| Classic Platform, application layer | SWCs, ports, S/R and C/S interfaces and runnables are described in `03_arxml/CruiseControl_System.arxml`. The file validates with no unresolved references. |
| Classic RTE | `generate_rte.py` produces `Rte_*.c/.h`; `opensdv/codegen/rte_sched_gen.py` produces `Rte_Sched.c` (tasks and alarms from timing events). This is a project-specific generator, not a vendor RTE. |
| Classic Com | `opensdv/codegen/com_gen.py` produces `Com_Cfg.c/.h` from the DBCs (pack/unpack against `g_can_bus`). No PDU Router, CanIf, signal gateway or I-PDU groups. |
| Classic OS | `opensdv/osek/` is an OSEK-style shim (tasks, alarms). The OS configuration is described as ECUC in `03_arxml/CruiseControl_ECUC_Os.arxml`, generated from the same plan as `Rte_Sched.c`. It covers OsOS, OsCounter, OsTask and OsAlarm only; there are no OS applications, resources, events or protection settings. |
| MCAL, EcuC, NvM, DEM/DCM, SchM, WdgM | Not implemented as AUTOSAR modules. Diagnostics and NvM behaviour exist as application-level code (`PowerStateSWC.c`, `11_diaglib_tests`). |
| Adaptive Platform | Not implemented: no `ara::com`, Execution Management, Persistency or manifests. Service-oriented traffic uses hand-built SOME/IP-compatible events (service 0x0007 and others) over UDP, which is wire-level compatible only. |
| Mixed use | The QNX and Android parts are the Adaptive-like, high-performance side; they are not generated from ARXML. |

Conclusion: the repository demonstrates a Classic-style, model-driven flow (ARXML -> RTE, scheduler, Com and
ECUC for the OS) on a simulated target. It is not an AUTOSAR-certified stack and no vendor BSW is used.

## ASPICE alignment (informal, not an assessment)

| Process | Evidence in the repository | Gap |
|---|---|---|
| SYS.2 System requirements | `01_requirements/system_requirements.md` | Many SYS-VF rows have no derived software requirement |
| SWE.1 Software requirements | `01_requirements/software_requirements.md` (62 requirements) | Verification criteria are not per-requirement |
| SWE.2 Architecture | `04_design/architecture.md`, ARXML | No documented rationale per decision |
| SWE.3 Detailed design / unit construction | `06_src/`, generated code is marked "Do not hand-edit" | |
| SWE.4 Unit verification | `07_unit_tests` (Python model), `07_unit_tests/c` (C, gcov gate 90% on `CruiseControl.c`, `tools/coverage_c.sh`) | C unit tests cover only CruiseControl |
| SWE.5/6 Integration and qualification | `08_integration_tests`, `09_tests`, SIL/HIL runs | Not tied to requirement IDs |
| Bidirectional traceability | `tools/trace_matrix.py` -> `TRACEABILITY.md` | Most software requirements do not name their ID in code or tests; the report lists every gap |

Regenerate the traceability report with `python3 tools/trace_matrix.py`.
