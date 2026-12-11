# QNX SDP 8.0 ECUs, hypervisor domains and boot-image config

Native QNX code for openSDV: a cruise-control ECU plus a set of vehicle-domain ECUs that run
as QNX processes, on the QNX Hypervisor, and in a QNX boot image under QEMU. The openSDV host
tooling (Python) talks to them over DoIP (ISO 13400-2), UDS and SOME/IP.

| | |
|---|---|
| **QNX version** | QNX SDP 8.0 (guest reports `QNX qnx-ecu 8.0.0 2026/10/30-09:10:05EDT x86pc x86_64`) |
| **Target** | QEMU x86_64 (TCG; KVM is not used, QNX's `devb` disk driver fails under KVM here). No physical QNX hardware is required. |
| **Toolchain** | `qcc` 12.2.0 (`gcc_ntox86_64`) from QNX SDP 8.0, `mkqnximage`, `mkifs`, QNX Hypervisor (`qvm`) |
| **Host OS used** | Ubuntu Linux (any Linux host with QNX SDP 8.0 works) |

## One-command check (what the judges can run)

```bash
source ~/qnx800/qnxsdp-env.sh          # QNX SDP 8.0 (free via QNX Everywhere)
cd QNX/ecu && make && cp qnx_cruise_ecu /tmp/qnx_cruise_ecu_build
cd ../images/qemu-x86
mkqnximage --type=qemu --arch=x86_64 --boot-mode=qemu --ip=dhcp --cpu=2 --ram=2G --noprompt --force --build
bash judge_demo.sh                      # boots QNX in QEMU, runs the tests against it
```

`judge_demo.sh` boots the image, waits until the ECU answers a real DoIP routing activation,
then runs the 20 integration tests and the 5 formal DiagLib cases against the live QNX guest.
A recorded run is in [`docs/submission/judge_demo_transcript.txt`](../docs/submission/judge_demo_transcript.txt).

## What is QNX-specific here

| QNX feature | Where |
|---|---|
| Native message passing: `ChannelCreate`, `MsgReceive`, `MsgReply`, `ConnectAttach`, `MsgSend`, `struct _pulse` | `ecu/qnx_cruise_ecu.c` (all of them), `ecu/qnx_ecu_client.c` (`MsgSend`, pulses), `ecu/qnx_{bcm,ivi,powertrain}.c` (channels, pulses) |
| Name service: `name_attach` / `name_open` | `ecu/qnx_cruise_ecu.c`, `ecu/qnx_ecu_client.c` |
| POSIX shared memory between processes: `shm_open` + `mmap` | `ecu/qnx_cruise_ecu.c` |
| Real-time timing: POSIX `timer_create` with `SIGEV_PULSE` (pulse delivered to a channel, priority-inherit) and a `SCHED_RR` publisher thread at priority 10 for a fixed 100 ms SOME/IP cadence | `ecu/qnx_cruise_ecu.c`; `SIGEV_PULSE` timers also in `ecu/qnx_{bcm,ivi,powertrain}.c` |
| QNX Screen (graphics) API for the instrument cluster | `ecu/ic_qnx_screen.c`, `ecu/build_ic_qnx_screen.sh` |
| AUTOSAR Adaptive style `ara::com` Skeleton/Proxy over SOME/IP-SD on QNX | `ecu/aracom.c`, `ecu/aracom.h` |
| QNX Hypervisor: six running SDV domains, each a guest VM defined with `qvm` configs and per-guest `mkifs` build files | `hypervisor/guest-*/*.build`, `hypervisor/guest-*/*.qvmconf`, `hypervisor/host/` |
| Custom boot image: ECU embedded in the IFS and started from `/proc/boot` | `images/qemu-x86/local/snippets/` |
| `mkqnximage` configuration (2 CPU, 2 GB, DHCP, SSH) | `images/qemu-x86/local/options` |

## Layout

```text
QNX/
├── ecu/                      QNX C sources, built with qcc (make in this directory)
│   ├── qnx_cruise_ecu.c      cruise-control ECU: DoIP + UDS + SOME/IP + native IPC
│   ├── qnx_{gateway,powertrain,bcm,ivi,tcu}.c   vehicle-domain ECUs
│   ├── ic_qnx_screen.c       instrument cluster on QNX Screen
│   ├── aracom.[ch]           ara::com binding (SOME/IP-SD)
│   ├── qnx_ecu_client.c      name_open client
│   └── linux_bcm_ecu.c       Linux twin of the BCM (runs on a UDOO board for HIL)
├── hypervisor/               QNX Hypervisor: host config and the guest definitions (six run in the topology)
└── images/qemu-x86/          QEMU run scripts, mkqnximage options, boot-image snippets
```

## Hypervisor build

```bash
source ~/qnx800/qnxsdp-env.sh
cd QNX/ecu && make deploy-hyp-guests          # builds the ECUs, copies them to /tmp/*_build
cd ../hypervisor && make all            # guest IFS images
bash build_hyp_ifs.sh                   # host IFS -> images/qemu-x86/output/ifs-hyp.bin
cd ../images/qemu-x86 && bash run_qnx_hypervisor.sh
```

## License and what is not in this repository

Our own code in this repository is licensed under the GNU AGPL-3.0 (see the root `LICENSE`; a commercial licence is available, see `COMMERCIAL_LICENSE.md`).

QNX software is licensed by BlackBerry under the QNX non-commercial license and is **not**
redistributed here. This repository contains no QNX boot images (`*.ifs`, `ifs.bin`),
no `procnto`, no QNX headers/libraries/BSP sources, no QNX-built binaries, and no symbol files.
Everything above is rebuilt from the sources and scripts in this directory with your own QNX SDP 8.0
installation. The root `tools/export_submission.sh` produces a snapshot with these excluded.

Not committed, and why: `images/qemu-x86/output/` (derived disk image and IFS),
`images/qemu-x86/local/misc_files/` (generated SSH host keys), compiled `ecu/*` binaries.
