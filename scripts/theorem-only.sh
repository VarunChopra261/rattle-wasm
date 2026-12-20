#!/bin/bash
# Copyright 2026 Varun Chopra
# SPDX-License-Identifier: Apache-2.0
# Runs only a program crate's theorem step and prints its open goals; extra arguments go to the step
# (such as --trial, or --only PREFIX).
# Usage: theorem-only.sh CRATE_DIR NAME OUTPUT_DIR [ARG...]
set -euo pipefail
source "$(dirname "$0")/common.sh"
dir=$(realpath "$1") name=$2 out=$(realpath -m "$3"); shift 3
mkdir -p "$out"
mapfile -t logic < <(logic_args "$LOGIC/logic_roots.txt")
opts=()
for c in core std; do opts+=(--interface "$RLIB/$c.rti" --codegen-interface "$RLIB/$c.rtc"); done
for c in "${ORDER[@]}"; do opts+=(--contracts "$RLIB/$c.contracts"); done
files=()
while read -r f; do [ -n "$f" ] && files+=(--spec "${f#specs/}=$dir/$f"); done < <(cd "$dir" && find specs -name '*.antt' 2>/dev/null | sort)
while read -r f; do [ -n "$f" ] && files+=(--antt "${f#proofs/}=$dir/$f"); done < <(cd "$dir" && find proofs -name '*.antt' 2>/dev/null | sort)
root="$dir/src/main.rt"; [ -f "$root" ] || root="$dir/src/main.rs"
"$RATTLE" theorem --crate-name "$name" --output "$out/$name.theorem" --threads "$THREADS" --checked-logic "$LOGIC/checked-logic" \
  --logic-hashes "$LOGIC/logic.hashes" "${logic[@]}" "${opts[@]}" "${files[@]}" "$@" --untracked "$root"
