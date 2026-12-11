# Cruise Control System — Architecture Design

## 1. System Context

```
┌──────────────────────────────────────────────────────────────────┐
│                        CAN Bus  500 kbps                         │
│                                                                  │
│  ┌──────────┐  ┌──────────────┐  ┌──────────────┐  ┌────────┐  │
│  │BodyCtrl  │  │CruiseControl │  │SteeringCtrl  │  │HeadUnit│  │
│  │  (BCM)   │  │    (CC)      │  │    (SC)      │  │  (HU)  │  │
│  └────┬─────┘  └──────┬───────┘  └──────┬───────┘  └───┬────┘  │
│       │               │                 │               │       │
│  VehicleSpeed   CC_Command         ActualSpeed     CC_HMI      │
│  BrakePedal     IC_Display                                      │
│                                                                  │
│  ┌──────────────────┐                                           │
│  │ InstrumentCluster│                                           │
│  │      (IC)        │                                           │
│  └──────────────────┘                                           │
└──────────────────────────────────────────────────────────────────┘
```

## 2. Software Architecture Layers (per ECU)

```
┌────────────────────────────────────┐
│   Application Layer (SWC)          │  CruiseControl.c / SteeringController.c / ...
├────────────────────────────────────┤
│   RTE (Runtime Environment)        │  Signal routing via shared CanComBuffer
├────────────────────────────────────┤
│   BSW – Com Stack                  │  Can_Com.c (shared volatile struct)
├────────────────────────────────────┤
│   BSW – OS                         │  FreeRTOS (bare-metal stub for SiL/QEMU)
├────────────────────────────────────┤
│   MCAL / Platform                  │  startup_stm32f4.c, main.c
└────────────────────────────────────┘
```

## 3. Task Scheduling

| Task  | Period | ECUs / Runnables |
|-------|--------|-----------------|
| 10 ms | 100 Hz | BodyControl_Run, SteeringController_Run, CruiseControl_Run |
| 20 ms |  50 Hz | InstrumentCluster_Run |
| 100 ms | 10 Hz | HeadUnit_Run |

## 4. CruiseControl State Machine

```
           ┌──────────┐
     ┌────▶│ INACTIVE │◀──── CANCEL ────────────────────────────┐
     │     └────┬─────┘                                          │
     │          │  SET (speed in [30,200])                       │
     │          ▼                                                 │
     │     ┌──────────┐    brake OR speed < 25    ┌──────────┐  │
  CANCEL   │  ACTIVE  │──────────────────────────▶│ OVERRIDE │  │
     │     └──────────┘                            └────┬─────┘  │
     │          ▲                                        │        │
     │          └──── RESUME (speed >= 30, stored) ─────┘        │
     │                                                            │
     └─────────────────── CANCEL ─────────────────────────────── ┘

   FAULT: entered if any dependent ECU reports a fault (reserved)
```

## 5. PID Controller Design

```
error(t) = setSpeed - vehicleSpeed(t)

u(t) = Kp·e(t) + Ki·∫e(t)dt + Kd·(de/dt)
     = 0.8·e + 0.05·∫e·dt + 0.10·(Δe/Δt)

Anti-windup: integral clamped to [-50, +50]
Saturation warning: |u| > 100 for > 20 consecutive ticks (200 ms)
```

## 6. Vehicle Dynamics Model (SteeringController)

```
Throttle lag (τ=50ms):
  θ_filtered(t) = θ_filtered(t-1) + α·(θ_target - θ_filtered(t-1))
  α = ΔT / (τ + ΔT) = 0.01 / 0.06 ≈ 0.167

Acceleration:
  F    = θ_filtered · 0.01 · M · a_max
  a(t) = F/M - drag·v
  v(t) = v(t-1) + a(t)·ΔT

Parameters: M=1500 kg, drag=0.03, a_max=3 m/s², a_min=-6 m/s²
```

## 7. CAN Signal Encoding

| Frame    | ID    | Signal         | Bits  | Factor | Range       |
|----------|-------|----------------|-------|--------|-------------|
| VehicleSpeed | 0x0C8 | VehicleSpeed | 0..15 | 0.1    | 0–200 km/h |
| BrakePedal   | 0x12C | BrakePedal   | 0..0  | 1      | 0–1        |
| CC_Command   | 0x064 | CCActive      | 0..0  | 1      | 0–1        |
|              |       | CC_SetSpeed   | 1..8  | 1      | 0–200 km/h |
|              |       | CC_State      | 9..12 | 1      | 0–4        |
|              |       | CC_Warning    | 13..14| 1      | 0–3        |
| CC_HMI       | 0x1F4 | CC_HMI_Cmd   | 0..3  | 1      | 0–5        |
|              |       | CC_HMI_Speed  | 4..11 | 1      | 0–255 km/h |
| ActualSpeed  | 0x0C9 | ActualSpeed   | 0..15 | 0.1    | 0–200 km/h |
| IC_Display   | 0x200 | IC_CC_State   | 0..3  | 1      | 0–4        |
|              |       | IC_SetSpeed   | 4..11 | 1      | 0–255 km/h |
|              |       | IC_ActualSpd  | 12..19| 0.5    | 0–200 km/h |
|              |       | IC_Warning    | 20..21| 1      | 0–3        |
