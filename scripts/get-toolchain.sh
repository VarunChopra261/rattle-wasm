#!/bin/bash
# Copyright 2026 Varun Chopra
# SPDX-License-Identifier: Apache-2.0
# Unpacks the built Rattle toolchain that the proof check uses, after checking its parts against
# toolchain/SHA256SUMS. Usage: scripts/get-toolchain.sh PARTS_DIR DEST
# PARTS_DIR holds rattle-toolchain.tar.gz.part-00 and part-01 (see toolchain/README.md).
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
parts=$(cd "$1" && pwd)
dest=$2
(cd "$parts" && sha256sum -c "$repo/toolchain/SHA256SUMS")
mkdir -p "$dest"
cat "$parts"/rattle-toolchain.tar.gz.part-* | tar -xzf - -C "$dest"
TOOLCHAIN=$(cd "$dest" && pwd) "$dest/scripts/relocate.sh"
