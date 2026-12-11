# Interface Control Document — Cruise Control System

## 1. CAN Bus Definition

- Baud rate: 500 kbps
- Protocol: CAN 2.0B (29-bit IDs supported, all frames use 11-bit IDs)
- Bus: single physical channel, all 5 ECUs connected

## 2. CAN Frames

### Frame: VehicleSpeed (0x0C8)
| Property | Value |
|----------|-------|
| ID | 0x0C8 (200 decimal) |
| DLC | 4 bytes |
| Cycle time | 10 ms |
| Publisher | BodyControl ECU |
| Consumers | CruiseControl, SteeringController, InstrumentCluster |

| Signal | Bit Start | Bit Length | Factor | Offset | Min | Max | Unit |
|--------|-----------|------------|--------|--------|-----|-----|------|
| VehicleSpeed | 0 | 16 | 0.1 | 0 | 0 | 200 | km/h |

### Frame: BrakePedal (0x12C)
| Property | Value |
|----------|-------|
| ID | 0x12C (300 decimal) |
| DLC | 1 byte |
| Cycle time | 10 ms |
| Publisher | BodyControl ECU |
| Consumers | CruiseControl |

| Signal | Bit Start | Length | Values |
|--------|-----------|--------|--------|
| BrakePedal | 0 | 1 | 0=released, 1=pressed |

### Frame: CC_Command (0x064)
| Property | Value |
|----------|-------|
| ID | 0x064 (100 decimal) |
| DLC | 4 bytes |
| Cycle time | 10 ms |
| Publisher | CruiseControl ECU |
| Consumers | SteeringController, InstrumentCluster |

| Signal | Bit Start | Length | Factor | Values / Range |
|--------|-----------|--------|--------|----------------|
| CCActive | 0 | 1 | 1 | 0=inactive, 1=active |
| CC_SetSpeed | 1 | 8 | 1 | 0–200 km/h |
| CC_State | 9 | 4 | 1 | 0=INACTIVE, 1=ACTIVE, 2=OVERRIDE, 3=FAULT, 4=RESUME |
| CC_WarningLevel | 13 | 2 | 1 | 0=none, 1=saturation, 2=speed_error, 3=fault |

### Frame: CC_HMI (0x1F4)
| Property | Value |
|----------|-------|
| ID | 0x1F4 (500 decimal) |
| DLC | 2 bytes |
| Cycle time | 100 ms (event-driven) |
| Publisher | HeadUnit ECU |
| Consumers | CruiseControl |

| Signal | Bit Start | Length | Values |
|--------|-----------|--------|--------|
| CC_HMI_Command | 0 | 4 | 0=NOP, 1=SET, 2=RESUME, 3=CANCEL, 4=ACCEL(+5), 5=DECEL(-5) |
| CC_HMI_SetSpeed | 4 | 8 | 0–255 km/h (0 = use current speed) |

### Frame: ActualSpeed (0x0C9)
| Property | Value |
|----------|-------|
| ID | 0x0C9 (201 decimal) |
| DLC | 4 bytes |
| Cycle time | 10 ms |
| Publisher | SteeringController ECU |
| Consumers | CruiseControl, InstrumentCluster |

| Signal | Bit Start | Length | Factor | Range |
|--------|-----------|--------|--------|-------|
| ActualSpeed | 0 | 16 | 0.1 | 0–200 km/h |

### Frame: IC_Display (0x200)
| Property | Value |
|----------|-------|
| ID | 0x200 (512 decimal) |
| DLC | 4 bytes |
| Cycle time | 20 ms |
| Publisher | CruiseControl ECU |
| Consumers | InstrumentCluster |

| Signal | Bit Start | Length | Factor | Values |
|--------|-----------|--------|--------|--------|
| IC_CC_State | 0 | 4 | 1 | 0–4 (CcState) |
| IC_SetSpeed | 4 | 8 | 1 | 0–255 km/h |
| IC_ActualSpeed | 12 | 8 | 0.5 | 0–127.5 km/h (resolution 0.5) |
| IC_Warning | 20 | 2 | 1 | 0–3 (CcWarn) |

### Frame: TelltaleMask2 (0x232) — VF-016/017/024/026/041/042
| Property | Value |
|----------|-------|
| ID | 0x232 (562 decimal) |
| DLC | 1 byte |
| Cycle time | 50 ms |
| Publisher | BodyControl ECU (or manual test panel) |
| Consumers | InstrumentCluster |

| Signal | Bit Start | Length | Factor | Values |
|--------|-----------|--------|--------|--------|
| ABSFault | 0 | 1 | 1 | 0/1 |
| ESCActive | 1 | 1 | 1 | 0/1 |
| TPMSFault | 2 | 1 | 1 | 0/1 |
| HSAActive | 3 | 1 | 1 | 0/1 |
| RearFog | 4 | 1 | 1 | 0/1 |
| FrontFog | 5 | 1 | 1 | 0/1 |

### Frame: NavExtended (0x23A) — VF-064/065/067
| Property | Value |
|----------|-------|
| ID | 0x23A (570 decimal) |
| DLC | 4 bytes |
| Cycle time | 500 ms |
| Publisher | HeadUnit ECU (bridged from QNX ECU DID 0x0110 in this demo) |
| Consumers | InstrumentCluster |

| Signal | Bit Start | Length | Factor | Values |
|--------|-----------|--------|--------|--------|
| NavMode2 | 0 | 4 | 1 | 0=Straight 1=Left 2=Right 3=Roundabout 4=UTurn 5=Merge |
| SpeedLimit | 4 | 8 | 1 | 0–250 km/h |
| ETASeconds | 12 | 16 | 1 | 0–65535 s |

### Frame: EVStatus (0x244) — VF-103/104/105
| Property | Value |
|----------|-------|
| ID | 0x244 (580 decimal) |
| DLC | 4 bytes |
| Cycle time | 200 ms |
| Publisher | CruiseControl ECU (bridged from QNX ECU DID 0x0111 in this demo) |
| Consumers | InstrumentCluster |

| Signal | Bit Start | Length | Factor | Values |
|--------|-----------|--------|--------|--------|
| ERange_km | 0 | 12 | 1 | 0–4095 km |
| EVReady | 12 | 1 | 1 | 0/1 |
| RegenPower_kW | 13 | 7 | 1, offset -50 | -50–+50 kW |

### Frame: HVACStatus (0x24E) — VF-130/131/132
| Property | Value |
|----------|-------|
| ID | 0x24E (590 decimal) |
| DLC | 2 bytes |
| Cycle time | 500 ms |
| Publisher | HeadUnit ECU (bridged from QNX ECU DID 0x0112 in this demo) |
| Consumers | InstrumentCluster |

| Signal | Bit Start | Length | Factor | Values |
|--------|-----------|--------|--------|--------|
| HvacSetpoint_C | 0 | 8 | 1 | 16–30 degC |
| HvacFanSpeed | 8 | 4 | 1 | 0–7 |
| HvacAcOn | 12 | 1 | 1 | 0/1 |

> These 4 frames were added for the hackathon's "4 new vehicle features" demo (expanded
> tell-tale pack, turn-by-turn nav upgrade, EV/battery status, HVAC). In this demo the
> live values originate from new UDS DIDs on the QNX cruise-control ECU
> (`QNX/ecu/qnx_cruise_ecu.c`) and are bridged onto these CAN frames by
> `10_simulation/qnx_ic_bridge.py`, exactly like the original CC_Command/VehicleSpeed
> signals — see `project_hil_setup`/session notes for that bridging pattern. They can
> equally be driven directly, with no ECU at all, from the manual test panel
> (`ic_test_panel.py`) for isolated HMI testing, or from the CAPL scripts under
> `18_vf_features/`.

## 3. HMI Button Mapping (HeadUnit)

| Button | CC_HMI_Command | Effect |
|--------|---------------|--------|
| CC ON / SET | SET (1) | Activate CC at current speed, or at CC_HMI_SetSpeed if non-zero |
| RESUME | RESUME (2) | Resume from OVERRIDE state at stored set speed |
| CANCEL / CC OFF | CANCEL (3) | Deactivate CC, return to INACTIVE |
| + (Accel) | ACCEL (4) | Increase set speed by 5 km/h |
| − (Decel) | DECEL (5) | Decrease set speed by 5 km/h |

## 4. Test Scenario Timing (simulation script)

| t (s) | Event | HU tick |
|-------|-------|---------|
| 0 | System start, BCM begins ramp-up | — |
| 5 | HMI SET at 80 km/h | 50 |
| 10 | HMI ACCEL → 85 km/h | 100 |
| 12 | HMI DECEL → 80 km/h | 120 |
| 15 | BCM brake event (1 s) → CC OVERRIDE | — |
| 18 | HMI CANCEL → CC INACTIVE | 180 |
