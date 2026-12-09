# MCP server

```bash
fhir-synth mcp [--runs-dir runs] [-e local|docker|process] [--skills-dir DIR ...]
```

Stdio transport. Needs the `mcp` extra. See [Getting started](../getting-started.md) for client config.

## Tools

| Tool | Arguments | Returns |
|---|---|---|
| `list_skills` | | Name and description of every skill |
| `get_skill` | `name`, `file="SKILL.md"` | A skill's body or one of its reference files |
| `fhir_spec` | `resource_types`, `fhir_version="R4B"` | Field names, types, cardinality, then exact import paths |
| `run_generator` | `path` or `code`, `n`, `seed`, `fhir_version`, `meta`, `bundles` | `ok`, `stage`, `problems`, validation summary, a 3-resource sample, and `run_dir` on success |
| `validate_fhir` | `payload` or `path` | Validation summary for a Bundle, list, resource or NDJSON |

`run_generator` writes to `--runs-dir`. Pass `path` when the agent has written the file to
disk: the run then validates the same file you'll commit.

## Skills extension

The server also implements the [MCP skills extension](https://github.com/modelcontextprotocol/ext-skills)
(`io.modelcontextprotocol/skills`, SEP-2640):

- `skills/list` returns each skill's URI, frontmatter, and every file with a `sha256` digest and size.
- `skills/get` returns one skill by URI.
- Every file is a readable resource at `skill://<name>/<path>`, for example
  `skill://fhir-synth/references/terminology.md`.

Clients that support the extension can load skills natively and cache them by digest. The
`list_skills` and `get_skill` tools carry the same content for clients that don't.
