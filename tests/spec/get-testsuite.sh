#!/bin/bash
# Copyright 2026 Varun Chopra
# SPDX-License-Identifier: Apache-2.0
# Fetches WebAssembly's official tests, at the commit that results/RESULTS.md was made with.
set -euo pipefail
dir=$(dirname "$0")/testsuite
commit=8e2554a5363cfc97c12b99604cde12bd04c4e11c
[ -d "$dir/.git" ] || git clone --quiet https://github.com/WebAssembly/testsuite "$dir"
git -C "$dir" fetch --quiet origin "$commit" 2>/dev/null || true
git -C "$dir" checkout --quiet "$commit"
echo "WebAssembly tests at $commit in $dir"
