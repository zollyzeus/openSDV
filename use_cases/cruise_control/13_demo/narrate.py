#!/usr/bin/env python3
"""Generate TTS narration audio for all 4 openSDV demo videos.

Uses Microsoft Edge Neural TTS (en-US-GuyNeural) — crisp, professional male voice.
Outputs per-beat MP3s and a merged narration MP3 per demo.
Also writes a timing JSON used by record_demo.sh to sync terminal and audio.

Usage:
    python3 narrate.py              # generate all demos
    python3 narrate.py --demo A     # just the security scanner demo
"""

import argparse
import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

try:
    import edge_tts
except ImportError:
    sys.exit("edge-tts not found. Run:  pip install edge-tts")

VOICE = "en-US-GuyNeural"
RATE  = "+0%"   # nominal speaking speed
VOLUME = "+0%"

HERE = Path(__file__).parent
AUDIO_DIR = HERE / "audio"

# ── Narration text per demo, per beat ────────────────────────────────────────

DEMOS = {
    "main": {
        "title": "openSDV × QNX SDP 8.0 — AI-Powered ECU Testing",
        "script": "run_demo.sh",
        "beats": [
            {
                "id": "hook",
                "label": "Hook / title card",
                "text": (
                    "What if you could point an AI at a live QNX embedded ECU and say — "
                    "in plain English — 'check if cruise control works'? "
                    "That's what I built for the QNX Global Hackathon. "
                    "I'm going to show you how openSDV connects Python, DoIP, SOME/IP, and "
                    "Claude's MCP server to test a native QNX SDP 8.0 ECU in three minutes."
                ),
            },
            {
                "id": "beat1",
                "label": "QNX ECU auto-starts in QEMU",
                "text": (
                    "The ECU is a native QNX daemon cross-compiled with qcc for x86 64. "
                    "It uses QNX-native IPC — ChannelCreate, MsgReceive, MsgReply — "
                    "alongside a DoIP TCP server and a SOME/IP UDP publisher. "
                    "It's embedded directly in the IFS boot image so it starts automatically on every boot. "
                    "QEMU is running in TCG mode — no KVM needed — with port 13400 forwarded to the host for DoIP."
                ),
            },
            {
                "id": "beat2",
                "label": "openSDV connects via DoIP",
                "text": (
                    "openSDV connects directly to the ECU over DoIP — ISO 13400-2. "
                    "qnx_ecu_status does the DoIP routing activation handshake and reads two DIDs in one shot. "
                    "The ECU is at 90 kilometres per hour with cruise control active. "
                    "I can also send raw UDS bytes — here, ReadDataByIdentifier 0x0101 — "
                    "and get a decoded response back."
                ),
            },
            {
                "id": "beat3",
                "label": "DiagLib formal test suite",
                "text": (
                    "openSDV's DiagLib framework gives you structured test cases with named steps, assertions, and timing. "
                    "Five test cases cover the full CruiseControl diagnostic spec: "
                    "session control, speed DID reads, CC activation, write-readback, and negative responses. "
                    "Each one maps to a software requirement. All five pass in under 200 milliseconds. "
                    "The runner also generates a self-contained HTML report you can drop into a CI artifact."
                ),
            },
            {
                "id": "beat4",
                "label": "MCP + Claude drives the ECU",
                "text": (
                    "Here's the AI integration. "
                    "openSDV runs an MCP server with 35 tools — 27 platform tools and 8 that connect directly to the QNX ECU. "
                    "When you tell Claude: 'run the CC activation test, then set the target to 100 kilometres per hour "
                    "and watch the speed' — it calls qnx_run_scenario, qnx_set_cc_target, and qnx_someip_snapshot in sequence. "
                    "The SOME/IP snapshot catches the ECU publishing vehicle signals at 100 millisecond intervals. "
                    "You can see the speed climbing step by step toward the new target."
                ),
            },
            {
                "id": "beat4b",
                "label": "SOME/IP → IC cluster live bridge",
                "text": (
                    "Here's the full-stack moment. "
                    "We start the SOME/IP bridge — a single Python script that listens on UDP port 30500 "
                    "and forwards every QNX ECU notification directly to the instrument cluster display. "
                    "With the bridge running, the IC's speed gauge is no longer driven by a test script "
                    "— it's driven by the live QNX ECU. "
                    "I set the cruise control target to 100 kilometres per hour, "
                    "and you can watch the speed climb in real time on both the SOME/IP snapshot "
                    "and the IC cluster window simultaneously. "
                    "QNX ECU, SOME/IP, bridge, UART, bare-metal renderer — all in one chain."
                ),
            },
            {
                "id": "beat5",
                "label": "Claude generates TC_CC_006 live",
                "text": (
                    "The most important capability is test generation. "
                    "I asked Claude: 'write a test case that fails if speed doesn't increase by at least 5 "
                    "kilometres per hour within 2 seconds of raising the cruise control target.' "
                    "Claude observed the ECU's behaviour, then wrote TC_CC_006. "
                    "It reads the current speed, sets a new target 20 kilometres per hour higher, "
                    "then samples SOME/IP packets for 2 seconds and asserts the delta. "
                    "PASS — the speed climbs well past the 5 kilometre-per-hour threshold. "
                    "That test went from natural language to passing in under 60 seconds."
                ),
            },
            {
                "id": "outro",
                "label": "Outro",
                "text": (
                    "openSDV: a host-based developer tool that brings AI test generation to native QNX ECUs. "
                    "QNX SDP 8.0, DoIP, SOME/IP, name_attach IPC, DiagLib, MCP, and a live IC cluster bridge — all open source. "
                    "Links in the description."
                ),
            },
        ],
    },

    "A": {
        "title": "openSDV — ISO/SAE 21434 Cybersecurity Scanner",
        "script": "run_demo_security.sh",
        "beats": [
            {
                "id": "beat1",
                "label": "Market framing",
                "text": (
                    "Every automotive OEM shipping a QNX ECU must pass ISO/SAE 21434 cybersecurity engineering "
                    "and produce a Threat Analysis and Risk Assessment — a TARA — for each ECU. "
                    "Commercially, that audit runs through tools like Escrypt EB Guard at eighty to one hundred "
                    "and fifty thousand dollars per seat per year. "
                    "openSDV does it in one command."
                ),
            },
            {
                "id": "beat2",
                "label": "ECU confirm",
                "text": (
                    "Our QNX SDP 8.0 cruise control ECU is running in QEMU right now. "
                    "Let's confirm it's reachable over DoIP."
                ),
            },
            {
                "id": "beat3",
                "label": "Seed entropy test",
                "text": (
                    "First let's check that the SecurityAccess seed — the random number the ECU sends back "
                    "when you request a key exchange — is actually random. "
                    "ISO/SAE 21434 flags static seeds as a tampering risk. "
                    "openSDV requests three seeds in a row and checks they differ."
                ),
            },
            {
                "id": "beat4",
                "label": "Full 6-test suite",
                "text": (
                    "Now the full six-test suite, covering every STRIDE threat category: "
                    "Timing side-channel, seed randomness, unauthenticated write, TesterPresent suppression, "
                    "session fencing, and graceful timeout. "
                    "Six pass. Zero fail."
                ),
            },
            {
                "id": "beat5",
                "label": "TARA HTML report",
                "text": (
                    "The HTML report maps each test result directly to its TARA threat entry: "
                    "the asset, the attack vector, the damage scenario, and the defense mechanism. "
                    "One command. One report. No AUTOSAR license required."
                ),
            },
            {
                "id": "beat6",
                "label": "AI session fence via MCP",
                "text": (
                    "And because this is an MCP server, Claude can drive the entire audit by natural language. "
                    "Type: 'Check if RoutineControl is gated behind extended session.' "
                    "Claude calls qnx_check_session_fence, openSDV confirms the ECU rejects it, returns a verdict. "
                    "openSDV — automotive cybersecurity testing. No commercial tools. No compromise."
                ),
            },
        ],
    },

    "B": {
        "title": "openSDV — COVESA VSS Signal Gateway",
        "script": "run_demo_vss.sh",
        "beats": [
            {
                "id": "beat1",
                "label": "Market framing",
                "text": (
                    "The vehicle signal spec — COVESA VSS — is the OEM-neutral signal catalog adopted by BMW, "
                    "Toyota, Rivian and dozens of other manufacturers. "
                    "Instead of hex UDS DID addresses, engineers write 'Vehicle.Speed' or "
                    "'Vehicle.ADAS.CruiseControl.IsActive'. "
                    "The problem: no open-source tool bridges VSS paths to the actual transport layer — "
                    "SOME/IP service IDs or UDS DID addresses. That gap costs forty thousand dollars a year."
                ),
            },
            {
                "id": "beat2",
                "label": "Built-in VSS catalog",
                "text": (
                    "openSDV ships with a built-in COVESA VSS 4.0 catalog covering the cruise control signals. "
                    "Each entry maps a human-readable path to its UDS DID or SOME/IP service ID."
                ),
            },
            {
                "id": "beat3",
                "label": "Live snapshot from QNX ECU",
                "text": (
                    "Now we read live values from our QNX ECU in QEMU. "
                    "openSDV sends DoIP requests under the hood — DID 0x0101 for speed, 0x0102 for CC state — "
                    "and returns them as VSS paths."
                ),
            },
            {
                "id": "beat4",
                "label": "Single-signal query by name",
                "text": (
                    "You can query any signal by its VSS path. "
                    "No DID address. No protocol knowledge required. "
                    "The API reads like the architecture spec."
                ),
            },
            {
                "id": "beat5",
                "label": "Claude queries vehicle via MCP",
                "text": (
                    "And with the MCP server running, Claude can inspect the vehicle the same way: "
                    "'Is cruise control active? What is the current speed?' "
                    "Claude calls vss_read with the VSS path. openSDV resolves to the DID. Returns the answer. "
                    "The LLM reasons about the vehicle using the same vocabulary as the design spec."
                ),
            },
            {
                "id": "beat6",
                "label": "Extending to any OEM VSS tree",
                "text": (
                    "The gateway loads any VSS JSON catalog — a full two-thousand-signal OEM tree works exactly "
                    "the same way. Any ECU with a UDS or SOME/IP transport becomes VSS-queryable."
                ),
            },
        ],
    },

    "C": {
        "title": "openSDV — AUTOSAR ARXML Zero-Hardware SDV Loop",
        "script": "run_demo_arxml.sh",
        "beats": [
            {
                "id": "beat1",
                "label": "Market framing",
                "text": (
                    "The standard SDV development workflow starts with an ARXML architecture spec. "
                    "You define your software components, their signal interfaces, the data types. "
                    "Then a tool like dSPACE SystemDesk reads that ARXML and generates your AUTOSAR "
                    "RTE configuration. VEOS simulates it. That toolchain costs eighty to one hundred "
                    "and twenty thousand dollars per seat. "
                    "openSDV reads the same ARXML for free."
                ),
            },
            {
                "id": "beat2",
                "label": "Parse ARXML",
                "text": (
                    "Here's a real AUTOSAR R4 ARXML file — the CruiseControl system architecture. "
                    "openSDV's extractor finds six software components: CC Controller, Steering Actuator, "
                    "IC Renderer, HU CC Interface, BCM Sensors, and PowerState SWC. "
                    "Fifteen signal port definitions. All from XML, in pure Python."
                ),
            },
            {
                "id": "beat3",
                "label": "Signal flow",
                "text": (
                    "The signal flow tells us which SWC sends which signal to which consumer. "
                    "CC Controller provides CCActive and CC SetSpeed to Steering Actuator. "
                    "BCM Sensors provides VehicleSpeed to CC Controller. "
                    "This is the architecture spec turned into a readable dependency map — "
                    "no AUTOSAR tool required."
                ),
            },
            {
                "id": "beat4",
                "label": "Auto-derived SOME/IP config",
                "text": (
                    "Now openSDV auto-assigns SOME/IP service IDs to each SWC and method IDs to each signal. "
                    "Service 0x0CC0 is CC Controller. Method 0x0001 is CCActive. "
                    "This configuration is derived entirely from the ARXML port definitions. "
                    "No manual BSW configuration. No Elektrobit Tresos."
                ),
            },
            {
                "id": "beat5",
                "label": "Live SOME/IP publisher",
                "text": (
                    "Let's prove it's real. openSDV reads live DID values from the QNX ECU in QEMU — "
                    "vehicle speed, CC state — and publishes them as SOME/IP notifications under the "
                    "ARXML-derived service IDs. Any SOME/IP subscriber on the network receives these by "
                    "service and method ID, without ever knowing the underlying UDS DID addresses. "
                    "Fifty events per second for ten seconds. Zero commercial tools."
                ),
            },
            {
                "id": "beat6",
                "label": "Signal-flow HTML visualization",
                "text": (
                    "Finally — a static HTML visualization of the complete signal flow. "
                    "Provider SWCs on the left. Consumer SWCs on the right. "
                    "Each arrow names the signal, its data type, and the SOME/IP service and method ID. "
                    "ARXML to running QNX system to signal visualization. "
                    "No AUTOSAR license. No dSPACE. No hardware. "
                    "openSDV — the complete SDV development loop, open source."
                ),
            },
        ],
    },
}

# ── TTS generation ────────────────────────────────────────────────────────────

async def synthesise(text: str, path: Path) -> float:
    """Generate MP3 at path; return duration in seconds."""
    communicate = edge_tts.Communicate(text, VOICE, rate=RATE, volume=VOLUME)
    await communicate.save(str(path))
    # measure duration via ffprobe
    result = subprocess.run(
        ["ffprobe", "-v", "quiet", "-show_entries",
         "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True,
    )
    return float(result.stdout.strip() or "0")


def concat_audio(files: list[Path], out: Path, gap_s: float = 0.6):
    """Concatenate MP3 files with a brief silent gap between beats."""
    # build a silent gap file
    gap = out.parent / "_gap.mp3"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i",
         f"anullsrc=r=24000:cl=mono", "-t", str(gap_s),
         "-q:a", "9", "-acodec", "libmp3lame", str(gap)],
        capture_output=True,
    )
    # interleave: beat, gap, beat, gap … beat
    interleaved = []
    for i, f in enumerate(files):
        interleaved.append(f)
        if i < len(files) - 1:
            interleaved.append(gap)
    # write concat list
    lst = out.parent / "_concat.txt"
    lst.write_text("\n".join(f"file '{p.resolve()}'" for p in interleaved))
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0",
         "-i", str(lst), "-c", "copy", str(out)],
        capture_output=True,
    )
    gap.unlink(missing_ok=True)
    lst.unlink(missing_ok=True)


async def generate_demo(key: str, demo: dict, out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    beat_files = []
    timing = {"demo": key, "title": demo["title"], "beats": []}

    print(f"\n{'='*60}")
    print(f"Demo {key}: {demo['title']}")
    print(f"{'='*60}")

    for beat in demo["beats"]:
        mp3 = out_dir / f"{beat['id']}.mp3"
        print(f"  Generating {beat['id']}: {beat['label']} …", end=" ", flush=True)
        dur = await synthesise(beat["text"], mp3)
        print(f"{dur:.1f}s")
        beat_files.append(mp3)
        timing["beats"].append({
            "id": beat["id"],
            "label": beat["label"],
            "audio_file": mp3.name,
            "duration_s": round(dur, 2),
        })

    # merged narration track
    merged = out_dir / "narration.mp3"
    concat_audio(beat_files, merged)
    result = subprocess.run(
        ["ffprobe", "-v", "quiet", "-show_entries",
         "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(merged)],
        capture_output=True, text=True,
    )
    total = float(result.stdout.strip() or "0")
    timing["total_s"] = round(total, 1)
    timing["merged_audio"] = merged.name
    print(f"  → Merged: {merged.name}  ({total:.1f}s total)")

    # timing json
    tj = out_dir / "timing.json"
    tj.write_text(json.dumps(timing, indent=2))
    print(f"  → Timing: {tj.name}")
    return timing


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", choices=["main", "A", "B", "C"],
                        help="Generate only this demo (default: all)")
    args = parser.parse_args()

    keys = [args.demo] if args.demo else list(DEMOS.keys())
    all_timing = {}

    for key in keys:
        demo = DEMOS[key]
        out_dir = AUDIO_DIR / key
        timing = await generate_demo(key, demo, out_dir)
        all_timing[key] = timing

    # write summary
    summary = AUDIO_DIR / "all_timing.json"
    summary.write_text(json.dumps(all_timing, indent=2))
    print(f"\n✓  All done. Timing summary: {summary}")
    print("\nNext step:")
    print("  ./record_all_demos.sh")


if __name__ == "__main__":
    asyncio.run(main())
