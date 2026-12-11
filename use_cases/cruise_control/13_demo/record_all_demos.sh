#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# openSDV — Full Demo Recording Pipeline
#
# Generates 1920×1080 MP4 videos for each demo:
#   • TTS narration via edge-tts (en-US-GuyNeural)
#   • Dark-background video with beat-title overlays via ffmpeg lavfi
#   • No X11 / screen capture needed
#
# Requirements:
#   • pip install edge-tts     (in repo venv)
#   • apt install ffmpeg
#   • Ubuntu fonts at /usr/share/fonts/truetype/ubuntu/
#
# Output: use_cases/cruise_control/13_demo/videos/demo_{main,A,B,C}.mp4
#
# Usage:
#   ./record_all_demos.sh           # all 4 demos
#   ./record_all_demos.sh A         # one demo
# ─────────────────────────────────────────────────────────────────────────────
set -euo pipefail

REPO="$(cd "$(dirname "$0")/../../.." && pwd)"
HERE="$(cd "$(dirname "$0")" && pwd)"
AUDIO_DIR="$HERE/audio"
VIDEO_DIR="$HERE/videos"
mkdir -p "$VIDEO_DIR"

C_RESET='\033[0m'; C_BOLD='\033[1m'
C_TEAL='\033[36m'; C_GREEN='\033[32m'; C_AMBER='\033[33m'; C_DIM='\033[2m'
info()  { printf "${C_TEAL}${C_BOLD}[rec]${C_RESET} %s\n" "$*"; }
ok()    { printf "${C_GREEN}${C_BOLD}[ ok]${C_RESET} %s\n" "$*"; }
warn()  { printf "${C_AMBER}${C_BOLD}[!!!]${C_RESET} %s\n" "$*"; }
die()   { warn "$*"; exit 1; }

# ── 0. TTS audio generation ───────────────────────────────────────────────────
generate_audio() {
    local key="${1:-}"
    info "Generating TTS narration (en-US-GuyNeural)…"
    local cmd="python3 '$HERE/narrate.py'"
    [[ -n "$key" ]] && cmd+=" --demo $key"
    cd "$REPO" && source venv/bin/activate && eval "$cmd"
    ok "Audio ready in $AUDIO_DIR/"
}

# ── 1. Video generation (ffmpeg lavfi — no X11) ───────────────────────────────
generate_video() {
    local key="$1"
    info "Generating video for demo $key…"
    cd "$REPO" && source venv/bin/activate
    python3 "$HERE/make_demo_videos.py" "$key"
}

# ── Main ─────────────────────────────────────────────────────────────────────
TARGET="${1:-all}"

printf "\n${C_TEAL}${C_BOLD}openSDV Demo Recording Pipeline${C_RESET}\n"
printf "${C_DIM}en-US-GuyNeural TTS | ffmpeg lavfi | 1920×1080 | 30 fps${C_RESET}\n\n"

if [[ "$TARGET" == "all" ]]; then
    for key in main A B C; do
        [[ -f "$AUDIO_DIR/$key/narration.mp3" ]] || generate_audio "$key"
    done
    for key in main A B C; do
        generate_video "$key"
    done
else
    [[ -f "$AUDIO_DIR/$TARGET/narration.mp3" ]] || generate_audio "$TARGET"
    generate_video "$TARGET"
fi

printf "\n${C_GREEN}${C_BOLD}All recordings complete.${C_RESET}\n"
printf "Videos in: %s\n\n" "$VIDEO_DIR"
ls -lh "$VIDEO_DIR"/demo_*.mp4 2>/dev/null || true
