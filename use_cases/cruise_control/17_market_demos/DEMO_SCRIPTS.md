# openSDV Market Demos — Narration Scripts

Three demo videos, each ~3 min, targeting a specific $40–150k/yr commercial tool gap.
Record at 1920×1080, 120×36 terminal, JetBrains Mono 16px.
Run with `--auto` flag for unattended timed recording.

---

## Demo A: ISO/SAE 21434 Cybersecurity Scanner
**Script:** `run_demo_security.sh --auto`
**Duration:** ~3:00
**Market gap:** Escrypt EB Guard / Vector CANoe.Security — $80–150k/yr

### YouTube chapter markers
```
0:00 The gap — mandatory ISO/SAE 21434, $80k/yr tools
0:30 QNX ECU confirmed live
1:00 Seed entropy test — TC_SEC_002
1:30 Full 6-test suite (TC_SEC_001–006)
2:15 TARA HTML report opened in browser
2:45 AI session-fence test via MCP
```

### Narration

**[0:00 — Market framing]**
"Every automotive OEM shipping a QNX ECU must pass ISO/SAE 21434 cybersecurity engineering
and produce a Threat Analysis and Risk Assessment — a TARA — for each ECU.
Commercially, that audit runs through tools like Escrypt EB Guard at eighty to a hundred
and fifty thousand dollars per seat per year.

openSDV does it in one command."

**[0:30 — ECU confirm]**
"Our QNX SDP 8.0 cruise control ECU is running in QEMU right now.
Let's confirm it's reachable over DoIP."

**[1:00 — Seed entropy]**
"First let's check that the SecurityAccess seed — the random number the ECU sends back
when you request a key exchange — is actually random.
ISO/SAE 21434 flags static seeds as a tampering risk.
openSDV requests three seeds in a row and checks they differ."

**[1:30 — Full suite]**
"Now the full six-test suite, covering every STRIDE threat category:
Timing side-channel, seed randomness, unauthenticated write, TesterPresent suppression,
session fencing, and graceful timeout.
Six pass. Zero fail."

**[2:15 — Report]**
"The HTML report maps each test result directly to its TARA threat entry:
the asset, the attack vector, the damage scenario, and the defense mechanism.
One command. One report. No AUTOSAR license required."

**[2:45 — AI via MCP]**
"And because this is an MCP server, Claude can drive the entire audit by natural language.
Type: 'Check if RoutineControl is gated behind extended session'
Claude calls qnx_check_session_fence, openSDV verifies both sessions, returns a verdict.

openSDV — automotive cybersecurity testing. No commercial tools. No compromise."

---

## Demo B: COVESA VSS Signal Gateway
**Script:** `run_demo_vss.sh --auto`
**Duration:** ~2:30
**Market gap:** COVESA commercial tools — $40k/yr

### YouTube chapter markers
```
0:00 The gap — VSS is the OEM signal language, no OSS bridge
0:30 Built-in VSS catalog
1:00 Live snapshot from QNX ECU by VSS path
1:30 Single-signal query by name
2:00 Claude queries vehicle state via MCP
2:15 Extending to any OEM VSS tree
```

### Narration

**[0:00 — Market framing]**
"The vehicle signal spec — COVESA VSS — is the OEM-neutral signal catalog adopted by BMW,
Toyota, Rivian and dozens of other manufacturers.
Instead of hex UDS DID addresses, engineers write 'Vehicle.Speed' or
'Vehicle.ADAS.CruiseControl.IsActive'.

The problem: no open-source tool bridges VSS paths to the actual transport layer —
SOME/IP service IDs or UDS DID addresses. That gap costs forty thousand dollars a year."

**[0:30 — Catalog]**
"openSDV ships with a built-in COVESA VSS 4.0 catalog covering the cruise control signals.
Each entry maps a human-readable path to its UDS DID or SOME/IP service ID."

**[1:00 — Snapshot]**
"Now we read live values from our QNX ECU in QEMU.
openSDV sends DoIP requests under the hood — DID 0x0101 for speed, 0x0102 for CC state —
and returns them as VSS paths."

**[1:30 — Single query]**
"You can query any signal by its VSS path.
No DID address. No protocol knowledge required.
The API reads like the architecture spec."

**[2:00 — AI via MCP]**
"And with the MCP server running, Claude can inspect the vehicle the same way:
'Is cruise control active? What is the current speed?'
Claude calls vss_read with the VSS path. openSDV resolves to the DID. Returns the answer.

The LLM reasons about the vehicle using the same vocabulary as the design spec."

**[2:15 — Extension]**
"The gateway loads any VSS JSON catalog — a full two-thousand-signal OEM tree works exactly
the same way. Any ECU with a UDS or SOME/IP transport becomes VSS-queryable."

---

## Demo C: ARXML Zero-Hardware SDV Loop
**Script:** `run_demo_arxml.sh --auto`
**Duration:** ~3:00
**Market gap:** dSPACE VEOS + SystemDesk — $80–120k/yr

### YouTube chapter markers
```
0:00 The gap — dSPACE at $80k/yr does this workflow
0:30 Parse real ARXML (6 SWCs, 15 signal ports)
1:00 Signal flow: provider → signal → consumer
1:30 Auto-derived SOME/IP service IDs
2:00 Live SOME/IP publisher from QNX ECU (10 s)
2:45 Signal-flow HTML visualization
```

### Narration

**[0:00 — Market framing]**
"The standard SDV development workflow starts with an ARXML architecture spec.
You define your software components, their signal interfaces, the data types.
Then a tool like dSPACE SystemDesk reads that ARXML and generates your AUTOSAR
RTE configuration. VEOS simulates it. That toolchain costs eighty to a hundred
and twenty thousand dollars per seat.

openSDV reads the same ARXML for free."

**[0:30 — Parse ARXML]**
"Here's a real AUTOSAR R4 ARXML file — the CruiseControl system architecture.
openSDV's extractor finds six software components: CC_Controller, Steering_Actuator,
IC_Renderer, HU_CC_Interface, BCM_Sensors, PowerStateSWC.
Fifteen signal port definitions. All from XML, in pure Python."

**[1:00 — Signal flow]**
"The signal flow tells us which SWC sends which signal to which consumer.
CC_Controller provides CCActive and CC_SetSpeed to Steering_Actuator.
BCM_Sensors provides VehicleSpeed to CC_Controller.
This is the architecture spec turned into a readable dependency map —
no AUTOSAR tool required."

**[1:30 — SOME/IP config]**
"Now openSDV auto-assigns SOME/IP service IDs to each SWC and method IDs to each signal.
Service 0x0CC0 is CC_Controller. Method 0x0001 is CCActive.
This configuration is derived entirely from the ARXML port definitions.
No manual BSW configuration. No Elektrobit tresos."

**[2:00 — Live publisher]**
"Let's prove it's real. openSDV reads live DID values from the QNX ECU in QEMU —
vehicle speed, CC state — and publishes them as SOME/IP notifications under the
ARXML-derived service IDs. Any SOME/IP subscriber on the network receives these by
service and method ID, without ever knowing the underlying UDS DID addresses.

Fifty events per second for ten seconds. Zero commercial tools."

**[2:45 — Visualization]**
"Finally — a static HTML visualization of the complete signal flow.
Provider SWCs on the left. Consumer SWCs on the right.
Each arrow names the signal, its data type, and the SOME/IP service:method ID.

ARXML to running QNX system to signal visualization.
No AUTOSAR license. No dSPACE. No hardware.

openSDV — the complete SDV development loop, open-source."
