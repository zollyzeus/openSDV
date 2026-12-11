# Digital Instrument Cluster — HMI Requirements Specification
**Reference basis:** Audi Virtual Cockpit Plus (Q8 e-tron) · Maserati Grecale · BMW Live Cockpit Professional  
**Derivation method:** OEM owner documentation + ISO 2575:2021 color rules  
**Target:** openSDV ic_display firmware, 1920×720 px, ARM Cortex-A15 / Sabre Lite

---

## 0. OEM Survey Summary

| OEM | Model | Screen | Extractability | Best asset |
|-----|-------|--------|----------------|------------|
| **Audi** | Q8 e-tron Virtual Cockpit Plus | 12.3" TFT 1920×720 60 Hz | ★★★★☆ | Zone layout, resolution, view-switching model |
| **Maserati** | Grecale / GranTurismo | 12.3" TFT | ★★★★☆ | Named display modes (Classic/Evolved/Relaxed/Corsa), widget menu |
| **BMW** | Live Cockpit Professional | 12.3" | ★★★☆☆ | Warning catalog with color + urgency, CBS service system |
| **Ferrari** | Roma / SF90 Stradale | 16" curved | ★★☆☆☆ | Styling intent only; no public HMI detail |

**Chosen reference combination:** Audi (layout) + Maserati (modes) + BMW (warning catalog) + ISO 2575:2021 (colors).  
Ferrari is treated as styling aspiration (rev-counter prominence, clean dark background, red accent).

---

## 1. Screen Architecture

### 1.1 Physical specification
| Property | Value |
|----------|-------|
| Diagonal | 12.3 inch |
| Resolution | 1920 × 720 pixels |
| Colour depth | 24 bpp XRGB8888 |
| Refresh rate | 60 Hz (Audi confirmed) |
| Luminance | Auto-dimming (day/night) |
| Coordinate origin | Top-left (0,0) |

### 1.2 Fixed zones (all display modes)

```
╔══════════════════════════════════════════════════════════════╗
║  LEFT POD (480 px)  │   CENTER BAND (960 px)  │  RIGHT POD  ║ ← 720 px tall
║  primary gauges     │   telltales / nav / info │  secondary  ║
║                     │                          │  gauges     ║
║─────────────────────┼──────────────────────────┼─────────────║
║  STATUS BAR (full width, 30 px, bottom)                      ║
╚══════════════════════════════════════════════════════════════╝
```

| Zone | X | Y | W | H | Z-order |
|------|---|---|---|---|---------|
| Left pod | 0 | 0 | 480 | 690 | 1 |
| Center band | 480 | 0 | 960 | 690 | 1 |
| Right pod | 1440 | 0 | 480 | 690 | 1 |
| Status bar | 0 | 690 | 1920 | 30 | 2 |
| Warning strip | 480 | 660 | 960 | 30 | 3 |
| Alert overlay | 480 | 300 | 960 | 120 | 10 (modal) |

### 1.3 Status bar (always visible, bottom 30 px)
Fixed left-to-right order:
1. Outside temperature (°C) — left anchor x=20
2. Clock HH:MM 24h — center
3. Odometer (km) — right of center
4. Active telltale mini-icons strip — right anchor

---

## 2. Display Modes

Maserati Grecale defines four named configurations; mapped to openSDV themes:

| Mode ID | Maserati name | Description | Gauge style | Background |
|---------|--------------|-------------|-------------|------------|
| 0 | **Classic** | Traditional analog-look dials, all pods visible | Large circular gauges, fine graduation marks | Dark charcoal `#1A1A1A` |
| 1 | **Evolved** | Sporty with graphic arc bars, digital numerics | Arc + numeric hybrid | Deep black `#0D0D0D`, red accents |
| 2 | **Relaxed** | Minimal / eco, simplified info, muted colors | Thin-arc minimal | Soft dark blue `#121820` |
| 3 | **Corsa** | Track-focused, rev counter dominant, lap timer | Full-screen tach, bar speed | Black `#000000`, white digits, red redline |

**Switching:** View button on steering wheel cycles Classic→Evolved→Relaxed (→Corsa when equipped).  
**Auto-activation:** Corsa mode activates automatically in Sport/Track drive mode.

### 2.1 Sub-views within each mode (Audi model)
Each mode supports two sub-views selectable by a secondary steering-wheel button:

| Sub-view | Left pod | Center | Right pod |
|----------|----------|--------|-----------|
| **Drive** | Speed (large) + range/fuel | Telltales row + ADAS overlay | Tach (large) + gear |
| **Infotainment** | Speed (small arc) | Full map OR media player OR trip | Tach (small arc) |

---

## 3. Zone Content Specifications

### 3.1 Left Pod — Primary Cluster

#### Speed display (primary)
| Property | Value |
|----------|-------|
| Data | Vehicle speed (km/h or mph, unit configurable) |
| Range | 0–299 km/h |
| Display | Drive mode: large circular dial 320 px diameter, center at (240,340). Infotainment mode: arc 160 px. |
| Numeral | Digital readout inside dial, font size 96 pt (Drive) / 48 pt (Infotainment) |
| Color | White digits on dark. Speed > speed limit: amber digit flash at 2 Hz |
| Decimal | None (integer km/h) |
| Update rate | Every render frame (60 Hz), smoothed ±2 km/h per frame max |

#### Gear / PRND indicator
| Property | Value |
|----------|-------|
| Data | GearPos: P=0, R=1, N=2, D=3, D1–D8=4–11 |
| Display | Below speed numeral, 36 pt, selected gear highlighted green; others muted |
| Active gear | White, weight bold |
| P/N | Gray (no torque) |
| R | Amber |

#### Fuel / Energy gauge
| Property | Value |
|----------|-------|
| ICE | Fuel level 0–100 %, arc gauge bottom-left of pod. Low warning < 15 % (amber), critical < 7 % (red flash) |
| EV | Battery SOC 0–100 %. Additional: EV range (km), regen power arc (green, −50..0 kW) |
| Range remaining | Numeric below gauge: "242 km" |
| Charging | When plugged: animated fill with charging bolt, kW rate shown |

#### RPM / Power meter (secondary in left pod, Drive mode)
Not shown in left pod — RPM lives in right pod. EV models substitute a power meter (−100..+300 kW arc).

---

### 3.2 Right Pod — Secondary Cluster

#### Tachometer (ICE) / Power meter (EV)
| Property | Value |
|----------|-------|
| ICE range | 0–8000 RPM (Corsa: 0–9000 RPM) |
| Redline | Configurable; default 6500 RPM. Redline zone: red fill from redline to max |
| Needle | Classic/Relaxed: smooth analog needle. Evolved: arc bar. Corsa: thick bar + numeral |
| EV power | −100 kW (max regen) to +300 kW (max power) |
| Color | Green arc for regen zone (negative power) |

#### Engine/battery temperature
| Property | Value |
|----------|-------|
| Data | Coolant temp 40–130 °C |
| Display | Small arc bottom-right of tach, 80 px. Normal: blue→white gradient. Overheat (>105 °C): red |
| EV | Battery temp (10–50 °C) substitutes coolant |

#### ADAS lane assist indicator (right pod lower)
Shown when LKA or LDW active: left/right lane line icons, offset indicator bar, confidence pct.

---

### 3.3 Center Band — Multi-function

The center band hosts one of the following content blocks, selectable per sub-view:

#### 3.3.1 Telltale strip (default Drive sub-view)
Single horizontal row at y≈320, 40 px per icon, ISO 2575:2021 symbols.  
Maximum 16 icons displayed simultaneously (overflow: priority-sorted, highest leftmost).  
Icon layout: 8 icons left-of-center + 8 icons right-of-center; gap at center for speed-limit badge.

#### 3.3.2 Navigation overlay
| Element | Position | Description |
|---------|----------|-------------|
| Turn arrow | Center-left (x=580, y=200) | 100×100 px directional arrow; left/right/U-turn/straight |
| Distance to turn | Below arrow (x=580, y=310) | "In 350 m" or "350 m", font 32 pt |
| Street name | Below distance (x=580, y=350) | Current road name, 24 pt, truncated at 24 chars |
| Speed limit badge | Center (x=960, y=200) | ISO circular sign: white fill, red ring 80 px. Inner numeral 36 pt black |
| ETA | Right (x=1300, y=200) | "ETA 14:32" + remaining time "12 min", 24 pt |
| NavMode icons | 0=none, 1=straight, 2=turn-left, 3=turn-right, 4=U-turn, 5=ramp, 6=roundabout, 7=arrive |

#### 3.3.3 Media player sub-menu
Triggered when MediaPlayState > 0 (not always-on).

| Element | Description |
|---------|-------------|
| Source icon | Radio/BT/USB/Streaming (20×20 px) top-left of card |
| Track/station name | 32 pt, max 24 chars, truncated with ellipsis |
| Artist / frequency | 24 pt muted, below track |
| Playback state | PLAY / PAUSE / FF / REW icon |
| Volume bar | Thin 4 px green progress bar, 0–100 % width |
| Album art | 80×80 px thumbnail (when available) |
| Previous / Next | Steering-wheel source; no on-screen buttons |

MediaSource values: 0=FM, 1=AM, 2=Bluetooth, 3=USB, 4=Streaming  
MediaPlayState values: 0=Stop (hide), 1=Play, 2=Pause, 3=FF, 4=RW

#### 3.3.4 Trip computer
| Field | Unit | Range | Display |
|-------|------|-------|---------|
| Trip distance | km | 0–99999 | 36 pt white |
| Average speed | km/h | 0–250 | 28 pt |
| Fuel/energy economy | L/100km or kWh/100km | 0–30 | 28 pt |
| Trip time | h:mm | 0–99:59 | 28 pt |
| Since last reset button | — | — | Small soft-key hint text |

#### 3.3.5 HVAC / Climate display
| Field | Unit | Range |
|-------|------|-------|
| Driver setpoint | °C | 16.0–30.0 (0.5 step) |
| Fan speed | 1–8 | Graphical fan icon with speed bars |
| A/C on | Boolean | Snowflake icon green when on |
| Ambient outside temp | °C | −40..+60 | Small top-right of card |
| Rear defrost | Boolean | Icon |
| Seat heat driver | 0–3 | Icon with level dots |

#### 3.3.6 EV / Energy display
| Field | Unit | Range |
|-------|------|-------|
| EV range remaining | km | 0–600 |
| Battery SOC | % | 0–100 |
| Regen power | kW | −100..0 (green) |
| Drive power | kW | 0..+300 |
| Energy flow diagram | qualitative | Motor / battery / regen arrows |
| EVReady | Boolean | "READY" green badge when driveable |

#### 3.3.7 Warnings sub-menu (round-robin)
When WarnActive=1:
| Element | Description |
|---------|-------------|
| Category badge | 8 categories: ADAS, POWERTRAIN, CHASSIS, BODY, EV, SAFETY, COMFORT, DIAG |
| Warning code | "WARN 042" — 3-digit code |
| Priority color | Priority 0=info (blue), 1=caution (amber), 2=warning (amber flash), 3=critical (red flash) |
| Count indicator | "2 / 3" if multiple warnings queued |
| Acknowledge hint | "Press OK to acknowledge" for AckReq=1 warnings |
| Blink behavior | WarnBlink=1: entire text field flashes at 2 Hz |

---

## 4. Warning & Telltale Catalog (ISO 2575:2021 + OEM)

### 4.1 Color rules (ISO 2575:2021)
| Color | Hex | Meaning | Action |
|-------|-----|---------|--------|
| **Red** | `#FF2020` | Danger / stop immediately | Pull over, shutdown |
| **Amber** | `#FFA500` | Caution / act soon | Service required |
| **Green** | `#00C040` | System active / normal | Informational |
| **Blue** | `#4080FF` | Information / headlamp state | No action |
| **White** | `#FFFFFF` | Informational | No action |

### 4.2 Telltale catalog

#### RED — stop immediately
| ID | ISO symbol name | Trigger condition | Chime |
|----|----------------|-------------------|-------|
| `TT_OIL_PRESS` | Oil pressure low | oil_pressure < threshold | 3× urgent beep |
| `TT_COOLANT_TEMP` | Coolant temperature high | coolant_temp > 115 °C | 3× urgent beep |
| `TT_BATTERY` | Battery / charging fault | charging_fault = 1 | 2× beep |
| `TT_BRAKE` | Brake system fault | brake_fault = 1 | 3× urgent beep |
| `TT_AIRBAG` | Airbag / SRS fault | airbag_fault = 1 | Single chime |
| `TT_SEATBELT_DRV` | Driver seatbelt | sbelt_driver = 0 AND speed > 5 km/h | Repeating chime 1 Hz while buckled-out |
| `TT_SEATBELT_PASS` | Passenger seatbelt | sbelt_pass = 0 AND speed > 5 km/h | Repeating chime 1 Hz |
| `TT_DOOR_OPEN` | Door ajar | any door open AND speed > 5 km/h | Single chime on state change |
| `TT_TRUNK` | Trunk open | trunk_open = 1 AND speed > 5 km/h | Single chime |

#### AMBER — act soon
| ID | ISO symbol name | Trigger condition | Chime |
|----|----------------|-------------------|-------|
| `TT_ABS` | ABS fault | abs_fault = 1 | Single chime |
| `TT_ESC_OFF` | ESC/DSC fault or off | esc_active override | None (status) |
| `TT_ESC_ACTIVE` | ESC/DSC intervening | esc_intervening = 1 | None |
| `TT_TPMS` | Tire pressure warning | tpms_fault = 1 | Single chime |
| `TT_MIL` | Check engine / MIL | dtc_active = 1 (steady); flashing=active misfire | Single chime |
| `TT_SERVICE` | Service due | svc_due_km < 500 OR oil_life < 15% | None |
| `TT_FUEL_LOW` | Fuel / charge low | fuel_level < 15 % OR ev_range < 30 km | Single chime |
| `TT_POWER_STEER` | Electric steering fault | eps_fault = 1 | Single chime |
| `TT_HSA` | Hill start assist active | hsa_active = 1 | None |
| `TT_REAR_FOG` | Rear fog lamp on | rear_fog = 1 | None |

#### GREEN — system active
| ID | ISO symbol name | Trigger |
|----|----------------|---------|
| `TT_LKA` | Lane keeping active | lka_active = 1 |
| `TT_ACC` | Adaptive cruise active | cc_state ∈ {1,2,3} |
| `TT_LEFT_TURN` | Left turn signal | left_turn = 1 (flash 2 Hz) |
| `TT_RIGHT_TURN` | Right turn signal | right_turn = 1 (flash 2 Hz) |
| `TT_EV_READY` | EV ready / electric mode | ev_ready = 1 |
| `TT_FRONT_FOG` | Front fog lamp | front_fog = 1 |

#### BLUE — info
| ID | ISO symbol name | Trigger |
|----|----------------|---------|
| `TT_HIGH_BEAM` | Main beam (high beam) | high_beam = 1 |
| `TT_HBA` | High beam assistant | hba_active = 1 |
| `TT_EV_CHARGING` | Charging | charging = 1 (EV) |

---

## 5. Drive Mode Integration

Drive modes change the IC layout automatically:

| Drive mode | IC theme | Gauge color | Redline color | Background |
|-----------|----------|-------------|---------------|------------|
| COMFORT | Classic | White/blue | Red | Charcoal |
| SPORT | Evolved | White/red | Red (earlier trigger) | Black |
| SPORT+ | Evolved | White/red | Red (earlier trigger +200 RPM) | Black |
| ECO | Relaxed | White/green | — (EV: power meter replaces tach) | Dark blue |
| TRACK / CORSA | Corsa | White | Red, animated | Black |
| INDIVIDUAL | User configured | — | — | — |

---

## 6. Audio Specification

### 6.1 Chime priority levels
| Level | Trigger type | Pattern | Frequency | Duration |
|-------|-------------|---------|-----------|---------|
| 0 — Info | Nav instruction, media change | Soft single tone | 880 Hz | 200 ms |
| 1 — Caution | Amber telltale onset, speed limit exceeded | Double tone | 1046 Hz, 1175 Hz | 150 ms + 150 ms |
| 2 — Warning | Red telltale onset, door open moving | Triple rapid beep | 1319 Hz × 3 | 100 ms on, 100 ms off |
| 3 — Critical | Airbag, oil pressure, brake fault | Continuous alarm until ack | 1319 Hz, pulsed 4 Hz | Until driver ack |

### 6.2 Per-system audio mapping
| System | Chime level | Additional behavior |
|--------|-------------|---------------------|
| Seatbelt unfastened + speed > 5 km/h | Level 2 repeating | Chime every 10 s until fastened or speed < 5 km/h |
| Door ajar + speed > 5 km/h | Level 1 single | Repeats every 30 s |
| Speed limit exceeded (>10 km/h over) | Level 1 | Only in Speed Limit Assist active mode |
| Navigation turn instruction | Level 0 | 300 m before, 100 m before, at turn |
| Fuel/range low first occurrence | Level 1 | Single, then no repeat for 10 min |
| Critical fault (oil, coolant, brake) | Level 3 | Cannot be muted, displayed in alert overlay |
| EV ready / not ready state change | Level 0 | Transition tone only |
| Reverse engaged | Level 0 | Single soft beep |
| Park brake released with door open | Level 1 | Safety reminder |

---

## 7. ADAS Display Requirements

### 7.1 Lane departure warning / LKA
| State | LDW_Left / LDW_Right | Display |
|-------|---------------------|---------|
| Inactive | 0 / 0 | No indicator |
| Detecting (confident) | — | Lane lines shown in green (LKA) |
| Departure left | 1 / 0 | Left lane line flashes amber |
| Departure right | 0 / 1 | Right lane line flashes amber |
| LKA correcting | lka_active=1 | Lane lines green, steering icon shows |
| LKA override | lka_override=1 | Lines dim white, "DRIVER OVERRIDE" caption |
| Lane offset | lane_offset_cm | Offset bar: center = 0, left negative (amber), right positive (amber) |
| Confidence | lane_conf_pct < 60 | Lines shown dashed instead of solid |

### 7.2 Adaptive Cruise Control
| CC state | Display |
|---------|---------|
| 0 = Off | No ACC indicator |
| 1 = Active | Green ACC telltale, set speed shown adjacent to speedometer |
| 2 = Braking | ACC indicator turns amber, brake intervention arc animation |
| 3 = Standstill hold | ACC indicator with pause symbol |
| Set speed | Shown as ghost arc on speedometer dial at set speed value |

### 7.3 Speed limit recognition
| Condition | Display |
|-----------|---------|
| SpeedLimit = 0 | Badge hidden |
| SpeedLimit > 0 | ISO circular badge: white fill, red ring, black numeral |
| Vehicle speed > SpeedLimit + 10 km/h | Badge gains amber fill, speed digit pulses amber |
| Vehicle speed > SpeedLimit + 20 km/h | Badge red fill, chime Level 1 |

---

## 8. Navigation Display Requirements

| NavMode | Arrow icon | Description |
|---------|-----------|-------------|
| 0 | — | No nav, hide all nav elements |
| 1 | ↑ | Continue straight |
| 2 | ↰ | Turn left |
| 3 | ↱ | Turn right |
| 4 | ↩ | U-turn |
| 5 | ↗ | Take ramp/exit |
| 6 | ⟳ | Roundabout (exit count shown) |
| 7 | ⬛ | Destination reached |
| 15 | — | Navigation active, no current instruction |

**Distance format:**
- > 1000 m: show as "1.2 km"
- 100–999 m: "350 m"
- < 100 m: "50 m" (amber color, chime Level 0)
- 0 m: "Now →" (at turn)

**ETA format:** "ETA 14:32 (12 min)" — disappears when NavMode = 0

---

## 9. Trip Computer Requirements

Displayed in center band Infotainment sub-view, or as right-pod secondary (Relaxed mode):

| Field | CAN signal | Unit | Format | Range |
|-------|-----------|------|--------|-------|
| Trip distance | TripDist_m | km | "42.0 km" (÷1000) | 0–99999 km |
| Average speed | AvgSpeed_kph | km/h | "85 km/h" | 0–250 |
| Fuel economy | FuelEcon_dL100 | L/100km | "7.2 L/100" | 0–30.0 |
| EV economy | — | kWh/100km | "15.4 kWh" | 0–50.0 |
| Trip time | TripTime_s | h:mm | "0:29" | 0–99:59 |
| Maintenance | ServiceDue_km | km | "4,800 km to service" | 0–50000 |
| Oil life | OilLife_pct | % | Oil life bar + "62%" | 0–100 |

**Reset:** Trip reset via steering wheel OK + hold 3 s. Resets TripDist, AvgSpeed, FuelEcon, TripTime.

---

## 10. Safety Pack Display

Triggered when any safety signal active (door, seatbelt, airbag):

### 10.1 Door ajar indicators
Top-down vehicle schematic (120×80 px), doors shown as open/closed:
- Door FL (front-left), FR, RL (rear-left), RR, Trunk
- Open door: amber outline + gap indicator
- Display persists until all doors closed + 3 s fade-out

### 10.2 Seatbelt indicators
- Driver unbuckled: `TT_SEATBELT_DRV` red + chime (see §6.2)
- Passenger unbuckled at speed: `TT_SEATBELT_PASS` red + chime
- Rear occupant detection (when equipped): rear seat icons

### 10.3 Airbag fault
- `TT_AIRBAG` red permanently lit
- Alert overlay shows: "AIRBAG FAULT — HAVE SYSTEM CHECKED IMMEDIATELY"
- Chime Level 2 on fault onset

---

## 11. Diagnostics Display

### 11.1 DTC / Check Engine
- MIL (TT_MIL): amber when stored fault present, flashing amber = active misfire (reduce speed)
- DTC code shown in warning sub-menu: "P0300 — ENGINE MISFIRE"
- Up to 10 DTCs queued in round-robin

### 11.2 Service / CBS (Condition-Based Service, BMW model)
| CBS item | Signal | Display |
|---------|--------|---------|
| Oil service | OilLife_pct < 20 % | "OIL SERVICE — 4,800 km" |
| Brake fluid | — | "BRAKE FLUID — 2 YR" |
| General inspection | ServiceDue_km < 1000 | "INSPECTION DUE — 500 km" |
| Microfilter | — | "CABIN FILTER — 15,000 km" |

CBS items shown in yellow (non-urgent) in warning sub-menu at power-on and when < threshold.

### 11.3 Real-time sensor values (service mode)
Accessible via diagnostic menu (not shown during normal drive):
- Coolant temp (°C), oil temp (°C), battery voltage (V), alternator output (V)
- Vehicle speed source (ABS wheel sensors), throttle position (%), brake pressure (bar)
- CAN bus status (active message count, error frames)

---

## 12. Animation & Transition Specification

| Transition | Type | Duration | Easing |
|-----------|------|----------|--------|
| Mode switch (Classic↔Evolved etc.) | Cross-dissolve all zones | 400 ms | Ease-in-out |
| Sub-view switch (Drive↔Infotainment) | Horizontal slide | 300 ms | Ease-out |
| Telltale onset | Fade-in from 0% | 200 ms | Linear |
| Warning strip appearance | Fade-in + slight upward translate | 250 ms | Ease-out |
| Gauge needle at startup | Sweep 0→max→operating | 2000 ms | Ease-in-out (Ferrari "needle sweep" startup ritual) |
| Speed limit badge appear/disappear | Scale from 0.5 + fade | 150 ms | Ease-out |
| RPM redline approach | Gauge arc brightens from 80% to 100% saturated | Continuous proportional | — |
| Navigation instruction change | Slide arrow out left, new arrow slide in right | 300 ms | Ease-in-out |
| Alert overlay (critical warning) | Pop-in scale 1.2→1.0 + fade | 200 ms | Ease-out |
| Gear indicator change | Brief highlight flash then settle | 100 ms | — |

---

## 13. Personalization / Configuration

| Setting | Options | Default |
|---------|---------|---------|
| Display theme | Classic / Evolved / Relaxed / Corsa | Classic |
| Units | km/h + km + °C / mph + mi + °F | km/h |
| Fuel economy unit | L/100km / km/L / mpg | L/100km |
| Speed alert | Off / Speed-limit+10 / Speed-limit+20 / Custom | Off |
| Night brightness | 10–100 % | 60 % |
| Day brightness | 20–100 % | 85 % |
| Chime volume | Off / Low / Medium / High | Medium |
| Nav source | No nav / Internal / Android Auto / CarPlay | No nav |
| Trip auto-reset | Never / At refuel / Daily | Never |
| Telltale animation | Static / Fade | Fade |

---

## 14. Startup / Shutdown Sequence

### 14.1 Power-on sequence (Ferrari inspiration — needle sweep ritual)
1. **t=0 ms:** Background fades from black to theme color (200 ms)
2. **t=200 ms:** OEM logo / product badge fades in center (500 ms hold)
3. **t=700 ms:** Logo fades out, gauges fade in
4. **t=900 ms:** Needle sweep — tach 0→redline→0, speedo 0→220→0 (1200 ms, synchronized)
5. **t=2100 ms:** All telltales illuminate briefly (bulb check, 1000 ms)
6. **t=3100 ms:** Telltales extinguish (faults stay on)
7. **t=3300 ms:** Normal operating display (current drive mode layout)
8. **t=3300+ ms:** Chime: single welcome tone (Level 0)

### 14.2 Power-off sequence
1. All gauges sweep to zero (300 ms)
2. Display dims to 0 % (500 ms fade)
3. Status bar last to fade (goodnight mode)

---

## 15. Accessibility & Safety Requirements

| Requirement | Specification |
|-------------|---------------|
| Minimum text size | 18 pt for status text; 24 pt for warning text; 36 pt for primary numerics |
| Color alone not sufficient | Every warning also uses shape + position + text, not just color |
| Contrast ratio | Minimum 4.5:1 (WCAG AA) for all text on background |
| Flashing content | Max 3 Hz to avoid photosensitivity risk (ISO 15008) |
| Critical warning cannot be dismissed without action | Airbag, brake, oil pressure — persist until fault cleared |
| Night mode dimming | Automatic: ambient light sensor; manual override via stalk |
| Glare protection | No white backgrounds in night mode; max luminance auto-limited |

---

## 16. openSDV Implementation Gap Analysis

Current `ic_layout.c` coverage vs. this spec:

| Requirement | Status | Gap |
|-------------|--------|-----|
| 4 display modes | ⚠️ 1 mode (PyQt Classic only) | Evolved, Relaxed, Corsa modes |
| Drive sub-view + Infotainment sub-view | ⚠️ 1 sub-view | View switching logic |
| Speed dial analog | ⚠️ Numeric only | Circular gauge rendering |
| Needle sweep startup | ❌ Not implemented | Startup animation sequence |
| Navigation center zone | ✅ Partial | Arrow + distance + ETA present |
| Speed limit badge | ✅ Done | — |
| Media sub-menu (triggered) | ✅ Done | — |
| HVAC display | ✅ Done | — |
| EV range + regen | ✅ Done | — |
| Lane departure visual | ✅ Done | — |
| Warnings round-robin | ✅ Done | Category badge, priority |
| Trip computer | ✅ Done | — |
| Safety pack (door/belt schematic) | ⚠️ Text only | Vehicle schematic diagram |
| ISO 2575 telltale colors | ⚠️ Partial | 6 new telltales correct; original 11 arbitrary |
| Audio chimes | ❌ Not implemented | Chime PWM or audio sink |
| Startup / shutdown animation | ❌ Not implemented | Needle sweep, logo |
| 4+ display mode themes | ❌ Not implemented | Mode framework in ic_layout.c |
| Diagnostics CBS sub-menu | ❌ Not implemented | Service item display |
| Status bar (temp/clock/odo) | ✅ Partial | Clock missing |
| Configuration persistence | ❌ Not implemented | NV storage |

**Priority order for demo completeness:**
1. Needle sweep startup (high visual impact, Ferrari authenticity)
2. Evolved mode (sporty arc bars — differentiates from Classic)
3. Vehicle schematic for safety pack (door/seatbelt diagram)
4. ISO 2575 color correction for original 11 telltales
5. Clock in status bar
6. CBS service sub-menu

---

*Sources consulted:*
- Audi Q8 e-tron Virtual Cockpit page (audi.com)
- electrichasgoneaudi.net Q8 e-tron Virtual Cockpit (Jul 2026)
- Maserati Grecale digital cluster description (maserati.com brochure)
- BMW warning light guide (europremiumparts.com, Jun 2026)
- ISO 2575:2021 color rules (standards.iteh.ai summary)
- Ferrari Roma/SF90 HMI design intent (ferrari.com magazine, carexpert.com.au)
ENDOFFILE