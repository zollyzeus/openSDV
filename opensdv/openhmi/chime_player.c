/* Portable chime-playback scheduling: calls hmi_audio_tone()/hmi_audio_silence() (declared in
 * audio.h) but never touches hardware registers itself, so this compiles and runs identically
 * on the host (see tests/test_chime_player_native.c, linked against a stub audio backend) and on
 * a real target (linked against audio.c's real PL041 driver). */
#include "audio.h"
#include <stddef.h>

void hmi_chime_play_once(const HmiChime *chime, int16_t amplitude)
{
    for (int i = 0; i < chime->note_count; i++) {
        const HmiChimeNote *n = &chime->notes[i];
        if (n->freq_hz == 0)
            hmi_audio_silence(n->duration_ms);
        else
            hmi_audio_tone(n->freq_hz, n->duration_ms, amplitude);
    }
}

void hmi_chime_trigger(HmiChimePlayer *player, const HmiChime *chime, HmiChimeType type,
                        uint32_t now_ms, uint32_t duration_ms, uint32_t interval_ms,
                        int16_t amplitude)
{
    player->chime = chime;
    player->type = type;
    player->duration_ms = duration_ms;
    player->interval_ms = interval_ms;
    player->play_count = 1;
    player->triggered_at_ms = now_ms;
    player->next_due_ms = now_ms + interval_ms;
    /* ONCE has nothing left to do after this: deactivate immediately so a later service() call
     * (e.g. once next_due_ms has passed) can't fall through into the CONTINUOUS repeat branch
     * below, which has no type check of its own. */
    player->active = (type != HMI_CHIME_ONCE);
    hmi_chime_play_once(chime, amplitude);
}

void hmi_chime_service(HmiChimePlayer *player, uint32_t now_ms, int16_t amplitude)
{
    if (!player->active || player->chime == NULL)
        return;

    if (player->type == HMI_CHIME_CONTINUOUS && player->duration_ms != 0
        && (now_ms - player->triggered_at_ms) >= player->duration_ms) {
        player->active = 0;
        return;
    }

    if (now_ms < player->next_due_ms)
        return;

    if (player->type == HMI_CHIME_TWICE) {
        if (player->play_count < 2) {
            hmi_chime_play_once(player->chime, amplitude);
            player->play_count++;
        }
        if (player->play_count >= 2)
            player->active = 0;
        else
            player->next_due_ms = now_ms + player->interval_ms;
        return;
    }

    /* HMI_CHIME_CONTINUOUS */
    hmi_chime_play_once(player->chime, amplitude);
    player->play_count++;
    player->next_due_ms = now_ms + player->interval_ms;
}

void hmi_chime_stop(HmiChimePlayer *player)
{
    player->active = 0;
}
