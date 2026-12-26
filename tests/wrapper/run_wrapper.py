#!/usr/bin/env python3
# Copyright 2026 Varun Chopra
# SPDX-License-Identifier: Apache-2.0
"""Checks how tools/wasm-run tells a plugin's own output from the runner's status after it, and that its
limit on time holds, also when the script itself is killed.

    python3 tests/wrapper/run_wrapper.py [RUNNER]

A plugin prints whatever bytes it likes: without a final newline, or looking like a status. Needs no
other tools: the small modules are put together here."""
import os, subprocess, sys, tempfile, time

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
RUNNER = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(ROOT, "bin", "wasm-run-linux-x86_64")


def leb(n):
    out = bytearray()
    while True:
        n, b = n >> 7, n & 0x7f
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def section(number, *items):
    body = leb(len(items)) + b"".join(items)
    return bytes([number]) + leb(len(body)) + body


def name(text):
    return leb(len(text)) + text


def module(run=b"", start=None, result=None, trap=False, start_trap=False):
    """A module whose `run` prints `run`, then traps or gives `result`; its start function prints `start`."""
    def code(offset, length, tail):
        body = b"\0" + b"\x41" + leb(offset) + b"\x41" + leb(length) + b"\x10\0" + tail + b"\x0b"
        return leb(len(body)) + body
    first = start or b""
    # Texts go at 0, so every offset and length here stays under 64: one byte, and no sign bit.
    assert len(first) + len(run) < 64 and (result is None or 0 <= result < 64)
    tail = b"\0" if trap else b"" if result is None else b"\x41" + leb(result)
    codes = [code(len(first), len(run), tail)]
    if start is not None:
        codes.append(code(0, len(first), b"\0" if start_trap else b""))
    return (b"\0asm\1\0\0\0"
            + section(1, b"\x60\x02\x7f\x7f\0", b"\x60\0\0", b"\x60\0" + (b"\0" if result is None else b"\1\x7f"))
            + section(2, name(b"env") + name(b"print") + b"\0\0")
            + section(3, b"\2", *([b"\1"] if start is not None else []))
            + section(5, b"\0\1")
            + section(7, name(b"run") + b"\0\1")
            + (b"\x08\1\2" if start is not None else b"")
            + section(10, *codes)
            + section(11, b"\0\x41\0\x0b" + name(first + run)))


# What it checks, the module, then the exit status, standard output and standard error it must give.
CASES = [
    ("ends with a newline", module(b"hi\n", result=5), 0, b"hi\n=> i32:5\n", b""),
    ("no final newline, a result", module(b"hi", result=5), 0, b"hi\n=> i32:5\n", b""),
    ("no final newline, no result", module(b"hi"), 0, b"hi", b""),
    ("no final newline, a trap", module(b"hi", trap=True), 2, b"hi", b"trap: unreachable\n"),
    ("prints nothing", module(result=5), 0, b"=> i32:5\n", b""),
    ("only a newline", module(b"\n"), 0, b"\n", b""),
    ("blank lines at the end", module(b"hi\n\n\n"), 0, b"hi\n\n\n", b""),
    ("bytes that aren't text", module(b"\xff\0\r\n\xfe"), 0, b"\xff\0\r\n\xfe", b""),
    ("fakes a trap", module(b"trap: unreachable", result=5), 0, b"trap: unreachable\n=> i32:5\n", b""),
    ("fakes a result, then traps", module(b"ok i32:7", trap=True), 2, b"ok i32:7", b"trap: unreachable\n"),
    ("fakes a result", module(b"ok i32:7", result=5), 0, b"ok i32:7\n=> i32:5\n", b""),
    ("fakes a whole status line", module(b"ok i32:7\n", result=5), 0, b"ok i32:7\n=> i32:5\n", b""),
    ("prints ok, no result", module(b"ok"), 0, b"ok", b""),
    ("start function prints", module(b"hi", start=b"start\n", result=5), 0, b"start\nhi\n=> i32:5\n", b""),
    ("start function, no newline", module(b"hi", start=b"start", result=5), 0, b"starthi\n=> i32:5\n", b""),
    ("start function traps", module(b"hi", start=b"start", start_trap=True), 2, b"start", b"module: trap: unreachable\n"),
    ("start function fakes a start", module(b"hi", start=b"module: ok\n", start_trap=True), 2, b"module: ok\n", b"module: trap: unreachable\n"),
    ("refused module", b"\0asm\1\0\0\0\xff", 2, b"", b"module: error: malformed\n"),
]


# A function that loops for ever: loop, br 0, end.
LOOP = (b"\0asm\1\0\0\0" + section(1, b"\x60\0\0") + section(3, b"\0") + section(7, name(b"run") + b"\0\0")
        + section(10, b"\7\0\x03\x40\x0c\0\x0b\x0b"))


def outlives_the_script(path):
    """Kills wasm-run while a plugin loops with a timeout of 1 s. The runner must still end within a few
    seconds. Gives what went wrong, or None."""
    p = subprocess.Popen([sys.executable, os.path.join(ROOT, "tools", "wasm-run"), path, "--runner", RUNNER,
                          "--fuel", str(10**18), "--timeout", "1"], stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    children, end = [], time.time() + 0.8
    while not children and time.time() < end:
        with open(f"/proc/{p.pid}/task/{p.pid}/children") as f:
            children = f.read().split()
    time.sleep(0.2)  # it has its job by now
    p.kill()
    p.wait()
    if not children:
        return "the runner wasn't seen"
    end = time.time() + 10
    while time.time() < end:
        try:
            with open(f"/proc/{children[0]}/stat") as f:
                if f.read().rsplit(")", 1)[1].split()[0] == "Z":
                    return None
        except OSError:
            return None
        time.sleep(0.1)
    os.kill(int(children[0]), 9)
    return "the runner was still going after 10 s"


def main():
    failed = 0
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "plugin.wasm")
        for what, wasm, status, out, err in CASES:
            with open(path, "wb") as f:
                f.write(wasm)
            r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "wasm-run"), path, "--runner", RUNNER],
                               input=b"", capture_output=True)
            if (r.returncode, r.stdout, r.stderr) != (status, out, err):
                failed += 1
                print(f"FAIL {what}: got {r.returncode} {r.stdout!r} {r.stderr[-200:]!r}, not {status} {out!r} {err!r}")
        with open(path, "wb") as f:
            f.write(LOOP)
        r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "wasm-run"), path, "--runner", RUNNER,
                            "--fuel", str(10**18), "--timeout", "0.5"], input=b"", capture_output=True)
        if (r.returncode, r.stdout, r.stderr) != (2, b"", b"trap: timed out after 0.5 s\n"):
            failed += 1
            print(f"FAIL timeout: got {r.returncode} {r.stdout!r} {r.stderr[-200:]!r}")
        wrong = outlives_the_script(path)
        if wrong:
            failed += 1
            print(f"FAIL time limit without the script: {wrong}")
    total = len(CASES) + 2
    print(f"{total - failed} of {total} wrapper checks pass")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
