#!/usr/bin/env python3
"""
Generate demo videos from REAL captured terminal content (demo_screens.py)
using ffmpeg lavfi (no X11 needed). Each beat shows the actual command run
and its actual captured output against the live QNX ECU, revealed line by
line in sync with the beat's narration window from timing.json.
"""
import json, os, subprocess, sys
from demo_screens import SCREENS

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../.."))
AUDIO_DIR = os.path.join(REPO, "use_cases/cruise_control/13_demo/audio")
VIDEO_DIR = os.path.join(REPO, "use_cases/cruise_control/13_demo/videos")
FONT_B = "/usr/share/fonts/truetype/ubuntu/Ubuntu-B.ttf"
FONT_R = "/usr/share/fonts/truetype/ubuntu/Ubuntu-R.ttf"
FONT_MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
FONT_MONO_B = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"

W, H = 1920, 1080
TERM_X, TERM_Y = 80, 170
TERM_W, TERM_H = 1760, 820
LINE_H = 30

# "split" beat: narrow terminal left + IC screenshot right
SPLIT_TERM_W = 860        # terminal width in split mode
SPLIT_IMG_X  = 960        # screenshot left edge
SPLIT_IMG_W  = 920        # screenshot display width
SPLIT_IMG_H  = int(920 * 720 / 1920)  # = 345  (preserve 1920×720 AR)

CAPTURES_DIR = os.path.join(REPO, "use_cases/cruise_control/18_vf_features/demo_loops/captures")

COLOR = {
    "gold":  "#FFD700",
    "green": "#5FD38D",
    "cyan":  "#5FD3F3",
    "red":   "#FF6B6B",
    "dim":   "#6B7280",
    "fg":    "#D8DEE9",
}

os.makedirs(VIDEO_DIR, exist_ok=True)


def esc(s: str) -> str:
    # Unquoted drawtext value. Escaping needs differ per character (verified
    # empirically against this ffmpeg build): ':' and '"' need a DOUBLE
    # backslash (they survive the filtergraph-level unescape and must still
    # be escaped for drawtext's own text parser, or a bare ':' gets misread
    # as the next key=value separator). ',' ';' '[' ']' '%' need only a
    # SINGLE backslash — doubling those breaks parsing instead of fixing it.
    # A bare apostrophe (e.g. "What's") makes drawtext enter its own internal
    # quoted-text mode regardless of any backslash in front of it, consuming
    # everything up to the NEXT apostrophe it finds — which is the opening
    # quote of a later enable='between(...)' clause in the same filter chain —
    # silently corrupting the render (no ffmpeg error) rather than failing.
    # Sidestep it entirely: use a typographic apostrophe, which has no special
    # meaning to the parser and reads better in a rendered video anyway.
    s = s.replace("'", "’")
    s = s.replace("\\", "\\\\")
    s = s.replace(":", "\\\\:")
    s = s.replace('"', '\\\\"')
    s = s.replace(",", "\\,")
    s = s.replace(";", "\\;")
    s = s.replace("[", "\\[")
    s = s.replace("]", "\\]")
    s = s.replace("%", "\\%")
    return s


def classify(line: str, is_code: bool):
    if is_code:
        return COLOR["dim"]
    s = line.strip()
    if s.startswith("$ "):
        return COLOR["cyan"]
    if "0 FAIL" not in s and "FAIL" in s:
        return COLOR["red"]
    if s.startswith("✓") or "PASS" in s or s.startswith("[PASS]"):
        return COLOR["green"]
    return COLOR["fg"]


def terminal_chrome_filters(title: str, t0: float, t1: float):
    """Dark terminal window: title bar + traffic-light dots + body border.
    Must be time-gated to this beat's window — otherwise a later beat's
    unconditional chrome redraw paints over every earlier beat's text for
    the whole video (box fills have no concept of "only when visible")."""
    en = f"enable='between(t,{t0:.2f},{t1:.2f})'"
    parts = []
    # body background
    parts.append(
        f"drawbox=x={TERM_X}:y={TERM_Y}:w={TERM_W}:h={TERM_H}:"
        f"color=#0d1117@1.0:t=fill:{en}"
    )
    # title bar
    parts.append(
        f"drawbox=x={TERM_X}:y={TERM_Y-44}:w={TERM_W}:h=44:"
        f"color=#1c2128@1.0:t=fill:{en}"
    )
    # traffic lights
    for i, c in enumerate(["#FF5F57", "#FEBC2E", "#28C840"]):
        cx = TERM_X + 24 + i * 26
        parts.append(
            f"drawbox=x={cx}:y={TERM_Y-44+15}:w=14:h=14:color={c}@1.0:t=fill:{en}"
        )
    # title text
    parts.append(
        f"drawtext=fontfile='{FONT_MONO}':text={esc(title)}:fontsize=20:"
        f"fontcolor=#8B949E:x={TERM_X+110}:y={TERM_Y-44+12}:{en}"
    )
    return parts


def build_split_filters(beat, t0, t1, img_infos):
    """Split beat: narrow terminal on left, IC screenshot on right.
    Appends (path, x, y, w, h, t0, t1) to img_infos for later overlay."""
    filters = []
    en = f"enable='between(t,{t0:.2f},{t1:.2f})'"

    # Narrow terminal chrome (left half)
    filters.append(
        f"drawbox=x={TERM_X}:y={TERM_Y}:w={SPLIT_TERM_W}:h={TERM_H}:"
        f"color=#0d1117@1.0:t=fill:{en}"
    )
    filters.append(
        f"drawbox=x={TERM_X}:y={TERM_Y-44}:w={SPLIT_TERM_W}:h=44:"
        f"color=#1c2128@1.0:t=fill:{en}"
    )
    for i, c in enumerate(["#FF5F57", "#FEBC2E", "#28C840"]):
        cx = TERM_X + 24 + i * 26
        filters.append(
            f"drawbox=x={cx}:y={TERM_Y-44+15}:w=14:h=14:color={c}@1.0:t=fill:{en}"
        )
    title_txt = f"bash — openSDV demo — {beat.get('_demo_key', '')}"
    filters.append(
        f"drawtext=fontfile='{FONT_MONO}':text={esc(title_txt)}:fontsize=20:"
        f"fontcolor=#8B949E:x={TERM_X+110}:y={TERM_Y-44+12}:{en}"
    )

    # Vertical divider
    filters.append(
        f"drawbox=x={SPLIT_IMG_X-14}:y={TERM_Y-44}:w=1:h={TERM_H+44}:"
        f"color=#333333@0.9:t=fill:{en}"
    )

    # Right panel: screenshot background + caption + border
    img_path = os.path.join(CAPTURES_DIR, beat["screenshot"])
    img_x = SPLIT_IMG_X + 10
    img_y = (H - SPLIT_IMG_H) // 2
    img_w = SPLIT_IMG_W
    img_h = SPLIT_IMG_H
    cap = beat.get("caption", "IC cluster display")
    cap_y = img_y - 34

    # Panel background (slightly larger than image)
    filters.append(
        f"drawbox=x={img_x-6}:y={img_y-6}:w={img_w+12}:h={img_h+12}:"
        f"color=#1c2128@1.0:t=fill:{en}"
    )
    # Panel border
    filters.append(
        f"drawbox=x={img_x-6}:y={img_y-6}:w={img_w+12}:h={img_h+12}:"
        f"color=#444444@1.0:t=2:{en}"
    )
    # Caption above panel
    filters.append(
        f"drawtext=fontfile='{FONT_R}':text={esc(cap)}:fontsize=20:"
        f"fontcolor=#888888:x={img_x}:y={cap_y}:{en}"
    )

    # Terminal rows (truncated to 78 chars for narrow terminal)
    rows = []
    for bi, block in enumerate(beat["blocks"]):
        if bi > 0:
            rows.append(("", False))
        if block.get("cmd"):
            rows.append((f"$ {block['cmd']}", False))
        for cl in block.get("code", []):
            rows.append((cl, True))
        for ol in block.get("output", []):
            rows.append((ol, False))

    D = t1 - t0
    n = max(len(rows), 1)
    reveal_span = max(D - 2.5, 1.0)
    line_delay = min(0.22, reveal_span / n)

    y = TERM_Y + 24
    for i, (text, is_code) in enumerate(rows):
        if text == "":
            y += LINE_H
            continue
        reveal_t = min(t0 + i * line_delay, t1 - 0.3)
        color = classify(text, is_code)
        disp = text if len(text) <= 78 else text[:75] + "..."
        filters.append(
            f"drawtext=fontfile='{FONT_MONO}':text={esc(disp)}:fontsize=21:"
            f"fontcolor={color}:x={TERM_X+24}:y={y}:"
            f"enable='between(t,{reveal_t:.2f},{t1:.2f})'"
        )
        y += LINE_H

    # Register image for overlay pass
    img_infos.append((img_path, img_x, img_y, img_w, img_h, t0, t1))
    return filters


def build_beat_filters(beat, t0, t1):
    """Return list of drawtext/drawbox filter strings for one beat's window."""
    filters = []
    kind = beat["kind"]

    if kind == "ascii":
        lines = beat["lines"]
        color = COLOR[beat.get("color", "fg")]
        n = len(lines)
        block_h = n * 40
        start_y = (H - block_h) // 2
        for i, line in enumerate(lines):
            y = start_y + i * 40
            filters.append(
                f"drawtext=fontfile='{FONT_MONO_B}':text={esc(line)}:fontsize=26:"
                f"fontcolor={color}:x=(w-tw)/2:y={y}:"
                f"enable='between(t,{t0:.2f},{t1:.2f})'"
            )
        return filters

    if kind == "info":
        lines = beat["lines"]
        n = len(lines)
        start_y = (H - n * 46) // 2
        D = t1 - t0
        line_delay = min(0.3, max(D - 2.0, 1.0) / max(n, 1))
        for i, line in enumerate(lines):
            reveal_t = min(t0 + i * line_delay, t1 - 0.3)
            y = start_y + i * 46
            filters.append(
                f"drawtext=fontfile='{FONT_MONO}':text={esc(line)}:fontsize=24:"
                f"fontcolor={COLOR['fg']}:x=(w-tw)/2:y={y}:"
                f"enable='between(t,{reveal_t:.2f},{t1:.2f})'"
            )
        return filters

    # kind == "terminal"
    filters.extend(terminal_chrome_filters(f"bash — openSDV demo — {beat.get('_demo_key','')}", t0, t1))

    # flatten all blocks into one ordered line list: (text, is_code)
    rows = []
    for bi, block in enumerate(beat["blocks"]):
        if bi > 0:
            rows.append(("", False))
        if block.get("cmd"):
            rows.append((f"$ {block['cmd']}", False))
        for cl in block.get("code", []):
            rows.append((cl, True))
        for ol in block.get("output", []):
            rows.append((ol, False))

    D = t1 - t0
    n = max(len(rows), 1)
    # stagger reveal across first (D-2.5)s, leave tail to read; cap line delay
    reveal_span = max(D - 2.5, 1.0)
    line_delay = min(0.22, reveal_span / n)

    y = TERM_Y + 24
    for i, (text, is_code) in enumerate(rows):
        if text == "":
            y += LINE_H
            continue
        reveal_t = t0 + i * line_delay
        reveal_t = min(reveal_t, t1 - 0.3)
        color = classify(text, is_code)
        font = FONT_MONO
        # truncate extremely long lines to keep within terminal width
        disp = text if len(text) <= 118 else text[:115] + "..."
        filters.append(
            f"drawtext=fontfile='{font}':text={esc(disp)}:fontsize=21:"
            f"fontcolor={color}:x={TERM_X+24}:y={y}:"
            f"enable='between(t,{reveal_t:.2f},{t1:.2f})'"
        )
        y += LINE_H

    return filters


def persistent_filters(demo_key, title):
    f = []
    f.append(
        f"drawtext=fontfile='{FONT_B}':text=openSDV:fontsize=30:"
        f"fontcolor=#4EC9B0:x=48:y=40"
    )
    f.append(
        f"drawtext=fontfile='{FONT_R}':text=QNX Hackathon 2026:fontsize=22:"
        f"fontcolor=#888888:x=w-tw-48:y=46"
    )
    f.append(
        f"drawtext=fontfile='{FONT_R}':text={esc(title)}:fontsize=26:"
        f"fontcolor=#E4EAF8:x=(w-tw)/2:y=96"
    )
    f.append(
        f"drawtext=fontfile='{FONT_R}':text=QNX x openSDV  ·  github.com/opensdv/opensdv:"
        f"fontsize=20:fontcolor=#666666:x=(w-tw)/2:y=h-50"
    )
    return f


def make_video(key):
    td = json.load(open(f"{AUDIO_DIR}/{key}/timing.json"))
    total_s = td["total_s"]
    beats_meta = td["beats"]
    title = td["title"]
    narration = f"{AUDIO_DIR}/{key}/narration.mp3"
    out_mp4 = f"{VIDEO_DIR}/demo_{key}.mp4"
    screens = SCREENS[key]

    t = 0.0
    chain = []
    img_infos = []  # (path, x, y, w, h, t0, t1) for split beats

    for bm in beats_meta:
        t0, t1 = t, t + bm["duration_s"]
        t += bm["duration_s"]
        beat = screens.get(bm["id"])
        if not beat:
            continue
        beat["_demo_key"] = key
        if beat.get("kind") == "split":
            chain.extend(build_split_filters(beat, t0, t1, img_infos))
        else:
            chain.extend(build_beat_filters(beat, t0, t1))

    chain.extend(persistent_filters(key, title))

    base_input = f"color=c=0x07090f:size={W}x{H}:rate=30:duration={total_s}"

    if img_infos:
        # Build filter_complex: scale each image, draw chain on [0:v], then overlay
        fc_parts = []
        for i, (path, x, y, w, h, it0, it1) in enumerate(img_infos):
            fc_parts.append(f"[{i+2}:v]scale={w}:{h}[img{i}]")
        fc_parts.append("[0:v]" + ",".join(chain) + "[vdraw]")
        cur = "[vdraw]"
        for i, (path, x, y, w, h, it0, it1) in enumerate(img_infos):
            en = f"enable='between(t,{it0:.2f},{it1:.2f})'"
            nxt = "[vout]" if i == len(img_infos) - 1 else f"[vo{i}]"
            fc_parts.append(f"{cur}[img{i}]overlay={x}:{y}:{en}{nxt}")
            cur = nxt
        fc = "; ".join(fc_parts)
        img_inputs = []
        for path, *_ in img_infos:
            img_inputs += ["-i", path]
        cmd = [
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", base_input,
            "-i", narration,
        ] + img_inputs + [
            "-filter_complex", fc,
            "-map", "[vout]", "-map", "1:a:0",
            "-c:v", "libx264", "-preset", "medium", "-crf", "21",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k",
            "-shortest",
            out_mp4,
        ]
    else:
        vf = ",".join(chain) if chain else "null"
        cmd = [
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", base_input,
            "-i", narration,
            "-vf", vf,
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "libx264", "-preset", "medium", "-crf", "21",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k",
            "-shortest",
            out_mp4,
        ]

    print(f"\n[gen] demo_{key}.mp4  ({total_s:.0f}s, {len(beats_meta)} beats, {len(chain)} filters)")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"  ERROR:\n{result.stderr[-3000:]}")
        sys.exit(1)

    size = os.path.getsize(out_mp4) / (1024 * 1024)
    print(f"  -> {out_mp4}  ({size:.1f} MB)")
    return out_mp4


if __name__ == "__main__":
    keys = sys.argv[1:] if len(sys.argv) > 1 else list(SCREENS.keys())
    for k in keys:
        if k not in SCREENS:
            print(f"[skip] no captured screens for demo '{k}' yet")
            continue
        make_video(k)
    print("\nDone.")
