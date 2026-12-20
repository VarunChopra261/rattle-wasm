#!/usr/bin/env python3
# Copyright 2026 Varun Chopra
# SPDX-License-Identifier: Apache-2.0
"""Feeds the runner damaged modules: real ones (the sample plugins and random valid modules) with
bytes flipped, inserted, deleted or cut off, and pure noise. Each run must end on its own, exit with
status 0, and say `module: ...` first: a crash, a hang or a garbled answer is a failure.

Usage: mutate.py WASM_RUN COUNT [SEED]"""
import glob, os, random, subprocess, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "tools"))
import wasmjob as w

HERE = os.path.dirname(os.path.abspath(__file__))


def seeds(rng):
    out = [open(p, "rb").read() for p in glob.glob(os.path.join(HERE, "..", "..", "plugins", "*.wasm"))]
    for _ in range(50):
        p = subprocess.run(["wasm-tools", "smith", "--ensure-termination", "--max-imports", "0"],
                           input=bytes(rng.getrandbits(8) for _ in range(4096)), capture_output=True)
        if p.returncode == 0:
            out.append(p.stdout)
    return out


def damage(rng, m):
    m = bytearray(m)
    for _ in range(rng.randint(1, 8)):
        kind = rng.randrange(5)
        i = rng.randrange(len(m) + 1)
        if kind == 0 and m:
            m[min(i, len(m) - 1)] = rng.getrandbits(8)
        elif kind == 1:
            m[i:i] = bytes(rng.getrandbits(8) for _ in range(rng.randint(1, 8)))
        elif kind == 2 and m:
            del m[i:i + rng.randint(1, 8)]
        elif kind == 3:
            m = m[:i]
        else:
            m[min(i, max(len(m) - 1, 0)):min(i, max(len(m) - 1, 0)) + 1] = rng.choice([b"\xff\xff\xff\xff\x0f", b"\x80" * 6, b"\x00"])
    return bytes(m)


def main():
    runner, count = sys.argv[1], int(sys.argv[2])
    rng = random.Random(int(sys.argv[3]) if len(sys.argv) > 3 else 1)
    pool = seeds(rng)
    bad, outcomes = 0, {}
    for n in range(count):
        if n % 10 == 0:
            m = bytes(rng.getrandbits(8) for _ in range(rng.randint(0, 200)))
            if rng.random() < 0.5:
                m = b"\x00asm\x01\x00\x00\x00" + m
        else:
            m = damage(rng, rng.choice(pool))
        calls = [("invoke", name, [], 1_000_000) for name in ("run", "", "_start", "main")]
        try:
            r = subprocess.run([runner], input=w.job(m, calls, echo=False), capture_output=True, timeout=60)
        except subprocess.TimeoutExpired:
            bad += 1
            open(f"/tmp/mutant-hang-{n}.wasm", "wb").write(m)
            print(f"mutant {n}: no answer in 60 s")
            continue
        first = r.stdout.split(b"\n", 1)[0].decode(errors="replace")
        if r.returncode != 0 or not first.startswith("module: "):
            bad += 1
            open(f"/tmp/mutant-{n}.wasm", "wb").write(m)
            print(f"mutant {n}: exit {r.returncode}, {first!r}")
            continue
        key = first.split(":")[1].strip() if first.count(":") >= 2 else first[8:]
        outcomes[key] = outcomes.get(key, 0) + 1
    print(f"{count} damaged modules, {bad} failures; outcomes: " + ", ".join(f"{k} {v}" for k, v in sorted(outcomes.items())))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
