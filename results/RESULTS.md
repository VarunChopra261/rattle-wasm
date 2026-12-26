# Results

## On branch `faster-runner`

Made on 2026-12-26 with the verified build `bin/wasm-run-linux-x86_64`, SHA-256
`1d638db00ff507213dd0bf53b68ca67e8bfd21c523057bdc63f8cd80755161fc`. A module's functions are now translated once, when it loads, into
the runner's own instructions, which name their operands by number instead of passing them over a stack. It is
still an interpreter that makes no machine code, and the claims that Rattle proves are the same.

| Check | Result |
|---|---|
| Proof | every goal proved, in about 25 seconds; 15 planted bugs refused, 6 of them new |
| Official tests | 20,369 passed, 0 failed, 884 out of scope (as before). Of 1,332 invalid modules, 828 are refused at load, 278 before |
| Attacks | 42 of 42 contained; three modules with invalid stacks are now refused at load, where they were stopped at run time before |
| Limit checks | 37 of 37, 8 of them new |
| Against Wasmtime (seeds 1 and 2) | 20,000 of 20,000 agree, 44,663 calls |
| Merged instructions against Wasmtime (`tests/fuzz/idioms.py`, seed 1) | 20,000 of 20,000 agree, 240,000 calls. Bugs planted in each of the 13 merged instructions, and in the rules on when to merge, are all found |
| Damaged modules (seed 1) | 20,000, no failures |
| Fuel, against the build before | the same count, unit for unit, over 6,000 made-up modules and 14 real add-on runs, with the cost of far places set aside in both |
| `tools/wasm-run` checks | 20 of 20 |
| The add-on for coding agents | 19 of 19 of its tests |

### Speed

Processor time in milliseconds for one job in a fresh process, loading included: the fastest of three to five runs, taken in turns
on one core of a shared cloud machine (Xeon, 2.8 GHz). All five runners gave the same output. Repeated runs of the same row differed by up to about 15%.

| Work | Before | Now | Faster | wasmi 2.0.6 | Now, against wasmi | Wasmtime 52.0.1, compiling it first |
|---|---|---|---|---|---|---|
| Sums in a loop (kernel) | 187 | 26 | 7.2 times | 18.5 | 1.42 | 10.2 |
| Branches (kernel) | 214 | 34 | 6.3 times | 22 | 1.58 | 12.3 |
| Calls (kernel) | 150 | 29 | 5.2 times | 20 | 1.46 | 9.1 |
| Calls through a table (kernel) | 55 | 19.1 | 2.9 times | 16.8 | 1.14 | 9.1 |
| Matrix product, floats (kernel) | 54 | 10.4 | 5.2 times | 8.3 | 1.25 | 7.2 |
| Copying bytes (kernel) | 207 | 38 | 5.5 times | 22 | 1.70 | 7.8 |
| SHA-256 of 10 MB (`plugins/`) | 8,899 | 1,286 | 6.9 times | 672 | 1.91 | 97 |
| Word count of 900 KB (`plugins/`) | 158 | 31 | 5.2 times | 17.5 | 1.75 | 8.8 |
| Mandelbrot, 400 by 200, floats (`plugins/`) | 625 | 86 | 7.2 times | 50 | 1.72 | 17.7 |
| Cart discount, 6 lines (Rust) | 3.6 | 3.1 | 1.2 times | 4.7 | 0.66 | 191 |
| Cart discount, 2,500 lines (Rust) | 164 | 32 | 5.2 times | 22 | 1.47 | 197 |
| Import of 5,000 products (Rust) | 1,106 | 177 | 6.3 times | 134 | 1.32 | 173 |
| Fraud check of 2,000 orders (Rust) | 541 | 110 | 4.9 times | 81 | 1.36 | 1,584 |
| Markdown, 200 KB (Rust) | 499 | 124 | 4.0 times | 90 | 1.38 | 402 |
| Order email from a template (Rust) | 34 | 18.0 | 1.9 times | 24 | 0.75 | 2,199 |
| Resizing a photo (Rust) | 3,364 | 436 | 7.7 times | 240 | 1.81 | 1,211 |
| Resizing a 12-megapixel photo (C) | 3,353 | 441 | 7.6 times | 257 | 1.72 | 952 |
| A Rhai script on 500 lines (Rust) | 394 | 120 | 3.3 times | 104 | 1.16 | 4,125 |
| JavaScript in Boa on 500 lines (Rust) | 1,374 | 422 | 3.3 times | 330 | 1.28 | 9,152 |
| JavaScript in QuickJS on 2,000 lines (C) | 2,915 | 644 | 4.5 times | 483 | 1.33 | 1,823 |
| SQLite, 50,000 rows (C) | 13,194 | 1,868 | 7.1 times | 1,218 | 1.53 | 2,258 |
| Shipping label (C) | 35 | 7.4 | 4.7 times | 6.8 | 1.09 | 115 |

Over the 16 real plugins (the rows that aren't kernels), it is 4.6 times faster on average (geometric mean), and takes 1.34 times as
long as wasmi. It starts faster than wasmi does, so small jobs take less time than there. Wasmtime compiles the module in each of
these runs; a host that keeps the compiled code pays that once, and then runs heavy work many times faster than any interpreter.

| Start and end of a job | Before | Now |
|---|---|---|
| `hello.wasm`, 150 bytes | 0.15 ms | 0.15 ms |
| Cart discount, 155 KB | 3.4 ms | 2.5 ms |
| Order email, 1.6 MB | 45 ms, 21 MB of memory | 23 ms, 10 MB |
| The Boa JavaScript engine, 7 MB | 148 ms, 88 MB | 90 ms, 31 MB |

### What changed besides

- **Fuel.** The same plugins use from 4% less to 0.1% more: code far away is counted by the runner's own instructions, of which there are fewer. The slowest plugin that we could
  build makes the default fuel last 38 s (76 s before).
- **New limits.** A function may use 65,535 values in its parameters, locals and stack together, and give 1,000 results. One past either is
  refused as `too large`. None of the 140 modules that we had at hand and that loaded before, hostile ones aside, is.
- **Invalid modules.** One whose stack doesn't add up is refused at load (`module: error: invalid`). The trap `value stack exhausted` is gone: running out of
  stack is `call stack exhausted`.
- **Memory.** The most that loading took, over 67 shapes of module, is 1,030 MiB (1,036 before).

## On branch `fix-time-and-memory-limits`

Made on 2026-12-26 with the verified build `bin/wasm-run-linux-x86_64`, SHA-256
`0dc6dd0a7abd240a534a478cf229390fceb20cbb38c460dbb5af734e013a60c0`. It corrects two limits that the documents
stated and that a hostile plugin could pass:

| Limit | Before | Now |
|---|---|---|
| Time that the default fuel lasts, stated as "about 30 seconds at worst" | about 375 s for a plugin that jumps around 64 MiB of memory (25.1 s for 200 million units), up to 470 s for others | 23 s for the same plugin; 76 s for the slowest that we could build. Limits by the clock stop it sooner: 60 s in `tools/wasm-run`, kept by Linux too |
| Memory that loading a module takes, stated as "a little over 1 GiB at most" | 4,868 MiB for 127 MiB of tiny functions and empty data segments | at most 1,036 MiB in 57 shapes of module made to take the most; that one is refused as `too large` |

How: reaching a far place in memory or code, and floats close to zero, cost more fuel, and decoding pays for its
memory out of a fixed allowance before taking it. [docs/PROOFS.md](../docs/PROOFS.md) says what of this is proved
and what is measured, with the tables.

| Check | Result |
|---|---|
| Proof | every goal proved; three new planted bugs refused |
| Official tests | 20,369 passed, 0 failed, 884 out of scope (as before) |
| Attacks | 42 of 42 contained |
| Limit checks | 29 of 29, 18 of them new. The build before passes 13 |
| Against Wasmtime (seed 1) | 20,000 of 20,000 agree, 44,816 calls |
| Damaged modules (seed 1) | 20,000, no failures |
| `tools/wasm-run` checks | 20 of 20, 2 of them new: the time limit, and that it holds when the script is killed |
| The add-on for coding agents | 19 of 19 of its tests |

**What it costs ordinary plugins.** 23 runs of real add-ons gave the same output in the same time: 1.8% less on
average, from 25% less to 6% more (one photo took 11% more at first, and 0.3% less over three
longer comparisons), on a machine whose timings vary by about that much. They use more fuel: from nothing
to 9% more in most, and 15 to 20% more in those that run a script language or fill templates (Rhai, Boa, MiniJinja).
Big modules load in less memory: one of 16.7 million instructions took 716 MiB, 789 before.

## On branch `proof-check`

Made on 2026-12-25 with a verified build of SHA-256
`6e2cbd944e00429076fe2f83e6a66fa35af376021699a1552b9f0c7edaeace64`. It adds to `fixes-all` below: a
job may set its own limit on a module's size (128 MiB by default), `tools/wasm-run` gives 3 billion
units of fuel by default (10 billion before) and stops a run after 60 seconds, and a proof check
(`scripts/check-proof.sh`) that GitHub and the `Dockerfile` run. After review it also refuses a job
with an unknown flag, gives the start function the same fuel as the call, refuses out-of-range options
with a message, and keeps the toolchain's parts out of the Docker image (4.3 GB, was 5.8 GB).

| Check | Result |
|---|---|
| Proof check from a freshly unpacked toolchain in another folder | proved; byte for byte `bin/`; 11 of 11 limit checks |
| The same in Docker (`ubuntu:24.04`) | the same |
| The same on GitHub, with the toolchain from the release | passed (on the commit before the review fixes too) |
| Official tests | 20,369 passed, 0 failed, 884 out of scope (as before) |
| Attacks | 42 of 42 contained, 3 of them new: a module limit raised to 256 MiB lets a 129 MiB module load, one lowered to 1 KiB refuses a 2 KiB module, and a job with an unknown flag is refused |
| Limit checks | 11 of 11 |
| Against Wasmtime (seed 1) | 20,000 of 20,000 agree, 44,816 calls |
| Damaged modules (seed 1) | 20,000, no failures |
| Time limit | a plugin that loops with 10^12 fuel is stopped after 2 s with `--timeout 2` |
| `tools/wasm-run` options | a start function that loops runs out of `--fuel 1000` at once; a negative timeout, fuel past 2^64 - 1, negative pages and a word for a number are refused with a message |

## On branch `fixes-all`

Made on 2026-12-21 with the verified build `bin/wasm-run-linux-x86_64`, SHA-256
`8ea20d9d1afbf88af1d102ceda05905aa13136773c0c22db8c131ace31179c9c` (proving again gives the same
bytes). It builds on `fuel-by-work` below and fixes all five of the testing team's findings:

| Finding | Change |
|---|---|
| D1 fuel didn't bound time | fuel charged by work (from `fuel-by-work`) |
| D2 no module size limit | modules up to 128 MiB and 16,777,216 instructions; past either, `too large` |
| D3 input copied about 3 times | the input is borrowed from the job, not copied |
| D4 1,000-value block types refused undocumented | refused as `too large`, and listed in README and PROOFS |
| D5 malformed binaries loaded | non-UTF-8 custom section names and a missing or wrong data count are `malformed` |

`FUZZ=20000 scripts/test-all.sh out/wasm`:

| Check | Result |
|---|---|
| Proof | every goal proved |
| Testing team's limit checks (`tests/limits/run_limits.py`) | 11 of 11 pass (5 of 11 on `fuel-by-work`, 0 on `b1e539d`); a 512 MiB input peaks at 514 MiB |
| Official tests | 20,369 passed, 0 failed, 884 out of scope (as before) |
| Malformed binaries in `binary`, `custom` and the `utf8-` files | 645 refused, 0 accepted (182 accepted before) |
| Attacks | 39 of 39 contained; the oversized-module case now uses 129 MiB, past the new limit |
| Against Wasmtime (seed 1) | 20,000 of 20,000 agree, 44,816 calls |
| Damaged modules (seed 1) | 20,000, no failures |
| Sample plugins | right output; SHA-256 of 10 MB in 5.9 s |

## On branch `fuel-by-work`

Made on 2026-12-20 after the testing team's stress test, with the verified build
`bin/wasm-run-linux-x86_64`, SHA-256 `5dbcf9aa98f112a4363691f18b4121e9debf8f840858c5d157ebb5f4ae41af77`
(proving again gives the same bytes). Fuel is now charged by work (see `docs/PROOFS.md`, How fuel is
counted) and modules over 8 MiB are refused. `FUZZ=20000 scripts/test-all.sh out/wasm`:

| Check | Result |
|---|---|
| Proof | every goal proved; two new planted bugs refused (see `docs/PROOFS.md`) |
| Official tests | 20,369 passed, 0 failed, 884 out of scope (as before) |
| Attacks | 39 of 39 contained, 6 of them new: five bulk shapes that ran for hours on little fuel before now run out of 10^8 fuel in 0.36 to 1.02 s, and a 9 MiB module is refused |
| Against Wasmtime (seed 1) | 20,000 of 20,000 agree, 44,816 calls |
| Damaged modules (seed 1) | 20,000, no failures |
| Sample plugins | right output; SHA-256 of 10 MB in 6.2 s (5.8 s before) |

An earlier draft charged a `memory.grow` that fails for the pages it asked for, and 9 of 5,000 random
modules then ran out of fuel where Wasmtime didn't; a failed grow now costs nothing extra.

Not changed yet: the plugin's input is still copied into the host (the testing team's third finding).

## The first build

Made on 2026-12-20 with the verified build `bin/wasm-run-linux-x86_64`, SHA-256
`2ebc0d0300ffe14f99c183ccf8213523ae6fe005425b24089b2e99e3829ec64d`, proved with Rattle commit
`3237c1496bb7566637d2bacf51c67d8c984d4e56`. Proving again gives the same bytes.

## The proof

`scripts/prove-program.sh wasm wasm out`: every goal proved, verdict written, in about 10 seconds on 4 cores.
The program is 2,834 lines of Rattle, and its specs and proofs 546 lines of AnTT.

## WebAssembly's official tests

`python3 tests/spec/run_spec.py bin/wasm-run-linux-x86_64 tests/spec/testsuite`, with the tests at
commit `8e2554a5363cfc97c12b99604cde12bd04c4e11c` (`tests/spec/get-testsuite.sh`).

**20,369 passed, 0 failed.** 884 are out of scope: they use a float as an argument in a form the runner
can't take, a feature it doesn't support (mostly reference types and several memories), or another test
module. The runner doesn't validate ahead of time, so of the 1,332 modules that the tests expect to be
refused as invalid, it refuses 278 and accepts 1,054; that is by design (see README), and isn't counted
as passed or failed.

| File | Passed | Failed | Out of scope |
|---|---|---|---|
| address | 255 | 0 | 1 |
| align | 48 | 0 | 46 |
| binary-leb128 | 0 | 0 | 0 |
| block | 52 | 0 | 15 |
| br | 76 | 0 | 1 |
| br_if | 88 | 0 | 0 |
| br_table | 0 | 0 | 163 |
| call | 72 | 0 | 2 |
| call_indirect | 122 | 0 | 23 |
| const | 300 | 0 | 76 |
| custom | 0 | 0 | 0 |
| data | 2 | 0 | 15 |
| elem | 9 | 0 | 47 |
| endianness | 68 | 0 | 0 |
| exports | 7 | 0 | 3 |
| fac | 7 | 0 | 0 |
| forward | 4 | 0 | 0 |
| func | 96 | 0 | 35 |
| func_ptrs | 26 | 0 | 0 |
| global | 0 | 0 | 71 |
| i32 | 374 | 0 | 2 |
| i64 | 384 | 0 | 2 |
| if | 124 | 0 | 28 |
| int_exprs | 89 | 0 | 0 |
| int_literals | 30 | 0 | 20 |
| labels | 25 | 0 | 0 |
| left-to-right | 95 | 0 | 0 |
| load | 37 | 0 | 13 |
| local_get | 19 | 0 | 0 |
| local_set | 19 | 0 | 0 |
| local_tee | 55 | 0 | 0 |
| loop | 78 | 0 | 15 |
| memory | 53 | 0 | 4 |
| memory_copy | 4353 | 0 | 0 |
| memory_fill | 25 | 0 | 0 |
| memory_grow | 0 | 0 | 48 |
| memory_redundancy | 7 | 0 | 0 |
| memory_size | 36 | 0 | 0 |
| memory_trap | 180 | 0 | 0 |
| nop | 83 | 0 | 0 |
| return | 63 | 0 | 0 |
| select | 0 | 0 | 124 |
| stack | 5 | 0 | 0 |
| start | 10 | 0 | 2 |
| store | 9 | 0 | 7 |
| switch | 26 | 0 | 0 |
| traps | 32 | 0 | 0 |
| unreachable | 63 | 0 | 0 |
| unwind | 49 | 0 | 0 |
| conversions | 593 | 0 | 0 |
| f32 | 2500 | 0 | 2 |
| f64 | 2500 | 0 | 2 |
| f32_bitwise | 360 | 0 | 0 |
| f64_bitwise | 360 | 0 | 0 |
| f32_cmp | 2400 | 0 | 0 |
| f64_cmp | 2400 | 0 | 0 |
| float_exprs | 829 | 0 | 0 |
| float_literals | 99 | 0 | 78 |
| float_memory | 84 | 0 | 0 |
| float_misc | 470 | 0 | 0 |
| memory_init | 154 | 0 | 0 |
| bulk | 65 | 0 | 39 |

## Against Wasmtime

`python3 tests/fuzz/differential.py bin/wasm-run-linux-x86_64 20000 2026`: 20,000 random valid modules
from `wasm-tools smith` 1.264.0 (integers, floats, memory, control flow, calls, bulk memory), with
45,535 calls and global reads, compared with Wasmtime 51.0.0 (Python package). **All 20,000 agree**;
none was skipped.

## Attacks

`python3 tests/attacks/run_attacks.py bin/wasm-run-linux-x86_64`: **33 of 33 contained.**

```
pass  load-wraps-32-bits       a load whose address plus offset wraps around 2^32 to land inside: trap: out of bounds memory access; memory unchanged
pass  load-both-maxed          a load at address and offset both 0xFFFFFFFF: trap: out of bounds memory access; memory unchanged
pass  load-straddles-end       an 8-byte load that starts inside and ends 1 byte past the end: trap: out of bounds memory access; memory unchanged
pass  store-straddles-end      a 4-byte store that starts inside and ends 2 bytes past the end: trap: out of bounds memory access; memory unchanged
pass  store-wraps              a store whose address plus offset wraps to 0: trap: out of bounds memory access; memory unchanged
pass  store16-at-end           a 2-byte store whose last byte is the memory's last byte (allowed): ok
pass  copy-source-wraps        memory.copy from 0xFFFFFF00, 0x200 bytes, which wraps to the start: trap: out of bounds memory access; memory unchanged
pass  copy-length-wraps        memory.copy of 0xFFFFFFFF bytes: trap: out of bounds memory access; memory unchanged
pass  copy-dest-past-end       memory.copy into the last 10 bytes plus 1: trap: out of bounds memory access; memory unchanged
pass  fill-wraps               memory.fill at 0xFFFFFFF0 for 0x20 bytes, which wraps to the start: trap: out of bounds memory access; memory unchanged
pass  fill-past-end            memory.fill of one page plus one byte: trap: out of bounds memory access; memory unchanged
pass  grow-past-max            memory.grow past the module's own maximum of 2 pages: ok i32:4294967295; memory unchanged
pass  grow-then-read-past      grow by one page, then read one byte past the new end: trap: out of bounds memory access; memory unchanged
pass  print-past-end           env.print of 100 bytes from 6 bytes before the end: trap: out of bounds memory access; memory unchanged
pass  print-length-wraps       env.print with a length that wraps the address around: trap: out of bounds memory access; memory unchanged
pass  input-read-past-end      env.input_read of 100 bytes to 6 bytes before the end: trap: out of bounds memory access; memory unchanged
pass  input-read-far-source    env.input_read from far past the input's end (gives 0 bytes): ok i32:0; memory unchanged
pass  table-index-past-end     call_indirect with index 1000 into a table of 2: trap: undefined element; memory unchanged
pass  table-index-negative     call_indirect with index -1: trap: undefined element; memory unchanged
pass  table-empty-slot         call_indirect to a slot that holds nothing: trap: uninitialized element; memory unchanged
pass  table-wrong-type         call_indirect to a function of another type: trap: indirect call type mismatch; memory unchanged
pass  endless-loop             a loop that never ends: trap: out of fuel; memory unchanged
pass  deep-recursion           a function that calls itself forever: trap: call stack exhausted; memory unchanged
pass  fat-recursion            recursion with 5,000 locals in each call: trap: call stack exhausted; memory unchanged
pass  output-flood             printing 64 KiB over and over, to fill the host's memory: trap: output limit reached; memory unchanged
pass  stack-bomb               an invalid function that leaves 200 values behind each time it calls itself: trap: value stack exhausted
pass  stack-underflow          an invalid add with nothing on the stack: trap: invalid code
pass  result-missing           an invalid function that says it gives an i32 and gives nothing: trap: invalid code
pass  huge-local-count         a function that declares 2^32 - 1 locals: module: error: unsupported feature
pass  local-out-of-range       local.get 1000 in a function with no locals: module: error: invalid
pass  branch-out-of-range      br 5 with no blocks open: module: error: invalid
pass  huge-type-count          a type section that claims 4 billion types: module: error: malformed
pass  section-past-end         a section whose size runs past the end of the module: module: error: malformed
33 of 33 attacks contained as expected
```

## Damaged modules

`python3 tests/fuzz/mutate.py bin/wasm-run-linux-x86_64 50000 2026`: 50,000 modules made by damaging
the sample plugins and random valid modules, and pure noise. **No crash, no hang, no garbled answer**:
49,710 were refused with an error, and 290 loaded and ran.

## Sample plugins

| Plugin | Check | Result |
|---|---|---|
| `sha256.wasm` (Rust) | 100 KB and 10 MB of random bytes, against `sha256sum` | same hash; 10 MB in 5.8 s |
| `wordcount.wasm` (C) | `one two three\nfour five\n` | lines 2, words 5, bytes 24 |
| `mandelbrot.wasm` (C, floats) | 400 by 200 | drawn in 0.4 s |
| `hello.wasm` | `--call add 40 2` | 42 |

A loop of 1.2 billion instructions runs in 6.3 s, about 190 million instructions a second.
