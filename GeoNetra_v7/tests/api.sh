#!/bin/bash
cd "$(dirname "$0")/.."
set -e
GN_SIM=1 python groundstation/gs_server.py --port 8055 >/dev/null 2>&1 & pid=$!
trap 'kill $pid' EXIT
sleep 1
python - <<'PY'
import urllib.request as u,json,time
def call(c=''):
 return json.load(u.urlopen('http://localhost:8055/'+('formation/'+c if c else 'api/state'),b'' if c else None))
assert call('auto')['mode']=='AUTO'
for i in range(12):time.sleep(.18);call('keep')
s=call()
print("Checking formation endpoints");assert s['formation']['craft']['gas']['x']>0
assert call('hold')['mode']=='HOLD';time.sleep(.25);x=call()['formation']['craft']['gas']['x'];time.sleep(.35);assert call()['formation']['craft']['gas']['x']==x
call('auto');time.sleep(1.25);assert call()['formation']['mode']=='HOLD'
PY
echo "PASS: HTTP Auto, Hover and dashboard timeout"
