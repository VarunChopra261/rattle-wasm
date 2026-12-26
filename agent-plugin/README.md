# rattle-wasm for coding agents

This add-on lets a coding agent run `.wasm` files in a sandbox. The sandbox is
[rattle-wasm](https://github.com/VarunChopra261/rattle-wasm), whose repository holds this folder: a
WebAssembly runner with a machine-checked proof that a module can't touch any memory but its own. A module gets no files, no network and no
processes, only the input you give it.

It works in Claude Code, Codex, Grok Build (formerly Cursor) and any agent that can start a local MCP server or run a command.

In this README, **add-on** is what you install into your agent, and **module** is the `.wasm` file it runs.
(The rest of the repository calls those files plugins.)

## What your agent gets

- `run_wasm` calls a function in a module, with input and limits, and gives back its results and output.
- `inspect_wasm` says whether a module loads, why not, and what it exports and imports.
- `wasm_guide` explains how to write and compile a module that loads, in C, Rust and others.
- A skill that tells the agent when and how to use these, with a command line that does the same.

## Before you start

You need Python 3.9 or later, as `python3`. There is nothing else to install on Linux x86-64.

| Computer | How it runs |
|---|---|
| Linux, x86-64 | Directly |
| macOS, or Linux on ARM | Through Docker, which must be running. Nothing is downloaded |
| Windows | Run your agent inside WSL 2, where it runs directly. Or use Docker Desktop, with `python` in place of `python3` in the settings if that is your command |

## Install

### Claude Code

```sh
claude plugin marketplace add VarunChopra261/rattle-wasm
claude plugin install rattle-wasm@rattle-wasm
```

### Codex

```sh
codex plugin marketplace add VarunChopra261/rattle-wasm
codex plugin add rattle-wasm@rattle-wasm
```

### Grok Build (formerly Cursor)

In the terminal, with the `grok` command:

```sh
grok plugin install VarunChopra261/rattle-wasm#agent-plugin --trust
```

`--trust` is your confirmation that this plugin may run its tool server on your computer. Without it, `grok`
stops and asks you to add it.

For the desktop app, copy the folder to where it looks for local plugins (it skips links to other places):

```sh
git clone https://github.com/VarunChopra261/rattle-wasm ~/rattle-wasm
mkdir -p ~/.cursor/plugins/local
cp -r ~/rattle-wasm/agent-plugin ~/.cursor/plugins/local/rattle-wasm
```

Restart the app, open **Customize** and check that the skill and the server `rattle-wasm` are there. If only
the skill shows, `python3 ~/rattle-wasm/agent-plugin/skills/rattle-wasm/scripts/rattle_wasm.py config cursor`
prints the server's settings for `.cursor/mcp.json` in your project, which the terminal reads too.

### Gemini CLI

Clone the repository as for Grok Build's desktop app, then:

```sh
gemini extensions install ~/rattle-wasm/agent-plugin
```

### Any other agent

Clone the repository in the same way, then do either or both:

- **Tools:** `rattle_wasm.py config other` prints settings that most agents take. `config` also knows
  `claude-code`, `codex`, `grok-build`, `claude-desktop`, `copilot`, `opencode` and `zed`.
- **Skill:** copy the folder `skills/rattle-wasm` to `~/.agents/skills/`, which many agents read. It is
  complete by itself. With no skills folder, tell the agent to read `SKILL.md`.

For claude.ai, zip the folder `skills/rattle-wasm` and upload it as a skill.

### Check it

Ask your agent: "Run example:hello.wasm in the rattle-wasm sandbox." It should answer with "Hello from
inside the box!". If it doesn't:

- `claude mcp list`, `codex mcp list`, `grok mcp doctor` or your agent's own list shows whether the server started.
- In a clone, `python3 agent-plugin/skills/rattle-wasm/scripts/rattle_wasm.py doctor` says whether your computer can run it.

## Settings

These are environment variables. An agent can't change them in a call. Where to set them:

- **Claude Code plugin:** in `~/.claude/settings.json`, as `{"env": {"RATTLE_WASM_ROOTS": "/a:/b"}}`.
- **Codex plugin:** when you start it, as `RATTLE_WASM_ROOTS=/a:/b codex`.
- **Your own MCP settings:** in the server's `env`.

| Variable | What it does |
|---|---|
| `RATTLE_WASM_ROOTS` | The only folders the tools may read, separated by `:` (`;` on Windows). Default: the folder that the agent was started in or has open, never your home folder |
| `RATTLE_WASM_MAX_SECONDS` | The longest run an agent may ask for. Default 120 |
| `RATTLE_WASM_MAX_MEMORY_MIB` | The most memory an agent may give a module. Default 1024 |
| `RATTLE_WASM_BACKEND` | `native` or `docker`. Default: chosen for your computer |

If the tools say that no folder is allowed, your agent didn't tell them which project is open. Set
`RATTLE_WASM_ROOTS` to it.

## What works

Modules use WebAssembly 1.0 and most of 2.0, and may import five functions from `env`. There is no WASI,
so most ready-made `.wasm` files need a rebuild. [The guide](skills/rattle-wasm/references/writing-wasm.md)
has templates and build commands.

## How safe is it?

The runner is proved. This add-on's script around it is tested, not proved.
[docs/SECURITY.md](docs/SECURITY.md) says exactly what each part guarantees and what is left.
[docs/TESTED.md](docs/TESTED.md) says which setups were really run.

## Develop

`python3 tests/test_rattle_wasm.py` runs the tests with no other tools, and `RATTLE_WASM_BACKEND=docker`
runs them through Docker. An installed add-on has to work by itself, so it carries its own copy of the
runner. After a proved rebuild, copy `bin/wasm-run-linux-x86_64` over the one in
`skills/rattle-wasm/scripts/` and update `RUNNER_SHA256` in `rattle_wasm.py`. A test fails until both match.
Raise the version in the three `plugin.json` files, `gemini-extension.json` and `rattle_wasm.py` for each
release, because agents update only when it changes.

## License

Apache License 2.0. Copyright 2026 Varun Chopra. See `NOTICE` for the parts adapted from Rattle.
