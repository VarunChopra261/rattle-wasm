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
| What decoding may still allocate is paid for before it is allocated: the allowance only goes down, by exactly the amount asked for, and a module that asks for more than is left is refused. (That each amount matches what the heap really hands out is measured, not proved: see The memory that loading takes.) | `module::take`'s contract, and `falls` on `value_types` and `compile::function` |
| Decoding, compiling and running are total: every call of a plugin ends, after at most its fuel in steps, and fuel is only ever taken away. | every function but `main` and the two of `cli.rt` is `#[total]`; measures in `wasm/proofs/Invariants.antt` |

How the pieces fit: a plugin is data that the interpreter reads, and Rattle proves the interpreter free
of undefined behaviour, so nothing a plugin does can reach memory except through the interpreter's own
code. That code touches the plugin's bytes only through `Memory`, whose contracts say exactly which
bytes each access reads or writes. The plugin's other state (its value stack, locals, globals) lives in
the interpreter's own vectors, and every access to them is proved to be within bounds.

A module's functions are translated once, when it loads, into the runner's own instructions, 16 bytes each, which name
their operands by number (`wasm/src/ops.rt`). An operand is one of 65,536 slots, numbered by 16 bits, and a call always
sees 65,536 slots, so the proof needs no check at run time for it. This is still an interpreter: no machine code is made.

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
| the slots that a call sees are one fewer than an instruction can name | `exec::steps` (index out of bounds) |
| a call whose slots start past the end of the stack | `exec::steps` |
| `global.get` without its bounds check | `exec::steps` |
| `call_indirect` without the table's bounds check | `exec::find` |
| instructions that take no fuel | `exec::steps` (no measure falls) |
| a jump back that took no fuel | `exec::steps` (no measure falls) |
| `charge` adds the fuel it should take away | `exec::charge`'s contract |
| jumping to far code gives fuel instead of taking it | `exec::steps` |
| `take` grants memory without taking it from the allowance, or adds it | `module::take`'s contract |
| `run` goes on without checking that the last stretch took fuel | `exec::run` (no measure falls) |
| `Guarantee.antt` claims that `main` may panic | `Guarantee.antt` |

What the proof doesn't cover, by design: whether the compiler (`compile.rt`) translates a function rightly. If it
named a wrong slot, a plugin would compute a wrong result, but only from its own values: the interpreter proves
its own safety for any instructions whatever, and trusts nothing that the compiler did. Right translation is
tested, below.

## Tested only

| Property | How | Result |
|---|---|---|
| It runs WebAssembly as the spec says | WebAssembly's official tests for the supported features (`tests/spec/run_spec.py`) | see `results/RESULTS.md` |
| It agrees with a mature runtime | random valid modules from `wasm-tools smith`, compared with Wasmtime (`tests/fuzz/differential.py`) | see `results/RESULTS.md` |
| What the compiler merges still does what its parts did | made-up functions full of the sequences that it merges, compared with Wasmtime (`tests/fuzz/idioms.py`) | see `results/RESULTS.md` |
| Escape attempts are contained | 42 attack plugins, each followed by a checksum of the whole memory (`tests/attacks/run_attacks.py`) | all contained |
| Damaged modules can't crash or hang it | flipped, inserted, deleted and cut bytes, and noise (`tests/fuzz/mutate.py`) | no crash, no hang |

Not claimed: that a valid module computes the right answer (that is tested, against the spec and
Wasmtime), how fast it runs, or anything about side channels such as timing.

## How fuel is counted

Every instruction costs one unit of fuel. Work that one instruction or host call does in bulk costs one
more unit per 64 bytes, paid before the work is done: `memory.fill`, `memory.copy`, `memory.init`,
`memory.grow` (1,024 units per 64 KiB page zeroed, and nothing more when the grow fails), `env.print` and `env.input_read`, calling a function (per 8
locals zeroed, and one unit for any call), a branch or return (per 8 values moved) and `call_indirect` (per 16 value types compared).
A bulk operation that would go out of bounds traps first, before any of this is taken.

Two more costs are for work that is slow without moving much:

- **Far places.** A processor reads what it used lately in a nanosecond or so, and anything else from main
  memory about a hundred times slower. So the interpreter remembers what a call used lately: 256 pages of
  4 KiB of the plugin's memory, and 256 other places (functions, stretches of 256 of the runner's own instructions, table slots,
  globals, segments, input). Reaching any other costs 16 units more, or 32 for a function, a
  table slot or a segment. Reading on in order costs this once per page. What is remembered depends only on
  what the plugin does, so the same call always costs the same.
- **Subnormal floats.** Processors can be tens of times slower with numbers this close to zero, so a sum,
  product, quotient, square root or conversion that meets one costs 8 units more.

The count is WebAssembly's, whatever the runner merges: an instruction of the runner's own costs what those that it
stands for cost, and one that needs no work, like `nop`, still costs its unit. When a run is about to end for want of fuel, it can
stop a few instructions early, because the cost of a sequence that nothing can jump into is taken at once.

**Proved:** every call ends within its fuel, and fuel only goes down (`exec::charge`'s contract, and what `exec::steps`,
`enter`, `other`, `find`, `bulk`, `call_host` and `host::call` promise).

### How long a unit takes

**Measured, not proved.** The proof knows nothing of clocks, and the proved program can't read one. On the
machine that wrote this (Xeon, 2.8 GHz, otherwise idle), in nanoseconds of processor time per unit:

| Plugin | Interpreter before | Now |
|---|---|---|
| Real add-ons (carts, spreadsheets, photos, SQLite, two JavaScript engines), once loaded | 5 to 9 | 0.8 to 2 |
| Plain loops of one instruction | 3 to 11 | 0.5 to 4 |
| Calls of a small function, over and over | 10 to 12 | 3 |
| Loads that follow a random path through 64 MiB, or 256 MiB | 7, 12 | 8, 8 |
| Calls of a million functions in random order; the same through a table, each with its own type | 5, 4 | 4, 4 |
| Filling or copying a few bytes, or calling the host, over and over | 9 to 13 | 5 to 12 |
| Growing the memory, a page or 100 pages at a time (this ends when the memory is full) | 14, 24 | 14, 24 |
| A random path through 1 MiB, by a million different load instructions in turn | 23 | 10 |
| **The slowest found:** 100,000 different roundings, minima and maxima of floats in random order | 22 | 13 |

Each figure is the fastest of two or three runs. The machine was a shared one in the cloud, and single runs of some of these
took up to twice as long.

With the default fuel of 3 billion units, the slowest plugin in this table ran for 38 seconds, and the random path
through 64 MiB for 25. Another machine, or a busy one, can be slower, and a worse plugin than
ours may exist. So fuel is a limit on work that keeps time within a small factor, and **the limit on time is a
clock**:

- `tools/wasm-run --timeout` (60 s by default) stops the runner by the clock. It also sets Linux's own limit
  on the runner's processor time (`RLIMIT_CPU`) one to two seconds higher, which holds even if the script is killed.
- The add-on for coding agents does the same (30 s by default).
- A host that starts the runner itself should set such a limit too. The runner uses one thread and never
  waits for anything but its input and output, so a limit on processor time is enough to end it.

`tests/limits/run_limits.py` checks the extra costs exactly, and that two of these plugins stay within 10
times the time of a plain loop with the same fuel.

## The limits a plugin runs under

| Limit | Value | When it is hit |
|---|---|---|
| Fuel | per call, set by the host (`--fuel`, default 3 billion) | trap `out of fuel` |
| Time | `tools/wasm-run --timeout`, default 60 s; kept by the Python script and Linux, not proved | `trap: timed out`, with none of the plugin's output, since the runner writes it only when the job ends |
| Memory | the module's maximum, or the host's cap in pages (`--pages`), whichever is less | `memory.grow` gives -1 |
| Calls in progress | 20,000 | trap `call stack exhausted` |
| Parameters, locals and stack of all the calls in progress | 1,048,576 values below the last call | trap `call stack exhausted` |
| Parameters, locals and the deepest stack of one function | 65,535 values | module refused (`too large`) |
| Results of a function | 1,000 | module refused (`too large`) |
| Output | 64 MiB | trap `output limit reached` |
| Module size | 128 MiB by default; the job may set another, up to 4 GiB (`--max-module-mib`) | module refused (`too large`) |
| Memory for decoding a module | 768 MiB, plus the module's size; with the module itself, 1 GiB at the default size limit | module refused (`too large`), before that memory is taken |
| Instructions in all of a module's functions | 16,777,216 | module refused (`too large`) |
| Locals per function | 50,000 | module refused |
| Parameters or results of a block (`block`, `loop`, `if`) whose type names a function type | 1,000 each | module refused (`too large`) |
| Table size | 1,048,576 | module refused |

The decoder also refuses as `malformed` a custom section whose name isn't UTF-8, and a data count
section that doesn't match the data section, or is missing where `memory.init` or `data.drop` is used,
as the spec asks. The plugin's input is borrowed from the job rather than copied, so a job takes about
its own size in memory plus what the plugin uses.

## The memory that loading takes

A module's parts take more room decoded than in the file: an empty function is 4 bytes there and about 64
here. So decoding has an allowance of 768 MiB plus the module's size, and pays for every list and record out
of it before allocating it (`module::take`). A module that would need more is refused as `too large`. With the
module itself, loading takes at most twice the module's size plus 768 MiB: 1 GiB at the default limit of
128 MiB, and 2.75 GiB if a host raises that to 1 GiB. Before this, tiny parts weren't counted, and a 127 MiB
module took 4.9 GiB.

**Proved:** the allowance is never overdrawn (`module::take`). **Measured, not proved:** that what is paid
matches what the heap uses. We built 67 shapes of module out of as many tiny or awkward parts as would load
(functions, types, segments, exports, globals, imports, nested blocks, `br_table` lists), each made up to
128 MiB, and searched for the largest of each that loads. The highest peak of the whole process, loaded or
refused, was 1,030 MiB. By the size limit that a host sets, the most that the 14 heaviest shapes took:

| Module size limit | Highest peak |
|---|---|
| 1 MiB | 26 MiB |
| 8 MiB | 204 MiB |
| 16 MiB | 408 MiB |
| 32 MiB | 816 MiB |
| 64 MiB | 904 MiB |
| 128 MiB (the default) | 1,030 MiB |

Published modules are nowhere near this: of 530 that we collected (npm packages, plugins,
language runtimes), 3 are past the limit on instructions, as before, and by calculation with the earlier runner, whose code took
more room, the largest of the others needed about 490 of the 809 MiB that it is allowed.

What runs after loading comes on top: the plugin's own memory (`--pages`; while it grows, the old copy is held
too), 8 MiB of table, up to 64 MiB of output (128 MiB while it grows), and up to 9 MiB of stacks. Running
out of memory aborts the runner, as any program can; it doesn't let a plugin out of its box.
