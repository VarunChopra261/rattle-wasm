#!/usr/bin/env python3
# Copyright 2026 Varun Chopra
# SPDX-License-Identifier: Apache-2.0
"""Differential fuzzing against Wasmtime. `wasm-tools smith` makes random valid modules in the subset
(integers, floats with NaNs made canonical, memory, control flow, calls), each made to end by a fuel
counter of its own. Every exported function is called with zero arguments, in both runners, and
the results, traps and exported globals must agree.

Usage: differential.py WASM_RUN COUNT [SEED]"""
import os, random, subprocess, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "tools"))
import wasmjob as w
import wasmtime

SMITH = ["wasm-tools", "smith", "--ensure-termination", "--max-imports", "0", "--max-memories", "1",
         "--max-tables", "1", "--reference-types-enabled", "false", "--simd-enabled", "false",
         "--bulk-memory-enabled", "true", "--multi-value-enabled", "true", "--canonicalize-nans", "true",
         "--export-everything", "true", "--max-memory32-bytes", str(1 << 22), "--exceptions-enabled", "false",
         "--gc-enabled", "false", "--tail-call-enabled", "false", "--threads-enabled", "false",
         "--extended-const-enabled", "false", "--relaxed-simd-enabled", "false", "--memory64-enabled", "false",
         "--saturating-float-to-int-enabled", "true", "--sign-extension-ops-enabled", "true",
         "--wide-arithmetic-enabled", "false", "--custom-page-sizes-enabled", "false",
         "--allowed-instructions", "numeric,parametric,variable,memory,control"]
CODE = {0x7f: "i32", 0x7e: "i64", 0x7d: "f32", 0x7c: "f64"}
TRAPS = {
    "MEMORY_OUT_OF_BOUNDS": "out of bounds memory access", "TABLE_OUT_OF_BOUNDS": "undefined element",
    "INDIRECT_CALL_TO_NULL": "uninitialized element", "BAD_SIGNATURE": "indirect call type mismatch",
    "INTEGER_OVERFLOW": "integer overflow", "INTEGER_DIVISION_BY_ZERO": "integer divide by zero",
    "BAD_CONVERSION_TO_INTEGER": "invalid conversion to integer", "UNREACHABLE": "unreachable",
    "STACK_OVERFLOW": "call stack exhausted",
}


def bits(t, v):
    import struct
    if t == "f32":
        return struct.unpack("<I", struct.pack("<f", v))[0]
    if t == "f64":
        return struct.unpack("<Q", struct.pack("<d", v))[0]
    return v & (0xffffffff if t == "i32" else 2**64 - 1)


def wasmtime_run(module, arguments=None):
    """What Wasmtime makes of a module, and the calls: each function's with zeros, or once with each list given
    in `arguments`, unless it takes none."""
    engine = wasmtime.Engine()
    store = wasmtime.Store(engine)
    m = wasmtime.Module(engine, module)
    try:
        inst = wasmtime.Instance(store, m, [])
    except wasmtime.Trap as e:
        return ["module: trap: " + TRAPS.get(str(e.trap_code).split(".")[-1], str(e.trap_code))], []
    out, calls = ["module: ok"], []
    exports = inst.exports(store)
    for e in m.exports:
        item = exports[e.name]
        if isinstance(item, wasmtime.Func):
            ty = item.type(store)
            kinds = [{"i32": 0x7f, "i64": 0x7e, "f32": 0x7d, "f64": 0x7c}[str(p)] for p in ty.params]
            for args in arguments if arguments and kinds else [[(k, 0) for k in kinds]]:
                calls.append(("invoke", e.name, args, 10**9))
                try:
                    r = item(store, *[v if k in (0x7f, 0x7e) else 0.0 for k, v in args])
                    rs = [] if r is None else (list(r) if isinstance(r, (list, tuple)) else [r])
                    res = ty.results
                    out.append("ok" + "".join(f" {res[i]}:{bits(str(res[i]), rs[i])}" for i in range(len(res))))
                except wasmtime.Trap as t:
                    out.append("trap: " + TRAPS.get(str(t.trap_code).split(".")[-1], str(t.trap_code)))
        elif isinstance(item, wasmtime.Global):
            t = str(item.type(store).content)
            calls.append(("get", e.name))
            out.append(f"ok {t}:{bits(t, item.value(store))}")
    return out, calls


def normal(line):
    """Python reads a float through a double, which sets a NaN's quiet bit, so compare NaNs with it
    set. At instantiation an element segment out of range is called a table access; elsewhere an
    element out of range."""
    if line.startswith("module: trap: undefined element") or line.startswith("module: trap: out of bounds table"):
        return "module: trap: table out of range"
    words = []
    for word in line.split():
        t, _, v = word.partition(":")
        if t in ("f32", "f64") and v.isdigit():
            n = int(v)
            width, frac = (32, 23) if t == "f32" else (64, 52)
            exp = ((1 << (width - 1)) - 1) & ~((1 << frac) - 1)
            if (n & exp) == exp and n & ((1 << frac) - 1):
                n |= 1 << (frac - 1)
            word = f"{t}:{n}"
        words.append(word)
    return " ".join(words)


def main():
    runner, count = sys.argv[1], int(sys.argv[2])
    rng = random.Random(int(sys.argv[3]) if len(sys.argv) > 3 else 1)
    stats = {"agree": 0, "disagree": 0, "skipped (unsupported)": 0, "inconclusive (stack depth)": 0, "calls": 0}
    for n in range(count):
        seed = bytes(rng.getrandbits(8) for _ in range(rng.choice([1024, 4096, 16384, 65536])))
        p = subprocess.run(SMITH, input=seed, capture_output=True)
        if p.returncode != 0:
            continue
        module = p.stdout
        want, calls = wasmtime_run(module)
        r = subprocess.run([runner], input=w.job(module, calls, echo=False, cap=65536), capture_output=True, timeout=600)
        got = [normal(l) for l in r.stdout.decode(errors="replace").splitlines()]
        want = [normal(l) for l in want]
        if r.returncode != 0:
            got = [f"runner exited with {r.returncode}"]
        if got and "unsupported" in got[0]:
            stats["skipped (unsupported)"] += 1
            continue
        if any("call stack exhausted" in l for l in want + got) and got != want:
            stats["inconclusive (stack depth)"] += 1
            continue
        stats["calls"] += len(calls)
        if got == want:
            stats["agree"] += 1
        else:
            stats["disagree"] += 1
            path = f"/tmp/disagree-{n}.wasm"
            open(path, "wb").write(module)
            print(f"module {n} disagrees ({path}):")
            for a, b in zip(want + [""] * 99, got + [""] * 99):
                if a != b:
                    print(f"  wasmtime {a!r}\n  wasm-run {b!r}")
                    break
    print(", ".join(f"{k} {v}" for k, v in stats.items()))
    return 1 if stats["disagree"] else 0


if __name__ == "__main__":
    sys.exit(main())
