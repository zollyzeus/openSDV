# TAP Device Setup for Inter-vECU Ethernet Networking

This guide explains how to set up TAP (Tunnel/TAP) devices for Ethernet networking between virtual ECUs (vECUs) on the openSDV platform.

## Overview

TAP devices enable direct Ethernet communication between vECUs running on QEMU. Each vECU is assigned a TAP interface (e.g., `tap0`, `tap1`) that is bridged together via a Linux bridge (`br0`). This allows vECUs to communicate using standard IP protocols without requiring root for every operation once the devices are set up.

**Note:** TAP device setup requires root privileges and is typically done once at boot time via a systemd service.

## Quick Start

### Automatic Setup (Recommended)

Use the provided systemd service for persistent boot-time setup:

```bash
sudo cp deploy/opensdv-tap.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now opensdv-tap.service
```

This creates:
- Two TAP devices: `tap0`, `tap1`
- A network bridge: `br0`
- Connections between TAP devices and the bridge

Verify the setup:

```bash
ip addr show br0
ip addr show tap0
ip addr show tap1
```

### Manual Setup

If you prefer to set up TAP devices manually:

```bash
# Create TAP devices
sudo ip tuntap add mode tap name tap0
sudo ip tuntap add mode tap name tap1

# Create and configure the bridge
sudo ip link add br0 type bridge
sudo ip link set br0 up

# Add TAP devices to the bridge
sudo ip link set tap0 master br0
sudo ip link set tap1 master br0

# Bring up the TAP devices
sudo ip link set tap0 up
sudo ip link set tap1 up
```

Verify:

```bash
ip addr
brctl show br0
```

## How TAP Devices Work in openSDV

When a vECU is launched with the QEMU engine (MPU platform):

1. The platform assigns a unique TAP device (e.g., `tap0` for the first QEMU vECU)
2. QEMU is invoked with networking parameters:
   - `-netdev tap,id=net0,ifname=tap0,script=no,downscript=no`
   - `-device e1000,netdev=net0,mac=52:54:00:00:00:01`
3. The guest OS (inside QEMU) detects the e1000 Ethernet NIC
4. Traffic is bridged between vECUs via the shared `br0` bridge

## Monitoring Network Status

### Via REST API

Check TAP device and bridge availability:

```bash
curl http://localhost:5000/api/v1/platform/network
```

Response example:

```json
{
  "taps": ["tap0", "tap1"],
  "bridge": "br0",
  "bridge_members": ["tap0", "tap1"],
  "bridge_present": true
}
```

### Via Health Endpoint

```bash
curl http://localhost:5000/health
```

Response includes:

```json
{
  "status": "ok",
  "network": {
    "tap_available": true,
    "bridge_available": true,
    "tap_devices": ["tap0", "tap1"]
  }
}
```

### Via Command Line

```bash
# List TAP devices
ip addr show | grep tap

# View bridge configuration
brctl show

# View bridge members
ip link show master br0
```

## Troubleshooting

### "Permission denied" when starting vECU

The TAP device may not exist or you don't have the required permissions. Ensure the systemd service is enabled or manually create the TAP devices:

```bash
sudo systemctl status opensdv-tap.service
```

If the service failed, check its status:

```bash
sudo journalctl -u opensdv-tap.service -n 20
```

### TAP device disappears after reboot

Ensure the systemd service is enabled:

```bash
sudo systemctl enable opensdv-tap.service
```

### Bridge not visible

Check if the bridge was created:

```bash
ip link show br0
```

If missing, manually create it:

```bash
sudo ip link add br0 type bridge
sudo ip link set br0 up
```

### vECU cannot reach other vECUs

1. Verify all TAP devices are in the bridge:
   ```bash
   brctl show br0
   ```

2. Assign IP addresses to the vECUs (inside the guest OS):
   ```bash
   # Inside guest (example for Linux guest)
   ip addr add 192.168.1.2/24 dev eth0
   ip link set eth0 up
   ```

3. Test connectivity with ping:
   ```bash
   ping 192.168.1.1  # if another vECU has this IP
   ```

## Cleanup

### Disable systemd service

```bash
sudo systemctl disable --now opensdv-tap.service
```

### Manual cleanup

```bash
# Remove TAP devices from bridge
sudo ip link set tap0 nomaster
sudo ip link set tap1 nomaster

# Bring down TAP devices
sudo ip link set tap0 down
sudo ip link set tap1 down

# Delete bridge
sudo ip link delete br0

# Delete TAP devices
sudo ip tuntap delete mode tap name tap0
sudo ip tuntap delete mode tap name tap1
```

## Advanced Configuration

### Creating Additional TAP Devices

To add more vECUs, create additional TAP devices:

```bash
sudo ip tuntap add mode tap name tap2
sudo ip link set tap2 master br0
sudo ip link set tap2 up
```

### Assigning IP Addresses to the Bridge

For inter-host networking (advanced):

```bash
sudo ip addr add 192.168.100.1/24 dev br0
```

### Multicast Fallback (Future)

The openSDV platform is designed to support multicast-based networking as a rootless fallback. This is a planned feature that does not require TAP device setup. When implemented, the QEMU command will include:

```
-netdev socket,mcast=224.0.0.1:1234,localaddr=127.0.0.1
```

This allows vECU communication without root privileges.

## See Also

- Linux kernel TAP/TUN documentation: https://www.kernel.org/doc/Documentation/networking/tuntap.txt
- systemd.service(5) man page
- QEMU networking documentation: https://wiki.qemu.org/Documentation/Networking

## References

- TAP devices are created and managed by `/opensdv/core/channels.py`
- QEMU networking is configured in `/opensdv/targets/targets.py` (QemuTarget class)
- Boot-time setup is handled by `/deploy/opensdv-tap.service`
- Health checks are performed by `/opensdv/selfcheck.py`
