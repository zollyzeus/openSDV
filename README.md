# openSDV — AI-Augmented SDV Developer Platform on QNX

> Open-source replacement for commercial desktop applications for automotive network simulation and virtual-ECU-based product development. AI-native, with ECUs running natively on QNX SDP 8.0 (QEMU, a six-domain hypervisor, and a Raspberry Pi 4) over DoIP, SOME/IP-SD, ara::com and native IPC, with simultaneous SIL and HIL verification.

**QNX Hackathon 2026 · GNU AGPL-3.0 (commercial licence available, see COMMERCIAL_LICENSE.md)**

## Platform Architecture

```mermaid
flowchart TB
    subgraph Tools["Layer 3 — openSDV Tooling & AI"]
        AI["Claude AI\nMCP Server\n35 tools"]
        Panel["Panel SSE\nBrowser UI"]
        Tests["pytest + diaglib\n18+11 tests"]
        RF["ReqForge\nARXML"]
        VSS["VSS Gateway\n19 VSS paths"]
    end

    subgraph SIL["Layer 2 — QNX Hypervisor SIL  (QEMU q35+KVM, 8-core, 8G)"]
        ADAS["ADAS Hub\nASIL C/D\nDoIP :13400 | ara::com\nshm_open /opensdv_bms_state"]
        Cockpit["Cockpit\nASIL B\nQNX Screen 800×480\nSOME/IP 0x0003"]
        BCM["Body/BCM\nASIL A/B\nSOME/IP svc 0x0004\nIC_HMI + SafetyPack"]
        PT["Powertrain\nASIL C/D\nBMS+Motor\nSOME/IP 0x0006"]
        GW["CAN Gateway\nQM\nCAN-UDP :30506/7"]
        TCU["Connectivity/TCU\nQM\nJSON :9090\nDoIP proxy :9091"]
    end

    subgraph HIL["Layer 1 — HIL Hardware"]
        SL["Sabre Lite i.MX6Q\nLinux ARM\nic_hil_openhmi\n1920×1080 fb · 192.168.1.11"]
        UDOO["UDOO Neo Full\nAndroid 6.0.1 · i.MX6SoloX\nClimateHU APK\n192.168.1.12"]
        HPanel["HIL Injector Panel\nhil_panel.html\nCAN :9201 · fb :9202"]
    end

    AI -->|"DoIP TCP :13400 / UDS"| ADAS
    Panel -->|"SOME/IP-SD :30490 / SSE"| ADAS
    Tests -->|"pytest + diaglib"| ADAS
    RF -->|"ARXML / SWC gen"| ADAS
    VSS -->|"Vehicle.* paths"| ADAS

    ADAS <-->|"virtio-net P2P"| Cockpit
    ADAS <-->|"virtio-net P2P"| BCM
    ADAS <-->|"virtio-net P2P"| PT
    ADAS <-->|"virtio-net P2P"| GW
    ADAS <-->|"virtio-net P2P"| TCU

    GW -->|"vcan0 → Kvaser → FlexCAN 500k"| SL
    UDOO -->|"SOME/IP svc 0x0007\nEthernet UDP :30504"| SL
    HPanel -->|"SocketCAN / fb pull"| SL

    classDef tool fill:#1a2540,stroke:#4f8ef7,color:#e8ecf0
    classDef qnx  fill:#0a1a28,stroke:#009bde,color:#e8ecf0
    classDef hil  fill:#0a1a10,stroke:#34c77b,color:#e8ecf0
    classDef android fill:#1a1500,stroke:#f7b84f,color:#e8ecf0
    classDef panel fill:#1a1030,stroke:#7c5cf7,color:#e8ecf0
    class AI,Panel,Tests,RF,VSS tool
    class ADAS,Cockpit,BCM,PT,GW,TCU qnx
    class SL hil
    class UDOO android
    class HPanel panel
```

## Build and run

- **QNX version:** QNX SDP 8.0 (bring your own install; nothing from QNX is redistributed).
- **Targets:** QEMU x86_64 for the ECUs and the six-domain hypervisor; **Raspberry Pi 4 (aarch64) running QNX 8.0** for the QNX Screen head unit (the QNX hardware target). The Sabre Lite cluster and the UDOO Neo Android head unit are optional hardware-in-the-loop extras.
- **Toolchain:** `qcc` 12.2 (`-Vgcc_ntox86_64`, `-Vgcc_ntoaarch64le`), `mkifs`, `mkqnximage`, `qvm`; Python 3 on the host.

```bash
source ~/qnx800/qnxsdp-env.sh
cd QNX/ecu && make && cp qnx_cruise_ecu /tmp/qnx_cruise_ecu_build
cd ../images/qemu-x86
mkqnximage --type=qemu --arch=x86_64 --boot-mode=qemu --ip=dhcp --cpu=2 --ram=2G --noprompt --force --build
bash judge_demo.sh        # boots QNX in QEMU, runs 20 ECU tests + 5 DiagLib cases
```

## Where to look

- `QNX/README.md`: QNX evidence (APIs, files, build and run), `QNX/hu/README.md`: the Raspberry Pi head unit.
- `docs/codelab.html`: the 8-step codelab. `EVIDENCE.md`: test evidence. `MCP_SERVER.md`: the 35-tool MCP server.
- `docs/submission/`: the Devpost text and recorded test runs.

## License

GNU AGPL-3.0 (see `LICENSE`); a commercial licence is available (`COMMERCIAL_LICENSE.md`).
