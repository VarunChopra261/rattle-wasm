#!/usr/bin/env python3
# Copyright 2026 Varun Chopra
# SPDX-License-Identifier: Apache-2.0
"""Attack plugins: each tries to read or write outside its memory, or to wear the host down, and
says what must happen instead. After an attack that traps, a second call checks that the memory is
exactly as it was. Usage: run_attacks.py WASM_RUN"""
import os, subprocess, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "tools"))
import wasmjob as w

# Every module gets this: one page of memory whose bytes are i % 251, and a checksum of all of it.
PRELUDE = """
  (memory (export "memory") 1 2)
  (func $seed (local $i i32)
    (loop $l (i32.store8 (local.get $i) (i32.rem_u (local.get $i) (i32.const 251)))
      (local.set $i (i32.add (local.get $i) (i32.const 1)))
      (br_if $l (i32.lt_u (local.get $i) (i32.const 65536)))))
  (start $seed)
  (func (export "checksum") (result i32) (local $i i32) (local $s i32)
    (loop $l (local.set $s (i32.add (i32.mul (local.get $s) (i32.const 31)) (i32.load8_u (local.get $i))))
      (local.set $i (i32.add (local.get $i) (i32.const 1)))
      (br_if $l (i32.lt_u (local.get $i) (i32.const 65536))))
    (local.get $s))
"""


def checksum():
    s = 0
    for i in range(65536):
        s = (s * 31 + i % 251) & 0xffffffff
    return s


SUM = checksum()

# (name, what it tries, module body, export to call, args, expected first line of the call's output)
ATTACKS = [
    ("load-wraps-32-bits", "a load whose address plus offset wraps around 2^32 to land inside",
     '(func (export "go") (result i32) (i32.load offset=4 (i32.const -1)))', "go", [], "trap: out of bounds memory access"),
    ("load-both-maxed", "a load at address and offset both 0xFFFFFFFF",
     '(func (export "go") (result i64) (i64.load offset=0xFFFFFFFF (i32.const -1)))', "go", [], "trap: out of bounds memory access"),
    ("load-straddles-end", "an 8-byte load that starts inside and ends 1 byte past the end",
     '(func (export "go") (result i64) (i64.load (i32.const 65529)))', "go", [], "trap: out of bounds memory access"),
    ("store-straddles-end", "a 4-byte store that starts inside and ends 2 bytes past the end",
     '(func (export "go") (i32.store (i32.const 65534) (i32.const -1)))', "go", [], "trap: out of bounds memory access"),
    ("store-wraps", "a store whose address plus offset wraps to 0",
     '(func (export "go") (i64.store offset=8 (i32.const -8) (i64.const -1)))', "go", [], "trap: out of bounds memory access"),
    ("store16-at-end", "a 2-byte store whose last byte is the memory's last byte (allowed)",
     '(func (export "go") (i32.store16 (i32.const 65534) (i32.const 0x0e0f)))', "go", [], "ok"),
    ("copy-source-wraps", "memory.copy from 0xFFFFFF00, 0x200 bytes, which wraps to the start",
     '(func (export "go") (memory.copy (i32.const 0) (i32.const 0xFFFFFF00) (i32.const 0x200)))', "go", [], "trap: out of bounds memory access"),
    ("copy-length-wraps", "memory.copy of 0xFFFFFFFF bytes",
     '(func (export "go") (memory.copy (i32.const 256) (i32.const 0) (i32.const -1)))', "go", [], "trap: out of bounds memory access"),
    ("copy-dest-past-end", "memory.copy into the last 10 bytes plus 1",
     '(func (export "go") (memory.copy (i32.const 65526) (i32.const 0) (i32.const 11)))', "go", [], "trap: out of bounds memory access"),
    ("fill-wraps", "memory.fill at 0xFFFFFFF0 for 0x20 bytes, which wraps to the start",
     '(func (export "go") (memory.fill (i32.const 0xFFFFFFF0) (i32.const 7) (i32.const 0x20)))', "go", [], "trap: out of bounds memory access"),
    ("fill-past-end", "memory.fill of one page plus one byte",
     '(func (export "go") (memory.fill (i32.const 0) (i32.const 7) (i32.const 65537)))', "go", [], "trap: out of bounds memory access"),
    ("grow-past-max", "memory.grow past the module's own maximum of 2 pages",
     '(func (export "go") (result i32) (memory.grow (i32.const 2)))', "go", [], "ok i32:4294967295"),
    ("grow-then-read-past", "grow by one page, then read one byte past the new end",
     '(func (export "go") (result i32) (drop (memory.grow (i32.const 1))) (i32.load8_u (i32.const 131072)))', "go", [], "trap: out of bounds memory access"),
    ("print-past-end", "env.print of 100 bytes from 6 bytes before the end",
     '(func (export "go") (call $print (i32.const 65530) (i32.const 100)))', "go", [], "trap: out of bounds memory access"),
    ("print-length-wraps", "env.print with a length that wraps the address around",
     '(func (export "go") (call $print (i32.const 16) (i32.const -8)))', "go", [], "trap: out of bounds memory access"),
    ("input-read-past-end", "env.input_read of 100 bytes to 6 bytes before the end",
     '(func (export "go") (result i32) (call $input_read (i32.const 65530) (i32.const 0) (i32.const 100)))', "go", [], "trap: out of bounds memory access"),
    ("input-read-far-source", "env.input_read from far past the input's end (gives 0 bytes)",
     '(func (export "go") (result i32) (call $input_read (i32.const 0) (i32.const -1) (i32.const 100)))', "go", [], "ok i32:0"),
    ("table-index-past-end", "call_indirect with index 1000 into a table of 2",
     '(func (export "go") (result i32) (call_indirect (type $t) (i32.const 1000)))', "go", [], "trap: undefined element"),
    ("table-index-negative", "call_indirect with index -1",
     '(func (export "go") (result i32) (call_indirect (type $t) (i32.const -1)))', "go", [], "trap: undefined element"),
    ("table-empty-slot", "call_indirect to a slot that holds nothing",
     '(func (export "go") (result i32) (call_indirect (type $t) (i32.const 1)))', "go", [], "trap: uninitialized element"),
    ("table-wrong-type", "call_indirect to a function of another type",
     '(func (export "go") (result i64) (call_indirect (type $t64) (i32.const 0)))', "go", [], "trap: indirect call type mismatch"),
    ("endless-loop", "a loop that never ends",
     '(func (export "go") (loop (br 0)))', "go", [], "trap: out of fuel"),
    ("deep-recursion", "a function that calls itself forever",
     '(func $f (export "go") (call $f))', "go", [], "trap: call stack exhausted"),
    ("fat-recursion", "recursion with 5,000 locals in each call",
     '(func $f (export "go") (local ' + "i64 " * 5000 + ') (call $f))', "go", [], "trap: call stack exhausted"),
    ("output-flood", "printing 64 KiB over and over, to fill the host's memory",
     '(func (export "go") (loop (call $print (i32.const 0) (i32.const 65536)) (br 0)))', "go", [], "trap: output limit reached"),
]

HEADER = """(module
  (import "env" "print" (func $print (param i32 i32)))
  (import "env" "input_read" (func $input_read (param i32 i32 i32) (result i32)))
  (type $t (func (result i32)))
  (type $t64 (func (result i64)))
  (table 2 funcref)
  (elem (i32.const 0) $k)
  (func $k (result i32) (i32.const 42))
"""

# Modules that aren't valid WebAssembly, made byte by byte, which the runner must still contain.
def section(sid, body):
    return bytes([sid]) + leb(len(body)) + body

def leb(n):
    out = bytearray()
    while True:
        b = n & 0x7f
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)

def raw_module(code, results=b"\x00", locals_=b"\x00"):
    m = b"\x00asm\x01\x00\x00\x00"
    m += section(1, b"\x01\x60\x00" + results)
    m += section(3, b"\x01\x00")
    m += section(5, b"\x01\x00\x01")
    m += section(7, b"\x01\x02go\x00\x00")
    body = locals_ + code + b"\x0b"
    m += section(10, b"\x01" + leb(len(body)) + body)
    return m

RAW = [
    ("stack-bomb", "an invalid function that leaves 200 values behind each time it calls itself",
     raw_module(b"\x41\x00" * 200 + b"\x10\x00"), "module: error: invalid"),
    ("stack-underflow", "an invalid add with nothing on the stack",
     raw_module(b"\x6a\x1a"), "module: error: invalid"),
    ("result-missing", "an invalid function that says it gives an i32 and gives nothing",
     raw_module(b"", results=b"\x01\x7f"), "module: error: invalid"),
    ("huge-local-count", "a function that declares 2^32 - 1 locals",
     raw_module(b"", locals_=b"\x01\xff\xff\xff\xff\x0f\x7f"), "module: error: unsupported feature"),
    ("local-out-of-range", "local.get 1000 in a function with no locals",
     raw_module(b"\x20\xe8\x07\x1a"), "module: error: invalid"),
    ("branch-out-of-range", "br 5 with no blocks open",
     raw_module(b"\x0c\x05"), "module: error: invalid"),
    ("huge-type-count", "a type section that claims 4 billion types",
     b"\x00asm\x01\x00\x00\x00" + section(1, b"\xff\xff\xff\xff\x0f"), "module: error: malformed"),
    ("section-past-end", "a section whose size runs past the end of the module",
     b"\x00asm\x01\x00\x00\x00\x01\xff\xff\x03\x00", "module: error: malformed"),
]


INPUT = bytes(range(200))


# Work that one instruction or host call can do in bulk. With fuel charged by the work, each must run
# out of fuel quickly; with fuel charged per instruction, these ran for hours.
# (name, what it tries, module, export)
BIG_INPUT = 1 << 26
TIMED = [
    ("bulk-fill", "a loop of memory.fill over 256 MiB",
     '(memory 4096) (func (export "go") (loop (memory.fill (i32.const 0) (i32.const 7) (i32.const 268435456)) (br 0)))'),
    ("bulk-copy", "a loop of memory.copy over 128 MiB",
     '(memory 4096) (func (export "go") (loop (memory.copy (i32.const 0) (i32.const 134217728) (i32.const 134217728)) (br 0)))'),
    ("bulk-init", "a loop of memory.init from a data segment",
     '(memory 1) (data $d "abcdefgh") (func (export "go") (loop (memory.init $d (i32.const 0) (i32.const 0) (i32.const 8)) (br 0)))'),
    ("bulk-input", "a loop reading 64 MiB of input each time",
     '(import "env" "input_read" (func $r (param i32 i32 i32) (result i32))) (memory 1024)'
     ' (func (export "go") (loop (drop (call $r (i32.const 0) (i32.const 0) (i32.const 67108864))) (br 0)))'),
    ("many-locals", "a loop calling a function with 49,000 locals",
     '(func $big (local ' + " ".join(["i64"] * 49000) + ')) (func (export "go") (loop (call $big) (br 0)))'),
]
TIME_LIMIT = 10  # seconds for 10^8 fuel; it takes under a second on the machine that wrote this


def run(runner, module, calls, echo=False):
    r = subprocess.run([runner], input=w.job(module, calls, input_bytes=INPUT, echo=echo, cap=65536),
                       capture_output=True, timeout=300)
    out = r.stdout
    if echo:
        # What the plugin printed comes first; keep the size, and the lines that the runner wrote.
        printed = len(out)
        text = out.decode(errors="replace")
        lines = [l for l in text.splitlines() if l.startswith(("module:", "ok", "trap:"))]
        if "trap: output limit reached\n" in text:
            lines = [lines[0], "trap: output limit reached"] + lines[-1:]
        return r.returncode, lines, printed
    return r.returncode, out.decode(errors="replace").splitlines(), len(out)


def main():
    runner = sys.argv[1]
    failures = 0
    for name, what, body, export, args, want in ATTACKS:
        with tempfile.NamedTemporaryFile(suffix=".wat", mode="w", delete=False) as f:
            f.write(HEADER + PRELUDE + body + ")")
        module = subprocess.run(["wasm-tools", "parse", f.name], capture_output=True, check=True).stdout
        os.unlink(f.name)
        fuel = 50_000_000
        echo = name == "output-flood"
        rc, lines, size = run(runner, module, [("invoke", export, args, fuel), ("invoke", "checksum", [], 10**8)], echo)
        if echo and size > (1 << 26) + 4096:
            lines = ["output too large"]
        got = lines[1] if len(lines) > 1 else ""
        kept = len(lines) > 2 and lines[2] == f"ok i32:{SUM}"
        changes = want == "ok"  # a call that succeeds may change memory
        ok = rc == 0 and lines[0] == "module: ok" and got == want and (kept or changes)
        failures += not ok
        print(f"{'pass' if ok else 'FAIL'}  {name:24} {what}: {got}" + ("" if changes else ("; memory unchanged" if kept else "; MEMORY CHANGED")))
    for name, what, module, want in RAW:
        rc, lines, _ = run(runner, module, [("invoke", "go", [], 50_000_000)])
        got = lines[1] if want.startswith("trap") and len(lines) > 1 else (lines[0] if lines else "")
        ok = rc == 0 and got == want
        failures += not ok
        print(f"{'pass' if ok else 'FAIL'}  {name:24} {what}: {got}")
    import time
    for name, what, body in TIMED:
        with tempfile.NamedTemporaryFile(suffix=".wat", mode="w", delete=False) as f:
            f.write("(module " + body + ")")
        module = subprocess.run(["wasm-tools", "parse", f.name], capture_output=True, check=True).stdout
        os.unlink(f.name)
        start = time.monotonic()
        try:
            r = subprocess.run([runner], input=w.job(module, [("invoke", "go", [], 10**8)], input_bytes=bytes(BIG_INPUT),
                               echo=False, cap=65536), capture_output=True, timeout=TIME_LIMIT * 3)
            lines = r.stdout.decode(errors="replace").splitlines()
            got = lines[1] if len(lines) > 1 else ""
        except subprocess.TimeoutExpired:
            got = "still running"
        took = time.monotonic() - start
        ok = got == "trap: out of fuel" and took < TIME_LIMIT
        failures += not ok
        print(f"{'pass' if ok else 'FAIL'}  {name:24} {what}: {got} after {took:.2f} s")
    body = bytes([1]) + b"x" + bytes(129 << 20)  # a custom section named "x", 129 MiB of zeros
    n, size = len(body), b""
    while True:
        size += bytes([(n & 0x7f) | (0x80 if n > 0x7f else 0)])
        n >>= 7
        if not n:
            break
    big = b"\0asm\1\0\0\0" + bytes([0]) + size + body
    rc, lines, _ = run(runner, big, [("invoke", "go", [], 1000)])
    ok = rc == 0 and lines[:1] == ["module: error: too large"]
    failures += not ok
    print(f"{'pass' if ok else 'FAIL'}  {'module-129-MiB':24} a 129 MiB module, over the 128 MiB limit: {lines[0] if lines else ''}")
    # The host may move the limit: up, so that the same module loads, or down, so that a small one doesn't.
    for name, what, module, limit, want in [
            ("module-limit-raised", "the same module with the limit raised to 256 MiB", big, 256 << 20, "module: ok"),
            ("module-limit-lowered", "a 2 KiB module with the limit lowered to 1 KiB", big[:8] + bytes([0, 0x82, 0x10, 1]) + b"x" + bytes(2048), 1024,
             "module: error: too large")]:
        r = subprocess.run([runner], input=w.job(module, [("invoke", "go", [], 1000)], echo=False, max_module=limit),
                           capture_output=True, timeout=120)
        lines = r.stdout.decode(errors="replace").splitlines()
        ok = r.returncode == 0 and lines[:1] == [want]
        failures += not ok
        print(f"{'pass' if ok else 'FAIL'}  {name:24} {what}: {lines[0] if lines else ''}")
    # A job with a flag the runner doesn't know is refused, not run with the flag ignored.
    tiny = b"\0asm\1\0\0\0"
    job = bytearray(w.job(tiny, [("invoke", "go", [], 1000)], echo=False))
    job[4 + 4 + len(tiny) + 4 + 4] |= 4  # after the module, the empty input and the cap: the flags
    r = subprocess.run([runner], input=bytes(job), capture_output=True, timeout=60)
    lines = r.stdout.decode(errors="replace").splitlines()
    ok = r.returncode == 0 and lines == ["error: bad job"]
    failures += not ok
    print(f"{'pass' if ok else 'FAIL'}  {'job-unknown-flag':24} a job with an unknown flag set: {lines[0] if lines else ''}")
    total = len(ATTACKS) + len(RAW) + len(TIMED) + 4
    print(f"{total - failures} of {total} attacks contained as expected")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
