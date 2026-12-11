#!/usr/bin/env bash
# sample_hil_fb.sh — pull the Sabre Lite board's real framebuffer over SSH at
# ~1 fps for N seconds, decode each raw RGB24 dump into a PNG. Used to build
# a real (if low frame-rate) recording of the physical HIL instrument cluster
# reacting to the live QNX ECU, since there is no local capture tool on the
# board itself (BusyBox userland, no ffmpeg/fbgrab).
set -euo pipefail
BOARD_IP="192.168.1.9"
OUT_DIR="/tmp/hil_frames"
DURATION="${1:-26}"

rm -rf "$OUT_DIR"
mkdir -p "$OUT_DIR"

i=0
end=$(( $(date +%s) + DURATION ))
while [[ $(date +%s) -lt $end ]]; do
    t0=$(date +%s.%N)
    sshpass -p root ssh -o StrictHostKeyChecking=no \
        -o KexAlgorithms=+diffie-hellman-group1-sha1 \
        -o HostKeyAlgorithms=+ssh-dss,ssh-rsa \
        -o ConnectTimeout=5 root@"$BOARD_IP" "cat /dev/fb0" > "$OUT_DIR/raw_$(printf %03d "$i").raw" 2>/dev/null
    ffmpeg -y -f rawvideo -pixel_format rgb24 -video_size 1920x1080 \
        -i "$OUT_DIR/raw_$(printf %03d "$i").raw" "$OUT_DIR/frame_$(printf %03d "$i").png" >/dev/null 2>&1
    rm -f "$OUT_DIR/raw_$(printf %03d "$i").raw"
    t1=$(date +%s.%N)
    echo "frame $i captured ($(echo "$t1 - $t0" | bc)s)"
    i=$((i + 1))
done
echo "Captured $i frames to $OUT_DIR"
