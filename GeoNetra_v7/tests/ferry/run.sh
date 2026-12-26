#!/bin/bash
set -eu
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
sed 's/void begin(int){}int parsePacket/int begin(int){return 1;}void stop(){}int parsePacket/' ../../node_tests/Arduino.h > "$tmp/Arduino.h"
cmp ../../node_c5/Recovery.h ../../drone_link_c5/Recovery.h
sed 's/REPLACE_WITH_RECOVERY_KEY/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/' ../../node_c5/Recovery.h > "$tmp/Recovery.h"
for which in node drone;do
 g++ -std=c++17 -I"$tmp" -I. -I../../node_tests -I../../drone_link_c5 "$which.cpp" -lcrypto -o "$tmp/$which"
done
"$tmp/node" > "$tmp/wire"
"$tmp/drone" < "$tmp/wire"
python ../test_v7.py "$tmp/wire"
