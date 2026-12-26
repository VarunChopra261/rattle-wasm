# Security of the agent add-on

"Module" means the `.wasm` file that runs in the sandbox. "Add-on" means what the folder `agent-plugin/`
adds to a coding agent: a script (`rattle_wasm.py`), a skill and the settings that start them.

## What is proved, and what isn't

**Still proved.** The add-on ships the rattle-wasm runner unchanged and checks its SHA-256 when it starts. Rattle proved of that build that a module can't read or write memory outside its own, that the runner
makes no system calls of its own but reads of standard input and writes of standard output, that it never
panics, and that every call ends within its fuel. The proof rests on Rattle's own trusted base.

**Not proved.** Everything in this folder but that one file. The script is ordinary Python, tested and
reviewed but not verified. It decides which files are read, sets the limits, and reports the result. If it
has a bug, the module still can't leave its box, but the wrong file could be handed to it, or a result
could be reported wrongly. That a module computes the right answer was never proved, only tested.

The SHA-256 check catches a damaged or swapped runner. It can't catch someone who changes the script as
well, so install only from a source you trust.

## What the add-on lets an agent do

| Risk | What stops it | What is left |
|---|---|---|
| An agent, or text that misleads it, reads files through this server that its own rules keep from it (MCP servers usually run outside an agent's sandbox) | The server reads only from the project that the agent names, or else the folder it was started in. If you set `RATTLE_WASM_ROOTS`, only that counts, and a mistake in it allows nothing. Links are resolved first, and on Linux the opened file is checked again. Your home folder or anything above it is never the default. Hidden files and folders (`.env`, `.git`, `.ssh`) are refused as input. A `path` must hold a WebAssembly module, and other files' contents are never shown | A secret in an ordinary file inside the project can be passed as input and printed back. An agent's "don't read this file" rules don't reach this server. If that matters, set `RATTLE_WASM_ROOTS` to a narrower folder. On macOS and Windows, a program that swaps a file for a link at the right moment could get past the check |
| An agent raises its own limits | The most time and memory are ceilings from the server's settings (120 s and 1 GiB), which a tool call can't change. Fuel has no ceiling of its own, because time bounds it | An agent that may edit its own MCP settings can change them, as with any server |
| A module exhausts the computer | Fuel, a timeout that kills the runner, limits on its memory and CPU time that hold even if the script is killed, module and input limits of 64 MiB, output of at most 64 MiB, and two runs at a time | Two runs can use two cores and, at the highest settings, about 4 GiB each. With Docker, a run can last 10 seconds past its timeout |
| A module's output or names try to instruct the agent | Results come as JSON, so output can't pass for the status. Control, direction and invisible characters are shown as `<U+XXXX>`, except the joiners and emoji selectors that ordinary text needs. Every reply with a module's words carries a warning, and the skill repeats it. At most 100,000 bytes of output are returned | Plain text can still try to persuade a model. No filter stops that, so the agent's own approvals still matter |
| A module fakes its result by printing text like the runner's | A refusal counts only when it is the runner's whole answer, and any other status only from the very end of it, where a module can't write | A start function can hide that a trap happened while the module was starting |
| A crafted module attacks the script's own reader (it lists exports and imports) | It is written in Python, reads within bounds, and limits every list | A 64 MiB module can take some seconds and a few hundred MiB to read. It could misdescribe a module. The runner alone decides what loads |
| Another program is run or something is downloaded | The script starts only the runner or `docker`, never through a shell. It makes no network connection. The Docker image is made from the bundled runner, so nothing is pulled | With Docker, its own privileges apply, and `DOCKER_HOST` decides which computer it runs on. An image already there under our name is trusted |

With Docker (macOS, Windows, ARM) the container has no network, a read-only file system, no
capabilities, an ordinary user, and limits on memory, processes and CPU. The proof is about the Linux
x86-64 program. An emulator that runs it on another processor isn't covered.

## From a shell

`rattle_wasm.py run` and `inspect` read any file that the shell may read, because the shell could read it
anyway. There the agent's own sandbox and approvals are the limit, not `RATTLE_WASM_ROOTS`.

## What it keeps

Nothing. It writes no log and no settings, and sends nothing anywhere. With Docker, one local
image named `rattle-wasm-runner` stays until you remove it.

## Reviewed

An independent review on December 26, 2026 attacked version 0.1.0 before release with working programs. It
found no way out of the box and no read outside the allowed folders. It did find 11 weaknesses in this
script, among them a faked refusal message, unlimited replies, a costly module reader and a folder setting
that a typing mistake switched off. They were fixed or are listed above, with tests for the main ones.
