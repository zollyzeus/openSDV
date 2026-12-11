# openSDV QNX Hackathon — Architecture & Demo Guide

## System Overview

openSDV replaces the Vector toolchain (CANoe, CANape, vTestStudio) end-to-end for the
cruise-control ECU use case.  The QNX SDP 8.0 `CruiseControl` ECU runs inside QEMU and
communicates with the openSDV host over three virtual transports:

```
┌──────────────────────────────────────────────────────────────────┐
│  openSDV Host (Linux)                                            │
│                                                                  │
│  ┌──────────────┐   ┌──────────────┐   ┌──────────────────────┐ │
│  │ integration_ │   │  mcp_qnx.py  │   │  openSDV REST/MCP    │ │
│  │  demo.py     │   │  (MCP tools) │   │  server              │ │
│  └──────┬───────┘   └──────┬───────┘   └──────────────────────┘ │
│         │                  │                                      │
│  TCP:13400 (DoIP)   UDP:30500 (SOME/IP)                          │
│  ══════════════════════════════════════════                       │
│            QEMU port-forward (user-mode net)                     │
│  ══════════════════════════════════════════                       │
│                                                                   │
│  ┌────────────────────────────────────────────────────────────┐  │
│  │  QEMU (aarch64/x86_64)  — QNX SDP 8.0                     │  │
│  │                                                            │  │
│  │  ┌──────────────────────────────────────────────────────┐  │  │
│  │  │  CruiseControl ECU binary                            │  │  │
│  │  │                                                      │  │  │
│  │  │  DoIP server  ─────────── TCP :13400 ──────────────► │  │  │
│  │  │  SOME/IP publisher ─────── UDP :30500 ──────────────► │  │  │
│  │  │  IPC message-passing ◄──── QNX pulse/channel ──────  │  │  │
│  │  │  CAN (vcan0) ◄──────────── virtual CAN bridge ──────  │  │  │
│  │  └──────────────────────────────────────────────────────┘  │  │
│  └────────────────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────────┘
```

---

## Components

### DoIP Server (TCP :13400)
- Protocol: ISO 13400-2 Diagnostic communication over Internet Protocol
- Activation: routing-activation request (payload type 0x0005); responds 0x0006 with code 0x10
- UDS services exposed:
  - `0x10` DiagnosticSessionControl (default 0x01, extended 0x03)
  - `0x22` ReadDataByIdentifier — DID 0x0101 vehicle speed, DID 0x0102 CC state, DID 0xF190 ECU SW version
  - `0x27` SecurityAccess level 1 (seed/key: key = seed XOR 0xA5A5A5A5)
  - `0x2E` WriteDataByIdentifier — DID 0x0102 CC target speed (requires extended session + SA)
  - `0x31` RoutineControl — routine 0x0001 enable/disable CC (requires extended session)
  - `0x3E` TesterPresent

### SOME/IP Publisher (UDP :30500)
- Service ID: 0x0101 (VehicleDynamics), Event ID: 0x8001
- 10 ms cycle; 22-byte payload:
  ```
  offset  0: service_id    u16  0x0101
  offset  2: method_id     u16  0x8001
  offset  4: length        u32
  offset  8: client_id     u16
  offset 10: session_id    u16
  offset 12: protocol_ver  u8   0x01
  offset 13: iface_ver     u8   0x01
  offset 14: msg_type      u8   0x02 (notification)
  offset 15: return_code   u8   0x00
  offset 16: speed         u16  km/h (1 km/h LSB)
  offset 18: cc_flags      u8   bit0=cc_active, bit1=cc_enabled
  offset 19: cc_target     u16  km/h
  offset 21: (padding)     u8
  ```
- Service Discovery runs on UDP multicast 239.0.0.1:30490

### XCP Server (optional, TCP :17725)
- Exposes A2L-mapped measurements and characteristics for CANape-equivalent calibration
- Supported by openSDV's `CalSession` REST API

### QNX IPC (message passing / pulses)
- Internal ECU communication using QNX native `MsgSend`/`MsgReceive`/`MsgSendPulse`
- Scheduler policy: `SCHED_RR` with SIGEV_PULSE for periodic tasks
- slogger2 for structured logging (`slog2info` to read)

---

## Running the Demo

### Prerequisites
```bash
# 1. QNX ECU must be running in QEMU (or already started)
#    The standard QEMU startup forwards ports 13400 (DoIP) and 30500 (SOME/IP)

# 2. From repo root:
cd use_cases/cruise_control/13_demo
python3 integration_demo.py
```

Optional environment overrides:
```bash
QNX_ECU_HOST=192.168.1.100 QNX_ECU_DOIP_PORT=13400 python3 integration_demo.py
```

Command-line flags:
```bash
python3 integration_demo.py --host localhost --doip-port 13400 --someip-port 30500
```

### Expected output (all pass)
```
openSDV QNX Integration Demo
  ECU: localhost  DoIP:13400  SOME/IP:30500

  [✓] Step 01 SOME/IP VehicleDynamics SD: PASS  (230 ms)
  [✓] Step 02 DoIP routing activation: PASS  (12 ms)
  [✓] Step 03 UDS ReadDID 0xF190 (ECU SW version): PASS  (8 ms)
  [✓] Step 04 UDS ReadDID 0x0101 (vehicle speed): PASS  (7 ms)
  [✓] Step 05 CC baseline state: PASS  (7 ms)
  [✓] Step 06 Set CC target to 80 km/h (UDS+SecurityAccess): PASS  (25 ms)
  [✓] Step 07 Enable CC via RoutineControl: PASS  (110 ms)
  [✓] Step 08 SOME/IP: verify CC_Active in live stream: PASS  (500 ms)
  [✓] Step 09 Disable CC via RoutineControl: PASS  (110 ms)
  [✓] Step 10 Cleanup: return to default session: PASS  (8 ms)

============================================================
  Integration Demo — PASS
  10/10 PASS   0 FAIL   0 SKIP   1.0s
============================================================
```

### MCP scenario runner (alternative)
The `mcp_qnx.py` tool suite can run the same scenario via AI orchestration:
```python
qnx_run_scenario("cc_activation_test")
qnx_run_scenario("cc_disable_test")
qnx_run_scenario("speed_set_test")
```

---

## OTA Stretch Goal

See `ota_demo.py` for the UDS-based firmware update flow:
- UDS `0x34` RequestDownload + `0x36` TransferData + `0x37` RequestTransferExit
- Version verification via `0x22 0xF1 0x89` (ECU SW number) before and after

---

## Test Coverage Summary

| Transport | Test | Coverage |
|-----------|------|----------|
| DoIP TCP | Routing activation | integration_demo step 2 |
| UDS 0x22 | ReadDataByIdentifier (DID 0x0101, 0x0102, 0xF190) | steps 3–5 |
| UDS 0x27 | SecurityAccess seed/key handshake | step 6 |
| UDS 0x2E | WriteDataByIdentifier (CC target) | step 6 |
| UDS 0x31 | RoutineControl enable + disable | steps 7, 9 |
| UDS 0x10 | Session control (extended + default) | steps 6, 10 |
| SOME/IP | VehicleDynamics event publication | steps 1, 8 |
| SOME/IP | CC_Active flag in live stream | step 8 |
| MCP tools | 5 named scenarios (18 assertions) | mcp_qnx.py |
| OTA stub | RequestDownload→TransferData→TransferExit | ota_demo.py |

Day 1 test suite: 18/18 passing (DoIP, SOME/IP, IPC, SIGEV_PULSE, SCHED_RR, slogger2, GNS info).
