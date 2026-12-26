#!/bin/bash
# Copyright 2026 Varun Chopra
# SPDX-License-Identifier: Apache-2.0
# The proof check: proves the runner again with the toolchain in $TOOLCHAIN, checks that the verified
# executable is byte for byte the one in bin/ (its SHA-256 is in bin/SHA256SUMS), and runs the
# limit checks on it. Exits non-zero if any step fails.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${TOOLCHAIN:?set TOOLCHAIN to the unpacked Rattle toolchain (scripts/get-toolchain.sh)}"
out=$(mktemp -d)
echo "== proving"
scripts/prove-program.sh wasm wasm "$out"
echo "== comparing with bin/"
sha256sum "$out/wasm" | sed "s|$out/wasm|bin/wasm-run-linux-x86_64|"
cmp "$out/wasm" bin/wasm-run-linux-x86_64
(cd bin && sha256sum -c SHA256SUMS)
echo "== limit checks"
python3 tests/limits/run_limits.py "$out/wasm"
python3 tests/wrapper/run_wrapper.py "$out/wasm"
echo "proof check passed"
