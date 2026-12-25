# What is proved, and what is tested

## The sandbox, exactly

**Proved by Rattle.** The verified build fails unless every proof checks, and the executable comes out
of that build. Nothing in the crate is `unsafe`, unproved or assumed as an axiom.

| Claim | Where |
|---|---|
| A plugin's linear memory is held only by `Memory`, whose bytes are a private field. The interpreter and the host functions reach them only through `Memory`'s methods. | `wasm/src/memory.rt` (privacy is Rattle's, as Rust's) |
| `read(addr, offset, n)` gives exactly the bytes from `addr + offset` to `addr + offset + n`, or nothing when that end is past the memory. The sum is in ℕ, so it never wraps. | `Memory::read`'s contract |
| `write(addr, offset, bytes)` makes the memory `take a old ++ bytes ++ drop (a + n) old` for `a = addr + offset`, or leaves it exactly as it was when the bytes don't fit whole. | `Memory::write`'s contract |
| From that: a write keeps the memory's length, every byte before `a` and every byte from `a + n` on. | `written_length`, `written_before`, `written_after` in `wasm/specs/Sandbox.antt` |
| `fill` and `copy` (which may overlap) change only their target range, and nothing when either range doesn't fit. | `Memory::fill`, `Memory::copy` |
| `grow` keeps the old bytes, adds whole 64 KiB pages, never goes past the memory's maximum or 4 GiB, and changes nothing when it fails. The size is always a whole number of pages. | `Memory::grow`, `Memory::pages`, `Memory`'s invariant |
| A call of a plugin can't change the module's code, its table, or the plugin's input. | `exec::invoke`'s contract (`code`, `table`, `input`) |
| The program's own code makes no system calls but reads of standard input and writes of standard output, whatever the plugin does. When it exits with 0, it read all its input and wrote all its output. | `main`'s contract, pinned in `wasm/proofs/Guarantee.antt` |
| It never panics, and has no undefined behaviour, for any input. So a plugin can't corrupt the host's memory. | `#![never_panics]` and the verdict |
| Decoding, compiling and running are total: every call of a plugin ends, after at most its fuel in steps, and fuel is only ever taken away. | every function but `main` and the two of `cli.rt` is `#[total]`; measures in `wasm/proofs/Invariants.antt` |

How the pieces fit: a plugin is data that the interpreter reads, and Rattle proves the interpreter free
of undefined behaviour, so nothing a plugin does can reach memory except through the interpreter's own
code. That code touches the plugin's bytes only through `Memory`, whose contracts say exactly which
bytes each access reads or writes. The plugin's other state (its value stack, locals, globals) lives in
the interpreter's own vectors, bounds-checked like everything else.

**What the proofs assume.** Rattle's trusted base: its proof checker, front end, models of x86 and
Linux, and the standard library's contracts (see Rattle's `docs/THREAT_MODEL.md`). Rattle's runtime
makes its own system calls for memory, startup and exit, which the claim about system calls leaves
out. The program can still abort by running out of memory, as any program can; `--pages` and the
limits below keep a plugin's share small. A pipe that never closes keeps it waiting for input.

## Checks that the proofs bite

Each of these bugs was planted in a copy of the code, and Rattle refused to build it:

| Planted bug | Refused at |
|---|---|
| `write` puts its bytes one place late | `Memory::write`'s contract |
| `write` without its bounds check | `Memory::write` |
| `read` adds the address and offset with 32-bit wrapping | `Memory::read`'s contract |
| `copy` also changes byte 0 | `Memory::copy`'s contract |
| `grow` adds one byte too many | `Memory::grow`'s contract |
| `local.get` without its bounds check | `exec::step` (index out of bounds) |
| `call_indirect` without the table's bounds check | `exec::step` |
| the interpreter's loop without a fuel limit | `exec::invoke` (no measure falls) |
| `charge` adds the fuel it should take away | `exec::charge`'s contract |
| `step` without its promise that fuel only goes down | `exec::invoke` (no measure falls) |
| `Guarantee.antt` claims that `main` may panic | `Guarantee.antt` |

One more planted change built fine, as it should: dropping the check that a local's index is below
the function's count of locals. The access is still bounds-checked on the stack, so it can't escape;
it would only let an invalid module read its own stack.

## Tested only

| Property | How | Result |
|---|---|---|
| It runs WebAssembly as the spec says | WebAssembly's official tests for the supported features (`tests/spec/run_spec.py`) | see `results/RESULTS.md` |
| It agrees with a mature runtime | random valid modules from `wasm-tools smith`, compared with Wasmtime (`tests/fuzz/differential.py`) | see `results/RESULTS.md` |
| Escape attempts are contained | 33 attack plugins, each followed by a checksum of the whole memory (`tests/attacks/run_attacks.py`) | all contained |
| Damaged modules can't crash or hang it | flipped, inserted, deleted and cut bytes, and noise (`tests/fuzz/mutate.py`) | no crash, no hang |

Not claimed: that a valid module computes the right answer (that is tested, against the spec and
Wasmtime), how fast it runs, or anything about side channels such as timing.

## How fuel is counted

Every instruction costs one unit of fuel. Work that one instruction or host call does in bulk costs one
more unit per 64 bytes, paid before the work is done: `memory.fill`, `memory.copy`, `memory.init`,
`memory.grow` (per 64 KiB page zeroed, and nothing more when the grow fails), `env.print` and `env.input_read`, calling a function (per 8
locals zeroed), a branch or return (per 8 values moved) and `call_indirect` (per value type compared).
A bulk operation that would go out of bounds traps first, before any fuel is taken.

The proofs show that every call ends and that fuel only goes down (`exec::charge`'s contract, and the
`fuel` clause on `step`, `call`, `enter`, `ret`, `branch`, `memory_op` and `host::call`). How long a unit
of fuel takes is tested, not proved: on the machine that wrote this, 10^8 units took under 1.1 s for a
plain loop and for every bulk shape (`tests/attacks/run_attacks.py`, the `bulk-` and `many-locals`
cases). Before this change fuel counted instructions only, and one `memory.fill` of 256 MiB cost one
unit; the testing team measured up to 6 ms per unit that way.

## The limits a plugin runs under

| Limit | Value | When it is hit |
|---|---|---|
| Fuel | per call, set by the host (`--fuel`, default 3 billion) | trap `out of fuel` |
| Time | `tools/wasm-run --timeout`, default 60 s; kept by the Python script, not proved | `trap: timed out`, with none of the plugin's output, since the runner writes it only when the job ends |
| Memory | the module's maximum, or the host's cap in pages (`--pages`), whichever is less | `memory.grow` gives -1 |
| Calls in progress | 20,000 | trap `call stack exhausted` |
| Values on the stack | 1,048,576 | trap `value stack exhausted` (or `call stack exhausted` on a call) |
| Output | 64 MiB | trap `output limit reached` |
| Module size | 128 MiB by default; the job may set another, up to 4 GiB (`--max-module-mib`) | module refused (`too large`) |
| Instructions in all of a module's functions | 16,777,216 | module refused (`too large`) |
| Locals per function | 50,000 | module refused |
| Parameters or results of a block (`block`, `loop`, `if`) whose type names a function type | 1,000 each | module refused (`too large`) |
| Table size | 1,048,576 | module refused |

The decoder also refuses as `malformed` a custom section whose name isn't UTF-8, and a data count
section that doesn't match the data section, or is missing where `memory.init` or `data.drop` is used,
as the spec asks. The plugin's input is borrowed from the job rather than copied, so a job takes about
its own size in memory plus what the plugin uses.

Memory for decoding grows with the module size limit. Apart from the job itself, a module takes up to
about 4 bytes of the host's memory per byte (for element segments and `br_table` targets, held as
32-bit numbers) plus its decoded code, which the instruction limit holds to 512 MiB whatever the size
limit. With the job, at the default 128 MiB that is a little over 1 GiB at most; a host that raises the
limit to 1 GiB should allow about 5.5 GiB. Running out of memory aborts the runner, as any program can; it doesn't
let a plugin out of its box.
