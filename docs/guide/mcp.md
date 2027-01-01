# MCP server

```bash
fhir-synth mcp [--runs-dir runs] [-e local|docker|process] [--skills-dir DIR ...]
```

Stdio transport. Needs the `mcp` extra. See [Getting started](../getting-started.md) for client config.

## How an agent uses it

```mermaid
sequenceDiagram
    actor U as You
    participant A as Agent
    participant F as fhir-synth MCP
    U->>A: "10 patients with T2DM and quarterly HbA1c"
    A->>F: get_skill("fhir-synth")
    F-->>A: workflow, contract, FHIR traps
    A->>F: get_skill("vitals-and-labs"), get_skill("patient-variation")
    A->>F: fhir_spec(["Observation", "Condition"])
    F-->>A: fields, types, import paths
    A->>A: write gen.py
    A->>F: run_generator(path="gen.py", n=10)
    F-->>A: ok: false, stage: checks, "uuid4() is non-deterministic, use ..."
    A->>A: fix gen.py
    A->>F: run_generator(path="gen.py", n=10)
    F-->>A: ok: true, counts, sample, run_dir
    A-->>U: generator + data in runs/<name>/
```

The agent repeats the fix-and-rerun step until the run is ok. Each problem says what's wrong
and what to use instead.

## Tools

| Tool | Arguments | Returns |
|---|---|---|
| `list_skills` | | Name, description, resource types and [checks](skills.md#checks) of every skill |
| `get_skill` | `name`, `file="SKILL.md"` | A skill's body or one of its reference files |
| `fhir_spec` | `resource_types`, `fhir_version="R4B"` | Field names, types, cardinality, then exact import paths |
| `run_generator` | `path` or `code`, `n`, `seed`, `fhir_version`, `meta`, `bundles`, `prompt`, `checks` | `ok`, `stage`, `problems`, validation summary, `anchor`, a 3-resource sample, and `run_dir` on success |
| `validate_fhir` | `payload` or `path` | Validation summary for a Bundle, list, resource or NDJSON |

`run_generator` writes to `--runs-dir`. Pass `path` when the agent has written the file to
disk: the run then validates the same file you'll commit.

A run below 200 patients that passes is run again at 200 with `seed + 1`, without the
determinism check. Code in a branch only some patients reach, such as an empty list or a
made-up code, passes a small run and fails a big one. If the bigger run fails, the result has
`ok: false`, a `stage` naming that run, and its `problems`; the data you asked for is still
written to `run_dir`.

## Skills extension

The server also implements the [MCP skills extension](https://github.com/modelcontextprotocol/ext-skills)
(`io.modelcontextprotocol/skills`, SEP-2640):

- `skills/list` returns each skill's URI, frontmatter, and every file with a `sha256` digest and size.
- `skills/get` returns one skill by URI.
- Every file is a readable resource at `skill://<name>/<path>`, for example
  `skill://fhir-synth/references/terminology.md`.

Clients that support the extension can load skills natively and cache them by digest. The
`list_skills` and `get_skill` tools carry the same content for clients that don't.
