#include "audio.h"

#define PL041_BASE   0x10004000UL
#define PL041_TXCR1  (*(volatile uint32_t *)(PL041_BASE + 0x04))
#define PL041_SR1    (*(volatile uint32_t *)(PL041_BASE + 0x08))
#define PL041_MAINCR (*(volatile uint32_t *)(PL041_BASE + 0x78))
#define PL041_DR1_0  (*(volatile uint32_t *)(PL041_BASE + 0x90))

#define MAINCR_AACIFE   (1u << 0)

#define TXCR1_TXEN      (1u << 0)
#define TXCR1_TXSLOT3   (1u << 3)   /* AC'97 PCM Left  */
#define TXCR1_TXSLOT4   (1u << 4)   /* AC'97 PCM Right */
#define TXCR1_TSIZE_16  (0u << 13)

#define SR1_TXFF        (1u << 5)  /* TX FIFO full */

#define SAMPLE_RATE_HZ  48000u

/* Set by hmi_audio_init() after confirming the PL041 is present (read-back check).
 * Zero by default (BSS), so write_sample() is a no-op on targets without PL041 —
 * e.g. QEMU arm virt, which has no AC'97 controller at 0x10004000. */
static int s_audio_ok;

void hmi_audio_init(void)
{
    PL041_MAINCR = MAINCR_AACIFE;
    if (!(PL041_MAINCR & MAINCR_AACIFE))
        return;  /* no PL041 present — stay silent */
    s_audio_ok = 1;
    PL041_TXCR1 = TXCR1_TXEN | TXCR1_TXSLOT3 | TXCR1_TXSLOT4 | TXCR1_TSIZE_16;
}

static void write_sample(int16_t left, int16_t right)
{
    uint32_t n;
    if (!s_audio_ok) return;
    /* Bounded spin: QEMU's TCG-mode PL041 drains the FIFO asynchronously; cap at ~1 M
     * iterations so the firmware doesn't hang if the FIFO never clears (e.g. no audio
     * sink attached, or the backend is slower than the CPU). */
    n = 0; while ((PL041_SR1 & SR1_TXFF) && n++ < 1000u) {}
    PL041_DR1_0 = (uint32_t)(uint16_t)left;
    n = 0; while ((PL041_SR1 & SR1_TXFF) && n++ < 1000u) {}
    PL041_DR1_0 = (uint32_t)(uint16_t)right;
}

void hmi_audio_tone(uint32_t freq_hz, uint32_t duration_ms, int16_t amplitude)
{
    if (!s_audio_ok) return;  /* no PL041: skip entire sample loop, not just each write_sample() */
    if (freq_hz == 0) {
        hmi_audio_silence(duration_ms);
        return;
    }
    uint32_t total_samples = (SAMPLE_RATE_HZ / 1000u) * duration_ms;
    uint32_t period_samples = SAMPLE_RATE_HZ / freq_hz;
    if (period_samples < 2) period_samples = 2;
    uint32_t half = period_samples / 2;

    for (uint32_t i = 0; i < total_samples; i++) {
        uint32_t phase = i % period_samples;
        int16_t s = (phase < half) ? amplitude : (int16_t)(-amplitude);
        write_sample(s, s);
    }
}

void hmi_audio_silence(uint32_t duration_ms)
{
    if (!s_audio_ok) return;
    uint32_t total_samples = (SAMPLE_RATE_HZ / 1000u) * duration_ms;
    for (uint32_t i = 0; i < total_samples; i++)
        write_sample(0, 0);
}

/* The chime scheduler (hmi_chime_*) lives in chime_player.c, not here: it only calls
 * hmi_audio_tone()/hmi_audio_silence() through this header, never touches PL041 registers
 * directly, so it's portable logic that can be compiled and unit-tested on the host — see
 * tests/test_chime_player_native.c. */
