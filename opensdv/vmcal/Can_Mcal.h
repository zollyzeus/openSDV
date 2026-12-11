#pragma once
/*
 * Can_Mcal.h — AUTOSAR-style CAN driver shim for QEMU kvaser_pci.
 *
 * Supports two PCI host controller types (selected at compile time):
 *   Default (no flag):         QEMU arm virt — PCIe ECAM, PCI MMIO 0x10000000
 *   -DCAN_MACHINE_VERSATILEPB: QEMU versatilepb — VPB one-hot config, MMIO 0x44000000
 *
 * Usage (RX-only / IC vECU):
 *   if (Can_Init(CAN_MODE_LISTEN_ONLY) == CAN_E_OK) {
 *       CanFrameType fr;
 *       while (Can_Receive(&fr) == CAN_E_OK) { ... }
 *   }
 *
 * Usage (TX+RX / CC vECU):
 *   if (Can_Init(CAN_MODE_NORMAL) == CAN_E_OK) {
 *       Can_Transmit(&fr);
 *   }
 */
#include "Std_Types.h"

/* AUTOSAR-compatible return values */
#define CAN_E_OK        E_OK
#define CAN_E_NOT_OK    E_NOT_OK
#define CAN_E_NO_DATA   ((Std_ReturnType)2u)

/* Maximum CAN 2.0B data length */
#define CAN_MAX_DLC     8u

/* CAN frame (send or receive) */
typedef struct {
    uint32_t id;        /* 11-bit standard or 29-bit extended CAN ID */
    uint8_t  extended;  /* 1 = 29-bit extended frame */
    uint8_t  dlc;       /* data length code 0–8 */
    uint8_t  data[CAN_MAX_DLC];
} CanFrameType;

/* SJA1000 operating mode requested at Can_Init() */
typedef enum {
    CAN_MODE_LISTEN_ONLY = 0,   /* no TX, no ACK — safe for simulation */
    CAN_MODE_NORMAL      = 1,   /* full TX+RX */
} Can_ModeType;

/*
 * Can_Init — discover kvaser_pci via PCI config space, map SJA1000 BAR1,
 * and initialise the controller in the requested mode.
 *
 * Returns CAN_E_OK if hardware was found and initialised.
 * Returns CAN_E_NOT_OK if PCI device not found (caller should fall back to UART).
 */
Std_ReturnType Can_Init(Can_ModeType mode);

/*
 * Can_Receive — poll SJA1000 RX FIFO for one frame.
 *
 * Returns CAN_E_OK      if a frame was read into *frame.
 * Returns CAN_E_NO_DATA if the RX FIFO is empty.
 * Returns CAN_E_NOT_OK  if the driver was not initialised.
 */
Std_ReturnType Can_Receive(CanFrameType *frame);

/*
 * Can_Transmit — enqueue one frame for transmission (CAN_MODE_NORMAL only).
 *
 * Returns CAN_E_OK     on success.
 * Returns CAN_E_NOT_OK if driver uninitialised, TX buffer busy, or listen-only mode.
 */
Std_ReturnType Can_Transmit(const CanFrameType *frame);

/*
 * Can_IsAvailable — returns 1 if Can_Init succeeded.
 */
uint8_t Can_IsAvailable(void);
