#pragma once
#include <stdint.h>

#define HMI_AUDIO_STUB_MAX_CALLS 256

typedef struct {
    int is_silence;
    uint32_t freq_hz;
    uint32_t duration_ms;
    int16_t amplitude;
} HmiAudioCall;

extern HmiAudioCall g_audio_calls[HMI_AUDIO_STUB_MAX_CALLS];
extern int g_audio_call_count;

void hmi_audio_stub_reset(void);
