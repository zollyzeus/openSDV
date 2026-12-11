#include "chimes_catalog.h"

/* "blinker" — a single short click, matching a turn-signal relay tick. */
static const HmiChimeNote blinker_notes[] = { { 900, 60 } };
const HmiChime HMI_CHIME_BLINKER = { "blinker", blinker_notes, 1 };

/* "seatbelt" — a sharp three-note ascending alert. */
static const HmiChimeNote seatbelt_notes[] = { { 700, 120 }, { 0, 40 }, { 900, 120 }, { 0, 40 }, { 1100, 160 } };
const HmiChime HMI_CHIME_SEATBELT = { "seatbelt", seatbelt_notes, 5 };

/* "low_fuel" — two alternating tones, a classic low-fuel/low-resource pattern. */
static const HmiChimeNote low_fuel_notes[] = { { 500, 180 }, { 0, 60 }, { 700, 180 } };
const HmiChime HMI_CHIME_LOW_FUEL = { "low_fuel", low_fuel_notes, 3 };

/* "engine_check" — a single mid tone; telltales pair this with chime_type TWICE/ONCE as needed,
 * matching how PyQtClusterDemo reuses the same "engine_check" asset across several telltales
 * with different chime_type values. */
static const HmiChimeNote engine_check_notes[] = { { 850, 140 } };
const HmiChime HMI_CHIME_ENGINE_CHECK = { "engine_check", engine_check_notes, 1 };

/* "door_ajar" — a lower, longer single tone. */
static const HmiChimeNote door_ajar_notes[] = { { 450, 220 } };
const HmiChime HMI_CHIME_DOOR_AJAR = { "door_ajar", door_ajar_notes, 1 };

/* "jeep_seatbelt_alert" — a faster, more insistent 4-note alternation than plain "seatbelt",
 * matching PyQtClusterDemo's TELL_TALES use (continuous, 90s duration) for the driver's own
 * seatbelt warning. */
static const HmiChimeNote jeep_seatbelt_alert_notes[] = {
    { 800, 90 }, { 0, 30 }, { 1200, 90 }, { 0, 30 },
};
const HmiChime HMI_CHIME_JEEP_SEATBELT_ALERT = { "jeep_seatbelt_alert", jeep_seatbelt_alert_notes, 4 };

/* ── Extended chimes for ADAS/EV/Safety VFs ───────────────────────────── */

/* VF-055 FCW Critical: 3 rapid beeps 880 Hz / 80 ms on / 60 ms off */
static const HmiChimeNote fcw_critical_notes[] = {
    { 880, 80 }, { 0, 60 }, { 880, 80 }, { 0, 60 }, { 880, 80 },
};
const HmiChime HMI_CHIME_FCW_CRITICAL = { "fcw_critical", fcw_critical_notes, 5 };

/* VF-056 AEB Intervention: continuous single-tone 1000 Hz */
static const HmiChimeNote aeb_intervention_notes[] = { { 1000, 200 } };
const HmiChime HMI_CHIME_AEB_INTERVENTION = { "aeb_intervention", aeb_intervention_notes, 1 };

/* VF-019 Brake Fault: 2 beeps 660 Hz */
static const HmiChimeNote brake_fault_notes[] = {
    { 660, 150 }, { 0, 80 }, { 660, 150 },
};
const HmiChime HMI_CHIME_BRAKE_FAULT = { "brake_fault", brake_fault_notes, 3 };

/* VF-013 Seatbelt Driver: repeating 440 Hz (120 ms on / 60 ms off) */
static const HmiChimeNote seatbelt_driver_notes[] = {
    { 440, 120 }, { 0, 60 }, { 440, 120 }, { 0, 60 },
};
const HmiChime HMI_CHIME_SEATBELT_DRIVER = { "seatbelt_driver", seatbelt_driver_notes, 4 };

/* VF-020-023 Tire Critical: 2 beeps 550 Hz */
static const HmiChimeNote tire_critical_notes[] = {
    { 550, 160 }, { 0, 80 }, { 550, 160 },
};
const HmiChime HMI_CHIME_TIRE_CRITICAL = { "tire_critical", tire_critical_notes, 3 };

/* VF-029-034 Door Open: single 500 Hz / 220 ms */
static const HmiChimeNote door_open_notes[] = { { 500, 220 } };
const HmiChime HMI_CHIME_DOOR_OPEN = { "door_open", door_open_notes, 1 };

/* VF-003 Fuel Low extended: 1 beep 400 Hz */
static const HmiChimeNote fuel_low_ext_notes[] = { { 400, 200 } };
const HmiChime HMI_CHIME_FUEL_LOW_EXT = { "fuel_low_ext", fuel_low_ext_notes, 1 };

/* VF-006 Oil Low: 1 beep 420 Hz */
static const HmiChimeNote oil_low_notes[] = { { 420, 200 } };
const HmiChime HMI_CHIME_OIL_LOW = { "oil_low", oil_low_notes, 1 };

/* VF-106 HV Thermal Warning: 3 beeps 760 Hz */
static const HmiChimeNote hv_thermal_notes[] = {
    { 760, 120 }, { 0, 60 }, { 760, 120 }, { 0, 60 }, { 760, 120 },
};
const HmiChime HMI_CHIME_HV_THERMAL = { "hv_thermal", hv_thermal_notes, 5 };

/* VF-107 Plug-In Reminder: soft 2-tone 350/440 Hz */
static const HmiChimeNote plug_reminder_notes[] = {
    { 350, 180 }, { 0, 40 }, { 440, 180 },
};
const HmiChime HMI_CHIME_PLUG_REMINDER = { "plug_reminder", plug_reminder_notes, 3 };

/* VF-062-063 Park Sensor 1 (>100 cm): 300 ms pulse */
static const HmiChimeNote park_sensor_1_notes[] = { { 600, 300 } };
const HmiChime HMI_CHIME_PARK_SENSOR_1 = { "park_sensor_1", park_sensor_1_notes, 1 };

/* VF-062-063 Park Sensor 5 (<30 cm): rapid 100 ms pulses */
static const HmiChimeNote park_sensor_5_notes[] = { { 800, 100 }, { 0, 50 } };
const HmiChime HMI_CHIME_PARK_SENSOR_5 = { "park_sensor_5", park_sensor_5_notes, 2 };
