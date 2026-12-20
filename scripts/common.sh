# Copyright 2026 Varun Chopra
# SPDX-License-Identifier: Apache-2.0
# Paths shared by the scripts. Source this file. Override any of them in the environment.
# RATTLE_SRC: the compiler's source tree (its `rattle/` folder), which holds the library and the logic.
# TOOLCHAIN: a built Rattle toolchain, which holds bin/, rlib/, logic/ and src/ (see the README).
TOOLCHAIN=${TOOLCHAIN:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}
RATTLE_SRC=${RATTLE_SRC:-$TOOLCHAIN/src/rattle}
RATTLE=${RATTLE:-$TOOLCHAIN/bin/rattle}
RLIB=${RLIB:-$TOOLCHAIN/rlib}
LOGIC=${LOGIC:-$TOOLCHAIN/logic}
THREADS=${THREADS:-$(nproc)}
LIBS=core,os,access,heap,global,alloc,std
ORDER=(core os access heap global alloc std)
# The arguments that name each library of a logic: --logic NAME=FOLDER, from a roots file.
logic_args() { local n f; while read -r n f; do echo "--logic"; echo "$n=$f"; done < "$1"; }
if [ ! -x "$RATTLE" ]; then
  echo "no Rattle compiler at $RATTLE: set TOOLCHAIN to a built Rattle toolchain (see the README)" >&2
  exit 1
fi
