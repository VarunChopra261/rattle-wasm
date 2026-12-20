#!/bin/bash
# Copyright 2026 Varun Chopra
# SPDX-License-Identifier: Apache-2.0
# Builds a program crate quickly with no proofs (rattle build --unproved), for trying it out.
# Rattle makes no guarantees for such a build. Usage: build-unproved.sh CRATE_DIR NAME OUTPUT_FILE
set -euo pipefail
source "$(dirname "$0")/common.sh"
dir=$(realpath "$1") name=$2 out=$(realpath -m "$3")
mkdir -p "$(dirname "$out")"
root="$dir/src/main.rt"; [ -f "$root" ] || root="$dir/src/main.rs"
"$RATTLE" build --unproved --crate-name "$name" --output "$out" \
  core="$RLIB/core.rti" os="$RLIB/os.rti" access="$RLIB/access.rti" heap="$RLIB/heap.rti" \
  global="$RLIB/global.rti" alloc="$RLIB/alloc.rti" std="$RLIB/std.rti" "$name=$root,core,std"
