# Cruise Control System — System Requirements

## SYS-01: System Overview
The Cruise Control (CC) system shall maintain a vehicle speed set by the driver without requiring
continuous throttle input, subject to driver override and safety interlocks.

| ID | Requirement | Priority | Verification |
|----|------------|----------|--------------|
| SYS-REQ-001 | The system shall allow the driver to activate CC when vehicle speed is between 30 km/h and 200 km/h | M | Test |
| SYS-REQ-002 | The system shall deactivate CC immediately when the brake pedal is depressed | M | Test |
| SYS-REQ-003 | The system shall deactivate CC immediately when vehicle speed falls below 25 km/h | M | Test |
| SYS-REQ-004 | The system shall allow the driver to set a target speed via HMI (Head Unit) | M | Test |
| SYS-REQ-005 | The system shall allow the driver to resume the last set speed after a temporary deactivation | S | Test |
| SYS-REQ-006 | The system shall display CC state and set speed on the Instrument Cluster | M | Inspect |
| SYS-REQ-007 | The system shall maintain set speed within ±2 km/h under steady-state conditions | M | Test |
| SYS-REQ-008 | The system shall respond to speed deviation within 100 ms | M | Test |
| SYS-REQ-009 | The system shall not activate CC if a fault is detected in any dependent ECU | M | Test |
| SYS-REQ-010 | The system shall issue a warning signal if the PID controller saturates for more than 2 seconds | S | Test |

## SYS-02: ECU Partitioning

| ECU | Role |
|-----|------|
| CruiseControl ECU | PID speed controller, CC state machine, CAN gateway for CC commands |
| SteeringController ECU | Throttle/brake actuator, receives CC setpoint, outputs ActualSpeed |
| InstrumentCluster ECU | Renders CC status and set speed on virtual display |
| HeadUnit ECU | Driver HMI — CC activation, set/resume/cancel buttons |
| BodyControl ECU | Brake pedal sensor, vehicle speed sensor (VSS) publisher |

## SYS-03: CAN Network

All ECUs communicate over a single CAN bus at 500 kbps.

| Signal | Frame ID | Publisher | Consumers |
|--------|----------|-----------|-----------|
| VehicleSpeed | 0x0C8 | BodyControl | CruiseControl, SteeringController, InstrumentCluster |
| BrakePedal | 0x12C | BodyControl | CruiseControl |
| CC_Command | 0x064 | CruiseControl | SteeringController, InstrumentCluster |
| CC_HMI | 0x1F4 | HeadUnit | CruiseControl |
| ActualSpeed | 0x0C9 | SteeringController | CruiseControl, InstrumentCluster |
| IC_Display | 0x200 | CruiseControl | InstrumentCluster |
| IC_HMI_Status | 0x230 | HeadUnit | InstrumentCluster |
| IC_Extended | 0x231 | BodyControl | InstrumentCluster |
| TelltaleMask2 | 0x232 | BodyControl | InstrumentCluster |
| NavExtended | 0x23A | HeadUnit | InstrumentCluster |
| EVStatus | 0x244 | CruiseControl | InstrumentCluster |
| HVACStatus | 0x24E | HeadUnit | InstrumentCluster |

---

## SYS-04: Instrument Cluster Vehicle Functions (VF series)

### SYS-04a: Expanded Telltale Pack (VF-016/017/024/026/041/042)

| ID | Requirement | Priority | Verification |
|----|------------|----------|--------------|
| SYS-VF-016 | The IC shall display an amber ABS telltale when TelltaleMask2.ABSFault=1 | M | Test (run_telltale_pack.py) |
| SYS-VF-017 | The IC shall display an amber ESC telltale when TelltaleMask2.ESCActive=1 | M | Test (run_telltale_pack.py) |
| SYS-VF-024 | The IC shall display an amber TPMS telltale when TelltaleMask2.TPMSFault=1 | M | Test (run_telltale_pack.py) |
| SYS-VF-026 | The IC shall display an amber HSA telltale when TelltaleMask2.HSAActive=1 | M | Test (run_telltale_pack.py) |
| SYS-VF-041 | The IC shall display an amber Rear Fog telltale when TelltaleMask2.RearFog=1 | M | Test (run_telltale_pack.py) |
| SYS-VF-042 | The IC shall display a green Front Fog telltale when TelltaleMask2.FrontFog=1 | M | Test (run_telltale_pack.py) |

### SYS-04b: Turn-by-Turn Navigation Upgrade (VF-064/065/067/068)

| ID | Requirement | Priority | Verification |
|----|------------|----------|--------------|
| SYS-VF-064 | The IC shall display the active navigation manoeuvre (Straight/Left/Right/Roundabout/UTurn/Merge) using NavExtended.NavMode2 | M | Test (run_nav_upgrade.py) |
| SYS-VF-065 | The IC shall display a speed-limit badge (km/h) when NavExtended.SpeedLimit > 0 | M | Test (run_nav_upgrade.py) |
| SYS-VF-067 | The IC shall display ETA (minutes:seconds) when NavExtended.ETASeconds > 0 | M | Test (run_nav_upgrade.py) |
| SYS-VF-068 | The IC shall display distance to next manoeuvre (m or km) when NavExtended.NavDistance_m > 0 (DLC≥5) | M | Test (run_nav_upgrade.py) |

### SYS-04c: EV / Battery Status (VF-103/104/105)

| ID | Requirement | Priority | Verification |
|----|------------|----------|--------------|
| SYS-VF-103 | The IC shall display electric range (km) from EVStatus.ERange_km; value must be plausible within ±20% of dead-reckoning | M | Test (run_ev_battery.py) |
| SYS-VF-104 | The IC shall display regenerative braking power (kW, signed) from EVStatus.RegenPower_kW | M | Test (run_ev_battery.py) |
| SYS-VF-105 | The IC shall display an EV-ready indicator when EVStatus.EVReady=1 | M | Test (run_ev_battery.py) |

### SYS-04d: HVAC / Climate Control (VF-130/131/132/133)

| ID | Requirement | Priority | Verification |
|----|------------|----------|--------------|
| SYS-VF-130 | The IC shall display HVAC setpoint temperature (°C) from HVACStatus.HvacSetpoint_C | M | Test (run_hvac.py) |
| SYS-VF-131 | The IC shall display fan speed level (0–7) from HVACStatus.HvacFanSpeed | M | Test (run_hvac.py) |
| SYS-VF-132 | The IC shall display A/C active state from HVACStatus.HvacAcOn | M | Test (run_hvac.py) |
| SYS-VF-133 | The IC shall display ambient outside temperature (°C) from HVACStatus.AmbientTemp_C (DLC≥3 extension) | M | Test (run_hvac.py) |

### SYS-04e: PRNDL Gear Indicator

| ID | Requirement | Priority | Verification |
|----|------------|----------|--------------|
| SYS-VF-200 | The IC shall display PRNDL (P/R/N/D) at all times after power-up; at least one gear shall be fully visible | M | Inspect (SIL + HIL screenshot) |
| SYS-VF-201 | The active gear (from IC_Extended.GearPos) shall be rendered at full opacity; inactive gears shall be rendered at ≤30% opacity | M | Inspect |
| SYS-VF-202 | When GearPos is undefined (-1) the IC shall auto-select P (speed<0.5 km/h) or D (CC active) | S | Test |

---

## SYS-05: AI-Powered Test Platform (openSDV)

| ID | Requirement | Priority | Verification |
|----|------------|----------|--------------|
| SYS-AI-001 | openSDV shall connect to a live QNX SDP 8.0 ECU over DoIP (ISO 13400-2) and read DIDs 0x0101/0x0102 | M | Test (test_qnx_ecu.py) |
| SYS-AI-002 | openSDV shall run structured diagnostic test cases via DiagLib with pass/fail verdicts and HTML report | M | Test (run_diaglib.py) |
| SYS-AI-003 | openSDV shall expose ≥20 MCP tools enabling an AI agent (Claude) to drive QNX ECU scenarios end-to-end | M | Inspect (mcp_server.py) |
| SYS-AI-004 | openSDV shall implement a COVESA VSS 4.0 signal gateway mapping VSS paths to UDS DIDs | S | Test (vss_demo.py) |
| SYS-AI-005 | openSDV shall implement an ISO/SAE 21434 TARA scanner with ≥6 UDS security test cases | S | Test (run_security.py) |
| SYS-AI-006 | openSDV shall implement an ARXML SDV Loop parsing AUTOSAR R4 ARXML and publishing SOME/IP notifications | S | Test (arxml_demo.py / run_arxml_sdv.py) |

---

## SYS-06: Sub-Menu and Extended IC Features (VF-300..404)

### SYS-06a: ADAS Lane Departure Warning (VF-300..303)

| ID | Requirement | Priority | Verification |
|----|------------|----------|--------------|
| SYS-VF-300 | The IC shall display a left LDW warning when LaneStatus.LDW_Left=1 (CAN 0x2BC) | M | Test (run_lane_departure.py) |
| SYS-VF-301 | The IC shall display a right LDW warning when LaneStatus.LDW_Right=1 | M | Test (run_lane_departure.py) |
| SYS-VF-302 | The IC shall display an LKA-active indicator when LaneStatus.LKA_Active=1 | M | Test (run_lane_departure.py) |
| SYS-VF-303 | The IC shall display the lane offset value (cm) from LaneStatus.LaneOffset_cm when |offset|>5 cm | S | Test (run_lane_departure.py) |

### SYS-06b: Media Player Sub-Menu (VF-310..313)

| ID | Requirement | Priority | Verification |
|----|------------|----------|--------------|
| SYS-VF-310 | The IC shall display the active media source (BT/USB/Radio/AUX/Stream) from MediaStatus.MediaSource (CAN 0x2C6) | M | Test (run_media_player.py) |
| SYS-VF-311 | The IC shall display the media play state (Stopped/Playing/Paused/FF) from MediaStatus.MediaPlayState | M | Test (run_media_player.py) |
| SYS-VF-312 | The IC shall display the volume level (0..63) from MediaStatus.MediaVolume | M | Test (run_media_player.py) |
| SYS-VF-313 | The IC shall display the track/station ID from MediaStatus.MediaTrackID | S | Test (run_media_player.py) |

### SYS-06c: Warnings Sub-Menu / Round-Robin (VF-320..323)

| ID | Requirement | Priority | Verification |
|----|------------|----------|--------------|
| SYS-VF-320 | The IC shall display a warning banner when WarningPack.WarnActive=1 (CAN 0x2D0) | M | Test (run_warnings.py) |
| SYS-VF-321 | The IC shall colour the warning banner by priority: Info=white, Low=yellow, High=amber, Critical=red | M | Test (run_warnings.py) |
| SYS-VF-322 | The IC shall display the active warning code from WarningPack.WarnCode | S | Test (run_warnings.py) |
| SYS-VF-323 | The IC shall cycle through multiple warnings at 1 Hz using WarnIndex/WarnCount round-robin; blink banner on Critical | M | Test (run_warnings.py) |

### SYS-06d: Trip Computer Sub-Menu (VF-330..333)

| ID | Requirement | Priority | Verification |
|----|------------|----------|--------------|
| SYS-VF-330 | The IC shall display trip distance (km) from TripData.TripDist_m (CAN 0x2DA) | M | Test (run_trip_computer.py) |
| SYS-VF-331 | The IC shall display average speed (km/h) from TripData.AvgSpeed_kph | M | Test (run_trip_computer.py) |
| SYS-VF-332 | The IC shall display fuel economy (L/100km, 1 d.p.) from TripData.FuelEcon_dL100 (factor 0.1) | M | Test (run_trip_computer.py) |
| SYS-VF-333 | The IC shall display elapsed trip time (HH:MM) from TripData.TripTime_s | S | Test (run_trip_computer.py) |

### SYS-06e: Maintenance Sub-Menu (VF-340..342)

| ID | Requirement | Priority | Verification |
|----|------------|----------|--------------|
| SYS-VF-340 | The IC shall display distance until next service (km) from MaintenanceStatus.ServiceDue_km (CAN 0x2E4) | M | Test (run_maintenance.py) |
| SYS-VF-341 | The IC shall display oil life percentage from MaintenanceStatus.OilLife_pct with a progress bar | M | Test (run_maintenance.py) |
| SYS-VF-342 | The IC shall display the next service type from MaintenanceStatus.NextSvcType; highlight URGENT when <1000 km or oil<15% | M | Test (run_maintenance.py) |

### SYS-06f: Safety Pack — Seatbelt / Door / Airbag (VF-350..353)

| ID | Requirement | Priority | Verification |
|----|------------|----------|--------------|
| SYS-VF-350 | The IC shall display a seatbelt warning icon when SafetyPack.SeatbeltDriver=0 (CAN 0x2EE) | M | Test (run_safety_pack.py) |
| SYS-VF-351 | The IC shall display a passenger seatbelt warning icon when SafetyPack.SeatbeltPass=0 | S | Test (run_safety_pack.py) |
| SYS-VF-352 | The IC shall display a door-ajar schematic indicating which door is open (DoorFL/FR/RL/RR/TrunkOpen) | M | Test (run_safety_pack.py) |
| SYS-VF-353 | The IC shall display a red airbag fault telltale when SafetyPack.AirbagFault=1 | M | Test (run_safety_pack.py) |

### SYS-06g: Vehicle Info — Odometer & Compass (VF-360..361)

| ID | Requirement | Priority | Verification |
|----|------------|----------|--------------|
| SYS-VF-360 | The IC shall display the total odometer reading (km) from VehicleInfo.Odometer_km (CAN 0x2F8) in the footer | M | Test (run_vehicle_info.py) |
| SYS-VF-361 | The IC shall display a compass heading and 8-point compass rose (N/NE/E/SE/S/SW/W/NW) from VehicleInfo.Heading_deg | S | Test (run_vehicle_info.py) |

---

## SYS-07: Diagnostic Extension Requirements (VF-400..404)

| ID | Requirement | Priority | Verification |
|----|------------|----------|--------------|
| SYS-DIAG-001 | The QNX ECU shall implement UDS ReadDID for DID 0x0200 (LaneCalibOffset, 1 signed byte), 0x0202 (Odometer, 3 bytes), 0x0203 (TripResetFlag, 1 byte) in extended diagnostic session | M | Test (test_qnx_diag_extended.py, run_diagnostics.py TC-DIAG-001) |
| SYS-DIAG-002 | The QNX ECU shall implement UDS WriteDID for DID 0x0201 (CompassCalibOffset, signed byte −127..+127) and 0x0204 (LaneCalibOffset_cm, signed byte), gated behind SecurityAccess SA level 0x01 | M | Test (test_qnx_diag_extended.py, run_diagnostics.py TC-DIAG-002) |
| SYS-DIAG-003 | The QNX ECU shall implement UDS RoutineControl for routine 0x0101 (CompassCalibration auto), 0x0102 (LaneOffsetCalibration), 0x0103 (TripReset), all requiring extended diagnostic session | M | Test (test_qnx_diag_extended.py, run_diagnostics.py TC-DIAG-003) |
| SYS-DIAG-004 | The QNX ECU shall implement UDS SecurityAccess SA level 0x01 using seed/key (32-bit seed, key = seed XOR 0xA5A5A5A5); WriteDID shall return NRC 0x33 (SecurityAccessDenied) without prior SA unlock | M | Test (test_qnx_diag_extended.py, run_diagnostics.py TC-DIAG-004) |
| SYS-DIAG-005 | The QNX ECU shall support UDS DiagnosticSessionControl transitions: Default (0x01) → Extended (0x03) for calibration access, Extended → Programming (0x02) for firmware update preparation | S | Test (test_qnx_diag_extended.py, run_diagnostics.py TC-DIAG-005) |
