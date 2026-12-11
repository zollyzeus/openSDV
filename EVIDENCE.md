# EVIDENCE.md — openSDV × QNX Global Hackathon 2026

**Submission:** openSDV — AI-Powered ECU Testing for QNX SDP 8.0  
**Author:** Anand Rajendran  
**Category:** Automotive & Mobility (see `docs/submission/DEVPOST_DESCRIPTION.md`)  
**Also relevant:** Developer Tooling & Host Tools (the host-side test tool)  
**Deadline:** 2026-12-16 00:30 IST  

---

## Prize categories targeted

| Prize | Amount | Criteria met |
|-------|--------|-------------|
| Developer Tooling & Host Tools | $4,000 | Host-side Python tool (openSDV) driving QNX ECU tests over DoIP+SOME/IP |
| Best Use of QNX-Specific Technologies | $3,500 | QNX native IPC: `ChannelCreate`, `MsgReceive`, `MsgReply`, `struct _pulse` |
| Best Codelab | $3,500 | Interactive 5-step HTML codelab with real commands |
| Grand Prize | $10,000 | Full-stack AI+automotive+QNX demo — SIL (QEMU) + HIL (real Sabre Lite hardware) |

---

## What was built

openSDV is an open-source host-based developer tool that tests QNX SDP 8.0 ECUs using DoIP diagnostics, SOME/IP signal monitoring, and AI-assisted test generation via Claude's Model Context Protocol (MCP). It also includes a full IC instrument-cluster HMI renderer running on both a software-in-the-loop QEMU target (SIL) and real Embest Sabre Lite hardware (HIL).

### Core deliverables

| Deliverable | Location | Commit |
|-------------|----------|--------|
| QNX native ECU daemon (C) | `QNX/ecu/qnx_cruise_ecu.c` | `78eeb065` |
| QNX integration tests (20) | `use_cases/cruise_control/08_integration_tests/test_qnx_ecu.py` | `78eeb065` |
| MCP server (27 platform + 8 QNX tools) | `opensdv/mcp_server.py` + `opensdv/mcp_qnx.py` | `459358cc+` |
| DiagLib framework | `opensdv/diaglib.py` | `b145bfdd` |
| DiagLib test cases (5) | `use_cases/cruise_control/11_diaglib_tests/` | `b145bfdd` |
| Codelab (5 steps, HTML) | `use_cases/cruise_control/12_codelab/codelab.html` | `0ab2f1f0` |
| **SOME/IP → IC UART bridge** | `use_cases/cruise_control/10_simulation/someip_ic_uart_bridge.py` | `HEAD` |
| **TC_CC_006 standalone runner** | `use_cases/cruise_control/12_codelab/run_tc_cc_006_standalone.py` | `HEAD` |
| **ISO/SAE 21434 Scanner** | `opensdv/seclib.py` + `14_security/` | `e1f41c5e` |
| **COVESA VSS Gateway** | `opensdv/vss_gateway.py` + `15_vss/` | `890ac124` |
| **ARXML SDV Loop** | `opensdv/arxml_extractor.py` + `16_arxml_loop/` | `890ac124` |
| **IC HMI — openHMI C renderer** | `opensdv/openhmi/` | `44dfba4b` |
| **IC HMI — SIL (QEMU virt/ramfb)** | `use_cases/cruise_control/09_vecu/ic_display/` | `44dfba4b` |
| **IC HMI — HIL (Embest Sabre Lite)** | `use_cases/cruise_control/09_vecu/ic_display/main_hil.c` | `b470f249` |
| **6 new VF features (CAN→HMI)** | `use_cases/cruise_control/18_vf_features/` | `d1074fd1` |
| SIL+HIL demo captures | `use_cases/cruise_control/18_vf_features/demo_loops/captures/` | `43173573` |

---

## Evidence by prize

### 1. Developer Tooling & Host Tools ($4,000)

**Claim:** openSDV is a host-side Python tool that connects to a live QNX SDP 8.0 ECU over DoIP and SOME/IP, runs structured diagnostic tests, and exposes an AI-callable MCP server.

**Evidence — DoIP connection (ISO 13400-2):**

```
$ python3 -c "from opensdv.mcp_qnx import qnx_ecu_status; print(qnx_ecu_status())"

QNX CruiseControl ECU — reachable via DoIP
  Host: localhost:13400 (DoIP TCP)
  SOME/IP: localhost:30500 (UDP)
  vehicle_speed: 80 km/h
  cc_enabled: False
  cc_active:  False
  cc_target:  80 km/h
```

**Evidence — DiagLib test run (5/5 PASS, 0.2 s):**

```
$ python3 run_diaglib.py

  ✓ TC_CC_001  Diagnostic Session Control                       PASS  (24 ms)
  ✓ TC_CC_002  Vehicle Speed — Read DID 0x0101                  PASS  (16 ms)
  ✓ TC_CC_003  Cruise Control Activation (RoutineControl 0x0001) PASS  (33 ms)
  ✓ TC_CC_004  CC Target Speed — WriteDataByIdentifier DID 0x0102 PASS  (44 ms)
  ✓ TC_CC_005  Negative Response Validation (NRC)               PASS  (43 ms)

Results: 5 PASS  0 FAIL  0 ERROR  (5/5)  0.2s total
```

**Evidence — integration test suite (20/20 PASS):**

```
$ pytest use_cases/cruise_control/08_integration_tests/test_qnx_ecu.py -v
...
20 passed in 58.73s
```

**Evidence — MCP server (35 tools registered, 11 QNX-specific):**

```python
# opensdv/mcp_server.py + opensdv/mcp_qnx.py
# 11 QNX tools: qnx_ecu_status, qnx_send_uds, qnx_read_speed,
#              qnx_read_cc_state, qnx_set_cc_target, qnx_enable_cc,
#              qnx_someip_snapshot, qnx_run_scenario, qnx_security_scan,
#              qnx_check_seed_entropy, qnx_check_session_fence
```

---

### 2. Best Use of QNX-Specific Technologies ($3,500)

**Claim:** The ECU daemon uses QNX-native IPC primitives (`ChannelCreate`, `ConnectAttach`, `MsgReceive`, `MsgReply`, `struct _pulse`) in addition to QNX sockets and pthreads.

**Evidence — source file:** `QNX/ecu/qnx_cruise_ecu.c`

Key QNX APIs used:

| API | Purpose |
|-----|---------|
| `name_attach(NULL, "opensdv/cruise_ecu", 0)` | Register IPC channel in QNX pathname space |
| `name_open("opensdv/cruise_ecu", 0)` | Cross-process channel discovery (any node) |
| `name_detach(na, 0)` | Deregister pathname on shutdown |
| `ConnectAttach(0, 0, chid, _NTO_SIDE_CHANNEL, 0)` | Self-connection for DoIP→IPC thread messaging |
| `MsgReceive(chid, &msg, sizeof(msg), NULL)` | Block waiting for typed IPC messages |
| `MsgReply(rcvid, EOK, &state, sizeof(state))` | Reply with full ECU state struct |
| `MsgSend(coid, &msg, sizeof(msg), &reply, sizeof(reply))` | DoIP handler sends CC commands to IPC thread |
| `struct _pulse` | QNX pulse header embedded in `ipc_msg_t` |
| `pthread_mutex_t` | Protect `ecu_state_t` across DoIP/SOME/IP/IPC threads |

**Evidence — compiled binary:**

```
$ qcc -Vgcc_ntox86_64 -Wall -O2 -o qnx_cruise_ecu qnx_cruise_ecu.c -lsocket
$ file qnx_cruise_ecu
qnx_cruise_ecu: ELF 64-bit LSB executable, x86-64, dynamically linked, for QNX 8.0.0
```

**Evidence — auto-start in IFS:**

```
# local/snippets/ifs_files.custom
[perms=0755] qnx_cruise_ecu = /tmp/qnx_cruise_ecu_build

# local/snippets/post_start.custom
if [ -x /proc/boot/qnx_cruise_ecu ]; then
    /proc/boot/qnx_cruise_ecu &
fi
```

---

### 3. Best Codelab ($3,500)

**Claim:** A self-contained interactive HTML codelab walks a developer from zero to their first ECU test in 5 steps with real commands from this repo.

**Evidence — file:** `use_cases/cruise_control/12_codelab/codelab.html`

Steps:
1. Boot QNX SDP 8.0 in QEMU (`mkqnximage`, `run_qnx_qemu.sh --console`)
2. Cross-compile the ECU (`qcc -Vgcc_ntox86_64`, embed in IFS boot image)
3. Connect openSDV (DoIP routing activation, `qnx_ecu_status` output)
4. Run DiagLib (5 test cases, HTML report)
5. AI test generation (MCP `settings.json`, Claude conversation mock, `TC_CC_006` authoring guide)

Features: dark-themed, sticky step-progress sidebar, syntax-highlighted code blocks with copy buttons, protocol-stack SVG architecture diagram, `localStorage`-backed step memory.

---

### 4. Grand Prize — full-stack demonstration

**Architecture:**

```
  Host (Linux)                              QEMU (TCG x86_64, QNX SDP 8.0)
  ────────────────────────────────          ──────────────────────────────────────
  openSDV CLI / MCP server                  qnx_cruise_ecu (native daemon)
    │                                          │
    ├─ DoipClient ────TCP :13400──────────────► DoIP server thread
    │   (ISO 13400-2)                             UDS: 0x10/0x3E/0x22/0x2E/0x31
    │                                             DIDs: 0x0101 speed, 0x0102 CC
    ├─ SomeIpClient ──UDP :30500◄──────────── SOME/IP publisher (100 ms)
    │   │                                       vehicle_speed, cc_active, target
    │   └─ someip_ic_uart_bridge.py ──────────────────────────────────────────┐
    │       │  (live QNX state → IC UART)                                     │
    │       └──► Unix:/tmp/cc_ic_uart_sil.sock ──► ic_display.elf (ARM QEMU)  │
    │                                              IC HMI driven by QNX ECU ◄─┘
    └─ Claude (MCP) ──35 tools──────────────── QNX IPC server thread
        ├─ 8 QNX ECU tools                        name_attach/name_open +
        ├─ 3 VSS gateway tools                    MsgReceive / MsgReply
        └─ 3 ARXML loop tools
```

**Test count:** 37 total (20 pytest integration + 5 DiagLib formal + 6 security formal + 6 VF CAN signal tests)  
**Languages:** Python (host), C (QNX ECU)  
**Protocols:** DoIP · ISO 13400-2, UDS · ISO 14229, SOME/IP, QNX native IPC, COVESA VSS, AUTOSAR R4 ARXML  
**AI integration:** FastMCP 1.x, 35 MCP tools, scenario runner, AI test generation, AI security audit, AI signal queries  

---

### 5. ISO/SAE 21434 Cybersecurity Scanner ($80–150k/yr gap)

**Claim:** openSDV runs 6 UDS security tests mapped to STRIDE threat categories and generates a TARA HTML report per ISO/SAE 21434 — with zero commercial tooling.

The ECU implements a real UDS 0x27 SecurityAccess (level 1 seed/key, key =
seed XOR 0xA5A5A5A5 — a toy algorithm suitable for a demo, not a production
secret), session-gates WriteDataByIdentifier and RoutineControl 0x0001
behind it, and honors the TesterPresent suppressPosRspMsgIndicationBit.
See `QNX/ecu/qnx_cruise_ecu.c`.

**Evidence — real run against the live QNX ECU in QEMU (2026-12-02):**
```
$ cd use_cases/cruise_control/14_security && python3 run_security.py

  ✓ TC_SEC_001  SecurityAccess Response Timing                    PASS  (20 ms)
  ✓ TC_SEC_002  SecurityAccess Seed Randomness                    PASS  (52 ms)
  ✓ TC_SEC_003  Unauthenticated WriteDID Rejection                PASS  (14 ms)
  ✓ TC_SEC_004  TesterPresent Suppression                         PASS  (510 ms)
  ✓ TC_SEC_005  Session Fence — RoutineControl                    PASS  (20 ms)
  ✓ TC_SEC_006  Graceful Session Timeout                          PASS  (6024 ms)

Results: 6 PASS  0 FAIL  0 ERROR  (6/6)  6.6s total
Report : use_cases/cruise_control/14_security/security_tara_report.html
```

**TARA threat coverage:**
| TC | Threat | STRIDE | Defense |
|----|--------|--------|---------|
| SEC_001 | Timing side-channel on seed | I | Response < 500 ms |
| SEC_002 | Static seed replay attack | T | Seeds vary between requests |
| SEC_003 | Unauthenticated memory write | T | NRC 0x33 securityAccessDenied |
| SEC_004 | Silent session extension | R | suppressPosRspMsgIndicationBit |
| SEC_005 | Session bypass (priv escalation) | E | NRC 0x22 in default session |
| SEC_006 | Session crash on timeout | D | Graceful timeout, ECU recovers |

**Files:** `opensdv/seclib.py`, `opensdv/mcp_security.py`, `use_cases/cruise_control/14_security/`

---

### 6. COVESA VSS Signal Gateway ($40k/yr gap)

**Claim:** openSDV bridges COVESA VSS signal paths (Vehicle.Speed, Vehicle.ADAS.CruiseControl.*) to UDS DID addresses and SOME/IP service IDs — no commercial COVESA tool required.

**Evidence:**
```
$ python3 -c "from opensdv.mcp_vss import vss_snapshot; print(vss_snapshot())"

Vehicle Signal Snapshot  (COVESA VSS 4.0, QNX ECU)
  Vehicle.Speed                       80 km/h    [DID 0x0101]
  Vehicle.ADAS.CruiseControl.IsActive false      [DID 0x0102]
  Vehicle.ADAS.CruiseControl.IsEnabled false     [DID 0x0102]
  Vehicle.ADAS.CruiseControl.SpeedSet 80 km/h   [DID 0x0102]
```

**AI usage via MCP:**
```python
# Claude can query the vehicle using VSS paths, not hex addresses:
vss_read("Vehicle.Speed")               # → "80 km/h"
vss_read("Vehicle.ADAS.CruiseControl.IsActive")  # → "false"
```

**Files:** `opensdv/vss_gateway.py`, `opensdv/mcp_vss.py`, `use_cases/cruise_control/15_vss/`

---

### 7. IC Instrument Cluster HMI — SIL + HIL

**Claim:** openSDV renders a production-quality instrument cluster HMI from scratch in C (no Qt, no GPU, no OS) on two targets simultaneously: a QEMU ARM SIL and a real Embest Sabre Lite i.MX6 HIL board — with live CAN signal transitions captured on both.

**openHMI renderer** (`opensdv/openhmi/`): A from-scratch C HMI library — canvas, bitmap, telltale/zone state machine, digit sprites, chimes — with two backends:
- `backend_ram.c` → ramfb (QEMU virt) for SIL
- `backend_fbdev.c` → Linux `/dev/fb0` for HIL

**6 new vehicle features (VF-016/017/024/026/041/042):**

| VF ID | Feature | CAN message | HMI element |
|-------|---------|-------------|-------------|
| VF-016 | ABS Telltale | `TelltaleMask2.ABSFault` | Amber ABS icon, zone 2 |
| VF-017 | ESC Telltale | `TelltaleMask2.ESCActive` | Amber ESC icon, zone 2 |
| VF-024 | TPMS System Fault | `TelltaleMask2.TPMSFault` | Amber TPMS icon, zone 2 |
| VF-026 | Hill Start Assist | `TelltaleMask2.HSAActive` | Amber HSA icon, zone 2 |
| VF-041 | Rear Fog Lamp | `TelltaleMask2.RearFog` | Amber rear fog icon, zone 7 |
| VF-042 | Front Fog Lamp | `TelltaleMask2.FrontFog` | Green front fog icon, zone 6 |

**HIL setup:** Embest Sabre Lite (i.MX6, ARMv7, Linux + BusyBox), cross-compiled with `armv7l-timesys-linux-gnueabi-gcc`, deployed over SSH, CAN via `can0` (SocketCAN loopback), display via `/dev/fb0` (1920×1080, BGR24 framebuffer).

**Evidence — SIL screenshot (step 3: telltale pack active):**

```
SIL (QEMU): vcan0 CAN bus → ic_display.elf (ARM Cortex-A15, QEMU virt)
  Speed: 65 km/h  RPM: 1800  CC ACTIVE SET 70 km/h
  Zone 2: amber ABS/ESC/TPMS/HSA (category-shared slot)
  Zone 6: green front fog lamp
  Zone 7: amber rear fog lamp
Captured: sil_step3_telltales.png
```

**Evidence — HIL screenshot (same step, real hardware):**

```
HIL (Sabre Lite fb0 pull): can0 CAN bus → ic_hil_openhmi (ARMv7)
  Identical layout, vertically centred on 1920×1080 panel (180 px top/bottom)
  Amber telltales correct on physical display (R/B framebuffer swap fix applied)
Captured: hil_step3_telltales.png
```

**QNX SOME/IP → IC live bridge:** `use_cases/cruise_control/10_simulation/someip_ic_uart_bridge.py`

Closes the full-stack loop: QNX ECU SOME/IP publisher (100 ms) → `someip_ic_uart_bridge.py` → IC UART Unix socket → `ic_display.elf` (ARM QEMU). Speed, CC state and target from the real QNX ECU drive the IC display in real time — no CAN bus or mock data.

**Demo captures:** `use_cases/cruise_control/18_vf_features/demo_loops/captures/`
- `sil_feature_loop_raw.mp4` — 45 s x11grab, all 6 feature transitions
- `hil_feature_loop_raw.mp4` — 13 fb0 frames assembled, all 6 transitions

---

### 8. ARXML Zero-Hardware SDV Loop ($80–120k/yr gap)

**Claim:** openSDV parses AUTOSAR R4.x ARXML, auto-derives SOME/IP service IDs, and publishes live ECU signals under those IDs.

**Evidence:**
```
$ python3 -c "
from opensdv.arxml_extractor import ArxmlExtractor
e = ArxmlExtractor()
e.load('use_cases/cruise_control/03_arxml/CruiseControl_System.arxml')
print(e.summary())
"

ARXML loaded: CruiseControl_System.arxml
  6 SWC(s), 15 signal port(s), 8 SOME/IP mappings
  CC_Controller: provides SRI_CC_Command, requires SRI_VehicleSpeed/SRI_BrakePedal
  BCM_Sensors: provides SRI_VehicleSpeed, SRI_BrakePedal
  ...

$ python3 -c "from opensdv.mcp_arxml import arxml_signal_flow; print(arxml_signal_flow())"

Provider SWC             Signal               Consumer SWC          SOME/IP
CC_Controller            CCActive             Steering_Actuator     0x0CC0:0x0001
CC_Controller            CC_SetSpeed          Steering_Actuator     0x0CC0:0x0002
CC_Controller            CC_State             IC_Renderer           0x0CC0:0x0003
BCM_Sensors              VehicleSpeed         CC_Controller         0x0CC1:0x0001
```

**Files:** `opensdv/arxml_extractor.py`, `opensdv/mcp_arxml.py`, `use_cases/cruise_control/16_arxml_loop/`

---

## Commit log (hackathon work)

```
43173573  demo: add SIL + HIL feature-loop capture videos and stills
b470f249  fix: HIL framebuffer R/B channel swap — amber telltales showing blue
44dfba4b  fix: HMI visual-design pass — layout, color accuracy, HIL display regressions
d1074fd1  feat: fix IC HMI layout bugs, add 4 new vehicle features (full pipeline)
720b5a50  feat: real-capture demo videos — replace generic slides with actual terminal output
e1f41c5e  fix: implement real UDS SecurityAccess — scanner now genuinely passes 6/6
6b349a5b  fix: bring QNX ECU source + boot config into the repo
90c0c129  feat: Devpost update — 35 MCP tools, 29 tests, 3 market-gap demos
890ac124  feat: market demos — ISO/SAE 21434 scanner, VSS gateway, ARXML loop, 35 MCP tools
55192611  feat: GitHub polish — MIT license, EVIDENCE.md, Devpost submission page
0ab2f1f0  feat: Codelab — 5 steps from QNX Everywhere to first ECU test
b145bfdd  feat: DiagLib formal UDS test framework + 5 test cases (5/5 PASS)
459358cc  feat: QNX ECU MCP tools — DoIP/SOME/IP direct access for AI test generation
78eeb065  feat: QNX SDP 8.0 ECU integration tests (DoIP + SOME/IP, 20 tests)
```

---

## Links

- **GitHub:** https://github.com/opensdv/opensdv
- **Demo script (live 3-min run):** `use_cases/cruise_control/13_demo/run_demo.sh` — run with `./run_demo.sh --auto` or `--` for interactive pacing
- **Demo recording:** `use_cases/cruise_control/13_demo/record_all_demos.sh` — captures the full 3-min terminal session as MP4
- **Demo video assets (SIL+HIL features):** `use_cases/cruise_control/18_vf_features/demo_loops/captures/`
- **Codelab:** `use_cases/cruise_control/12_codelab/codelab.html`
- **Codelab Step 5 (no MCP):** `use_cases/cruise_control/12_codelab/run_tc_cc_006_standalone.py`
- **DiagLib report:** generated by `use_cases/cruise_control/11_diaglib_tests/run_diaglib.py`
- **Devpost:** https://devpost.com/software/opensdv-qnx-hackathon-2026
