# fork-bridge

Runs a CodeGraff chat against one machine instead of this computer. Written in [Fire](bridge.fire).

`build.sh` downloads Fire, adds process support from [`fire-proc.patch`](fire-proc.patch), and compiles the bridge. The patch includes [Fire source excerpts](../THIRD_PARTY_NOTICES.md#fire) under the [MIT license](../licenses/Fire-MIT.txt).

| Command | Does |
| --- | --- |
| `fork-bridge bind CWD vx MACHINE DIR` | Ties the chat directory `CWD` to `DIR` in a Virtax machine |
| `fork-bridge bind CWD local DIR` | Uses a directory as a stand-in. For tests only: it isolates nothing |
| `fork-bridge export CWD` | Copies the machine's changes into `CWD` as an uncommitted diff |

nanoharness starts it through `GRAFF_EXECUTABLE`. In a bound directory it:

- runs `graff` with `--no-local-tools` and every configured MCP server off
- rewrites the session messages so the only tool server they name is its own, with four tools: run a command, and read, write or edit a file
- sends each tool call to the machine through `vx machine exec`

Keep `no-mcp.json` beside it. **A chat in a directory that is not bound runs normal `graff`, with full access to this computer.** Set `FORK_BRIDGE_REQUIRE=1` to refuse those instead, as `round/engine.sh` does.
