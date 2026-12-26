#!/usr/bin/env bash
# Copy the ground station to the Raspberry Pi 4 and install it.
# Run this ON YOUR LAPTOP, from the unzipped geonetra_v7 folder.
#
#   chmod +x deploy_to_pi.sh
#   ./deploy_to_pi.sh                    # uses geonetra.local
#   ./deploy_to_pi.sh 192.168.1.10       # or give the Pi's address
#   ./deploy_to_pi.sh 192.168.1.10 narayan
#
set -euo pipefail

PI_HOST="${1:-geonetra.local}"
PI_USER="${2:-pi}"
DEST="~/geonetra"

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ ! -f "$HERE/groundstation/gs_server.py" ]]; then
  echo "Run this from inside the unzipped geonetra_v7 folder." >&2
  exit 1
fi

echo "==> ${PI_USER}@${PI_HOST}:${DEST}"

# One connection for everything below. Without this you type the password
# four times; with it, once.
CTL="/tmp/gn-ssh-$$"
ssh -o ControlMaster=yes -o ControlPath="$CTL" -o ControlPersist=120 \
    -o ConnectTimeout=10 "${PI_USER}@${PI_HOST}" true
SSH=(ssh -o ControlPath="$CTL" "${PI_USER}@${PI_HOST}")
trap '"${SSH[@]}" -O exit 2>/dev/null || true' EXIT

"${SSH[@]}" "mkdir -p ${DEST}"

scp -o ControlPath="$CTL" -q \
    "$HERE/groundstation/gs_server.py" \
    "$HERE/groundstation/dashboard.html" \
    "$HERE/groundstation/formation.py" \
    "$HERE/groundstation/recovery.py" \
    "$HERE/groundstation/quality.py" \
    "$HERE/install_on_pi.sh" \
    "${PI_USER}@${PI_HOST}:${DEST}/"

echo "==> copied. installing dependencies (first run takes a minute)"
"${SSH[@]}" "chmod +x ${DEST}/install_on_pi.sh && ${DEST}/install_on_pi.sh"

echo
echo "Done. Start it with:"
echo "    ssh ${PI_USER}@${PI_HOST}"
echo "    cd geonetra && ./run.sh"
echo
echo "Then open  http://${PI_HOST}:8000/"
