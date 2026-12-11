Image gallery order and captions (all 3:2, PNG, under 1 MB each)

1. 01_overview.png: openSDV, AI-native ECU validation running natively on QNX.
2. 02_architecture_six_domains.png: One core, six QNX hypervisor domains, three real boards, AI (Claude) via MCP.
3. 03_three_layers.png: Three layers: AI tooling, QNX hypervisor SIL, HIL hardware.
4. 04_qnx_apis.png: Nine QNX API surfaces used in the shipped source (hypervisor, IPC, shared memory, Screen, slog2, SDP 8.0 toolchain).
5. 05_soa_someip_aracom.png: SOME/IP service discovery, ara::com Skeleton/Proxy and a COVESA VSS API.
6. 06_three_real_boards.png: Verified chain from QEMU SIL to a Sabre Lite cluster, a Raspberry Pi 4 running QNX, and an optional UDOO Neo Android head unit.
7. 07_qnx_head_unit_raspberry_pi4.png: The QNX head unit running on a Raspberry Pi 4 under QNX SDP 8.0 (QNX Screen, mouse operated): climate and cruise control, 22 C, A/C on, cruise SET at 62 km/h, hub 192.168.1.15.
8. 08_ai_mcp_qnx_ecu.png: Claude drives the live QNX ECU through 35 MCP tools (11 QNX-native).
9. 09_test_evidence.png: 84 integration tests, 20 ECU tests, 5 DiagLib cases.
10. 10_cluster_qnx_sil.png: Instrument cluster rendered by the QNX Screen API in the QEMU simulation(SIL).
11. 11_cluster_sabre_lite_hil.png: The same signals driving the physical Sabre Lite based Linux Instrument Cluster (framebuffer pulled over SSH).
12. 12_android_head_unit_optional.png: Optional UDOO Neo Android head unit sharing the same SOME/IP hub.
13. 13_judge_demo_run.png: judge_demo.sh output: QNX SDP 8.0 boots in QEMU, 20 ECU tests and 5 DiagLib cases pass.
14. 14_three_displays_in_sync.png: One cruise-control SET on the Raspberry Pi QNX head unit shows on the Sabre Lite and QEMU clusters through the shared SOME/IP hub.
15. 15_diaglib_test_report.png: DiagLib HTML test report: 5 of 5 UDS cases pass against the QNX SDP 8.0 ECU.
