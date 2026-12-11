#pragma once
/*
 * Eth_Mcal.h — Bare-metal RTL8139 Ethernet driver for QEMU arm virt.
 *
 * Discovers the RTL8139 PCI device (vendor 0x10EC, device 0x8139) via PCIe ECAM,
 * maps BAR1 (MMIO, 256 bytes), allocates a static 8K RX ring buffer in RAM,
 * and enables promiscuous receive.
 *
 * Usage:
 *   if (Eth_Init() == ETH_E_OK) {
 *       uint8_t buf[1518]; uint16_t len;
 *       while (Eth_Receive(buf, &len, sizeof(buf)) == ETH_E_OK) { ... }
 *   }
 *
 * Note: Only for QEMU arm virt (PCIe ECAM). The IC vECU must be launched with
 *   -device rtl8139,netdev=eth0
 *   -netdev socket,id=eth0,mcast=239.0.0.1:30490
 */
#include "Std_Types.h"

#define ETH_E_OK      E_OK
#define ETH_E_NOT_OK  E_NOT_OK
#define ETH_E_NO_DATA ((Std_ReturnType)2u)

#define ETH_MAX_FRAME  1518u    /* max Ethernet frame size (without FCS) */

/*
 * Eth_Init — scan PCI ECAM for RTL8139, map MMIO BAR, configure promiscuous RX.
 * Returns ETH_E_OK on success, ETH_E_NOT_OK if device not found.
 */
Std_ReturnType Eth_Init(void);

/*
 * Eth_Receive — read one frame from the RTL8139 RX ring buffer.
 * buf    : caller-supplied buffer of at least max_len bytes
 * len    : set to actual frame length on return (without FCS)
 * Returns ETH_E_OK if a frame was copied, ETH_E_NO_DATA if ring empty,
 *         ETH_E_NOT_OK if driver uninitialised.
 */
Std_ReturnType Eth_Receive(uint8_t *buf, uint16_t *len, uint16_t max_len);

/*
 * Eth_IsAvailable — returns 1 if Eth_Init succeeded.
 */
uint8_t Eth_IsAvailable(void);
