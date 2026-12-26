# rattle-wasm

A WebAssembly plugin runner written in [Rattle](https://github.com/anthropics/rattle), Anthropic's
Rust-like language with proofs. Rattle checks a proof that a plugin can't read or write any memory
but its own, whatever the plugin's bytes are.

> This project is complete, and no new features are planned. If you're using it,
> [open an issue](https://github.com/VarunChopra261/rattle-wasm/issues) and tell us what for. Bug reports are
> welcome. For busy production apps, consider [Wasmtime](https://github.com/bytecodealliance/wasmtime).

```console
$ printf 'hello\n' | tools/wasm-run plugins/sha256.wasm
5891b5b522d5df086d0ff0b110fbd9d21bb4fc7163af34d08286a2e846f6be03
$ tools/wasm-run plugins/hello.wasm --call add 40 2 < /dev/null
=> i32:42
```

## What is guaranteed

Rattle refuses to build the program unless every one of these is proved:

- **A plugin stays in its own memory.** Its linear memory is held by one type, `Memory`, and every
  read, write, fill and copy goes through it. Each says exactly which bytes it reads or changes, and
  an access that doesn't fit whole changes nothing. Addresses are added up as whole numbers, so
  `address + offset` can't wrap around and land somewhere else.
- **A plugin can't reach the world.** The program's own system calls are reads of standard input and
  writes of standard output, and nothing else: no files, no network, no processes.
- **The host can't be crashed.** It never panics and has no undefined behaviour (no buffer overflow,
  no use after free), for any plugin, valid or not.
- **Every call ends.** A call runs at most the number of instructions you give it, then stops. The
  interpreter never recurses on the host's own stack, so a deep plugin can't overflow it.
- **A plugin can't change its code, its table or the host's input.**

[docs/PROOFS.md](docs/PROOFS.md) states each claim exactly, says where it is in the code, and lists
what is only tested.

## Try it

You need Linux on x86-64 and Python 3. `bin/wasm-run-linux-x86_64` is the verified build.

```sh
tools/wasm-run PLUGIN.wasm [--call NAME] [ARG ...] [--fuel N] [--pages N] [--timeout SECONDS] [--max-module-mib N] < input
```

The plugin's input comes from standard input. `--call` names the exported function (default `run`),
each `ARG` is a number or `TYPE:VALUE` (`i64:5`, `f64:2.5`), and `--pages` limits memory in 64 KiB pages
(default 4096, 256 MiB). `--max-module-mib` changes the runner's limit on a module's size (default 128).

Two options limit how long a plugin runs:

- **`--fuel` limits its work** (default 3 billion units). An instruction costs one unit, and more when it moves
  many bytes or reaches a far part of memory or code ([how it is counted](docs/PROOFS.md#how-fuel-is-counted)).
  The runner itself keeps this limit, and Rattle proves that every call ends within it. It isn't a clock:
  the default lasts 2 to 6 seconds in ordinary plugins on the machine that wrote this, and about 40 seconds
  in the slowest plugin that we could build. The module's start function gets the same fuel as the call.
- **`--timeout` limits its time** (default 60 seconds, 0 for none). The Python script and Linux keep this limit,
  outside what is proved. The runner writes its output only when the job ends, so a run that is stopped
  prints nothing else.

If you start the runner without this script, set a limit on time yourself, such as `ulimit -t`.
Loading a module takes at most about 1 GiB of memory, whatever is in it
([measured](docs/PROOFS.md#the-memory-that-loading-takes)); a lower `--max-module-mib` lowers that.

A plugin may import these functions from `env`:

| Import | What it does |
|---|---|
| `print(ptr: i32, len: i32)` | Writes `len` bytes of the plugin's memory to the output |
| `print_i32(v: i32)`, `print_i64(v: i64)` | Writes a number and a newline |
| `input_len() -> i32` | The input's length |
| `input_read(dst: i32, from: i32, len: i32) -> i32` | Copies up to `len` bytes of input, from byte `from`, into memory at `dst` |

`plugins/` has four samples: `hello.wat`, `wordcount.c`, `sha256.rs` and `mandelbrot.c` (floats), with
`build.sh` to rebuild them.

## How fast it is

It is an interpreter: it makes no machine code. On heavy work, it takes 1.1 to 1.9 times as long as
[wasmi](https://github.com/wasmi-labs/wasmi) 2.0.6, a widely used interpreter, and up to 13 times as long as Wasmtime 52,
which compiles a plugin to machine code. A small plugin starts and ends in 0.2 ms, and one of 1.6 MB in about 20 ms.
[results/RESULTS.md](results/RESULTS.md) has the figures. They are measured, not proved.

## Use it from a coding agent

[agent-plugin/](agent-plugin/README.md) is an add-on that lets Claude Code, Codex, Grok Build
(formerly Cursor) and other coding agents run, inspect and write plugins in this sandbox. In Claude Code:

```sh
claude plugin marketplace add VarunChopra261/rattle-wasm
claude plugin install rattle-wasm@rattle-wasm
```

In Codex:

```sh
codex plugin marketplace add VarunChopra261/rattle-wasm
codex plugin add rattle-wasm@rattle-wasm
```

In Grok Build's terminal:

```sh
grok plugin install VarunChopra261/rattle-wasm#agent-plugin --trust
```

[Its README](agent-plugin/README.md) covers other agents, Mac and Windows. The add-on's script is outside
the proof: [its security notes](agent-plugin/docs/SECURITY.md) say what that leaves to trust.

## What it supports

WebAssembly 1.0 and most of 2.0: integer and float instructions (with NaNs as the spec allows), blocks
that take and give several values, one memory of up to 4 GiB with `memory.copy`, `memory.fill`,
`memory.init` and `data.drop`, one table of functions with `call_indirect`, sign extension and
saturating float-to-int conversions.

Not supported: reference types (`externref`, `ref.*`, `table.*`), several memories or tables, SIMD,
threads, exceptions, tail calls, 64-bit memories, and imports from other modules. A module that uses
them is refused with `unsupported feature`. When it loads a module, the runner checks that every
function's stack adds up, wherever its code can be reached, and refuses it as `invalid` if not. It doesn't check that types match: a module that mixes up,
say, floats and integers may load, and misbehaves inside its box.

Limits: modules up to 128 MiB (the host may set another limit) with up to 16,777,216 instructions in all, up to 50,000 locals per
function and 65,535 values in its parameters, locals and stack together, and functions and blocks that give up to 1,000
values each. What a module's parts need once loaded is
limited too, so one made of tens of millions of tiny parts is refused. A module past any of these is refused
with `too large` or `unsupported feature`. The full list, with the run-time limits, is in
[docs/PROOFS.md](docs/PROOFS.md).

## Tests

| Test | Result |
|---|---|
| WebAssembly's official tests, for the supported features | 20,369 pass, 0 fail |
| Random valid modules, compared with Wasmtime | 20,000 modules, all agree |
| Functions full of the sequences that the runner merges, compared with Wasmtime | 20,000 modules, all agree |
| Attack plugins that try to get out | 42 of 42 contained |
| Limit checks (time, fuel, sizes, loading memory, malformed binaries, input memory) | 37 of 37 pass |
| What the `wasm-run` command makes of plugins' output, fake results included, and its time limit | 20 of 20 pass |
| Damaged and random modules | 20,000 (50,000 on the first build), no crash or hang |

[results/RESULTS.md](results/RESULTS.md) has the numbers and how to rerun each.

The proof check (`scripts/check-proof.sh`) proves the runner again, checks that the result is byte for
byte `bin/wasm-run-linux-x86_64` (SHA-256 in `bin/SHA256SUMS`), and runs the limit checks. GitHub runs
it on every pull request and push to main (`.github/workflows/proof.yml`), and the `Dockerfile` runs it
anywhere; both need the built Rattle toolchain described in [toolchain/README.md](toolchain/README.md).

## Build it

[docs/BUILDING.md](docs/BUILDING.md) explains how to prove and build it from source, and
[docs/TESTING.md](docs/TESTING.md) how to test and stress it.

## License

Apache License 2.0. Copyright 2026 Varun Chopra. Some files are adapted from Rattle; see `NOTICE`.
