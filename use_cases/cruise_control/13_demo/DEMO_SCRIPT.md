# openSDV × QNX SDP 8.0 — Demo Narration Script
# 3-minute YouTube video · QNX Global Hackathon 2026

---

## Recording setup

| Setting | Value |
|---------|-------|
| Resolution | 1920 × 1080 (or 2560 × 1440 for 4K upload) |
| Terminal | 120 cols × 36 rows · dark theme · 16px JetBrains Mono |
| Font zoom | 130% so code is legible at YouTube thumbnail size |
| Screen share | Full-screen terminal only (no desktop frame) |
| Audio | Voiceover only — no mic noise, no keyboard clicks |
| Run script | `./run_demo.sh --auto` or use Enter-advance mode for more control |

---

## Storyboard & narration

### [0:00–0:20] — Hook / title card

**Screen:** ASCII title banner  
**Narration:**

> "What if you could point an AI at a live QNX embedded ECU and say — in plain English — *'check if cruise control works'*?
> That's what I built for the QNX Global Hackathon.
> I'm going to show you how openSDV connects Python, DoIP, SOME/IP, and Claude's MCP server to test a native QNX SDP 8.0 ECU in three minutes."

---

### [0:20–0:50] — BEAT 1: QNX ECU auto-starts in QEMU

**Screen:** `pidin | grep qnx_cruise` output showing the running process  
**Narration:**

> "The ECU is a native QNX daemon cross-compiled with qcc for x86_64.
> It uses QNX-native IPC — ChannelCreate, MsgReceive, MsgReply — alongside a DoIP TCP server and a SOME/IP UDP publisher.
> It's embedded directly in the IFS boot image so it starts automatically on every boot.
> QEMU is running in TCG mode — no KVM needed — with port 13400 forwarded to the host for DoIP."

---

### [0:50–1:20] — BEAT 2: openSDV connects via DoIP

**Screen:** `qnx_ecu_status()` output, then `qnx_send_uds('220101')` raw UDS read  
**Narration:**

> "openSDV connects directly to the ECU over DoIP — ISO 13400-2.
> qnx_ecu_status does the DoIP routing activation handshake and reads two DIDs in one shot.
> The ECU is at 90 km/h with cruise control active.
> I can also send raw UDS bytes — here, ReadDataByIdentifier 0x0101 — and get a decoded response back."

---

### [1:20–1:50] — BEAT 3: DiagLib formal test suite

**Screen:** `run_diaglib.py` console output — 5 PASS in 0.2 s  
**Narration:**

> "openSDV's DiagLib framework gives you structured test cases with named steps, assertions, and timing.
> Five test cases cover the full CruiseControl diagnostic spec:
> session control, speed DID reads, CC activation, write-readback, and negative responses.
> Each one maps to a software requirement. All five pass in under 200 milliseconds.
> The runner also generates a self-contained HTML report you can drop into a CI artifact."

---

### [1:50–2:20] — BEAT 4: MCP + Claude drives the ECU

**Screen:** Simulated MCP tool calls — scenario run, target set, SOME/IP snapshot with trend  
**Narration:**

> "Here's the AI integration.
> openSDV runs an MCP server with 35 tools — including 8 that connect directly to the QNX ECU.
> When you tell Claude 'run the CC activation test, then set the target to 100 km/h and watch the speed' —
> it calls qnx_run_scenario, qnx_set_cc_target, and qnx_someip_snapshot in sequence.
> The SOME/IP snapshot catches the ECU publishing vehicle signals at 100 millisecond intervals.
> You can see the speed ramping up — 90, 92, 94 — trending toward the new 100 km/h target."

---

### [2:20–2:50] — BEAT 5: Claude generates TC_CC_006 live

**Screen:** TC_CC_006 running inline — PASS shown with Δ speed  
**Narration:**

> "The most important capability is test generation.
> I asked Claude: 'write a test case that fails if speed doesn't increase by at least 5 km/h within 2 seconds of enabling cruise control.'
> Claude called qnx_read_speed, observed the ECU's behavior, then wrote TC_CC_006.
> It samples SOME/IP packets for 2 seconds and asserts the delta.
> Let's run it now — PASS, speed went from 86 to 93 km/h, a delta of 7.
> That test went from natural language to passing in under 60 seconds."

---

### [2:50–3:00] — Outro

**Screen:** Outro ASCII box — project summary  
**Narration:**

> "openSDV: a host-based developer tool that brings AI test generation to native QNX ECUs.
> QNX SDP 8.0, DoIP, SOME/IP, QNX IPC, DiagLib, MCP — all open source.
> Links in the description."

---

## Post-recording checklist

- [ ] Upload to YouTube as unlisted, add to Devpost submission
- [ ] Title: "openSDV × QNX SDP 8.0 — AI-Powered ECU Testing in 3 Minutes"
- [ ] Description: paste from EVIDENCE.md intro + link to GitHub + Devpost
- [ ] Thumbnail: title card screenshot from 0:00 (the gold ASCII box)
- [ ] Chapters: paste timecodes above into YouTube chapter field
- [ ] Add to Devpost: Video URL field + embed

---

## YouTube chapter markers (paste into description)

```
0:00 Intro — AI-powered QNX ECU testing
0:20 QNX SDP 8.0 booting in QEMU
0:50 openSDV connects via DoIP
1:20 DiagLib: 5 formal test cases, 5 PASS
1:50 MCP + Claude drives the ECU
2:20 AI generates TC_CC_006 live
2:50 Summary
```

## Full-stack demo with the QNX head unit (Dec 2026)

Bring everything up with one command (Raspberry Pi 4 running the QNX head unit starts it at boot; UDOO Android head unit
and Sabre Lite cluster on the LAN):

```bash
tools/start_stack.sh 4            # SIL + HIL + Pi sink; BOARD_IP (Sabre Lite, default 192.168.1.7) and PI_IP (default 192.168.1.11) can be overridden
curl -s localhost:9201            # hub state; HIL panel at http://localhost:9000/hil
```

Check, in this order:

1. Post a speed (panel, or `curl -d '{"speed":62}' localhost:9201`), then on the Pi click `-`, the A/C switch, fan `+`,
   **SET** (cruise captures the posted speed), `+5`, **CANCEL**.
2. The UDOO Android head unit, the Android emulator head unit, the Sabre Lite cluster (`curl localhost:9202/capture`) and the
   QEMU cluster (QMP `screendump`) all follow the hub (temp, A/C, fan, cruise set speed).
3. Known gap: the QNX head unit does not run inside the QNX QEMU guest yet (guest built without graphics); SIL uses the
   Android emulator head unit.

Recorded material: `live/qnxhu/` holds the step-by-step captures (Pi via VNC with real clicks, Sabre Lite, QEMU).
Videos: `python3 make_live_demo.py` (full, with the QNX head unit beat) and `python3 make_3min_demo.py` (3-minute overview).
Slides: `python3 make_pptx.py`, then render with `soffice --headless --convert-to pdf` and `pdftoppm -r 192 -png` into `slides_live/`.
