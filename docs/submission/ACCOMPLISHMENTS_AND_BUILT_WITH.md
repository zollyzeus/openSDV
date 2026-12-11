## Accomplishments that we're proud of

- **Real QNX, not a mock.** The ECUs are native QNX SDP 8.0 processes built on message-passing IPC, the name service, shared memory, real-time `SIGEV_PULSE` timers on a `SCHED_RR` thread, `slog2` and the QNX Screen API. A six-domain QNX hypervisor topology runs over virtio-net, and everything rebuilds from source with your own SDP install.
- **QNX on a physical board.** A Raspberry Pi 4 running QNX 8.0 hosts a mouse-operated QNX Screen head unit that starts at boot from `/boot/onboot`. Real clicks on it set cruise control, and the cluster follows.
- **Three real boards in one verified chain.** A Sabre Lite instrument cluster, a UDOO Neo Android head unit and the QNX Pi head unit run from the same CAN and SOME/IP signals as the simulation. 16 hardware-in-the-loop tests pass.
- **84 integration tests, one command to reproduce.** `judge_demo.sh` boots QNX in QEMU, waits for a real DoIP routing-activation response, then runs the ECU tests and the DiagLib formal cases against the live guest.
- **AI that drives a live ECU.** The MCP server exposes 35 tools, 11 of them talking straight to the QNX ECU over DoIP and SOME/IP. Claude runs a cruise-control scenario, sets a target and reads the speed ramp from plain English. It can also write a test from one sentence and run it.
- **Bugs found on hardware, fixed on hardware.** A wrong CAN message layout in the cluster decoder, a duplicate CAN ID, a BGR framebuffer, a duplicate-delivery bug in cruise control and an `mkifs` script quirk were all found by running on real systems.
- **A codelab that works.** All 8 steps were run from a clean checkout, which found 11 gaps. Each was fixed and re-tested.
- **Honest limits.** The known issues, including a QNX-supplied `sshd` that crashes at boot, are documented with a root-cause trace rather than hidden.
- **Open by design.** AGPL-3.0 with a commercial licence option, and no QNX software redistributed.

## Built with

**Languages**
C (QNX ECUs, head unit, cluster), Python (hub, tests, MCP server, tooling), Java (Android head unit), JavaScript, HTML and CSS (web panel), Bash and Make (build and run scripts).

**QNX platform and tooling**
QNX SDP 8.0, `qcc` 12.2 (x86_64 and aarch64le), `mkifs`, `mkqnximage`, `qvm` (QNX Hypervisor), QNX Screen, `slog2`, QNX IPC (channels, pulses, name service), POSIX shared memory, `SCHED_RR`.

**Hardware and virtualization**
QEMU with KVM, Raspberry Pi 4 (QNX), NXP i.MX6 Sabre Lite (cluster), UDOO Neo with Android 6.0.1 (head unit), Kvaser CAN interface, virtual CAN (`vcan`/SocketCAN).

**Protocols and standards**
DoIP (ISO 13400-2), UDS (ISO 14229), SOME/IP and SOME/IP-SD, `ara::com` (AUTOSAR Adaptive, a subset), CAN and CAN FD, DBC, XCP and A2L, ARXML, COVESA VSS 4.0, MCP (Model Context Protocol).

**Frameworks and libraries**
Flask, Flask-SocketIO and Server-Sent Events (web panel), FastMCP / `mcp` Python SDK, pytest, python-can, canmatrix, asammdf, NumPy, Paramiko, Prometheus client, Android SDK tools (`aapt`, `d8`, `apksigner`).

**AI**
Claude (via MCP) for AI-driven test generation and execution. Claude Code for development assistance.

**APIs**
MCP tool API (35 tools), REST and SSE endpoints for the panel and VSS vehicle API, DoIP/UDS and SOME/IP wire protocols.

**Cloud services**
None are required. openSDV runs entirely on a laptop with QEMU, and the only outside services are the Claude client for the MCP tools and GitHub for hosting the source.

**Devpost tags (copy and paste)**
`qnx`, `qnx-sdp-8`, `qnx-hypervisor`, `qnx-screen`, `c`, `python`, `java`, `javascript`, `flask`, `pytest`, `mcp`, `claude`, `someip`, `doip`, `uds`, `autosar`, `can`, `raspberry-pi`, `qemu`, `android`, `embedded`, `automotive`
