# fhir-synth v2 — less machinery, easier to adopt

Status: implemented on `v2-first-principles` · 2026-12-09. The "What shipped" section at the end is the source of truth where it differs from the proposal above.

## TL;DR

The MCP server today runs **a second LLM inside the tool**. When the client is Claude (the main
MCP use case) that means two models, two bills, an API key pasted into the MCP config, and the
inner model never sees the conversation. Flip it:

- **The host model writes the generator. fhir-synth supplies knowledge and a judge.**
  Skills go out over MCP (SEP-2640). The tools turn deterministic: look up the spec, run, validate.
  No API key, no LiteLLM, no DSPy and no embeddings on the MCP path.
- **Make the generated script the product.** It becomes `generate_resources(n, seed)`: seeded,
  reproducible, scalable. The LLM writes it once, then it produces 10 or 100k patients for free.
  That is the real answer to Synthea, not prompt-to-JSON.
- **Cut what hasn't earned its place.** Roughly a quarter to a third of `src/` (DSPy pipeline + selector + optimize cmd) and most of the install weight goes
  away or moves behind extras.

## What's there today (8.2k LOC in src)

| Area | LOC | Verdict |
|---|---|---|
| `code_generator/` (prompts, executors, validation, repair) | 2.6k | **Core. Keep.** Validation, reference repair and the spec are the moat. |
| `pipeline/` (DSPy two-stage, evaluator, enricher) + `optimize` cmd + 1.4 MB compiled programs | 1.6k | **Move to an extra or delete.** No eval is checked in that shows it beats single-stage. |
| `skills/selector.py` (fastembed semantic + fuzzy keyword) | 0.4k | **Delete.** The model picks skills from their descriptions, as agentskills intends. |
| `fhir_spec.py` | 0.7k | **Core. Expose as an MCP tool.** |
| `mcp/server.py` | 0.6k | **Rewrite smaller** (see below). |
| `cli.py` (generate / codegen / optimize / bundle, ~20 flags) | 0.7k | **Shrink** to `generate`, `run`, `validate`, `mcp`. |
| Executors: local, docker, e2b, blaxel | — | Keep local + docker. Drop blaxel. Keep e2b only if someone uses it. |

The install weight is a bigger adoption tax than the LOC. Core deps include `dspy`, `litellm`,
`fastembed` (downloads an ONNX model on first run), `numpy`, `boto3` and `smolagents`. Someone
trying it via MCP pays for all of that and then still needs an API key.

## Proposed shape

```
fhir-synth (core, small)          deps: fhir.resources, pydantic, faker, pyyaml, smolagents
  spec        field/type/US Core introspection per resource (R4B, STU3)
  skills      SKILL.md loader (built-in + user dirs). No selection logic.
  run         execute generator in sandbox → repair refs → validate → bundle/NDJSON
  validate    pydantic + choice-type + reference integrity + US Core

fhir-synth[llm]                   + litellm   → headless CLI `generate` (CI, no host model)
fhir-synth[mcp]                   + mcp       → server below
fhir-synth[docker|e2b]            sandbox backends
(DSPy pipeline removed — see Eval results)
```

### MCP server v2: knowledge + judge, no inner LLM

**Skills (SEP-2640, `io.modelcontextprotocol/skills`):** serve every built-in and user SKILL.md
at `skill://<name>/SKILL.md`, via `skills/list` / `skills/get` / `resources/read`. The host loads
only what it needs (progressive disclosure). The system prompt sections (`prompts/system/*.md`:
hard rules, sandbox, reference map, terminology) become **one `fhir-synth` meta-skill**. That
skill holds the generator contract and links the domain skills.

Client support for the extension is still rolling out. So we also expose the same content as
plain resources plus a `get_skill(name)` tool fallback. That costs one function.

**Tools (all deterministic):**

| Tool | Does |
|---|---|
| `fhir_spec(resource_type, version)` | Fields, types, cardinality, US Core must-support. Lets the model look up fields instead of guessing. In the eval, 2 of 3 host retries came from one trap: Encounter's field is `class_fhir` (alias `class`), and the model guessed `class_`. |
| `run_generator(code, n, seed, version, meta?)` | Static checks → sandbox exec → `repair_references` → validate → write `runs/<name>/` → return counts, quality score, **actionable errors**, small sample. |
| `validate_fhir(payload \| path)` | As today. |
| `list_runs` / `get_run` | As today. |

The self-healing loop doesn't go away. It moves to the host model, which reads the
`run_generator` errors and edits its own code with the full conversation in view. Today that loop
lives in `CodeGenerator._retry_with_error` and `TwoStagePipeline`.

**Config:** zero for the default path. `uvx fhir-synth mcp` (or
`claude mcp add fhir-synth -- uvx fhir-synth mcp`) and it works.

### The generator contract (the Synthea answer)

```python
def generate_resources(n: int = 10, seed: int = 0) -> list[dict]:
    rng = random.Random(seed); fake = Faker(); fake.seed_instance(seed)
    now = ANCHOR_DATE  # fixed, never datetime.now()
    ...
```

- **Deterministic.** Same `(code, n, seed)` gives byte-identical output, so it works in CI and in
  golden-file tests. Today's run scripts call `uuid4()` and `datetime.now()`, so each replay
  differs.
- **Scales without the LLM.** `fhir-synth run gen.py -n 50000 --seed 7` streams NDJSON.
- **Population realism lives in the script.** Prevalence, age and sex distributions and
  comorbidity correlations come from the skills, not from asking the LLM for "10 patients" one at
  a time.
- The validator enforces the contract: `uuid4`/`now()` are rejected, and the signature is
  checked.

This is where we're *not* trying to be Synthea. Synthea's value is curated, epidemiologically
calibrated disease modules. We win on "describe the cohort you need for your test, get a
reproducible generator in 30 seconds", plus custom shapes Synthea can't express: your profiles,
your tags, EMPI linkage, deliberately dirty data (the `edge-cases` skill).

## Adoption gaps (beyond MCP)

1. **Not on PyPI.** Install is `git+https://…`, and the classifier says "Production/Stable". Publish
   so `uvx fhir-synth` works. This is the single biggest friction point.
2. **No "first 60 seconds" path.** The README opens with `OPENAI_API_KEY` and defaults to
   `gpt-4`, while MCP defaults to `claude-sonnet-4-5`, so the two disagree. Lead with the MCP
   one-liner. Ship 3–4 committed example generators (`examples/generators/diabetes.py`,
   `empi.py`, `dirty-data.py`) that run with **no LLM at all**.
3. **No way to load the output anywhere.** Add `fhir-synth push runs/x --to http://localhost:8080/fhir`
   (a transaction Bundle POST to HAPI or a similar server). That shows it works end to end.
4. **No quality evidence.** No checked-in eval compares single-stage, DSPy and host-model.
   We need one before keeping any of the optimizer machinery (see open decision 1).
5. **Docs drift.** The README says 16 built-in skills in one place and 17 in another. It links
   `examples/optimize_pipeline.py`, which doesn't exist. The docs and README duplicate each
   other. After the cut, write one short README with the deep material in mkdocs.

## Repo hygiene (cheap, do first)

- `examples/training_examples_diverse.zip` (8.8 MB) is tracked in git. It's DSPy training data,
  so move it to a release asset or delete it.
- `examples/{miprov2,bootstrap_few_shot}.json` duplicate `src/fhir_synth/data/`. Delete one copy.
- `skills/oncology-comprehensive/SKILL.md` names a specific platform ("Claret") in a public repo.
  Make it generic, or move it out if it belongs to a client. It also reuses SNOMED `254878006` for
  both fallopian-tube and endometrial cancer. At least one of those is wrong. Check it before it
  teaches the model a bad code.
- The module-global `_SkillState` / `reset_skills()` exists only because skill config is global.
  The rewrite passes skills explicitly and deletes it.

## Operability

- **Observability:** every `run_generator` call writes `runs/<name>/run.json` with code hash,
  n, seed, version, validation summary and duration. `list_runs` reads that, not a directory scan.
- **Failure modes:** sandbox timeouts and resource caps are explicit `run_generator` args with
  sane defaults. The local AST executor is *not* a security boundary against a hostile model.
  Document that and make docker the recommendation for untrusted prompts.
- **Cost:** the MCP path drops to $0 of our own LLM spend. The headless CLI is one call plus
  retries, as today.

## Migration plan (each step shippable)

1. **Hygiene:** drop the zip and duplicate JSON, fix the doc drift, publish to PyPI.
2. **Contract:** add `n`/`seed` to the generator contract, the determinism checks and `fhir-synth run`.
3. **MCP v2:** add `fhir_spec` and `run_generator`, serve skills. Remove `generate_fhir_data` and
   every `FHIR_SYNTH_PROVIDER` / `_PIPELINE` / `_COMPILED` env var outright. No compatibility
   release (decided 2026-12-09).
4. **Cut:** remove the selector and fastembed, move litellm to `[llm]`, act on the DSPy decision.
5. **Adoption:** example generators, `push`, rewrite the README.

## Eval results (2026-12-09)

Harness: `eval/` holds 15 cases, each with checkable expectations: exact patient count, required
resource types, and required codes (LOINC/SNOMED/ICD/CVX). Every arm is scored by the same
`GenerationEvaluator` plus that adherence check. Pipeline arms ran on `deepseek/deepseek-chat`;
the Anthropic and OpenAI keys in `.env` are invalid, and Bedrock isn't available. The host arm
ran as Claude Code subagents (Sonnet), with only the skills folder and `eval/run_generator.py`.
Run it with `python eval/run_eval.py --arm <arm>` and summarize with `python eval/summarize.py`.

| arm | success | quality | adherence | avg sec | $ (15 cases) |
|---|---|---|---|---|---|
| single-stage (DeepSeek) | 15/15 | 0.986 | 1.00 | 9 | 0.10 |
| host agent: Claude Code + skills + `run_generator` | 15/15 | 1.000 | 1.00 | ~25 wall | n/a (subscription) |
| DSPy arms (DeepSeek) | see `eval/results` | ≤1.0 | ≤1.0 | 34–65 | — |

What it says:
- **DSPy cannot win on this suite.** Single-stage already scores at the ceiling. DSPy is 4–7×
  slower, has parse and truncation failures (`AdapterParseError`, 8192-token truncation), and its
  compiled programs were saved with dspy 3.1.3 while the lock is on 3.5.0. **Decision: delete it.**
- **Host mode works with no inner LLM.** 13/15 passed on the first `run_generator` call. Both
  retries were fixed from the tool's own error text: `base64` blocked by the sandbox, and the
  Encounter `class` field name.
- **The suite is too easy.** Every arm hits the ceiling, and the host agents mostly passed
  without opening a skill (2–5 tool calls per case). It measures "valid and on-request", not
  clinical realism. The next cases should be distributions (prevalence, age curves), longitudinal
  consistency (labs trending with meds), and dirty-data shapes. Those are where skills should earn
  their keep, or be shown not to.

Bugs found along the way:
- `CodeGenerator` calls `llm.generate_text(system_prompt, user_prompt)` against a
  `(prompt, system)` signature (`generator.py:72`, `:214`). The system rules go in as the user
  message and the request as the system prompt. It passed tests and the eval anyway, which says
  how little the prompt plumbing matters at current model strength.
- The sandbox allowlist blocks `base64`, which `Attachment.data` needs (DiagnosticReport,
  DocumentReference).
- `boto3` is declared in core but was missing from the venv, and the venv had drifted from
  `uv.lock`.

## Decisions taken

- No backward compatibility for the inner-LLM MCP path or its env vars.
- DSPy pipeline, `optimize` command and compiled programs: delete.
- Bedrock: no bespoke code. LiteLLM handles it under `[llm]`; `boto3` leaves core.
- Sandboxes: local (guardrail) + docker (isolation). Drop e2b and blaxel.
- Dependencies: loosen `~=` pins holding back faker and coolname, then `uv lock --upgrade` on
  the cleanup branch.

## What shipped

- **src/ went from 8.2k to 3.0k lines.** The modules: `runner` (checks → execute → determinism → validate),
  `sandbox/` (local, docker, process), `validation/`, `spec`, `output`, `skills/`,
  `mcp_server`, `generate` (headless), `cli`.
- **MCP tools:** `list_skills`, `get_skill`, `fhir_spec`, `run_generator`, `validate_fhir`, plus the
  SEP-2640 extension (`skills/list`, `skills/get`, `skill://` resources) on mcp 2.3's Extension API.
  `list_runs`/`get_run` were dropped. `run_generator` returns `run_dir`, and the agent can read files itself.
- **No env vars.** Configuration is CLI flags only. Provider keys are LiteLLM's own.
- **Executors:** `local` (smolagents guardrail), `docker` (rewritten on the docker CLI:
  `--network none --read-only`, resource limits, non-root, image pinned to the installed
  `fhir.resources`/`faker` versions), and `process` (no isolation, for reviewed scripts).
  The docker executor has no automated test because it needs a daemon.
- **Determinism is enforced.** Static checks catch `uuid4`/`now`/`today`/global `random`, and a second run
  catches the rest.
- **Headless CLI kept** behind `[llm]`: single-stage, skill pick by the model, retry with the
  run's problems fed back. That closes the old open decision.
- **Core deps:** fhir.resources, pydantic, faker, dateutil, smolagents, typer, pyyaml, coolname.
  dspy, fastembed, numpy and boto3 are gone. litellm and python-dotenv moved to `[llm]`; mcp>=2.3 is in `[mcp]`.

### v2 eval (same 15 cases)

| arm | ok | deterministic | adherence | US Core (advisory) | $ total | avg s |
|---|---|---|---|---|---|---|
| headless `generate` (DeepSeek) | 15/15 | 15/15 | 0.994 | 0.97 | 0.04 | 9 |
| host agent (Claude Code, Sonnet) | 15/15 | 15/15 | 1.000 | 0.53 | — | — |
| v1 single-stage, for reference | 15/15 | not checked | 1.000 | — | 0.10 | 9 |

14 of the 15 host agents passed on their first `fhir-synth run`. The US Core gap comes from host agents
skipping `patient-variation`, so they leave out Patient identifiers. The meta-skill now names it and the
must-support fields. Rerunning the three worst cases (medicare-claims 0.0, htn-meds 0.4,
mixed-cohort 0.27) brought all three to 1.0, with adherence still 1.0 and each passing on its first run.
The suite saturates. It needs cases for distributions, longitudinal consistency, and dirty data
before it can separate approaches.
