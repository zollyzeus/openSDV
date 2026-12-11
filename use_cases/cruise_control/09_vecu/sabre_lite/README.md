# Sabre Lite (i.MX6Q) HIL board setup

Boot scripts that run on the Embest Sabre Lite (BusyBox 1.20.2, Linux 3.0.35). They are
copies of what is installed in `/etc/init.d/` on the board; the repo is the reference, the
board is the deployment.

| Script | Purpose |
|---|---|
| `init.d/S25-can-hil` | brings up `can0` at 500 kbit/s (with the GPIO transceiver fix) |
| `init.d/S26-net-retry` | retries DHCP on `eth0` until it has a lease, then makes sure dropbear is running |
| `init.d/S99z-ic-hil` | starts `/opt/hil/bin/ic_hil_openhmi` and re-triggers HDMI init |

## Why S26-net-retry exists
After a power cycle `S20-network` (a single `ifup eth0`) left the board with no address and no
SSH, even with the link up. S26 runs in the background (it cannot block boot), uses absolute
`/sbin` paths because the init and SSH `PATH` differ, and starts dropbear as
`dropbear -F -E -p 22 &` (plain `dropbear` did not stay alive on this board).
Verified on 2026-12-10: after `reboot` the board was reachable about 35 s later with no manual step.

## Install
```
BOARD=<ip>
SSH="sshpass -p root ssh -o KexAlgorithms=+diffie-hellman-group1-sha1 -o HostKeyAlgorithms=+ssh-rsa root@$BOARD"
$SSH 'cat > /etc/init.d/S26-net-retry && chmod +x /etc/init.d/S26-net-retry' < init.d/S26-net-retry
```
(The board's dropbear has no scp; pipe through `cat`.)

## Notes
- The address is DHCP, so it can change between boots. Find it with `nmap -sn 192.168.1.0/24`
  or the serial console (`/dev/ttyUSB0`, 115200), then run `BOARD_IP=<ip> tools/start_stack.sh 3`.
- Do not type into the serial console during the first seconds after power-up: a keypress
  stops U-Boot autoboot (send `boot` to continue).
- Credentials are the board's default login; keep real secrets out of this folder.
