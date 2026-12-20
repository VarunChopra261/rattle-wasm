#!/bin/bash
# Copyright 2026 Varun Chopra
# SPDX-License-Identifier: Apache-2.0
# Builds the sample plugins. Needs wasm-tools, clang with the wasm32 target, and rustc with
# wasm32-unknown-unknown. The built .wasm files are kept in the repository too.
set -euo pipefail
cd "$(dirname "$0")"
wasm-tools parse hello.wat -o hello.wasm
clang --target=wasm32 -O2 -nostdlib -Wl,--no-entry -Wl,--export=run -o wordcount.wasm wordcount.c
clang --target=wasm32 -O2 -nostdlib -Wl,--no-entry -Wl,--export=run -o mandelbrot.wasm mandelbrot.c
rustc --target wasm32-unknown-unknown -C opt-level=2 -C panic=abort --crate-type cdylib sha256.rs -o sha256.wasm
wasm-tools strip sha256.wasm -o sha256.wasm
