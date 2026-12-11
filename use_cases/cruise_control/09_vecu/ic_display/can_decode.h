#pragma once
/*
 * can_decode.h — DBC-based CAN frame decoder for the IC vECU.
 *
 * Knows the cruise_control.dbc message layout and unpacks each received frame
 * into the shared IcSignals struct, exactly as the Python bridge's BusMirror
 * did for the UART path.
 *
 * Message → signal mapping (little-endian Intel byte order, all messages):
 *   0x0064 (100) CC_Command : CCActive[0|1@1+], CC_SetSpeed[1|8@1+], CC_State[9|4@1+]
 *   0x00C8 (200) VehicleSpeed: VehicleSpeed[0|16@1+] factor=0.1
 *   0x00C9 (201) ActualSpeed : ActualSpeed[0|16@1+]  factor=0.1
 *   0x012C (300) BrakePedal  : BrakePedal[0|1@1+]
 *   0x01F4 (500) CC_HMI      : CC_HMI_Command[0|4@1+], CC_HMI_SetSpeed[4|8@1+]
 *   0x0230 (560) IC_HMI_Status: DoorOpen[0|1], FuelLow[1|1], LeftTurn[2|1],
 *                               RightTurn[3|1], HighBeam[4|1], MusicOn[5|1],
 *                               EcoOn[6|1], NavMode[8|4]
 *   0x0231 (561) IC_Extended : EngineRPM[0|16@1+], GearPos[16|4@1+],
 *                               TelltalesMask[20|11@1+]
 */
#include "signals.h"
#include "Can_Mcal.h"

/*
 * Can_DecodeFrame — decode one CAN frame into *sig.
 * Only fields covered by the known message ID are updated; others unchanged.
 * Returns 1 if the frame was recognised, 0 if the message ID is unknown.
 */
int Can_DecodeFrame(const CanFrameType *frame, IcSignals *sig);
