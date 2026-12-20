#!/bin/bash
# Copyright 2026 Varun Chopra
# SPDX-License-Identifier: Apache-2.0
# Proves one program crate (a folder with src/main.rt, and specs/ and proofs/ if it has them) and links
# its verdict with the standard library's theorems, as a Bazel build of a `rattle_binary` does.
# Usage: prove-program.sh CRATE_DIR NAME OUTPUT_DIR
# Writes OUTPUT_DIR/NAME.theorem, NAME.rtb and the verified executable OUTPUT_DIR/NAME (an O3 build).
# The theorem step prints each open goal, with what is known there.
set -euo pipefail
source "$(dirname "$0")/common.sh"
dir=$(realpath "$1") name=$2 out=$(realpath -m "$3")
mkdir -p "$out"
mapfile -t logic < <(logic_args "$LOGIC/logic_roots.txt")
mapfile -t linux < <(logic_args "$LOGIC/linux_roots.txt")
opts=()
for c in core std; do opts+=(--interface "$RLIB/$c.rti" --codegen-interface "$RLIB/$c.rtc"); done
for c in "${ORDER[@]}"; do opts+=(--contracts "$RLIB/$c.contracts"); done
files=()
while read -r f; do [ -n "$f" ] && files+=(--spec "${f#specs/}=$dir/$f"); done < <(cd "$dir" && find specs -name '*.antt' 2>/dev/null | sort)
while read -r f; do [ -n "$f" ] && files+=(--antt "${f#proofs/}=$dir/$f"); done < <(cd "$dir" && find proofs -name '*.antt' 2>/dev/null | sort)
root="$dir/src/main.rt"; [ -f "$root" ] || root="$dir/src/main.rs"
echo "[$(date -u +%T)] $name: theorem"
"$RATTLE" theorem --crate-name "$name" --output "$out/$name.theorem" --threads "$THREADS" --checked-logic "$LOGIC/checked-logic" \
  --logic-hashes "$LOGIC/logic.hashes" "${logic[@]}" "${opts[@]}" "${files[@]}" --untracked "$root"
echo "[$(date -u +%T)] $name: verdict"
b=(); for c in "${ORDER[@]}"; do b+=(--bodies "$RLIB/$c.rtb"); done
"$RATTLE" bodies --crate-name "$name" --library-crates "$LIBS" --output "$out/$name.rtb" \
  --interface "$RLIB/core.rti" --codegen-interface "$RLIB/core.rtc" --interface "$RLIB/std.rti" --codegen-interface "$RLIB/std.rtc" "$root"
u=(); for c in "${ORDER[@]}"; do u+=("$RLIB/$c.untyped"); done
"$RATTLE" verdict --crate-name "$name" --output "$out/$name" --threads "$THREADS" --checked-logic "$LOGIC/checked-linux" \
  --logic-hashes "$LOGIC/linux.hashes" "${linux[@]}" -O3 "${b[@]}" --bodies "$out/$name.rtb" "${u[@]}" "$out/$name.theorem"
echo "[$(date -u +%T)] $name: verified executable $out/$name"
