#!/bin/bash
# Copyright 2026 Varun Chopra
# SPDX-License-Identifier: Apache-2.0
# Runs every test against a runner (by default the verified build in bin/).
# Needs wasm-tools and the wasmtime Python package (see docs/TESTING.md).
set -euo pipefail
cd "$(dirname "$0")/.."
runner=${1:-bin/wasm-run-linux-x86_64}
tests/spec/get-testsuite.sh
echo "== official tests"; python3 tests/spec/run_spec.py "$runner" tests/spec/testsuite | tail -1
echo "== attacks"; python3 tests/attacks/run_attacks.py "$runner" | tail -1
echo "== limits"; python3 tests/limits/run_limits.py "$runner" | tail -1
echo "== the wasm-run command"; python3 tests/wrapper/run_wrapper.py "$runner" | tail -1
echo "== against Wasmtime"; python3 tests/fuzz/differential.py "$runner" ${FUZZ:-2000} 1 | tail -1
echo "== merged instructions against Wasmtime"; python3 tests/fuzz/idioms.py "$runner" ${FUZZ:-2000} 1 | tail -1
echo "== damaged modules"; python3 tests/fuzz/mutate.py "$runner" ${FUZZ:-2000} 1 | tail -1
echo "== sample plugins"
printf 'hello\n' | tools/wasm-run plugins/sha256.wasm --runner "$runner" | grep -q 5891b5b522d5df086d0ff0b110fbd9d21bb4fc7163af34d08286a2e846f6be03
printf 'one two\nthree\n' | tools/wasm-run plugins/wordcount.wasm --runner "$runner" | tr '\n' ' ' | grep -q 'lines 2 words 3 bytes 14'
tools/wasm-run plugins/hello.wasm --runner "$runner" --call add 40 2 < /dev/null | grep -q '=> i32:42'
echo "all sample plugins give the expected output"
echo "== time limit"
loop=$(mktemp)
printf '(module (func (export "run") (loop (br 0))))' | wasm-tools parse -o "$loop"
said=$(tools/wasm-run "$loop" --runner "$runner" --fuel 1000000000000 --timeout 2 < /dev/null 2>&1 || true)
if [ "$said" = "trap: timed out after 2 s" ]; then
  echo "a plugin that loops past its time is stopped at the timeout"
else
  echo "FAIL: the timeout didn't stop a looping plugin"; exit 1
fi
startloop=$(mktemp)
printf '(module (func $s (loop (br 0))) (start $s) (func (export "run")))' | wasm-tools parse -o "$startloop"
said=$(tools/wasm-run "$startloop" --runner "$runner" --fuel 1000 --timeout 2 < /dev/null 2>&1 || true)
if [ "$said" = "module: trap: out of fuel" ]; then
  echo "a start function that loops runs out of the fuel given with --fuel"
else
  echo "FAIL: the start function didn't get --fuel's fuel: $said"; exit 1
fi
for bad in "--timeout -1" "--fuel 18446744073709551616" "--pages -1" "--fuel lots"; do
  said=$(tools/wasm-run "$loop" --runner "$runner" $bad < /dev/null 2>&1 || true)
  case "$said" in
    wasm-run:*) ;;
    *) echo "FAIL: $bad wasn't refused with a message: $said"; exit 1 ;;
  esac
done
echo "out-of-range options are refused with a message"
rm -f "$loop" "$startloop"
