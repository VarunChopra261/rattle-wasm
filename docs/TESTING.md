# Testing and stress testing

Everything here runs the verified build in `bin/` unless you name another runner.

## Setting up

```sh
cargo install wasm-tools        # makes test modules, turns .wast files into .wasm, prints modules
pip install wasmtime            # the reference runtime for differential tests
tests/spec/get-testsuite.sh     # WebAssembly's official tests, at a pinned commit
```

To rebuild the sample plugins you also need clang (with its `wasm32` target) and
`rustup target add wasm32-unknown-unknown`.

## The tests

| Command | What it checks |
|---|---|
| `scripts/test-all.sh` | All of the below, briefly (`FUZZ=N` sets how many fuzz cases) |
| `python3 tests/spec/run_spec.py RUNNER tests/spec/testsuite [NAME ...] [--show] [--why]` | The official tests. `--show` prints failures, `--why` says why a module is out of scope |
| `python3 tests/attacks/run_attacks.py RUNNER` | 42 attacks that try to get out of their memory or wear the host down; each must be contained, and the memory must be unchanged after a trap |
| `python3 tests/limits/run_limits.py RUNNER` | That fuel bounds time (bulk work, far places, slow floats), that loading stays within its memory, sizes, and malformed binaries. Needs about 2 GiB of free memory |
| `python3 tests/wrapper/run_wrapper.py [RUNNER]` | That `tools/wasm-run` passes on a plugin's output byte for byte, final newline or not, and doesn't take a fake result in it for the runner's own status, and that its time limit holds, even when the script is killed |
| `python3 tests/fuzz/differential.py RUNNER COUNT [SEED]` | Random valid modules, compared with Wasmtime call by call. Disagreements are saved as `/tmp/disagree-N.wasm` |
| `python3 tests/fuzz/idioms.py RUNNER COUNT [SEED]` | Made-up functions full of the sequences that the runner merges into one instruction, and of jumps and changes between their parts, compared with Wasmtime. Disagreements are saved as `/tmp/disagree-idioms-N.wat` |
| `python3 tests/fuzz/mutate.py RUNNER COUNT [SEED]` | Damaged modules and noise; any crash or hang is saved as `/tmp/mutant-N.wasm` |

## Stress testing

A failure worth reporting is any of these: the runner exits with a status other than 0, prints
nothing, hangs past its fuel, crashes, writes a byte outside a plugin's memory, or disagrees with
Wasmtime on a valid module in the supported subset. A trap with a sensible message is success.

Ideas that go further than the suites above:

- Long fuzz campaigns with new seeds: `differential.py`, `idioms.py` and `mutate.py` with COUNT in the millions.
- Big modules: tens of thousands of functions, deeply nested blocks, huge `br_table`s, data segments
  near the memory's size, many element segments.
- Long runs: plugins that run billions of instructions, with `--fuel` near its maximum.
- Memory at its limits: `--pages 65536` (4 GiB), growing a page at a time to the end, copies and fills
  that end exactly at the last byte.
- Host functions with hostile arguments: lengths and addresses near 2^32, inputs of hundreds of MiB.
- Real compilers' output: C, Rust, Zig or AssemblyScript programs built for `wasm32` without WASI.
- Many runs in parallel, to look for anything that depends on timing.

What the runner deliberately refuses (with `module: error: unsupported feature`) isn't a bug; README
lists those features.
