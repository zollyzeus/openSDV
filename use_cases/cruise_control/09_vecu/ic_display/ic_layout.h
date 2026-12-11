#pragma once
#include <stdint.h>
#include "canvas.h"
#include "signals.h"

/* One-time setup: initialises telltale state. Called by main() before StartOS(). */
void ic_layout_init(void);

/*
 * Render the full 1920×720 instrument cluster frame from the current signal snapshot.
 * All signal values come through s — pointer avoids updating the signature each time a
 * new signal is added. Called by Task_Render after ic_layout_service().
 */
void ic_layout_render(HmiCanvas *c, const IcSignals *s);

/*
 * Service chime players (must be called every render tick, before or after render).
 * now_ms: monotonic millisecond counter — caller owns it (no hardware dependency here).
 */
void ic_layout_service(uint32_t now_ms);
