# QNX Cruise-Control ECU

Native QNX SDP 8.0 ECU daemon for the openSDV hackathon demo.

## What it does

| Layer | Technology | Detail |
|-------|-----------|--------|
| Diagnostics | DoIP (ISO 13400-2) over TCP :13400 | UDS sessions from openSDV host |
| Signals | SOME/IP over UDP :30500 | Vehicle speed + CC state @ 10 Hz |
| Internal | QNX native IPC | ChannelCreate / MsgReceive / MsgReply |

## Build (host, requires QNX SDP 8.0)

```bash
source /path/to/qnx800/qnxsdp-env.sh
export PATH=$QNX_HOST/usr/bin:$PATH
make
```

## Deploy to running QNX VM

```bash
# Terminal 1: start HTTP server
make serve

# Inside QNX (via serial console):
curl http://10.0.2.2:8888/qnx_cruise_ecu -o /tmp/qnx_cruise_ecu
chmod +x /tmp/qnx_cruise_ecu
/tmp/qnx_cruise_ecu &
```

## Test from host (openSDV)

```bash
cd openSDV   # repo root
python3 -m pytest use_cases/cruise_control/08_integration_tests/test_qnx_ecu.py -v
# 20/20 tests pass
```

## UDS services

| SID | Name | DIDs/Routines |
|----|------|---------------|
| 0x10 | DiagnosticSessionControl | sub 0x01/0x03 |
| 0x3E | TesterPresent | sub 0x00/0x80 (0x80 = silent, suppressed) |
| 0x22 | ReadDataByIdentifier | 0x0101 (speed), 0x0102 (CC status) |
| 0x27 | SecurityAccess | level 1 seed/key — requires extended session |
| 0x2E | WriteDataByIdentifier | 0x0102 (set CC target speed) — requires SA unlock |
| 0x31 | RoutineControl | 0x0001 (enable/disable CC) — requires extended session |

## QNX-native APIs used

- `ChannelCreate(0)` — creates a QNX IPC message channel
- `ConnectAttach(0, 0, chid, _NTO_SIDE_CHANNEL, 0)` — attach to own channel
- `MsgReceive(chid, &msg, sizeof(msg), &info)` — blocking receive
- `MsgSend(coid, &req, sizeof(req), &reply, sizeof(reply))` — synchronous IPC
- `MsgReply(rcvid, EOK, &reply, sizeof(reply))` — reply to sender
- `nanosleep()` — POSIX-compatible RTOS sleep
