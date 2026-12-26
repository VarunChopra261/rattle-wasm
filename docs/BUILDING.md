# Building and proving

## The toolchain

You need Linux on x86-64 and a built Rattle compiler with its proved standard library, from Rattle
commit `3237c1496bb7566637d2bacf51c67d8c984d4e56`. Rattle's own build uses Bazel; the scripts in
`scripts/` run the same steps with the `rattle` command line. `TOOLCHAIN` names a folder that holds the
compiler as `bin/rattle`, Rattle's source tree as `src/rattle`, and the `logic/` and `rlib/` that
Rattle's bootstrap and the library's proofs make. (rattle-markdown's `docs/BUILDING.md` shows how to
make one: about 5 hours on 4 cores, once.)

```sh
export TOOLCHAIN=/path/to/rattle-toolchain
scripts/prove-program.sh wasm wasm out      # proves everything; writes the verified executable out/wasm (seconds)
scripts/theorem-only.sh wasm wasm out --trial   # lists any goal that isn't proved yet
scripts/build-unproved.sh wasm wasm out/wasm-dev   # a quick build that checks no proofs
```

`bin/wasm-run-linux-x86_64` is `out/wasm` from such a build. The build is reproducible: proving again
gives the same bytes (SHA-256 in `results/RESULTS.md`).

## The proof check

`scripts/check-proof.sh` proves again, compares the verified executable with `bin/` and runs the limit
checks. `scripts/get-toolchain.sh PARTS_DIR DEST` unpacks the built toolchain from its two parts after
checking their SHA-256 (`toolchain/README.md`). The `Dockerfile` does both in a clean Ubuntu 24.04:

```sh
cp /path/to/rattle-toolchain.tar.gz.part-0* toolchain/
docker build -t rattle-wasm-check . && docker run --rm rattle-wasm-check
```

`.github/workflows/proof.yml` runs the same check on GitHub, with the parts taken from the repository's
release `rattle-toolchain-3237c14`.

## Layout

| Path | What it holds |
|---|---|
| `wasm/src/memory.rt` | `Memory`, the only holder of a plugin's bytes, with the sandbox's contracts |
| `wasm/src/module.rt`, `reader.rt` | Decoding a module |
| `wasm/src/ops.rt` | The runner's own instructions, 16 bytes each, which name their operands by number |
| `wasm/src/compile.rt` | Translating a function into those, once, when the module loads |
| `wasm/src/exec.rt` | The interpreter, and building an instance |
| `wasm/src/float.rt` | Float arithmetic |
| `wasm/src/host.rt` | The functions a plugin may import |
| `wasm/src/job.rt` | Reading a job (module, input, calls) and writing the results |
| `wasm/src/main.rt`, `cli.rt` | `main` and its contract; standard input and output |
| `wasm/specs/` | `Sandbox.antt` (what a write leaves alone), `Filter.antt` (the claim about system calls) |
| `wasm/proofs/` | The proofs, the loops' invariants and measures, and `Guarantee.antt`, which pins the verdict's claim |
| `tools/wasm-run`, `tools/wasmjob.py` | The command, and the job format in Python |
| `plugins/` | Sample plugins and `build.sh` |
| `agent-plugin/`, `.claude-plugin/` | The add-on for coding agents, with its own docs and tests, and the listing that Claude Code and Codex install it from |
| `tests/` | The official tests' runner, attacks, and fuzzing |

## The job format

`wasm-run` (the Rattle program) reads one job from standard input and writes text to standard output;
`tools/wasm-run` builds the job for you. `wasm/src/job.rt` describes the format, and `tools/wasmjob.py`
writes it.
