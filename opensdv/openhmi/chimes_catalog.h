#pragma once
#include "audio.h"

/*
 * A small built-in chime catalog — melody data for the common automotive tell-tale sounds this
 * project's PyQt reference (PyQtClusterDemo) names in its CHIME_FILES table, reimplemented as
 * sequenced tones (see audio.h's HmiChime docs for why, not arbitrary audio files). Names match
 * PyQtClusterDemo's where there's a direct equivalent, so a telltale config ported from that
 * project's TELL_TALES table needs no renaming.
 */
extern const HmiChime HMI_CHIME_BLINKER;
extern const HmiChime HMI_CHIME_SEATBELT;
extern const HmiChime HMI_CHIME_LOW_FUEL;
extern const HmiChime HMI_CHIME_ENGINE_CHECK;
extern const HmiChime HMI_CHIME_DOOR_AJAR;

/* PyQtClusterDemo's TELL_TALES table names this one "jeep_seatbelt_alert" (distinct from its
 * plain "seatbelt" chime, which nothing in TELL_TALES actually references) — kept as a separate
 * entry, not an alias, so pyqt_cluster_layout.h's telltale table can use the exact name. */
extern const HmiChime HMI_CHIME_JEEP_SEATBELT_ALERT;

/* ── Extended chimes for ADAS/EV/Safety VFs ───────────────────────────── */
/* VF-055 FCW:  3 rapid beeps 880 Hz / 80 ms on / 60 ms off */
extern const HmiChime HMI_CHIME_FCW_CRITICAL;
/* VF-056 AEB:  continuous 1000 Hz while intervention active */
extern const HmiChime HMI_CHIME_AEB_INTERVENTION;
/* VF-019 Brake Fault: 2 beeps 660 Hz */
extern const HmiChime HMI_CHIME_BRAKE_FAULT;
/* VF-013 Seatbelt Driver: repeating 440 Hz (alias for JEEP_SEATBELT_ALERT pattern) */
extern const HmiChime HMI_CHIME_SEATBELT_DRIVER;
/* VF-020-023 Tire Critical: 2 beeps 550 Hz */
extern const HmiChime HMI_CHIME_TIRE_CRITICAL;
/* VF-029-034 Door Open: single 500 Hz */
extern const HmiChime HMI_CHIME_DOOR_OPEN;
/* VF-003 Fuel Low: 1 beep 400 Hz */
extern const HmiChime HMI_CHIME_FUEL_LOW_EXT;
/* VF-006 Oil Low: 1 beep 420 Hz */
extern const HmiChime HMI_CHIME_OIL_LOW;
/* VF-106 HV Thermal Warning: 3 beeps 760 Hz */
extern const HmiChime HMI_CHIME_HV_THERMAL;
/* VF-107 Plug-In Reminder: soft 2-tone 350/440 Hz */
extern const HmiChime HMI_CHIME_PLUG_REMINDER;
/* VF-062-063 Park Sensor 1 (>100 cm): pulse 300 ms */
extern const HmiChime HMI_CHIME_PARK_SENSOR_1;
/* VF-062-063 Park Sensor 5 (<30 cm): pulse 100 ms continuous */
extern const HmiChime HMI_CHIME_PARK_SENSOR_5;
