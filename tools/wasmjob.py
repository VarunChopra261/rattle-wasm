#!/usr/bin/env python3
# Copyright 2026 Varun Chopra
# SPDX-License-Identifier: Apache-2.0
"""Builds a wasm-run job (see wasm/src/job.rt) and parses wasm-run's output."""
import struct

I32, I64 = 0x7f, 0x7e


def job(module: bytes, calls, input_bytes: bytes = b"", cap: int = 4096, echo: bool = True,
        start_fuel: int = 10**9, max_module: int = None) -> bytes:
    """calls: a list of ("invoke", name, [(type, value), ...], fuel) or ("get", name).
    max_module: a limit on the module's size in bytes, in place of the runner's 128 MiB."""
    out = bytearray(b"WJOB")
    out += struct.pack("<I", len(module)) + module
    out += struct.pack("<I", len(input_bytes)) + input_bytes
    flags = (1 if echo else 0) | (2 if max_module is not None else 0)
    out += struct.pack("<IBQ", cap, flags, start_fuel)
    if max_module is not None:
        out += struct.pack("<I", max_module)
    out += struct.pack("<I", len(calls))
    for c in calls:
        if c[0] == "invoke":
            _, name, args, fuel = c
            nb = name.encode() if isinstance(name, str) else name
            out += struct.pack("<BI", 1, len(nb)) + nb + struct.pack("<I", len(args))
            for t, v in args:
                out += struct.pack("<BQ", t, v & (2**64 - 1))
            out += struct.pack("<Q", fuel)
        else:
            nb = c[1].encode() if isinstance(c[1], str) else c[1]
            out += struct.pack("<BI", 2, len(nb)) + nb
    return bytes(out)
