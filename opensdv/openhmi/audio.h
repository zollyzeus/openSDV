#pragma once
#include <stdint.h>

/*
 * ARM PrimeCell PL041 Advanced Audio CODEC Interface (AACI), QEMU versatilepb's built-in audio
 * device (an LM4549 AC'97 codec behind it). Verified against QEMU's own pl041/lm4549 emulation
 * source: the emulated codec opens its output voice already unmuted at full volume and never
 * gates playback on the AC'97 powerdown-control register, so no codec register negotiation is
 * needed for basic tone/sample output — only the PL041 side (enable AACI, enable channel 1's
 * TX on the PCM left/right slots, feed 16-bit samples through its FIFO) is required.
 *
 * Boot QEMU with an audio backend for this to produce sound, e.g.:
 *   -audiodev wav,id=snd0,path=out.wav   (headless, verifiable without real speakers)
 *   -audiodev pa,id=snd0                 (PulseAudio, real playback)
 */

void hmi_audio_init(void);

/* Blocking: writes `duration_ms` of a square wave at `freq_hz`, `amplitude` in [0, 32767]. */
void hmi_audio_tone(uint32_t freq_hz, uint32_t duration_ms, int16_t amplitude);

/* Blocking: writes `duration_ms` of silence (zero samples) — keeps the FIFO fed between tones
 * instead of leaving it to underrun, and gives a clean gap on a WAV capture. */
void hmi_audio_silence(uint32_t duration_ms);

/*
 * Chime library — openHMI's audio-notification upgrade, matching the named-chime +
 * once/twice/continuous playback model this project's PyQt reference (PyQtClusterDemo's
 * CHIME_FILES / TELL_TALES "chime_type") uses. Real automotive tell-tale chimes are short tone
 * sequences, not arbitrary audio files — a bare-metal target has no MP3/codec, so an HmiChime is
 * literal melody data (frequency/duration note pairs) rather than a sound file, which is the
 * honest embedded equivalent of what PyQtClusterDemo's bundled .mp3 chimes represent. This is
 * deliberately NOT a general media player (no arbitrary audio file decoding is attempted); it's
 * a sequenced-tone notification engine, scoped to what real embedded audio hardware like PL041
 * can actually do without a DSP/codec.
 */
typedef struct {
    uint16_t freq_hz;      /* 0 = rest/silence */
    uint16_t duration_ms;
} HmiChimeNote;

typedef struct {
    const char *name;
    const HmiChimeNote *notes;
    int note_count;
} HmiChime;

typedef enum {
    HMI_CHIME_ONCE,        /* play the melody exactly once */
    HMI_CHIME_TWICE,       /* play it, pause `interval_ms`, play it again */
    HMI_CHIME_CONTINUOUS,  /* repeat every `interval_ms` until stopped or `duration_ms` elapses */
} HmiChimeType;

typedef struct {
    const HmiChime *chime;
    HmiChimeType type;
    uint32_t duration_ms;   /* CONTINUOUS only: 0 = indefinite (until hmi_chime_stop), else
                                auto-stop this many ms after triggering */
    uint32_t interval_ms;   /* gap between repeats, for TWICE/CONTINUOUS */
    uint8_t active;
    uint8_t play_count;
    uint32_t triggered_at_ms;
    uint32_t next_due_ms;
} HmiChimePlayer;

/* Blocking: plays `chime`'s notes once, back to back. */
void hmi_chime_play_once(const HmiChime *chime, int16_t amplitude);

/* Starts (or restarts) `player` playing `chime` under the given repeat policy. `now_ms` is a
 * monotonic millisecond counter the caller tracks — openHMI has no hardware timer dependency of
 * its own, matching this project's existing app-driven-loop style (see each vECU's main.c).
 * Plays the first repetition immediately (blocking, like hmi_chime_play_once). */
void hmi_chime_trigger(HmiChimePlayer *player, const HmiChime *chime, HmiChimeType type,
                        uint32_t now_ms, uint32_t duration_ms, uint32_t interval_ms,
                        int16_t amplitude);

/* Call periodically from the main loop (every tick is fine). Non-blocking except for the brief
 * moment a repeat actually fires (the melody itself still plays via blocking hmi_audio_tone
 * calls — real automotive chime chips work the same way, a short bounded burst, not a streamed
 * file). Auto-deactivates a CONTINUOUS player once duration_ms has elapsed. */
void hmi_chime_service(HmiChimePlayer *player, uint32_t now_ms, int16_t amplitude);

void hmi_chime_stop(HmiChimePlayer *player);
