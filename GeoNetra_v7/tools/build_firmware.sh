#!/usr/bin/env bash
# Offline compile check after installing ESP32 core and supplying MAVLink headers.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${MAVLINK_ROOT:?Set MAVLINK_ROOT to a local mavlink/c_library_v2 checkout}"
test -f "$MAVLINK_ROOT/ardupilotmega/mavlink.h"
dest="$(pwd)/firmware_build"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cp -r drone_link_c5 "$tmp/"
for role in leader follower; do
  bit=0; if [[ $role = leader ]]; then bit=1; fi
  sed -E "s/^#define LEADER [01]/#define LEADER $bit/" drone_link_c5/config.h > "$tmp/drone_link_c5/config.h"
  arduino-cli compile --fqbn esp32:esp32:esp32c5 --build-property "compiler.cpp.extra_flags=-I$MAVLINK_ROOT" --output-dir "$dest/$role" "$tmp/drone_link_c5"
done
arduino-cli compile --fqbn esp32:esp32:esp32c5 --output-dir "$dest/wall" node_c5
arduino-cli compile --fqbn esp32:esp32:esp32cam --output-dir "$dest/camera" drone_cam
