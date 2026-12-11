# openSDV: open-source test and simulation toolchain for software-defined vehicles, with ECUs on QNX SDP 8.0

**Category:** Automotive & Mobility  **Also entered:** Best Use of QNX-Specific Technologies
**Video:** https://youtu.be/35FdI1T5K4Q  **Repository:** https://github.com/zollyzeus/openSDV  **License:** GNU AGPL-3.0 (our code; commercial licence available)

## What it is

openSDV lets you build, run and test the software of a vehicle without the vehicle. A host tool
(Python) drives ECUs over DoIP/UDS and SOME/IP, replays CAN traffic, and exposes an MCP server so
an AI assistant can write and run tests. The ECUs themselves run on **QNX SDP 8.0**: a
cruise-control ECU, a set of vehicle-domain ECUs, and an instrument-cluster process on the QNX
Screen API, all in QEMU, optionally split across QNX Hypervisor guests. The same CAN and SOME/IP
signals also drive a physical instrument-cluster board and head-unit displays, so a change can be
checked in simulation and on hardware.

## How QNX is used (files to check)

| QNX feature | Where |
|---|---|
| Native message passing (`ChannelCreate`, `MsgReceive`, `MsgReply`, `ConnectAttach`, `MsgSend`, `struct _pulse`) | `QNX/ecu/qnx_cruise_ecu.c`, `qnx_ecu_client.c`, `qnx_bcm.c`, `qnx_ivi.c`, `qnx_powertrain.c` |
| Name service (`name_attach` / `name_open`) | `QNX/ecu/qnx_cruise_ecu.c`, `qnx_ecu_client.c` |
| Shared memory between processes (`shm_open` + `mmap`) | `QNX/ecu/qnx_cruise_ecu.c` |
| Real-time timing: `timer_create` + `SIGEV_PULSE`, `SCHED_RR` publisher thread at priority 10 (fixed 100 ms SOME/IP cadence) | `QNX/ecu/qnx_cruise_ecu.c` (also `qnx_bcm.c`, `qnx_ivi.c`, `qnx_powertrain.c`) |
| QNX Screen API instrument cluster | `QNX/ecu/ic_qnx_screen.c` |
| QNX Screen head unit on a Raspberry Pi 4 (mouse input, software renderer, SOME/IP client) | `QNX/hu/qnx_hu.c`, `QNX/hu/hu_backend_screen.c`, `QNX/hu/hu_core.c` |
| Boot customization: head unit autostarted from `/boot/onboot` with a restart supervisor | `QNX/hu/pi/onboot`, `QNX/hu/pi/start_hu.sh` |
| Native logging with `slog2` | `QNX/ecu/*.c` |
| `ara::com` style Skeleton/Proxy over SOME/IP-SD | `QNX/ecu/aracom.c` |
| QNX Hypervisor: six running SDV domains (ADAS, cockpit, body, powertrain, gateway, connectivity), each a `qvm` guest with its own `mkifs` build file | `QNX/hypervisor/` |
| Custom boot image with the ECU embedded and started from `/proc/boot`; `mkqnximage` options | `QNX/images/qemu-x86/local/` |

**QNX version:** SDP 8.0 (guest reports `QNX qnx-ecu 8.0.0`).
**Targets:** QEMU x86_64 (TCG) for the ECUs and the hypervisor; Raspberry Pi 4 (aarch64) for the head unit.
**Toolchain:** `qcc` 12.2.0 (`gcc_ntox86_64`, `gcc_ntoaarch64le`), `mkqnximage`, `mkifs`, `qvm`.
You need your own QNX SDP 8.0 install (free from qnx.software); none of it is redistributed. Full steps: `QNX/README.md`, `QNX/hu/README.md`.

## Try it

**1. ECUs in QEMU (needs only a Linux host with SDP 8.0 and QEMU):**

```bash
source ~/qnx800/qnxsdp-env.sh
cd QNX/ecu && make && cp qnx_cruise_ecu /tmp/qnx_cruise_ecu_build
cd ../images/qemu-x86
mkqnximage --type=qemu --arch=x86_64 --boot-mode=qemu --ip=dhcp --cpu=2 --ram=2G --noprompt --force --build
bash judge_demo.sh
```

`judge_demo.sh` boots QNX in QEMU, waits for a real DoIP routing-activation response from the ECU,
then runs the 20 integration tests and the 5 formal DiagLib test cases against the live guest.
A recorded run is in `docs/submission/judge_demo_transcript.txt`. The hypervisor topology (6 domains over virtio-net) has its own 15 integration tests, run with `bash QNX/images/qemu-x86/run_qnx_hypervisor.sh --bg` and `pytest use_cases/cruise_control/08_integration_tests/test_multi_ecu_sil.py`; a recorded result is in `docs/submission/hypervisor_tests_transcript.txt`. (The hypervisor needs host UDP port 30505, so stop any other local service using it first.)

**2. Hypervisor with six domains (QEMU):**

```bash
source ~/qnx800/qnxsdp-env.sh
(cd QNX/ecu && make deploy-hyp-guests)                       # the ECU binaries the guest images embed
cd QNX/hypervisor && make all && bash build_hyp_ifs.sh     # guest images, then the host IFS
cd ../images/qemu-x86 && bash run_qnx_hypervisor.sh --bg
pip install paramiko                                  # three cockpit tests log in over SSH
pytest use_cases/cruise_control/08_integration_tests/test_multi_ecu_sil.py
```

**3. QNX head unit on a Raspberry Pi 4 (the QNX hardware target; needs the board):**

```bash
source ~/qnx800/qnxsdp-env.sh
cd QNX/hu && make                      # aarch64le binary qnx_hu; `make host` builds a display-less test build
../../tools/start_stack.sh            # on the host (menu option 4 adds the Pi as a hub sink)
qnx_hu --hub <host-ip>                 # on the Pi; or copy pi/onboot to /boot/onboot for autostart
```

Without a Pi, `pytest opensdv/tests/test_qnx_hu.py` runs the head unit's C core and the real binary (host backend)
against the real hub, with no hardware.

## Where to start reading

1. `QNX/ecu/qnx_cruise_ecu.c`: the native ECU (message passing, name service, shared memory, timers).
2. `QNX/hu/qnx_hu.c` and `QNX/hu/hu_backend_screen.c`: the QNX Screen head unit.
3. `QNX/hypervisor/`: host config and the six domain guest definitions.
4. `QNX/images/qemu-x86/judge_demo.sh`: boots QNX and runs the tests.

## What was built during the submission period (Nov 2 to Dec 15, 2026)

The project existed before the period (first commit Oct 16, 2026), mostly as the host-side Python
toolchain. Since Nov 2 the repository has 509 commits, about 1,750 changed files and 237,000
added lines. The work that matters for this entry:

- **QNX side (new):** the vehicle-domain ECUs (gateway, powertrain, body, IVI, telematics), the
  Screen-API cluster, the `ara::com` binding, the 11-guest hypervisor configuration, the boot
  image customization, and the one-command QNX run described above.
- **Hardware-in-the-loop:** a physical cluster board and head-unit displays driven by the same
  CAN/SOME-IP signals as the simulation, plus a hub that is the single source of truth for climate
  and cruise state.
- **QNX head unit on real hardware:** a climate and cruise-control head unit for the Raspberry Pi 4 (QNX SDP 8.0, QNX Screen,
  software renderer, mouse only), starting at boot, sharing the same SOME/IP hub as the optional Android head unit.
- **Head-unit cruise control:** SET / RESUME / CANCEL / +5 / -5 from either head unit over
  SOME/IP, applied by the hub, shown on both clusters. Duplicate-delivery handling was found and
  fixed on real hardware.
- **Model-driven tooling:** ARXML cleaned to a clean validation, a generated OS configuration,
  a requirements traceability matrix, and a coverage gate on the cruise-control C code.
- **Fixes found by actually running it:** wrong CAN message layout in the cluster decoder, a
  duplicate CAN ID, the QNX run script that could not boot the image.

## Known limitations

- QNX runs in QEMU (and the hypervisor guests) and on the project's QNX hardware target: a Raspberry Pi 4 running QNX 8.0 with our mouse-operated head unit on
  QNX Screen (`QNX/hu/`). The Sabre Lite cluster board (Linux) and the UDOO Neo Android head unit are optional extras for the hardware-in-the-loop demo; they are not QNX targets and nothing in the QNX build depends on them. That head unit does not yet run inside the QEMU guest (the guest image is built without graphics).
- In the QNX guest image, the stock `sshd` (OpenSSH 10.4 from the SDP) crashes at boot. We traced it: it faults while loading the RSA host key (the ed25519 key loads fine, and `ssh-keygen` reads the same RSA key), and with ed25519 only it then fails in its own re-exec step (`recv_rexec_state: ssh_msg_recv failed`). Both are inside the QNX-supplied binary. The demo and tests use DoIP/SOME-IP, not SSH, so nothing depends on it.
- The QEMU cluster's speed comes from its own vehicle simulation, so it can differ from the
  speed posted to the physical cluster; the cruise state is shared.

## License

Our code is licensed under the GNU AGPL-3.0, with a commercial licence available (`COMMERCIAL_LICENSE.md`). No QNX software is redistributed: this repository contains no QNX boot
images, binaries, headers or BSP sources. Everything is rebuilt from our sources with the judge's
own QNX SDP 8.0 install.
