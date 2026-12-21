#!/usr/bin/env python3
# Copyright 2026 Varun Chopra
# SPDX-License-Identifier: Apache-2.0
"""Regression tests for the host's limits: fuel must bound running time (bulk memory, host calls,
function setup), modules must be refused before they cost the host too much memory, the input must not
be copied over and over, and some malformed binaries must be refused.

Each case gives what the runner must say and, for fuel, how long it may take. Usage: run_limits.py WASM_RUN"""
import os, resource, subprocess, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "tools"))
import wasmjob as w

I32 = 0x7f
MiB = 1 << 20


def leb(n):
    out = bytearray()
    while True:
        b, n = n & 0x7f, n >> 7
        out.append(b | 0x80 if n else b)
        if not n:
            return bytes(out)


def sleb(n):
    out = bytearray()
    while True:
        b, n = n & 0x7f, n >> 7
        if (n == 0 and not b & 0x40) or (n == -1 and b & 0x40):
            out.append(b)
            return bytes(out)
        out.append(b | 0x80)


def vec(items):
    return leb(len(items)) + b"".join(items)


def section(sid, body):
    return bytes([sid]) + leb(len(body)) + body


def i32c(v):
    return b"\x41" + sleb(v)


def module(types, funcs, imports=(), memory=None, datas=(), datacount=False, extra=b""):
    """types: [(params, results)]; funcs: [(type, [(count, valtype)], body)]; one export "go" = the
    first defined function. `extra` goes in front of the type section (custom sections)."""
    m = b"\x00asm\x01\x00\x00\x00" + extra
    m += section(1, vec([b"\x60" + vec([bytes([p]) for p in ps]) + vec([bytes([r]) for r in rs]) for ps, rs in types]))
    if imports:
        m += section(2, vec([leb(len(a)) + a.encode() + leb(len(b)) + b.encode() + b"\x00" + leb(t) for a, b, t in imports]))
    m += section(3, vec([leb(t) for t, _, _ in funcs]))
    if memory is not None:
        m += section(5, b"\x01\x00" + leb(memory))
    m += section(7, b"\x01\x02go\x00" + leb(len(imports)))
    if datacount is not False:
        m += section(12, leb(len(datas) if datacount is True else datacount))
    bodies = []
    for _, locals_, body in funcs:
        b = vec([leb(c) + bytes([t]) for c, t in locals_]) + body + b"\x0b"
        bodies.append(leb(len(b)) + b)
    m += section(10, vec(bodies))
    if datas:
        m += section(11, vec(datas))
    return m


LOOP, END, BR0 = b"\x03\x40", b"\x0b", b"\x0c\x00"
NONE = ([], [])

# Fuel: each loop does a lot of work per instruction. With fuel 10^8 each must stop with
# "trap: out of fuel" in a few seconds (before the fix, the fill loop took about 10 minutes).
FUEL = 10**8
FUEL_CASES = [
    ("fuel-memory-fill", "memory.fill of 256 MiB in a loop",
     module([NONE], [(0, [], LOOP + i32c(0) + i32c(7) + i32c(256 * MiB) + b"\xfc\x0b\x00" + BR0 + END)], memory=4096, datacount=True), b""),
    ("fuel-memory-copy", "memory.copy of 128 MiB in a loop",
     module([NONE], [(0, [], LOOP + i32c(0) + i32c(128 * MiB) + i32c(128 * MiB) + b"\xfc\x0a\x00\x00" + BR0 + END)], memory=4096, datacount=True), b""),
    ("fuel-memory-init", "memory.init of a 64 MiB passive segment in a loop",
     module([NONE], [(0, [], LOOP + i32c(0) + i32c(0) + i32c(64 * MiB) + b"\xfc\x08\x00\x00" + BR0 + END)], memory=1024,
            datas=[b"\x01" + leb(64 * MiB) + b"\x09" * (64 * MiB)], datacount=True), b""),
    ("fuel-input-read", "env.input_read of a 64 MiB input in a loop",
     module([NONE, ([I32, I32, I32], [I32])], [(0, [], LOOP + i32c(0) + i32c(0) + i32c(-1) + b"\x10\x00\x1a" + BR0 + END)],
            imports=[("env", "input_read", 1)], memory=1024), b"x" * (64 * MiB)),
    ("fuel-locals", "calling a function with 49,999 locals in a loop",
     module([NONE], [(0, [], LOOP + b"\x10\x01" + BR0 + END), (0, [(49_999, 0x7e)], b"")]), b""),
]
FUEL_SECONDS = 10

# Decoding limits and malformed binaries.
DECODE_CASES = [
    ("module-too-large", "one function of 20 million nops",
     module([([], [I32])], [(0, [], b"\x01" * 20_000_000 + i32c(1))]), "module: error: too large"),
    ("block-type-1001-params", "a block whose type has 1,001 params",
     module([NONE, ([I32] * 1001, [])], [(0, [], b"\x02\x01" + END)]), "module: error: too large"),
    ("custom-name-not-utf8", "a custom section whose name isn't UTF-8",
     module([NONE], [(0, [], b"")], extra=section(0, b"\x01\xff")), "module: error: malformed"),
    ("data-count-mismatch", "a data count section of 1 with no data section",
     module([NONE], [(0, [], b"")], memory=1, datacount=1), "module: error: malformed"),
    ("data-count-missing", "memory.init without a data count section",
     module([NONE], [(0, [], i32c(0) + i32c(0) + i32c(0) + b"\xfc\x08\x00\x00")], memory=1,
            datas=[b"\x01\x01\x05"]), "module: error: malformed"),
]

# The input: a run with a 512 MiB input may use at most 1.5 times the input plus 64 MiB.
INPUT_SIZE = 512 * MiB


def run_file(runner, path, timeout):
    """Runs a job from a file, and gives the exit status, the output, the seconds and the peak memory."""
    with open(path, "rb") as fin:
        t = time.time()
        p = subprocess.Popen([runner], stdin=fin, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        timer = __import__("threading").Timer(timeout, p.kill)
        timer.start()
        out = p.stdout.read()
        _, status, ru = os.wait4(p.pid, 0)
        timer.cancel()
        return os.waitstatus_to_exitcode(status), out, time.time() - t, ru.ru_maxrss * 1024


def job_file(module, calls, input_bytes=b"", cap=4096, echo=False):
    f = tempfile.NamedTemporaryFile(delete=False)
    f.write(w.job(module, calls, input_bytes=input_bytes, cap=cap, echo=echo))
    f.close()
    return f.name


def main():
    runner = sys.argv[1]
    failures, total = 0, 0

    def report(ok, name, what, got):
        nonlocal failures, total
        total += 1
        failures += not ok
        print(f"{'pass' if ok else 'FAIL'}  {name:24} {what}: {got}", flush=True)

    for name, what, m, inp in FUEL_CASES:
        path = job_file(m, [("invoke", "go", [], FUEL)], input_bytes=inp)
        rc, out, secs, _ = run_file(runner, path, timeout=2 * FUEL_SECONDS)
        os.unlink(path)
        lines = out.decode(errors="replace").splitlines()
        got = lines[1] if len(lines) > 1 else f"no answer (exit {rc})"
        ok = rc == 0 and got == "trap: out of fuel" and secs <= FUEL_SECONDS
        report(ok, name, what, f"{got} in {secs:.1f} s")

    for name, what, m, want in DECODE_CASES:
        path = job_file(m, [("invoke", "go", [], 1000)])
        rc, out, _, _ = run_file(runner, path, timeout=60)
        os.unlink(path)
        got = out.decode(errors="replace").splitlines()[0] if out else f"no answer (exit {rc})"
        report(rc == 0 and got == want, name, what, got)

    # The input, written to the job file piece by piece so that this script stays small.
    m = module([([], [I32])], [(0, [], b"\x10\x00")], imports=[("env", "input_len", 0)])
    head = w.job(m, [("invoke", "go", [], 1000)], input_bytes=b"")
    # Splice the input into the job: after the module, a u32 length and the bytes.
    k = 4 + 4 + len(m)
    path = tempfile.NamedTemporaryFile(delete=False).name
    with open(path, "wb") as f:
        f.write(head[:k] + INPUT_SIZE.to_bytes(4, "little"))
        chunk = b"\x07" * (8 * MiB)
        for _ in range(INPUT_SIZE // len(chunk)):
            f.write(chunk)
        f.write(head[k + 4:])
    rc, out, _, peak = run_file(runner, path, timeout=120)
    os.unlink(path)
    lines = out.decode(errors="replace").splitlines()
    got = lines[1] if len(lines) > 1 else f"no answer (exit {rc})"
    limit = INPUT_SIZE * 3 // 2 + 64 * MiB
    report(rc == 0 and got == f"ok i32:{INPUT_SIZE}" and peak <= limit, "input-memory",
           "a 512 MiB input", f"{got}, peak {peak / MiB:.0f} MiB (limit {limit / MiB:.0f})")

    print(f"{total - failures} of {total} limit checks pass")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
