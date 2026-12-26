# What was really run

On December 26, 2026, on Linux x86-64, for version 0.1.0 (and 0.1.1 for Grok Build). For
0.1.2 and 0.1.3, which only bring a newer runner, just the test suite was run again. "Scripted model" means that the real agent program ran, but a small local server stood in for its model, so no account was used. That proves that the
install, the tools and the project folder work. It doesn't show how well a given model picks the tools.

| Setup | What was run | Result |
|---|---|---|
| Claude Code 2.1.358, plugin | Marketplace and install commands from this README, with the repository served locally. A scripted model ran a sample, used files by relative path, was refused a file outside the project, and inspected a module | Works |
| Claude Code 2.1.358, `config claude-code` and skill alone | The same tools through `claude mcp add`; the skill's script through the shell | Works |
| Codex CLI 0.180.0, plugin | As for Claude Code, in the default approval mode and the read-only sandbox. The script also ran in the read-only and workspace-write shells | Works |
| Codex CLI 0.180.0, `config codex` | The printed `codex mcp add` command | Works |
| Codex CLI 0.150.0 and 0.165.0 | A file by relative path | Works |
| Gemini CLI 0.74.1, extension | Install from a folder; the server connects and the skill is listed | Connects. No tool call was made |
| opencode 1.19.6 | The settings that `config opencode` prints | Connects. No tool call was made |
| The official MCP Python SDK 2.4.1, as any other client | List and call, with protocol 2026-07-28 | Works |
| Grok Build 1.0.116 in the terminal, plugin | Installed from GitHub with this README's command. `grok mcp doctor` connects and finds the three tools, and the skill is listed. A scripted model found the tools by search, ran a sample, used files by relative path, was refused a file outside the project, and inspected a module | Works. A run with `-p` needs `--allow "MCPTool(rattle-wasm__*)"` |
| **Grok Build's desktop app (formerly Cursor)** | Its manifest follows the maker's plugin reference and passes its published schema. The app itself was not run | **Not tested** |
| Claude Desktop, claude.ai, GitHub Copilot, Zed | Settings follow their documentation | **Not tested** |
| Docker in place of the direct run | The whole test suite, on Linux x86-64 | Works |
| **macOS, Windows, Linux on ARM** | Nothing was run on these computers | **Not tested** |
| A clean computer | The test suite in fresh `python:3.9-slim` and `python:3.14-slim` containers, as an ordinary user | Works |
| The guide | Its C and Rust examples built with clang 18, Zig 0.17.1 and rustc 1.100.1, and run. AssemblyScript and WAT with small examples | Works |

An AI agent that had never seen the project also followed the skill alone: it wrote, built, ran and
debugged modules in C and Rust. What misled it was fixed.
