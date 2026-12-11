/*
 * Bare-metal self-test for opensdv/openhmi/audio.c (PL041/AACI driver): plays a 440Hz tone,
 * silence, then an 880Hz tone, and announces completion over UART so a host-side test knows
 * when to stop capturing. Built and verified by opensdv/tests/test_openhmi_audio.py, which boots
 * this under QEMU with a `-audio driver=wav` backend and FFT-checks the captured WAV.
 */
#include "uart.h"
#include "audio.h"

int main(void)
{
    uart_init();
    hmi_audio_init();
    hmi_audio_tone(440, 500, 8000);
    hmi_audio_silence(100);
    hmi_audio_tone(880, 300, 8000);
    uart_puts("audio test done\n");
    for (;;) {}
    return 0;
}
