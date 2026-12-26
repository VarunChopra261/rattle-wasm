#!/usr/bin/env python3
# Copyright 2026 Varun Chopra
# SPDX-License-Identifier: Apache-2.0
"""Regression tests for the host's limits: fuel must bound running time (bulk memory, host calls,
function setup, jumping around memory, code and tables, slow floats), modules must be refused before they
cost the host too much memory, the input must not be copied over and over, and some malformed binaries
must be refused.

Each case gives what the runner must say and, for fuel, how long it may take. Usage: run_limits.py WASM_RUN"""
import os, random, subprocess, sys, tempfile, time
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


# Places that the processor is slow to reach (docs/PROOFS.md, How fuel is counted). Each case does one thing
# N times, in code without a loop, at N places far apart or at the same place N times. The first must cost
# much more fuel than the second. That is exact, whatever the machine.
N = 1000


def flat(body, types=(), funcs=(), sections=()):
    """One export "go" with this body, more functions after it, and other sections by number."""
    kinds = [NONE] + list(types)
    parts = {1: vec([b"\x60" + vec([bytes([p]) for p in ps]) + vec([bytes([r]) for r in rs]) for ps, rs in kinds]),
             3: vec([b"\0"] + [leb(t) for t, _ in funcs]), 7: b"\x01\x02go\x00\x00", **dict(sections)}
    bodies = [b"\0" + body + b"\x0b"] + [b"\0" + b + b"\x0b" for _, b in funcs]
    parts[10] = vec([leb(len(b)) + b for b in bodies])
    order = [1, 3, 4, 5, 6, 7, 9, 12, 10, 11]
    return b"\x00asm\x01\x00\x00\x00" + b"".join(section(k, parts[k]) for k in order if k in parts)


def f64(bits):
    return b"\x44" + bits.to_bytes(8, "little")


DROP = b"\x1a"
# Instructions that each need the one before, so that nothing merges them: 1,000 i32.eqz.
CHAIN = i32c(0) + b"\x45" * 1000 + DROP
MEMORY = {5: b"\x01\x00" + leb(N * 4096 // 65536 + 1)}
MUL = b"\xa2" + DROP
# (name, what, its module for the place numbered i(k), the instructions of each time)
PLACES = [
    ("load", "loads", lambda i: flat(b"".join(i32c(4096 * i(k)) + b"\x28\x02\x00" + DROP for k in range(N)), sections=MEMORY), 3),
    ("store", "stores", lambda i: flat(b"".join(i32c(4096 * i(k)) + i32c(1) + b"\x36\x02\x00" for k in range(N)), sections=MEMORY), 3),
    ("fill", "memory.fill of 1 byte", lambda i: flat(b"".join(i32c(4096 * i(k)) + i32c(1) + i32c(1) + b"\xfc\x0b\x00" for k in range(N)), sections=MEMORY), 4),
    ("call", "calls", lambda i: flat(b"".join(b"\x10" + leb(1 + i(k)) for k in range(N)), funcs=[(0, b"")] * N), 3),
    ("table", "call_indirect through a table", lambda i: flat(b"".join(i32c(i(k)) + b"\x11\x00\x00" for k in range(N)), funcs=[(0, b"")],
        sections={4: b"\x01\x70\x00" + leb(N), 9: b"\x01\x00\x41\x00\x0b" + vec([b"\x01"] * N)}), 4),
    ("global", "global.get", lambda i: flat(b"".join(b"\x23" + leb(512 * i(k)) + DROP for k in range(N)),
        sections={6: vec([b"\x7f\x01\x41\x00\x0b"] * (512 * N))}), 2),
    ("br-table", "br_table with long lists", lambda i: flat(b"".join(b"\x02\x40" + i32c(0) + b"\x0e" + leb(4096 * i(1)) + b"\x00" * (4096 * i(1) + 1) + b"\x0b"
        for _ in range(N))), 4),
    ("segment", "data.drop", lambda i: flat(b"".join(b"\xfc\x09" + leb(i(k)) for k in range(N)), sections={**MEMORY, 12: leb(N), 11: vec([b"\x01\x00"] * N)}), 1),
    ("jump", "jumps", lambda i: flat(b"".join(i32c(0) + b"\x04\x40" + (CHAIN if i(1) else b"") + b"\x0b" for k in range(N))), 3),
]
# Products with a subnormal in or out, against ordinary ones.
FLOATS = [("subnormal in", f64(100) + f64(0x3ff8000000000000)), ("subnormal out", f64(0x1ff0000000000000) + f64(0x1ff8000000000000))]

# Time: these run out of 10^8 units, and may take at most this many times as long as a loop of i32.eqz does,
# in which each unit is an instruction that waits for the one before.
TIME_FUEL, TIMES = 10**8, 10


def chase():
    """Links the 64-byte cells of a 64 MiB memory into one random cycle, then follows it for ever: every
    load waits for the one before, and the processor's caches don't have it."""
    get, cells = b"\x20\x00", MiB
    init = (LOOP + get + i32c(6) + b"\x74" + get + i32c(1664525) + b"\x6c" + i32c(1013904223) + b"\x6a" + i32c(cells - 1) + b"\x71"
            + i32c(6) + b"\x74" + b"\x36\x02\x00" + get + i32c(1) + b"\x6a\x22\x00" + i32c(cells) + b"\x49\x0d\x00" + END)
    follow = i32c(0) + b"\x21\x00" + LOOP + get + b"\x28\x02\x00" * 64 + b"\x21\x00" + BR0 + END
    return module([NONE], [(0, [(1, I32)], init + follow)], memory=1024)


def scattered(count):
    """Calls 100,000 of `count` empty functions in random order, for ever."""
    pick = random.Random(1)
    calls = b"".join(b"\x10" + leb(1 + pick.randrange(count)) for _ in range(100_000))
    return module([NONE], [(0, [], LOOP + calls + BR0 + END)] + [(0, [], b"")] * count)


TIME_CASES = [("time-chase", "following a random cycle through 64 MiB", chase),
              ("time-calls", "calling 300,000 functions in random order", lambda: scattered(300_000))]


# Memory while a module is decoded (docs/PROOFS.md, The memory that loading takes). Every module is made up
# to 128 MiB with a custom section, which leaves decoding its largest allowance.
PEAK = 1100 * MiB
SIZE = 128 * MiB


def packed(funcs, body, types=b"\x01\x60\x00\x00", memory=b"", datas=b""):
    """`funcs` functions of the same body, with whole sections for a memory and data if given."""
    m = (b"\x00asm\x01\x00\x00\x00" + section(1, types) + section(3, leb(funcs) + b"\0" * funcs) + memory
         + section(7, b"\x01\x02go\x00\x00") + section(10, leb(funcs) + (leb(len(body)) + body) * funcs) + datas)
    room = SIZE - len(m) - 16
    return m if room < 0 else m + section(0, b"\x01p" + bytes(room))


SEGMENTS = 33_000_000
MEMORY_CASES = [
    ("memory-tiny-parts", "127 MiB of tiny functions and empty data segments", "module: error: too large",
     lambda: packed(16_600_000, b"\0\x0b", memory=section(5, b"\x01\x00\x01"), datas=section(11, leb(SEGMENTS) + b"\x01\x00" * SEGMENTS))),
    ("memory-most-functions", "8.9 million empty functions", "module: ok", lambda: packed(8_900_000, b"\0\x0b")),
    ("memory-small-tables", "5.5 million functions with a br_table each", "module: ok", lambda: packed(5_500_000, b"\0" + i32c(0) + b"\x0e\0\0\x0b")),
    ("memory-most-types", "19 million types", "module: ok",
     lambda: packed(1, b"\0\x0b", types=leb(19_000_000) + b"\x60\0\0" * 19_000_000)),
    ("memory-most-code", "16.7 million instructions in functions of 100", "module: ok",
     lambda: packed(167_000, b"\0" + i32c(0) + b"\x45" * 97 + DROP + b"\x0b")),
    ("memory-one-table", "a br_table with 30 million targets", "module: ok",
     lambda: packed(1, b"\0\x02\x40" + i32c(0) + b"\x0e" + leb(30_000_000) + b"\0" * 30_000_001 + b"\x0b\x0b")),
]

# Decoding limits and malformed binaries.
DECODE_CASES = [
    ("module-too-large", "one function of 20 million nops",
     module([([], [I32])], [(0, [], b"\x01" * 20_000_000 + i32c(1))]), "module: error: too large"),
    ("too-many-slots", "a function that puts 65,600 values on the stack",
     module([NONE], [(0, [], i32c(1) * 65_600 + DROP * 65_600)]), "module: error: too large"),
    ("locals-and-stack", "a function with 50,000 locals that puts 16,000 values on the stack",
     module([NONE], [(0, [(50_000, I32)], i32c(1) * 16_000 + DROP * 16_000)]), "module: error: too large"),
    ("most-slots", "a function with 50,000 locals that puts 15,000 values on the stack",
     module([NONE], [(0, [(50_000, I32)], i32c(1) * 15_000 + DROP * 15_000)]), "module: ok"),
    ("results-1001", "a function that gives 1,001 results",
     module([([], [I32] * 1001)], [(0, [], i32c(1) * 1001)]), "module: error: too large"),
    ("values-left", "a block that leaves more values than its type says",
     module([NONE], [(0, [], b"\x02\x40" + i32c(1) + END + DROP)]), "module: error: invalid"),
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
    """Runs a job from a file. Gives the exit status, the output, the seconds, the peak memory and the
    processor's seconds."""
    with open(path, "rb") as fin:
        t = time.time()
        p = subprocess.Popen([runner], stdin=fin, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        timer = __import__("threading").Timer(timeout, p.kill)
        timer.start()
        out = p.stdout.read()
        _, status, ru = os.wait4(p.pid, 0)
        timer.cancel()
        return os.waitstatus_to_exitcode(status), out, time.time() - t, ru.ru_maxrss * 1024, ru.ru_utime + ru.ru_stime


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
        rc, out, secs, _, _ = run_file(runner, path, timeout=2 * FUEL_SECONDS)
        os.unlink(path)
        lines = out.decode(errors="replace").splitlines()
        got = lines[1] if len(lines) > 1 else f"no answer (exit {rc})"
        ok = rc == 0 and got == "trap: out of fuel" and secs <= FUEL_SECONDS
        report(ok, name, what, f"{got} in {secs:.1f} s")

    def answer(m, fuel, timeout=60):
        """Runs "go". Gives the status of the call (or of the module, if it didn't load) and how it ran."""
        path = job_file(m, [("invoke", "go", [], fuel)])
        rc, out, _, peak, cpu = run_file(runner, path, timeout)
        os.unlink(path)
        lines = out.decode(errors="replace").splitlines()
        return lines[1] if rc == 0 and len(lines) > 1 else lines[0] if rc == 0 and lines else f"no answer (exit {rc})", peak, cpu

    for name, what, make, each in PLACES:
        far, near = make(lambda k: k), make(lambda k: 0)
        got = [answer(near, N * (each + 1) + 200)[0], answer(far, N * (each + 12))[0], answer(far, N * (each + 260))[0]]
        report(got == ["ok", "trap: out of fuel", "ok"], "far-" + name, f"{what}, near and far apart",
               "far ones cost more" if got == ["ok", "trap: out of fuel", "ok"] else got)
    for what, operands in FLOATS:
        plain = f64(0x3ff8000000000000) * 2 + MUL
        got = [answer(flat(b * N), N * 6)[0] for b in (plain, operands + MUL)]
        report(got == ["ok", "trap: out of fuel"], "slow-float", what, "costs more" if got[0] != got[1] else got)

    loop = module([NONE], [(0, [(1, I32)], LOOP + b"\x20\x00" + b"\x45" * 64 + b"\x21\x00" + BR0 + END)])
    plain = min(answer(loop, TIME_FUEL)[2] for _ in range(3))
    for name, what, make in TIME_CASES:
        m = make()
        got, _, cpu = min((answer(m, TIME_FUEL) for _ in range(2)), key=lambda r: r[2])
        report(got == "trap: out of fuel" and cpu <= TIMES * plain, name, what,
               f"{got} in {cpu:.2f} s, {cpu / plain:.1f} times a plain loop (limit {TIMES})")

    for name, what, want, make in MEMORY_CASES:
        path = job_file(make(), [])
        rc, out, _, peak, cpu = run_file(runner, path, timeout=60)
        os.unlink(path)
        got = out.decode(errors="replace").strip() or f"no answer (exit {rc})"
        report(got == want and peak <= PEAK, name, what, f"{got}, peak {peak / MiB:.0f} MiB (limit {PEAK / MiB:.0f}), {cpu:.1f} s")

    for name, what, m, want in DECODE_CASES:
        path = job_file(m, [("invoke", "go", [], 1000)])
        rc, out, _, _, _ = run_file(runner, path, timeout=60)
        os.unlink(path)
        got = out.decode(errors="replace").splitlines()[0] if out else f"no answer (exit {rc})"
        report(rc == 0 and got == want, name, what, got)

    # Calls in progress: 20,000 and no more, and a list of them that grows on the way must lose none.
    deep = module([([I32], [I32])], [(0, [], b"\x20\x00\x04\x7f\x20\x00" + i32c(1) + b"\x6b\x10\x00" + i32c(1) + b"\x6a\x05" + i32c(1) + END)])
    depths = [1, 31, 32, 33, 63, 64, 65, 9_999, 10_000, 19_999, 20_000]
    path = job_file(deep, [("invoke", "go", [(I32, n)], FUEL) for n in depths])
    _, out, _, _, _ = run_file(runner, path, timeout=60)
    os.unlink(path)
    want = [f"ok i32:{n + 1}" for n in depths[:-1]] + ["trap: call stack exhausted"]
    report(out.decode().splitlines()[1:] == want, "call-depth", "calls 1 to 20,001 deep", "the 20,001st is refused" if out.decode().splitlines()[1:] == want else out.decode()[-200:])
    path = job_file(deep, [("invoke", "go", [(I32, 1)], FUEL)] * 20_000)
    _, out, _, _, cpu = run_file(runner, path, timeout=60)
    os.unlink(path)
    report(out.count(b"ok i32:2") == 20_000 and cpu < 0.2, "small-calls", "20,000 small calls in a job", f"{cpu * 50:.1f} microseconds each (limit 10)")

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
    rc, out, _, peak, _ = run_file(runner, path, timeout=120)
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
