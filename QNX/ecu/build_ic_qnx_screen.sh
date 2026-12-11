#!/usr/bin/env bash
# Build ic_qnx_screen (QNX Screen IC HMI) and deploy to /tmp for IFS inclusion.
set -e
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

source $HOME/qnx800/qnxsdp-env.sh 2>/dev/null || true
export PATH=$HOME/qnx800/host/linux/x86_64/usr/bin:${PATH}
export QNX_HOST=$HOME/qnx800/host/linux/x86_64
export QNX_TARGET=$HOME/qnx800/target/qnx

echo "==> Building ic_qnx_screen (QNX Screen IC HMI, x86_64)..."
make -C "$SCRIPT_DIR" ic_qnx_screen

echo "==> Deploying to /tmp/ic_qnx_screen_build"
cp "$SCRIPT_DIR/ic_qnx_screen" /tmp/ic_qnx_screen_build
# screen.conf must be at /tmp/qnx_screen.conf (mkifs can't handle spaces in paths)
cp "$(dirname "$SCRIPT_DIR")/images/qemu-x86/local/screen.conf" /tmp/qnx_screen.conf

echo "==> Done. Rebuild the QNX IFS with:"
echo "    source $HOME/qnx800/qnxsdp-env.sh"
echo "    export PATH=\$QNX_HOST/usr/bin:\$QNX_SDP_DIR/host/common/bin:\$PATH"
echo "    cd $(dirname "$SCRIPT_DIR")/images/qemu-x86"
echo "    mkifs output/build/ifs.build output/ifs.bin"
