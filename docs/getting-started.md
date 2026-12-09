# Getting started

fhir-synth isn't on PyPI yet. Every command below installs it from GitHub with
[uv](https://docs.astral.sh/uv/).

## Connect your agent

The MCP server runs over stdio. You need the `mcp` extra.

=== "Claude Code"

    ```bash
    claude mcp add fhir-synth -- uvx --from "git+https://github.com/alvinhenrick/fhir-synth[mcp]" fhir-synth mcp
    ```

=== "Codex"

    ```toml
    # ~/.codex/config.toml
    [mcp_servers.fhir-synth]
    command = "uvx"
    args = ["--from", "git+https://github.com/alvinhenrick/fhir-synth[mcp]", "fhir-synth", "mcp"]
    ```

=== "VS Code"

    ```json
    // .vscode/mcp.json
    {
      "servers": {
        "fhir-synth": {
          "command": "uvx",
          "args": ["--from", "git+https://github.com/alvinhenrick/fhir-synth[mcp]", "fhir-synth", "mcp"]
        }
      }
    }
    ```

=== "Cursor / PyCharm / Claude Desktop"

    ```json
    {
      "mcpServers": {
        "fhir-synth": {
          "command": "uvx",
          "args": ["--from", "git+https://github.com/alvinhenrick/fhir-synth[mcp]", "fhir-synth", "mcp"]
        }
      }
    }
    ```

Then ask for data in plain words:

> Use fhir-synth to generate 10 patients with type 2 diabetes, each with quarterly HbA1c
> for a year. Save the generator as `fixtures/t2dm.py`.

The agent reads the `fhir-synth` skill, writes the generator, and calls `run_generator`
until it reports `ok`. The output lands in `runs/<name>/`.

## Without MCP

Any agent that can run shell commands can use the CLI directly:

```bash
uv tool install "git+https://github.com/alvinhenrick/fhir-synth"
```

Tell the agent to start with `fhir-synth skills fhir-synth`. That skill has the workflow
and the contract, and it points the agent at `fhir-synth run`.

## Rerun without the agent

Once you have a generator, the agent is out of the loop:

```bash
fhir-synth run fixtures/t2dm.py -n 1000 --seed 42 --out data/t2dm --bundles
```
