# fhir-synth

Synthetic FHIR test data you can describe in a sentence and reproduce byte for byte.

Ask for a cohort and you get two things: the FHIR data, validated and ready to load, and the small
Python generator that produced it. Your coding agent (Claude Code, Codex, Cursor, Copilot, PyCharm's AI
Assistant) writes the generator. fhir-synth gives it the FHIR knowledge to write it well, then checks,
runs and validates it. Keep the generator: rerun it with a different `n` or `seed` whenever you need more
data, without the agent.

```mermaid
flowchart TB
    U(["You: '20 patients with CKD stage 3, eGFR and creatinine over 2 years'"])
    A["Your coding agent<br/>Claude Code, Codex, Cursor, PyCharm"]
    F["fhir-synth (MCP or CLI, no LLM)<br/>skills · FHIR spec · run_generator"]
    O[("runs/&lt;name&gt;/<br/>generator.py · resources.ndjson · run.json")]
    U --> A
    A -- "1 · read skills + spec" --> F
    A -- "2 · run gen.py" --> F
    F -- "problems + fixes" --> A
    F -- "3 · ok" --> O
    O -. "rerun at any n, seed — no agent" .-> F
```

No LLM runs inside fhir-synth unless you ask for one. The agent you already use does the writing.

## Quick start

The package isn't on PyPI yet, so install from GitHub.

### Claude Code

```bash
claude mcp add fhir-synth -- uvx --from "git+https://github.com/alvinhenrick/fhir-synth[mcp]" fhir-synth mcp
```

Then ask: *"Use fhir-synth to generate 10 patients with type 2 diabetes and quarterly HbA1c."*

### Codex

```toml
# ~/.codex/config.toml
[mcp_servers.fhir-synth]
command = "uvx"
args = ["--from", "git+https://github.com/alvinhenrick/fhir-synth[mcp]", "fhir-synth", "mcp"]
```

### VS Code, Cursor, PyCharm, Claude Desktop

Any MCP client works. The server entry is the same everywhere:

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

(VS Code puts this under `"servers"` in `.vscode/mcp.json`.)

### No MCP? Use the CLI

Agents that can run shell commands don't need the server. The CLI exposes the same operations:

```bash
uv tool install "git+https://github.com/alvinhenrick/fhir-synth"
fhir-synth skills fhir-synth          # the workflow + generator contract, for the agent to read
fhir-synth run gen.py -n 50 --seed 7  # check, run, validate
```

To see a run before writing anything, try the example generator (adults with type 2 diabetes
and three HbA1c results each):

```bash
curl -sO https://raw.githubusercontent.com/alvinhenrick/fhir-synth/main/examples/diabetes_a1c.py
fhir-synth run diabetes_a1c.py -n 20 --seed 1   # writes runs/<name>/resources.ndjson
```

### Keep the prompt, generator and sample together

Ask your coding agent to write a generator for a synthetic cohort. For a local example,
run the included generator and save the scenario with its output.

```bash
fhir-synth run examples/diabetes_a1c.py -n 5 --seed 7 --out runs/demo \
  --prompt "Five patients with type 2 diabetes and three HbA1c results each" --sample 3
fhir-synth run runs/demo/generator.py -n 500 --seed 7 --out runs/larger
```

The first command saves `prompt.txt`, `generator.py`, `resources.ndjson` and `run.json`.
The preview shows the first three resources. The second command reuses the code offline.
On `run`, the prompt records the scenario. To author new code from text, use your coding
agent or `fhir-synth generate "..." --model MODEL --sample 3` with the LLM extra.
Only save prompts containing synthetic information.

## The generator contract

Every generator is one function:

```python
def generate_resources(n: int = 10, seed: int = 0) -> list[dict]:
    rng = random.Random(seed)
    fake = Faker(); fake.seed_instance(seed)
    ...
    return resources  # plain FHIR JSON dicts: {"resourceType": "Patient", "id": ..., ...}
```

Same `n` and `seed` → identical output. That rules out `uuid4()`, `datetime.now()`, the global `random`
module and Faker's relative-date helpers. Use `uuid.UUID(int=rng.getrandbits(128), version=4)` and a fixed
anchor date instead. `fhir-synth run` enforces this twice: a static check catches the common mistakes
with a fix hint, and a second execution catches the rest.

Resources are plain dicts. fhir-synth validates every one against its
[`fhir.resources`](https://github.com/nazrulworld/fhir.resources) model after the run and reports every
bad field with its path, so the agent fixes them all in one pass instead of one per attempt.

## What's in the box

**MCP server** (`fhir-synth mcp`)

| Tool | What it does |
|---|---|
| `list_skills`, `get_skill` | Clinical knowledge: codes, distributions, FHIR traps |
| `fhir_spec` | Fields, types, cardinality and import paths for resource types |
| `run_generator` | Check, run twice, repair references, validate, run any skill checks asked for, rerun at 200 patients, write a run dir |
| `validate_fhir` | Validate any FHIR JSON, Bundle or NDJSON you already have |

Skills are also served through the [MCP skills extension](https://github.com/modelcontextprotocol/ext-skills)
(`skills/list`, `skills/get`, `skill://` resources) for clients that support it. The tools are the fallback
for clients that don't.

**Skills**: 21 built-in, from `patient-variation` and `vitals-and-labs` to `claims-eob`, `sdoh` and `empi`.
`patient-story` writes one patient's history to load onto a patient who already exists elsewhere.
Each is a folder with a `SKILL.md`. Add your own with `--skills-dir`.

**CLI**

```bash
fhir-synth run SCRIPT [-n N] [--seed S] [-v R4B|STU3] [--out DIR] [--bundles] [--meta meta.yaml]
                      [-e local|docker|process] [--check notes|story] [--prompt TEXT] [--sample K]
                      [--probe-n N]                # a pass below N (200) reruns at N, seed + 1
fhir-synth validate PATH              # JSON, Bundle or NDJSON
fhir-synth spec Encounter Observation # what fhir_spec returns
fhir-synth skills [NAME]              # list, or print one
fhir-synth mcp                        # stdio MCP server
fhir-synth generate "PROMPT" --model M  # headless; needs the [llm] extra
fhir-synth --version
```

Exit code is non-zero when a run fails, so `fhir-synth run` drops into CI as is.

## Output

```
runs/brave-phoenix/
  generator.py        the script that produced this data
  resources.ndjson    one resource per line (Bulk Data style)
  run.json            ok, stage, problems, counts, determinism, anchor, code hash, seconds
  bundles/            with --bundles: one transaction Bundle per patient, PUT Type/id
```

`PUT` entries make the bundles idempotent: load them into a FHIR server twice and you still have one copy.

## Sandboxing

| Executor | Isolation | Use when |
|---|---|---|
| `local` (default) | smolagents AST interpreter, import allowlist, no filesystem/network. Guards against accidents, not a security boundary | Day to day |
| `docker` | `--network none --read-only`, memory/CPU/PID limits, non-root | Untrusted generators |
| `process` | None. Plain subprocess. | Generators you've reviewed, for speed |

## Metadata

Stamp security labels, tags, profiles or `source` on every resource without touching the generator:

```bash
fhir-synth run gen.py --meta examples/meta-restricted.yaml
```

## Headless generation

For pipelines without an agent, `fhir-synth generate` runs the same loop with any
[LiteLLM](https://docs.litellm.ai/docs/providers) model. That includes OpenAI, Anthropic, Bedrock,
Vertex and local Ollama:

```bash
uv tool install "git+https://github.com/alvinhenrick/fhir-synth[llm]"
fhir-synth generate "5 patients with asthma and an albuterol prescription" --model anthropic/claude-sonnet-4-5
```

It picks relevant skills, writes a generator, runs it, and feeds any problems back for up to three
attempts. A generator that passes is also run at 200 patients, so code in a branch only some
patients reach is checked before you scale up. Keys come from the provider's usual environment variables (or a `.env` file).

## Python API

```python
from fhir_synth import run_generator, validate

report = run_generator(open("gen.py").read(), n=100, seed=1)
report.ok, report.stage, report.problems, report.validation["resource_counts"]

validate(resources)  # {"ok": ..., "errors": [...], "us_core_compliance": ...}
```

## How well does it work?

`eval/` has 31 cases with checkable expectations: diabetes labs, Medicare claims, pediatric
immunizations, longitudinal COPD, care teams, clinical notes with an answer key, patient stories
(diabetes, pregnancy, a child's asthma flare, a heart failure admission) to load onto an existing patient, and population mixes scored against published prevalence and lab-control figures. A run passes only if it's
valid, deterministic, on request, clinically consistent (ages, event order, trajectories), holds
up at 500–1,000 patients, and, where the case has them, matches the population figures and has
notes that agree with the coded data.

- **A coding agent with the skills** (Claude Sonnet in Claude Code, over MCP, 3 runs per case):
  93 of 93 runs pass on 31 cases, as of the 200-patient rerun in `run_generator` (December 31,
  2026). Before that rerun it was 91 of 93.
- **The headless loop** (DeepSeek, 3 runs per case): under the patient-level checks added
  in 2.9, 70 of 84 runs pass (83%) as of 2.12.0, with 17 of 28 cases passing all three.
  Fixed counts and clinical notes fail most often.

See [Evaluation](https://alvinhenrick.github.io/fhir-synth/evaluation/) for what each check means
and what the numbers don't tell you, and [eval/README.md](eval/README.md) for how to run it.

## Limits worth knowing

- **Nothing checks the data against your request.** Every run is checked for valid FHIR, codes,
  plausible values, dates in order and notes that agree with the coded data. Whether it has the
  30% with CKD or the falling HbA1c you asked for isn't checked at run time; only the eval does
  that, with checks written by hand. (Checks written by a model from the request failed good
  data about half the time; see `design/skill-checks.md`.) Put the numbers you care about in the
  request and look at the output.
- **Terminology checks are offline.** They catch codes that can't be right (bad LOINC/SNOMED/NPI
  check digits, malformed ICD-10/RxNorm/CVX/CPT, `code` fields outside their required value set),
  but a real code used for the wrong concept still passes. The code tables in the built-in skills
  are verified against a terminology server; a generator can still use codes that aren't in them.
- **Plausibility covers what it has data for.** Values outside physiological limits, wrong units,
  sex-specific codes on the wrong sex and similar are rejected, but only for the codes and units
  in its tables. Passing means nothing it knows how to check is wrong.
- **Note checks match text.** They catch a wrong value, age, sex or another patient's name in a
  note; they don't judge whether the note is clinically right.
- US Core compliance is reported but advisory.
- R4B and STU3 only; no R5.

## Development

```bash
uv sync --all-extras
uv run pytest
uv run ruff check src tests && uv run mypy src
```

## License

MIT
