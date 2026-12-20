#!/usr/bin/env python3
# Copyright 2026 Varun Chopra
# SPDX-License-Identifier: Apache-2.0
"""Runs WebAssembly's official tests (.wast files) through wasm-run.

Each .wast is turned into JSON and .wasm files by `wasm-tools json-from-wast`. Each module, with the
commands that follow it, becomes one job. A command counts as out of scope when it uses a float, or
when its module is refused as using an unsupported feature or importing another test module.

Usage: run_spec.py WASM_RUN TESTSUITE_DIR [NAME ...] [--show]
"""
import json, os, subprocess, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "tools"))
import wasmjob as w

FUEL = 300_000_000
DEFAULT = ("address align binary-leb128 block br br_if br_table call call_indirect const custom data "
           "elem endianness exports fac forward func func_ptrs global i32 i64 if int_exprs int_literals labels "
           "left-to-right load local_get local_set local_tee loop memory memory_copy memory_fill memory_grow "
           "memory_redundancy memory_size memory_trap nop return select stack start store switch traps "
           "unreachable unwind conversions f32 f64 f32_bitwise f64_bitwise f32_cmp f64_cmp float_exprs float_literals float_memory float_misc memory_init bulk").split()
TYPES = {"i32": w.I32, "i64": w.I64, "f32": 0x7d, "f64": 0x7c}
NAMES = {w.I32: "i32", w.I64: "i64", 0x7d: "f32", 0x7c: "f64"}


def value(v):
    if v["type"] not in TYPES or not isinstance(v.get("value"), str):
        return None
    if v["value"].startswith("nan:"):
        return (TYPES[v["type"]], v["value"])
    return (TYPES[v["type"]], int(v["value"]) & (2**64 - 1))


def matches(exp, got):
    """Whether the result line `got` ("ok i32:5 ...") gives the expected values."""
    if not got.startswith("ok"):
        return False
    parts = got[2:].split()
    if len(parts) != len(exp):
        return False
    for (ty, v), p in zip(exp, parts):
        name, _, n = p.partition(":")
        if name != NAMES[ty]:
            return False
        n = int(n)
        if isinstance(v, str):
            width = 32 if ty in (w.I32, 0x7d) else 64
            frac = 23 if width == 32 else 52
            exp_mask = ((1 << (width - 1)) - 1) & ~((1 << frac) - 1)
            quiet = 1 << (frac - 1)
            payload = n & ((1 << frac) - 1)
            is_nan = (n & exp_mask) == exp_mask and payload != 0
            if not is_nan:
                return False
            if v == "nan:canonical" and payload != quiet:
                return False
            if v == "nan:arithmetic" and not (payload & quiet):
                return False
        else:
            mask = 0xffffffff if ty in (w.I32, 0x7d) else 2**64 - 1
            if n != v & mask:
                return False
    return True


class Group:
    def __init__(self, path, line, name=None):
        self.path, self.line, self.cmds, self.name = path, line, [], name


def run_group(wasm_run, g, stats, show):
    calls, idx = [], []
    for c in g.cmds:
        a = c["action"]
        if a.get("module") and a["module"] != g.name:
            stats["out of scope"] += 1
            continue
        if a["type"] == "invoke":
            args = [value(x) for x in a["args"]]
            exp = [value(x) for x in c.get("expected", [])]
            if None in args or None in exp or any(isinstance(x[1], str) for x in args):
                stats["out of scope"] += 1
                continue
            calls.append(("invoke", a["field"], args, FUEL))
        elif a["type"] == "get":
            exp = [value(x) for x in c.get("expected", [])]
            if None in exp:
                stats["out of scope"] += 1
                continue
            calls.append(("get", a["field"]))
        else:
            stats["out of scope"] += 1
            continue
        idx.append(c)
    module = open(g.path, "rb").read() if g.path else b""
    data = w.job(module, calls, echo=False, cap=65536)
    r = subprocess.run([wasm_run], input=data, capture_output=True, timeout=600)
    lines = r.stdout.decode(errors="replace").splitlines()
    if r.returncode != 0 or not lines:
        stats["failed"] += len(idx)
        if show:
            print(f"  CRASH line {g.line}: rc={r.returncode}")
        return
    head = lines[0]
    if head != "module: ok":
        if "unsupported" in head or "unknown import" in head:
            stats["out of scope"] += len(idx)
            if "--why" in sys.argv:
                print(f"  module at line {g.line}: {head} ({len(idx)} commands)")
        else:
            stats["failed"] += len(idx)
            if show:
                print(f"  module at line {g.line}: {head}")
        return
    for c, got in zip(idx, lines[1:] + [""] * len(idx)):
        t = c["type"]
        if t in ("assert_return", "action"):
            exp = [value(x) for x in c.get("expected", [])]
            want = "ok " + " ".join(f"{NAMES[ty]}:{v}" for ty, v in exp)
            ok = matches(exp, got) if t == "assert_return" else got.startswith("ok")
        elif t in ("assert_trap", "assert_exhaustion"):
            want = "trap: " + c["text"]
            ok = got.startswith("trap: ") and (got[6:].startswith(c["text"]) or c["text"].startswith(got[6:]))
        else:
            want, ok = "?", False
        stats["passed" if ok else "failed"] += 1
        if not ok and show:
            print(f"  line {c['line']}: {t} {c['action'].get('field')}: want {want!r}, got {got!r}")


def run_file(wasm_run, suite, name, show):
    stats = {"passed": 0, "failed": 0, "out of scope": 0, "modules refused as invalid": 0,
             "invalid modules accepted": 0}
    with tempfile.TemporaryDirectory() as tmp:
        js = os.path.join(tmp, name + ".json")
        p = subprocess.run(["wasm-tools", "json-from-wast", os.path.join(suite, name + ".wast"), "-o", js,
                            "--wasm-dir", tmp], capture_output=True)
        if p.returncode != 0:
            print(f"{name}: json-from-wast failed: {p.stderr.decode()[:200]}")
            return stats
        cmds = json.load(open(js))["commands"]
        group = None
        for c in cmds:
            t = c["type"]
            if t == "module":
                if group:
                    run_group(wasm_run, group, stats, show)
                path = os.path.join(tmp, c["filename"]) if c.get("filename") else None
                group = Group(path, c["line"], c.get("name")) if path and c.get("module_type", "binary") == "binary" else None
            elif t in ("assert_return", "assert_trap", "assert_exhaustion", "action"):
                if group:
                    group.cmds.append(c)
                else:
                    stats["out of scope"] += 1
            elif t in ("assert_invalid", "assert_malformed"):
                f = c.get("filename")
                if not f or not f.endswith(".wasm"):
                    stats["out of scope"] += 1
                    continue
                r = subprocess.run([wasm_run], input=w.job(open(os.path.join(tmp, f), "rb").read(), [], echo=False),
                                   capture_output=True, timeout=60)
                if r.stdout.startswith(b"module: error"):
                    stats["modules refused as invalid"] += 1
                else:
                    stats["invalid modules accepted"] += 1
            else:
                stats["out of scope"] += 1
        if group:
            run_group(wasm_run, group, stats, show)
    return stats


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    show = "--show" in sys.argv
    wasm_run, suite, names = args[0], args[1], args[2:] or DEFAULT
    total = {}
    for n in names:
        s = run_file(wasm_run, suite, n, show)
        print(f"{n:22} passed {s['passed']:5}  failed {s['failed']:4}  out of scope {s['out of scope']:4}  "
              f"invalid refused {s['modules refused as invalid']:4}  invalid accepted {s['invalid modules accepted']:4}",
              flush=True)
        for k, v in s.items():
            total[k] = total.get(k, 0) + v
    print("total:", ", ".join(f"{k} {v}" for k, v in total.items()))


if __name__ == "__main__":
    main()
