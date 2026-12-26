# Commands
- Every script needs `TOOLCHAIN` set to a built Rattle toolchain (Rattle commit 3237c14, see docs/BUILDING.md).
- The check that counts: `scripts/prove-program.sh wasm wasm out`. It fails unless every proof checks and writes
  the verified `out/wasm`. Takes about 10 seconds.
- Open goals only: `scripts/theorem-only.sh wasm wasm out --trial` (add `--only PREFIX` for some functions).
- Quick build with no proofs: `scripts/build-unproved.sh wasm wasm out/wasm-dev`
- Tests: `scripts/test-all.sh out/wasm` (needs wasm-tools and `pip install wasmtime`; see docs/TESTING.md).

# Conventions
- Only `Memory` in wasm/src/memory.rt holds a plugin's bytes. Every access goes through its methods; don't add
  another path, and don't make its field public.
- `Memory`'s contracts, wasm/specs/ and `main`'s contract are the promise. Guarantee.antt fails if `main`'s claim changes.
- Every function but `main` and cli.rt's two is `#[total]`. A new `while` loop needs a measure in
  wasm/proofs/Invariants.antt, under the name `MODULE-FUNCTION`.
- The interpreter never recurses: callers wait in `frames` (`exec::run`). Keep it that way, since Rattle doesn't rule out
  a stack overflow.
- `exec::steps` runs the common instructions and calls nothing that isn't inlined, so that its state stays in
  registers. Rare work goes to `exec::other`. Measure before adding a call to it.
- The proof covers the interpreter for any instructions, not whether `compile.rt` translates rightly. So a new instruction
  in `ops.rt` or a new merge needs its shape in `tests/fuzz/idioms.py`, and must keep WebAssembly's fuel count.
- Check bounds at run time (`if i < v.len()`), rather than proving them from invariants, where it is cheap.
- New files start with `Copyright 2026 Varun Chopra` and `SPDX-License-Identifier: Apache-2.0`. Files adapted from
  Rattle keep Anthropic's header and are listed in NOTICE.

# Gotchas
- bin/wasm-run-linux-x86_64 is the verified build. Replace it after a proved rebuild and update its SHA-256 in
  results/RESULTS.md. agent-plugin/ carries a copy: see Develop in agent-plugin/README.md.
- `MaybeNan::new` needs its type spelled out (`MaybeNan::<f32>::new`), or it picks f64.
- `tools/wasm-run` reads standard input to its end; give it `< /dev/null` when there is no input.
