#pragma once
/*
 * cc_can.h — DBC-based CAN encode/decode interface for the CC vECU.
 *
 * RX messages (decoded into g_can_bus):
 *   ID 200  VehicleSpeed    — VehicleSpeed[0|16] factor=0.1
 *   ID 201  ActualSpeed     — ActualSpeed[0|16]  factor=0.1
 *   ID 300  BrakePedal      — BrakePedal[0|1]
 *   ID 500  CC_HMI          — CC_HMI_Command[0|4], CC_HMI_SetSpeed[4|8]
 *
 * TX messages (encoded from g_can_bus):
 *   ID 100  CC_Command      — CCActive[0|1], CC_SetSpeed[1|8], CC_State[9|4], CC_WarningLevel[13|2]
 *   ID 512  IC_Display      — IC_CC_State[0|4], IC_SetSpeed[4|8], IC_ActualSpeed[12|8](factor 0.5),
 *                             IC_Warning[20|2]
 */
#include "Can_Mcal.h"
#include "Can_Com.h"

/*
 * Cc_Can_Decode — decode one received CAN frame into g_can_bus.
 * Returns 1 if the frame was recognised, 0 otherwise.
 */
int Cc_Can_Decode(const CanFrameType *fr);

/*
 * Cc_Can_EncodeCcCommand — build CC_Command frame (ID 100) from g_can_bus.
 */
void Cc_Can_EncodeCcCommand(CanFrameType *fr);

/*
 * Cc_Can_EncodeIcDisplay — build IC_Display frame (ID 512) from g_can_bus.
 * actual_speed_kmh: physical actual speed in km/h (full precision, used for IC_ActualSpeed).
 */
void Cc_Can_EncodeIcDisplay(CanFrameType *fr, float actual_speed_kmh);
