#pragma once
/*
 * someip_recv.h — SOME-IP event notification decoder for the IC vECU.
 *
 * Parses a raw Ethernet frame (Eth_Receive output) through:
 *   IPv4 header → UDP header → SOME/IP header → payload
 *
 * Supported services (from someip_swc_stub.py):
 *   0x010A  AUTOSAR SWC status   payload[0]=status (0=OK; non-zero → SWC fault telltale)
 *   0x010B  EV powertrain status  payload[0]=SoC%  (< 20 → fuel_low=1; ≥ 20 → fuel_low=0)
 *   0x010C  V2X/CryptoMAC status  payload[0]=status (0=OK; non-zero → V2X alert telltale)
 *
 * Telltale bit assignments used here (see signals.h tt_mask):
 *   bit 9  = SWC_FAULT   (AUTOSAR SWC error flag)
 *   bit 10 = V2X_ALERT   (V2X/CryptoMAC alert)
 */
#include "signals.h"

/*
 * SomeIp_DecodeFrame — parse one Ethernet frame and update sig if a known
 * SOME-IP notification is found.  Silently ignores non-IP, non-UDP or unknown
 * service IDs.
 */
void SomeIp_DecodeFrame(const uint8_t *buf, uint16_t len, IcSignals *sig);
