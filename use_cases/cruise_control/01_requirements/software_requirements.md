# Cruise Control System — Software Requirements

## CruiseControl ECU (SWC: CC_Controller)

| ID | Requirement | Derived From |
|----|------------|--------------|
| SW-CC-001 | The CC SWC shall implement a discrete PID controller with Kp=0.8, Ki=0.05, Kd=0.10 | SYS-REQ-007 |
| SW-CC-002 | The CC SWC shall run at 100 Hz (10 ms period) | SYS-REQ-008 |
| SW-CC-003 | The CC SWC shall maintain a state machine: INACTIVE → ACTIVE → OVERRIDE → FAULT | SYS-REQ-001 |
| SW-CC-004 | The CC SWC shall read VehicleSpeed from Com buffer (signal 0x0C8) | SYS-REQ-007 |
| SW-CC-005 | The CC SWC shall read BrakePedal from Com buffer (signal 0x12C) | SYS-REQ-002 |
| SW-CC-006 | The CC SWC shall read CC_HMI command from Com buffer (signal 0x1F4) | SYS-REQ-004 |
| SW-CC-007 | The CC SWC shall write CC_Command to Com buffer (signal 0x064) | SYS-REQ-007 |
| SW-CC-008 | The CC SWC shall write IC_Display (state + set speed) to Com buffer (signal 0x200) | SYS-REQ-006 |
| SW-CC-009 | The PID integral term shall be clamped to [-50, +50] to prevent wind-up | SW-CC-001 |
| SW-CC-010 | The CC SWC shall set CC_WarningLevel=1 if PID output saturates >200 ms continuously | SYS-REQ-010 |
| SW-CC-012 | The CC SWC shall move ACTIVE to OVERRIDE within one 10 ms cycle when VehicleSpeed falls below 25 km/h (CC_SPEED_DEACT_KMH); exactly 25 km/h shall not deactivate | SYS-REQ-003 |
| SW-CC-013 | The CC SWC shall return OVERRIDE to ACTIVE on the RESUME command with the previously set speed, if VehicleSpeed is within 30..200 km/h and no fault is present | SYS-REQ-005 |
| SW-CC-014 | The CC SWC shall enter FAULT within one 10 ms cycle while the ABSFault signal of the body/brake ECU is set, shall refuse SET and RESUME in that cycle and while faulted, and shall return to INACTIVE (not ACTIVE) when the fault clears | SYS-REQ-009 |

## SteeringController ECU (SWC: Steering_Actuator)

| ID | Requirement | Derived From |
|----|------------|--------------|
| SW-SC-001 | The Steering SWC shall read CC_Command from Com buffer | SYS-REQ-007 |
| SW-SC-002 | The Steering SWC shall apply a first-order lag (τ=50 ms) to the throttle setpoint | SYS-REQ-007 |
| SW-SC-003 | The Steering SWC shall publish ActualSpeed to Com buffer every 10 ms | SYS-REQ-007 |
| SW-SC-004 | The Steering SWC shall simulate vehicle dynamics: a(t) = (throttle - drag) / mass | SYS-REQ-007 |
| SW-SC-005 | The Steering SWC shall read VehicleSpeed as seed for initial speed | SYS-REQ-007 |

## InstrumentCluster ECU (SWC: IC_Renderer)

| ID | Requirement | Derived From |
|----|------------|--------------|
| SW-IC-001 | The IC SWC shall read IC_Display from Com buffer every 20 ms | SYS-REQ-006 |
| SW-IC-002 | The IC SWC shall read ActualSpeed from Com buffer every 20 ms | SYS-REQ-006 |
| SW-IC-003 | The IC SWC shall render CC state (INACTIVE/ACTIVE/OVERRIDE/FAULT) to semihosting output | SYS-REQ-006 |
| SW-IC-004 | The IC SWC shall render set speed and actual speed numerically | SYS-REQ-006 |
| SW-IC-005 | The IC SWC shall write a structured display frame to UART (ASCII art) | SYS-REQ-006 |

## HeadUnit ECU (SWC: HU_CC_Interface)

| ID | Requirement | Derived From |
|----|------------|--------------|
| SW-HU-001 | The HU SWC shall publish CC_HMI command on button press events | SYS-REQ-004 |
| SW-HU-002 | The HU SWC shall implement SET, RESUME, CANCEL, ACCEL (+5), DECEL (-5) commands | SYS-REQ-004 |
| SW-HU-003 | The HU SWC shall read a command script from a register/memory buffer | SYS-REQ-004 |

## BodyControl ECU (SWC: BCM_Sensors)

| ID | Requirement | Derived From |
|----|------------|--------------|
| SW-BCM-001 | The BCM SWC shall publish VehicleSpeed every 10 ms | SYS-REQ-001 |
| SW-BCM-002 | The BCM SWC shall publish BrakePedal state every 10 ms | SYS-REQ-002 |
| SW-BCM-003 | The BCM SWC shall simulate a ramp-up scenario: 0→80 km/h over 8 seconds | SYS-REQ-001 |
| SW-BCM-004 | The BCM SWC shall simulate a brake event at t=15 s | SYS-REQ-002 |
| SW-BCM-005 | The BCM SWC shall publish TelltaleMask2 (CAN 0x232, DLC 1) at 50 ms cycle | SYS-VF-016/017/024/026/041/042 |
| SW-BCM-006 | The BCM SWC shall publish IC_Extended (CAN 0x231, DLC 4) with EngineRPM/GearPos/TelltalesMask at 10 ms | SYS-VF-200/201/202 |

## HeadUnit ECU (SWC: HU_CC_Interface) — extended

| ID | Requirement | Derived From |
|----|------------|--------------|
| SW-HU-004 | The HU SWC shall publish NavExtended (CAN 0x23A, DLC 5) with NavMode2/SpeedLimit/ETASeconds/NavDistance_m at 500 ms | SYS-VF-064/065/067/068 |
| SW-HU-005 | The HU SWC shall publish HVACStatus (CAN 0x24E, DLC 3) with HvacSetpoint_C/HvacFanSpeed/HvacAcOn/AmbientTemp_C at 500 ms | SYS-VF-130/131/132/133 |

## CruiseControl ECU (SWC: CC_Controller) — extended

| ID | Requirement | Derived From |
|----|------------|--------------|
| SW-CC-011 | The CC SWC shall publish EVStatus (CAN 0x244, DLC 4) with ERange_km/EVReady/RegenPower_kW at 200 ms | SYS-VF-103/104/105 |

## InstrumentCluster ECU (SWC: IC_Renderer) — vehicle functions

| ID | Requirement | Derived From |
|----|------------|--------------|
| SW-IC-006 | The IC SWC shall decode TelltaleMask2 (CAN 0x232) and render 6 new telltale icons per zone assignment | SYS-VF-016/017/024/026/041/042 |
| SW-IC-007 | The IC SWC shall decode NavExtended (CAN 0x23A) and render nav mode arrow, speed-limit badge, ETA, and distance-to-manoeuvre | SYS-VF-064/065/067/068 |
| SW-IC-008 | The IC SWC shall decode EVStatus (CAN 0x244) and render EV range bar, regen kW value, and EV-ready indicator | SYS-VF-103/104/105 |
| SW-IC-009 | The IC SWC shall decode HVACStatus (CAN 0x24E) and render HVAC setpoint, fan level, A/C state, and ambient temperature | SYS-VF-130/131/132/133 |
| SW-IC-010 | The IC SWC shall render PRNDL at all times after power-up; active gear at full opacity, inactive at ≤30% | SYS-VF-200/201/202 |
| SW-IC-011 | The IC SWC shall implement a 20 Hz render loop (50 ms period) on both QEMU SIL and /dev/fb0 HIL targets | SYS-REQ-008 |

## openSDV Host Platform

| ID | Requirement | Derived From |
|----|------------|--------------|
| SW-OS-001 | The openSDV MCP server shall register ≥8 QNX-specific tools: qnx_ecu_status, qnx_send_uds, qnx_read_speed, qnx_read_cc_state, qnx_set_cc_target, qnx_enable_cc, qnx_someip_snapshot, qnx_run_scenario | SYS-AI-003 |
| SW-OS-002 | The openSDV DiagLib shall support test cases with named steps, assertions, timing, and HTML report generation | SYS-AI-002 |
| SW-OS-003 | The openSDV VSS gateway shall map COVESA VSS 4.0 paths (Vehicle.Speed, Vehicle.ADAS.CruiseControl.*) to UDS DID addresses | SYS-AI-004 |
| SW-OS-004 | The openSDV security scanner shall run ≥6 UDS security tests covering STRIDE threat categories and generate a TARA HTML report | SYS-AI-005 |
| SW-OS-005 | The openSDV ARXML extractor shall parse AUTOSAR R4.x ARXML, derive SOME/IP service IDs, and publish live ECU signals under those IDs | SYS-AI-006 |
| SW-OS-006 | The openSDV DiagLib shall open a DoIP (ISO 13400-2) connection to the QNX ECU, perform routing activation, and read DIDs 0x0101 (VehicleSpeed) and 0x0102 (CC state) with UDS 0x22 | SYS-AI-001 |

## BodyControl ECU (SWC: BCM_Sensors) — Sub-Menu Extensions

| ID | Requirement | Derived From |
|----|------------|--------------|
| SW-BCM-007 | The BCM SWC shall publish SafetyPack (CAN 0x2EE, DLC 2) with SeatbeltDriver/Pass, DoorFL/FR/RL/RR, TrunkOpen, AirbagFault at 100 ms | SYS-VF-350/351/352/353 |
| SW-BCM-008 | The BCM SWC shall publish VehicleInfo (CAN 0x2F8, DLC 4) with Odometer_km and Heading_deg at 1000 ms; Odometer_km shall be monotonically increasing | SYS-VF-360/361 |
| SW-BCM-009 | The BCM SWC shall publish LaneStatus (CAN 0x2BC, DLC 3) with LDW_Left/Right, LKA_Active/Override, LaneOffset_cm, LaneConf_pct at 100 ms | SYS-VF-300/301/302/303 |
| SW-BCM-010 | The BCM SWC shall publish TripData (CAN 0x2DA, DLC 8) accumulating TripDist_m, AvgSpeed_kph, FuelEcon_dL100, TripTime_s at 100 ms; reset on UDS RoutineControl 0x0103 | SYS-VF-330/331/332/333 |

## HeadUnit ECU (SWC: HU_CC_Interface) — Sub-Menu Extensions

| ID | Requirement | Derived From |
|----|------------|--------------|
| SW-HU-006 | The HU SWC shall publish MediaStatus (CAN 0x2C6, DLC 4) with MediaSource, MediaPlayState, MediaVolume, MediaTrackID at 100 ms | SYS-VF-310/311/312/313 |
| SW-HU-007 | The HU SWC shall publish MaintenanceStatus (CAN 0x2E4, DLC 4) with ServiceDue_km, OilLife_pct, NextSvcType at 100 ms | SYS-VF-340/341/342 |
| SW-HU-008 | The HU SWC shall publish WarningPack (CAN 0x2D0, DLC 4) at 100 ms, supporting up to 15 concurrent warnings; WarnIndex shall advance at 1 Hz round-robin; WarnBlink shall be set when WarnPriority=3 (Critical) | SYS-VF-320/321/322/323 |

## InstrumentCluster ECU (SWC: IC_Renderer) — Sub-Menu Render

| ID | Requirement | Derived From |
|----|------------|--------------|
| SW-IC-012 | The IC SWC shall decode LaneStatus (CAN 0x2BC) and render LDW left/right arrows, an LKA-active band, and a lateral offset indicator | SYS-VF-300/301/302/303 |
| SW-IC-013 | The IC SWC shall decode MediaStatus (CAN 0x2C6) and render source icon, play-state indicator, volume bar, and track ID | SYS-VF-310/311/312/313 |
| SW-IC-014 | The IC SWC shall decode WarningPack (CAN 0x2D0) and render a priority-coloured warning banner; blink at 2 Hz on Critical priority | SYS-VF-320/321/322/323 |
| SW-IC-015 | The IC SWC shall decode TripData (CAN 0x2DA) and render a trip sub-menu: distance (km), average speed (km/h), fuel economy (L/100km), elapsed time (HH:MM) | SYS-VF-330/331/332/333 |
| SW-IC-016 | The IC SWC shall decode MaintenanceStatus (CAN 0x2E4) and render a maintenance sub-menu with oil life bar, service due countdown, and URGENT highlight | SYS-VF-340/341/342 |
| SW-IC-017 | The IC SWC shall decode SafetyPack (CAN 0x2EE) and render seatbelt warning icons, a door-ajar 5-door schematic, and a red airbag fault telltale | SYS-VF-350/351/352/353 |
| SW-IC-018 | The IC SWC shall decode VehicleInfo (CAN 0x2F8) and render the odometer in the cluster footer and a compass rose widget with 8-point heading | SYS-VF-360/361 |

## Diagnostic Extension (QNX ECU)

| ID | Requirement | Derived From |
|----|------------|--------------|
| SW-DIAG-001 | The QNX ECU shall implement UDS Service 0x22 (ReadDID) for DIDs 0x0200 (LaneCalibOffset sint8), 0x0202 (Odometer uint24), 0x0203 (TripResetFlag uint8) in extended session | SYS-DIAG-001 |
| SW-DIAG-002 | The QNX ECU shall implement UDS Service 0x2E (WriteDID) for DIDs 0x0201 (CompassCalibOffset sint8) and 0x0204 (LaneCalibOffset_cm sint8); both shall return NRC 0x33 without prior SA 0x01 unlock | SYS-DIAG-002 |
| SW-DIAG-003 | The QNX ECU shall implement UDS Service 0x31 (RoutineControl) for routines 0x0101 (CompassCalAuto), 0x0102 (LaneOffsetCal), 0x0103 (TripReset); all require extended session | SYS-DIAG-003 |
| SW-DIAG-004 | The QNX ECU shall implement UDS SecurityAccess SA level 0x01 (seed request only outside the default session, NRC 0x22 otherwise) with a 32-bit seed and key = requestedSeed XOR 0xA5A5A5A5; a wrong key returns NRC 0x35; unlock grants WriteDID access until the session ends (RoutineControl needs only the extended session, SW-DIAG-003) | SYS-DIAG-004 |
| SW-DIAG-005 | The QNX ECU shall support DiagnosticSessionControl transitions Default(0x01)→Extended(0x03) for calibration, and Extended→Programming(0x02) for firmware update prep; session timeout = 5 s without activity | SYS-DIAG-005 |
