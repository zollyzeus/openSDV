/* Host test double for audio.h's hardware entry points: records what was "played" instead of
 * touching PL041 registers, so chime_player.c's scheduling logic can be exercised natively. See
 * test_chime_player_native.c. */
#include "audio.h"
#include "audio_stub.h"

HmiAudioCall g_audio_calls[HMI_AUDIO_STUB_MAX_CALLS];
int g_audio_call_count = 0;

void hmi_audio_stub_reset(void)
{
    g_audio_call_count = 0;
}

void hmi_audio_init(void)
{
}

void hmi_audio_tone(uint32_t freq_hz, uint32_t duration_ms, int16_t amplitude)
{
    /* Ring buffer: wraps at HMI_AUDIO_STUB_MAX_CALLS so continuous chimes on the
     * HIL target (which links this stub instead of audio.c) never stop recording. */
    int idx = g_audio_call_count % HMI_AUDIO_STUB_MAX_CALLS;
    g_audio_calls[idx].is_silence = 0;
    g_audio_calls[idx].freq_hz = freq_hz;
    g_audio_calls[idx].duration_ms = duration_ms;
    g_audio_calls[idx].amplitude = amplitude;
    g_audio_call_count++;
}

void hmi_audio_silence(uint32_t duration_ms)
{
    int idx = g_audio_call_count % HMI_AUDIO_STUB_MAX_CALLS;
    g_audio_calls[idx].is_silence = 1;
    g_audio_calls[idx].freq_hz = 0;
    g_audio_calls[idx].duration_ms = duration_ms;
    g_audio_calls[idx].amplitude = 0;
    g_audio_call_count++;
}
