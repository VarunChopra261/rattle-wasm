#!/usr/bin/env python3
# Copyright 2026 Varun Chopra
# SPDX-License-Identifier: Apache-2.0
"""Differential fuzzing of what the runner's compiler makes of common sequences. The functions are made of
the shapes that compilers produce and that `wasm/src/compile.rt` merges: address sums, scaled indices, counting loops, masks in
conditions, a stack pointer that moves, comparisons before branches, values that wait on the stack while
the local or global they came from changes, and branches with values. Each module runs in Wasmtime too, and results,
traps, globals and a hash of the memory must agree.

Usage: idioms.py WASM_RUN COUNT [SEED]"""
import os, random, subprocess, sys
sys.path.insert(0, os.path.dirname(__file__))
from differential import w, normal, wasmtime_run
import wasmtime

COMPARE = "eq ne lt_s lt_u gt_s gt_u le_s le_u ge_s ge_u".split()
MATH = "add sub mul and or xor shl shr_s shr_u rotl rotr".split()
CONSTANTS = [0, 1, 2, 3, 4, 7, 8, 16, 31, 32, 33, 255, 256, 65535, 65536, 2**31 - 1, 2**31, 2**32 - 1, 2**32 - 4]


class Function:
    """One function's text. Locals 0 to 3 are i32, 4 and 5 are i64, and each loop has a counter from 6 on."""

    def __init__(self, rng, callees):
        self.rng, self.callees, self.counters, self.labels, self.out = rng, callees, 0, [], []

    def pick(self, *items):
        return self.rng.choice(items)

    def constant(self, t="i32"):
        v = self.pick(*CONSTANTS) if self.rng.random() < .8 else self.rng.getrandbits(32)
        if t == "i64" and self.rng.random() < .4:
            v = (self.rng.getrandbits(64) if self.rng.random() < .5 else 2**64 - 1 - v)
        return f"({t}.const {v})"

    def small(self):
        """An address inside the memory, most of the time."""
        return f"(i32.and {self.i32(2)} (i32.const {self.pick(255, 4095, 65535, 65528)}))"

    def local(self, t="i32"):
        return f"(local.get {self.rng.randrange(4) if t == 'i32' else self.rng.randrange(4, 6)})"

    def address(self):
        r = self.rng.random()
        if r < .3:
            return f"(i32.add {self.small()} {self.small()})"
        if r < .6:
            return f"(i32.add {self.small()} (i32.{self.pick('mul', 'shl')} (i32.and {self.local()} (i32.const 63)) (i32.const {self.pick(0, 1, 2, 3, 4, 8, 12)})))"
        if r < .97:
            return self.small()
        return self.i32(2)

    def i32(self, depth=4):
        r, d = self.rng.random(), depth - 1
        if depth <= 0 or r < .22:
            return self.local() if self.rng.random() < .7 else self.constant()
        if r < .30:
            return f"(local.tee {self.rng.randrange(4)} {self.i32(d)})"
        if r < .40:
            return f"(i32.{self.pick(*MATH)} {self.i32(d)} {self.constant()})"
        if r < .52:
            return f"(i32.{self.pick(*MATH)} {self.i32(d)} {self.i32(d)})"
        if r < .60:
            scaled = f"(i32.{self.pick('mul', 'shl')} {self.i32(d)} {self.constant()})"
            return f"(i32.add {scaled} {self.i32(d)})" if self.rng.random() < .5 else f"(i32.add {self.i32(d)} {scaled})"
        if r < .72:
            return f"(i32.{self.pick('load', 'load8_u', 'load8_s', 'load16_u', 'load16_s')} offset={self.pick(0, 1, 4, 100)} {self.address()})"
        if r < .80:
            return self.condition(d)
        if r < .84:
            return f"(select {self.i32(d)} {self.i32(d)} {self.condition(d)})"
        if r < .87:
            return f"(i32.wrap_i64 {self.i64(d)})"
        if r < .90:
            return f"(global.get {self.pick(0, 1)})"
        if r < .93 and self.callees:
            return f"(call {self.pick(*self.callees)} {self.i32(d)} {self.i32(d)} {self.i64(d)})"
        if r < .97:
            return f"(if (result i32) {self.condition(d)} (then {self.i32(d)}) (else {self.i32(d)}))"
        return f"(block $v{depth} (result i32) (br_if $v{depth} {self.i32(d)} {self.condition(d)}) (drop) {self.i32(d)})"

    def i64(self, depth=3):
        r, d = self.rng.random(), depth - 1
        if depth <= 0 or r < .35:
            return self.local("i64") if self.rng.random() < .7 else self.constant("i64")
        if r < .65:
            return f"(i64.{self.pick(*MATH)} {self.i64(d)} {self.pick(self.constant('i64'), self.i64(d))})"
        if r < .8:
            return f"(i64.extend_i32_{self.pick('s', 'u')} {self.i32(d)})"
        if r < .9:
            return f"(i64.{self.pick('load', 'load32_u', 'load32_s', 'load8_u', 'load16_s')} offset={self.pick(0, 8)} {self.address()})"
        return f"(local.tee {self.pick(4, 5)} {self.i64(d)})"

    def condition(self, depth):
        r, d = self.rng.random(), depth - 1
        if r < .25:
            return f"(i32.and {self.i32(d)} {self.constant()})"
        if r < .32:
            # A local that moves, and is compared with another one, or with itself.
            x = self.rng.randrange(4)
            moved = f"(local.tee {x} (i32.add (local.get {x}) {self.constant()}))"
            return self.pick(moved, f"(i32.{self.pick('ne', 'eq')} {moved} {self.local()})", f"(i32.{self.pick('ne', 'eq')} {self.local()} {moved})")
        if r < .45:
            return f"(i32.eqz {self.condition(d) if depth > 0 else self.i32(0)})"
        if r < .6:
            return f"(i64.{self.pick(*COMPARE)} {self.i64(d)} {self.pick(self.i64(d), self.constant('i64'))})"
        if r < .65:
            return f"(i64.eqz {self.i64(d)})"
        if r < .9:
            sides = [self.i32(d), self.pick(self.constant(), self.i32(d))]
            self.rng.shuffle(sides)
            return f"(i32.{self.pick(*COMPARE)} {sides[0]} {sides[1]})"
        return self.i32(d)

    def step(self):
        """A local plus a constant, on itself most of the time."""
        x = self.rng.randrange(4)
        y = x if self.rng.random() < .8 else self.rng.randrange(4)
        return f"(local.set {x} (i32.add (local.get {y}) {self.constant()}))"

    def statement(self, depth):
        r, d = self.rng.random(), depth - 1
        x = self.rng.randrange(4)
        if r < .14:
            return self.step() + self.step()
        if r < .24:
            return f"(local.set {x} {self.i32()})"
        if r < .29:
            return f"(local.set {self.pick(4, 5)} {self.i64()})"
        if r < .39:
            value = self.i32() if self.rng.random() < .7 else self.constant()
            return f"(i32.{self.pick('store', 'store8', 'store16')} offset={self.pick(0, 2, 64)} {self.address()} {value})"
        if r < .43:
            return f"(i64.{self.pick('store', 'store8', 'store32')} {self.address()} {self.pick(self.i64(), self.constant('i64'))})"
        if r < .48:
            # Values that wait on the stack while what they came from changes.
            return (f"(local.get {x}) (local.get {x}) (local.get {self.rng.randrange(4)}) (local.set {x} (i32.add (local.get {x}) {self.constant()}))"
                    f" (i32.{self.pick(*MATH)}) (i32.{self.pick(*MATH)}) (local.set {self.rng.randrange(4)})")
        if r < .53:
            size = self.pick(0, 16, 32, 2**32 - 16)
            how = self.pick("add", "sub")
            move = f"(i32.{how} (global.get {self.pick(0, 0, 1)}) (i32.const {size}))"
            return self.pick(f"(global.set 0 (local.tee {x} {move}))", f"(global.set {self.pick(0, 1)} {move})",
                             f"(global.set 0 (i32.{how} (local.get {x}) (i32.const {size})))", f"(local.set {x} (global.get 0)) (global.set 0 (i32.{how} (local.get {x}) (i32.const {size})))")
        if depth <= 0:
            return self.step()
        if r < .72:
            return self.loop(d)
        if r < .84:
            other = f"(else {self.body(d)})" if self.rng.random() < .5 else ""
            return f"(if {self.condition(3)} (then {self.body(d)}) {other})"
        if r < .92:
            self.labels.append(f"$b{len(self.labels)}")
            name = self.labels[-1]
            s = f"(block {name} {self.body(d)} (br_if {self.pick(*self.labels)} {self.condition(3)}) {self.body(d)})"
            self.labels.pop()
            return s
        if r < .96:
            n = len(self.labels)
            names = [f"$b{n}", f"$b{n + 1}", f"$b{n + 2}"]
            self.labels += names
            del self.labels[n + 2:]
            second = self.body(d)
            del self.labels[n + 1:]
            third = self.body(d)
            del self.labels[n:]
            return (f"(block {names[0]} (block {names[1]} (block {names[2]} (br_table {names[0]} {names[1]} {names[2]} {names[1]} {self.i32(2)}))"
                    f" {second} (br {names[0]})) {third})")
        return f"(if {self.condition(3)} (then (return {self.i32()})))"

    def loop(self, depth):
        """A loop that counts, up or down, and whose counter nothing else sets."""
        c = 6 + self.counters
        self.counters += 1
        n, by = self.rng.randrange(1, 9), self.pick(1, 1, 2, 4)
        inside = self.body(depth)
        if self.rng.random() < .4:
            inside = self.step() + inside
        up = self.rng.random() < .5
        begin = 0 if up else n * by
        r = self.rng.random()
        change = f"(i32.add (local.get {c}) (i32.const {by if up else 2**32 - by}))"
        limit = f"(i32.const {n * by if up else 0})"
        before = f"(local.set {c} (i32.const {begin}))"
        if up and r < .5:
            # The limit is in a local of its own.
            m = 6 + self.counters
            self.counters += 1
            before += f"(local.set {m} {limit})"
            limit = f"(local.get {m})"
        if not up and r < .6:
            again = f"(br_if $l{c} (local.tee {c} {change}))"
        elif r < .8:
            sides = [f"(local.tee {c} {change})", limit]
            if self.rng.random() < .4 and "local.get" in limit:
                sides.reverse()
            again = f"(br_if $l{c} (i32.ne {sides[0]} {sides[1]}))"
        else:
            again = f"(local.set {c} {change}) (br_if $l{c} (i32.ne (local.get {c}) {limit}))"
        if self.rng.random() < .3:
            again = again.replace(f"(br_if $l{c}", f"{self.step()} (br_if $l{c}", 1)
        if self.rng.random() < .4:
            before += self.step()
        return f"{before} (loop $l{c} {inside} {again})"

    def body(self, depth):
        return " ".join(self.statement(depth) for _ in range(self.rng.randrange(1, 4)))


def module(rng):
    texts = []
    for k in range(3):
        f = Function(rng, [2 * j for j in range(k)])
        body = " ".join(f.statement(3) for _ in range(rng.randrange(2, 6)))
        texts.append(f'(func (export "f{k}") (param i32 i32 i64) (result i32)'
                     f' (call $body{k} (local.get 0) (local.get 1) (i32.const 5) (i32.const 77) (local.get 2) (i64.const 9)))\n'
                     f"(func $body{k} (param i32 i32 i32 i32 i64 i64) (result i32) (local {'i32 ' * f.counters}) {body} {f.i32()})")
    text = "\n".join(texts)
    return ("(module (memory 2 2) (global (export \"g0\") (mut i32) (i32.const 65536)) (global (export \"g1\") (mut i32) (i32.const 7))\n" + text + """
(func (export "hash") (result i32) (local i32 i32) (loop $l
  (local.set 0 (i32.add (i32.mul (local.get 0) (i32.const 31)) (i32.load (local.get 1))))
  (br_if $l (i32.ne (local.tee 1 (i32.add (local.get 1) (i32.const 4))) (i32.const 131072)))) (local.get 0))
(data (i32.const 0) "\\01\\02\\03\\04\\ff\\fe\\fd\\80\\00\\7f\\80\\81"))""")


def main():
    runner, count = sys.argv[1], int(sys.argv[2])
    rng = random.Random(int(sys.argv[3]) if len(sys.argv) > 3 else 1)
    agree = disagree = calls_made = trapped = 0
    for n in range(count):
        text = module(rng)
        code = wasmtime.wat2wasm(text)
        arguments = [[(0x7f, rng.choice(CONSTANTS)), (0x7f, rng.getrandbits(32)), (0x7e, rng.getrandbits(64))] for _ in range(3)]
        want, calls = wasmtime_run(code, arguments)
        r = subprocess.run([runner], input=w.job(code, calls, echo=False, cap=65536), capture_output=True, timeout=600)
        got = [normal(l) for l in r.stdout.decode(errors="replace").splitlines()] if r.returncode == 0 else [f"runner exited with {r.returncode}"]
        want = [normal(l) for l in want]
        calls_made += len(calls)
        trapped += sum(l.startswith("trap") for l in want)
        if got == want:
            agree += 1
            continue
        disagree += 1
        path = f"/tmp/disagree-idioms-{n}.wat"
        open(path, "w").write(text)
        a, b = next(((a, b) for a, b in zip(want + [""] * 99, got + [""] * 99) if a != b), ("", ""))
        print(f"module {n} disagrees ({path}):\n  wasmtime {a!r}\n  wasm-run {b!r}")
    print(f"agree {agree}, disagree {disagree}, calls {calls_made}, of which {trapped} trapped")
    return 1 if disagree else 0


if __name__ == "__main__":
    sys.exit(main())
