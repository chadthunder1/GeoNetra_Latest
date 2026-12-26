#!/bin/bash
set -eu
cd "$(dirname "$0")"
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
for role in 0 1;do
 (sed "s/^#define LEADER 1/#define LEADER $role/" ../../drone_link_c5/config.h; sed '/^#include/d' ../../drone_link_c5/drone_link_c5.ino) > "$out/companion.inc"
 g++ -include bits/stdc++.h -std=c++17 -I"$out" test.cpp -o "$out/check" && "$out/check" || exit 1
done
