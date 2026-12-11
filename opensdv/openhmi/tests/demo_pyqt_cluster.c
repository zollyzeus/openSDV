/*
 * demo_pyqt_cluster.c — full 1920x720 PyQtClusterDemo-matched dashboard demo.
 *
 * Renders at the exact BG_RESOLUTION from workshop3_1.py using backend_ram.c (no PL110
 * CRTC — real PL110 hardware is capped at 1024 columns, see pyqt_cluster_layout.h). All
 * 11 TELL_TALES ids 51-61 and both gear deck stages use the real imported PNG assets from
 * pyqt_cluster_icons.h, placed at the real ZONE_COORDINATES from workshop3_1.py.
 *
 * Verified via QMP memsave (not screendump — backend_ram has no CRTC; not GDB-RSP — too
 * slow at 64ms/2KB for a 2.7MB framebuffer). See test_pyqt_cluster_demo.py.
 *
 * Timeline (one tick is ~1ms of busy-wait at QEMU's emulated clock):
 *   t=0ms     gear deck shows card "P"; all tell-tales off
 *   t=1500ms  gear deck switches to card "D"
 *   t=3000ms  all 11 tell-tales (TELL_TALES ids 51-61) activate simultaneously:
 *               zones 1-7 all lit, chimes from their respective specs (blinker/engine-
 *               check/low-fuel/seatbelt alert), blinking icons per duty_cycle
 */
#include "backend_ram.h"
#include "canvas.h"
#include "deck.h"
#include "pyqt_cluster_layout.h"
#include "telltale.h"

#define FB_BASE 0x05000000UL
#define N_TT    HMI_CLUSTER_ZONE_COUNT  /* one active tell-tale per zone — matches TELL_TALES table */

static void delay_ticks(int n)
{
    for (volatile int i = 0; i < n; i++) { }
}

int main(void)
{
    HmiCanvas c = hmi_ram_init(FB_BASE, HMI_CLUSTER_WIDTH, HMI_CLUSTER_HEIGHT, HMI_COL_BG);
    hmi_audio_init();

    HmiDeck gear;
    hmi_deck_init(&gear, HMI_CLUSTER_GEAR_CARDS, 4);
    hmi_deck_set_card(&gear, 0);  /* P */

    /* One runtime TellTale instance per TELL_TALES entry (11 total, covering all 7 zones). */
    HmiTellTale tts[11];
    for (int i = 0; i < 11; i++) {
        HmiTellTale z = {0};
        tts[i] = z;
    }

    uint32_t now_ms = 0;
    int tts_on = 0;

    for (;;) {
        /* Paced redraw every 50ms — same reasoning as demo_scaleup.c: a tight per-tick loop
         * races any live memory read (screendump or QMP memsave) and can be caught mid-frame.
         * Full hmi_fill() each frame is intentional for a demo that changes most of the canvas
         * between t=0 (blank except gear) and t=3000ms (all 11 TTs lit across 7 zones). */
        if (now_ms % 50 == 0) {
            hmi_fill(&c, HMI_COL_BG);
            hmi_deck_render(&c, &gear);
            for (int i = 0; i < 11; i++)
                hmi_telltale_render(&c, &tts[i], HMI_CLUSTER_ZONES, HMI_CLUSTER_ZONE_COUNT, now_ms);
        }

        if (now_ms == 1500)
            hmi_deck_set_card(&gear, 1);  /* D */

        if (now_ms >= 3000 && !tts_on) {
            for (int i = 0; i < 11; i++)
                hmi_telltale_activate(&tts[i], &HMI_CLUSTER_TELLTALES[i], now_ms, 8000);
            tts_on = 1;
        }
        for (int i = 0; i < 11; i++)
            hmi_telltale_service(&tts[i], now_ms, 8000);

        delay_ticks(20000);  /* ~1ms */
        now_ms += 1;
    }
    return 0;
}
