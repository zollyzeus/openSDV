/* Checks IC can_decode.c against the DBC layout of CC_Command (ID 100) as packed by Com_TxPack_CC_Command. */
#include <stdio.h>
#include <string.h>
#include "can_decode.h"
#include "Can_Com.h"
#include "Com_Cfg.h"

int main(void)
{
    int fails = 0;
    for (int state = 0; state <= 4; state++) {
        for (int spd = 0; spd <= 200; spd += 5) {
            g_can_bus.cc_active = state ? 1 : 0; g_can_bus.cc_set_speed = (uint8)spd;
            g_can_bus.cc_state = (uint8)state;    g_can_bus.cc_warning = 2;
            CanFrameType fr; memset(&fr, 0, sizeof fr);
            uint8 dlc = 0; Com_TxPack_CC_Command(fr.data, &dlc);
            fr.id = 100; fr.dlc = dlc;
            IcSignals sig; memset(&sig, 0, sizeof sig);
            if (!Can_DecodeFrame(&fr, &sig) || sig.cc_state != state || (int)sig.set_speed != spd) {
                printf("FAIL state=%d speed=%d -> state=%d speed=%d\n", state, spd, sig.cc_state, (int)sig.set_speed);
                fails++;
            }
        }
    }
    puts(fails ? "can_decode_test: FAILED" : "can_decode_test: CC_Command round trip ok");
    return fails ? 1 : 0;
}
