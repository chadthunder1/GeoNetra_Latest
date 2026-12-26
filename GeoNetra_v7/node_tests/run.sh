#!/bin/sh
set -eu
cd "$(dirname "$0")"
g++ -std=c++17 -I. test.cpp -o /tmp/geo_a2_tests
/tmp/geo_a2_tests > /tmp/geo_packets.jsonl
python3 - <<'PY'
import json
a,b=map(json.loads,open('/tmp/geo_packets.jsonl'))
assert a['chain'] is None and not a['peers'] and len(b['peers'])==4
print('Host assertions and JSON checks passed')
PY
