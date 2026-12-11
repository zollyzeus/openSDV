#!/usr/bin/env bash
# Build a clean, publishable snapshot of the repository for the hackathon submission.
#
#   tools/export_submission.sh [OUT_DIR]        # default: ../openSDV-submission
#
# Why a snapshot instead of pushing this repository's history:
#   * The QNX non-commercial license (section 4.6 g) forbids distributing QNX software. This
#     repository's history contains QNX boot images (*.ifs, which embed procnto/libc). A fresh
#     snapshot contains only our own source plus build scripts; judges rebuild with their own
#     free QNX SDP 8.0 install.
#   * It also leaves out the tracked venv/, build products, local-only scratch and large media.
#
# The script only copies files. It never pushes anything. It refuses to finish if the
# secrets scan finds a credential-looking string in the snapshot.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="${1:-$ROOT/../openSDV-submission}"

if [ -e "$OUT" ] && [ -n "$(ls -A "$OUT" 2>/dev/null)" ]; then
    echo "error: $OUT exists and is not empty; remove it or pick another directory" >&2
    exit 1
fi
mkdir -p "$OUT"

# Paths (git pathspec regexes, matched against the repo-relative path) that never ship.
EXCLUDE='
^venv/
^\.venv/
^legacy/
^Claude_artifacts/
^use_cases/FigmaReferenceDesigns/
^planning/
^implementation-plan/
^SILKIT_POC\.md$
^planning-blueprints/
^docker-compose\.silkit-poc\.yml$
^deploy/silkit-poc/
^QNX/hypervisor/(src|prebuilt|install|binary_files_with_symbols|images)/
^QNX/hypervisor/guest-[^/]+/[^/]+\.ifs$
^QNX/images/[^/]+/output/
^QNX/images/[^/]+/local/misc_files/
\.ifs$
\.bin$
\.sym$
\.map$
\.elf$
\.apk$
\.pptx$
\.mp4$
\.mp3$
\.pyc$
__pycache__/
^use_cases/cruise_control/13_demo/(_|audio|clips|live|videos|slides_live)
^use_cases/cruise_control/09_vecu/ic_display/\.backup_
^procnto
^docs/archive/
^COMPARISON_CANOE_VVIRTUALTARGET\.md$
^STATUS\.md$
^OPENSDV_ROADMAP\.md$
^OPENSDV_COMPLETION_PLAN\.md$
^docs/devpost\.html$
^docs/storyboard\.html$
^docs/arxml_signal_flow\.html$
^use_cases/cruise_control/16_arxml_loop/arxml_signal_flow\.html$
^opensdv/samples/stm32f429_lvgl/
\.o$
'
PAT="$(printf '%s' "$EXCLUDE" | grep -v '^$' | paste -sd'|')"

cd "$ROOT"
# Take committed content (HEAD), not the working tree, so uncommitted local edits never leak in.
git archive --format=tar HEAD | tar -x -C "$OUT"
( cd "$OUT" && find . \( -type f -o -type l \) -print | sed 's|^\./||' | grep -E "$PAT" | while IFS= read -r f; do rm -f -- "$f"; done
  find . -type d -empty -delete )
n="$(cd "$OUT" && find . -type f | wc -l)"

# QNX-owned content must never be in the snapshot, even if the exclude list drifts.
bad="$(cd "$OUT" && find . \( -name '*.ifs' -o -name '*.sym' -o -path './QNX/hypervisor/src/*' \
        -o -path './QNX/hypervisor/prebuilt/*' -o -name 'procnto*' \) -print | head -5)"
if [ -n "$bad" ]; then echo "error: QNX-owned files in snapshot:" >&2; echo "$bad" >&2; exit 2; fi

# Secrets scan: tokens, private keys, and the credential patterns this project has handled.
hits="$(cd "$OUT" && grep -rIlE \
    -e 'figd_[A-Za-z0-9_-]{20,}' \
    -e '-----BEGIN (RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----' \
    -e 'AKIA[0-9A-Z]{16}' \
    -e 'ghp_[A-Za-z0-9]{30,}' \
    -e 'sk-[A-Za-z0-9]{32,}' \
    -e 'xox[baprs]-[A-Za-z0-9-]{10,}' . 2>/dev/null | head -10 || true)"
if [ -n "$hits" ]; then echo "error: credential-looking strings found in:" >&2; echo "$hits" >&2; exit 3; fi

size="$(du -sh "$OUT" | cut -f1)"
echo "snapshot: $n files, $size -> $OUT"
echo "next: review it, then 'git init' there and push when you decide to publish."
