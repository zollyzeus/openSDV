## Inspiration

Testing the software of a modern vehicle usually means a commercial desktop toolchain: per-seat licences, dongles, Windows-only GUIs, and very little that fits a CI pipeline. Virtual ECUs and hardware-in-the-loop rigs are priced for large OEMs, so students, start-ups and small suppliers often cannot afford to test the way the industry does.

I wanted an open alternative that a single engineer can run on a laptop and then point at real hardware. QNX was the obvious place to make that real. It is what many cockpit and safety ECUs run, yet nearly every open test tool stops at Linux. And AI assistants are now good enough to write and run tests, if they have honest, structured access to a live ECU.

## What it does

openSDV is an open-source replacement for commercial desktop applications for automotive network simulation and virtual-ECU-based product development. It adds AI-native validation, and the ECUs run natively on QNX SDP 8.0.

- **Native QNX ECUs:** a cruise-control ECU and vehicle-domain ECUs using message-passing IPC, name service, shared memory, real-time pulse timers, `slog2` and the QNX Screen API. A six-domain QNX hypervisor topology runs over virtio-net.
- **Real protocols:** DoIP and UDS diagnostics, SOME/IP with service discovery, an `ara::com`-style Skeleton/Proxy binding, and a COVESA VSS vehicle API.
- **Three real boards:** a Sabre Lite instrument cluster, a UDOO Neo Android head unit, and a Raspberry Pi 4 running QNX with a mouse-operated QNX Screen head unit. Simulation and hardware are driven by the same CAN and SOME/IP signals.
- **AI in the loop:** an MCP server with 35 tools (11 of them talk directly to the QNX ECU) lets Claude run scenarios, write a test from one English sentence and execute it on the live ECU.
- **Evidence:** 84 integration tests, 16 hardware-in-the-loop tests, and a one-command `judge_demo.sh` that boots QNX in QEMU and runs the ECU tests.

## How I built it

The host side is Python: a hub, a web panel, a DiagLib UDS test library, pytest integration and the MCP server. The ECU side is C, cross-compiled with `qcc` for x86_64 (QEMU) and aarch64 (Raspberry Pi 4), packaged with `mkifs` and `mkqnximage`, and split across guests with `qvm`. A shared HVAC and cruise hub is the single source of truth for climate and cruise state, so both head units and the cluster stay consistent. I built it with Claude Code as a pair-programming partner for protocol code, hardware bring-up and test generation, then checked everything by running it.

## Challenges

- **Getting QNX to talk at all:** no serial output from the hypervisor until I switched to an ISA serial port and adjusted the multiboot image flags. A `}` inside a startup script block ended the block early in `mkifs` and broke an image build.
- **Real hardware disagrees with simulation:** the cluster's framebuffer is BGR, CAN IDs mix decimal and hex, the Android head unit needed unicast because multicast does not cross its Ethernet interface, and a duplicate-delivery bug in cruise control showed up only on the physical boards.
- **A wrong decoder:** the cluster's CAN message layout was wrong and had a duplicate CAN ID. The tests caught it, and only because they ran against the hardware.
- **A stateful ECU makes tests flaky:** speed ramps toward its target, so a test that assumed a starting speed failed intermittently. I rewrote it relative to the current speed.
- **A QNX-supplied `sshd` that crashes at boot:** I traced it to RSA host-key loading inside the shipped binary and designed the demo and tests to use DoIP and SOME/IP instead, rather than hide it.
- **Documentation that only works on my machine:** running the codelab from a clean checkout found 11 gaps, including a broken build backend, a missing `-lslog2`, security-unlock steps that were skipped and an MCP server that registered no tools under `python -m`. All are fixed.

## What I learned

QNX's microkernel model makes multi-domain testing natural: message passing gives bounded latency and clear failure isolation, and the hypervisor turns "six ECUs" into six processes on one laptop. I learned that an AI test assistant is only as good as the structure of the tool it drives. Small, typed, honest tools (read this DID, set that target, snapshot SOME/IP) work far better than a free-form shell. And the most valuable test is the one that runs on the real board, because every bug above was invisible in simulation.

## What's next

Run the QNX head unit inside the simulated guest, move the Sabre Lite cluster to QNX, add an A2L browser for measurement, OTA flash validation (UDS 0x34/0x36/0x37), CI that boots QNX in QEMU on every pull request, and ISO 26262 evidence generated from ARXML requirements.

Open source under AGPL-3.0 (commercial licence available). No QNX software is redistributed: you rebuild everything with your own QNX SDP 8.0 install.
