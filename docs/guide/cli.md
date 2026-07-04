# CLI Reference

## `fhir-synth generate`

End-to-end: prompt → LLM → code → execute → NDJSON.

```bash
fhir-synth generate "10 diabetic patients with HbA1c observations"
```

### Output Structure

All outputs are saved to `runs/` with an auto-generated Docker-style name (e.g. `brave_phoenix`).
Each run creates its own directory:

```
runs/brave_phoenix/
  prompt.txt              ← the user's prompt
  brave_phoenix.py        ← generated Python code
  brave_phoenix.ndjson    ← NDJSON data (one patient bundle per line)
  patient_001.json        ← (with --split) per-patient JSON files
  patient_002.json
```

### Options

| Flag | Default | Description |
|------|---------|-------------|
| `-p` / `--provider` | `gpt-4` | LLM model/provider |
| `--fhir-version` | `R4B` | FHIR version: `R4B`, `STU3` (case-insensitive) |
| `--split` | off | Also write per-patient JSON files into the run directory |
| `--empi` | off | Include EMPI Person→Patient linkage |
| `--persons` | `1` | Number of Persons (EMPI) |
| `--systems` | `emr1,emr2` | Comma-separated EMR system ids (EMPI) |
| `--no-orgs` | off | Skip Organization resources (EMPI) |
| `--meta-config` | — | Path to metadata YAML config file |
| `-e` / `--executor` | `local` | Execution backend: `local`, `docker`, `e2b`, or `blaxel` |
| `--aws-profile` | — | AWS profile for Bedrock |
| `--aws-region` | — | AWS region for Bedrock |
| `--skills-dir` | — | Directory with user-provided `SKILL.md` skills |
| `--selector` | `semantic` | Skill selection: `semantic` (cosine via fastembed) or `keyword` (fuzzy token overlap) |
| `--score-threshold` | `0.5` | Minimum cosine similarity 0.0–1.0 (semantic only) |
| `--context` | — | Path to NDJSON/JSON with existing resources for stateful generation |
| `--pipeline` | `default` | Generation pipeline: `default` (single-stage) or `dspy` (two-stage clinical planning) |
| `--compiled-program` | — | Path to compiled DSPy program JSON (from `dspy.save`). Only used with `--pipeline dspy`. |
| `--validate` / `--no-validate` | off | Check generated codes against a FHIR terminology server (see [Terminology validation](#terminology-validation)) |
| `--tx-server` | `https://tx.fhir.org/r4` | FHIR terminology server base URL (used with `--validate`) |
| `--cache` / `--no-cache` | off | Cache LLM calls on prompt + model + params so re-runs cost **$0 tokens** |
| `--seed` | — | Seed for best-effort reproducible generation |

All executor backends are powered by [smolagents](https://huggingface.co/docs/smolagents).

### Terminology validation

By default, generation runs offline structural validation (Pydantic models, US
Core must-support, and cross-resource reference integrity). Pass `--validate` to
additionally check every code against a live FHIR terminology server's
`$validate-code` — this catches **hallucinated codes** (a code that is a valid
string but not a real LOINC / RxNorm / SNOMED / CVX concept), which structural
validation cannot detect.

```bash
# Verify all generated codes are real, via the public HL7 terminology server
fhir-synth generate "10 diabetic patients with HbA1c labs" --validate

# Point at your own terminology server
fhir-synth generate "10 patients" --validate --tx-server https://tx.example.org/r4
```

It is **off by default** (it adds network calls) and degrades gracefully: if the
terminology server is unreachable, affected codes are reported as `unknown`
rather than failing the run.

### Reproducibility & cost

`fhir-synth` generates a **script** that produces your data, so the LLM cost is
paid once per dataset *shape* — the same script then makes 10 or 10,000 records
for free. Two flags sharpen that:

```bash
# Cache LLM calls — an identical prompt+model+params never hits the API twice
fhir-synth generate "10 diabetic patients" --cache

# Seed for best-effort reproducibility (forwarded to the model + generators)
fhir-synth generate "10 diabetic patients" --seed 42
```

> **Note:** LLM `seed` is best-effort — providers do not guarantee bit-identical
> output across model versions. The hard guarantee is that the *generated script*
> replays to identical data every time.

### Examples

```bash
# Basic usage — output in runs/brave_phoenix/
fhir-synth generate "10 diabetic patients with HbA1c observations"

# Split into per-patient JSON files alongside the NDJSON
fhir-synth generate "10 diabetic patients with HbA1c observations" --split

# EMPI: Person → Patient linkages across EMR systems
fhir-synth generate "EMPI dataset" --empi --persons 3

# Apply metadata (security labels, tags, profiles) from YAML
fhir-synth generate "20 patients" --meta-config examples/meta-normal.yaml

# Mock provider — no API key needed, great for testing
fhir-synth generate "5 patients" --provider mock

# Sandboxed execution backends
fhir-synth generate "5 patients" --executor docker   # Docker container
fhir-synth generate "5 patients" --executor e2b      # E2B cloud sandbox
fhir-synth generate "5 patients" --executor blaxel   # Blaxel cloud sandbox

# Generate STU3 resources instead of R4B
fhir-synth generate "10 patients with diabetes" --fhir-version stu3

# Stateful generation: add follow-ups to existing patients
fhir-synth generate "follow-up visits with HbA1c labs" \
  --context runs/brave_phoenix/brave_phoenix.ndjson

# Custom skills directory
fhir-synth generate "5 lung cancer patients" --skills-dir ~/.fhir-synth/skills

# Force keyword (zero-ML, deterministic) skill selection
fhir-synth generate "5 patients" --selector keyword

# Semantic selection (default) with a custom cosine threshold
fhir-synth generate "5 patients" --score-threshold 0.6

# AWS Bedrock provider
fhir-synth generate "5 patients" \
  --provider bedrock/us.anthropic.claude-3-5-sonnet-20241022-v2:0 \
  --aws-profile my-profile --aws-region us-east-1

# DSPy two-stage pipeline (uncompiled — works without optimization)
fhir-synth generate "5 diabetic patients with labs" --pipeline dspy

# DSPy with a compiled program (from fhir-synth optimize)
fhir-synth generate "5 diabetic patients" \
  --pipeline dspy --compiled-program runs/optimized_pipeline.json
```

### Environment Variables

| Variable | Used by | Description |
|----------|---------|-------------|
| `OPENAI_API_KEY` | `--provider gpt-4` | OpenAI API key |
| `ANTHROPIC_API_KEY` | `--provider claude-*` | Anthropic API key |
| `E2B_API_KEY` | `--executor e2b` | API key for [E2B](https://e2b.dev) cloud sandbox |

---

## `fhir-synth codegen`

Generate executable Python code from a prompt (without bundling or NDJSON output).

```bash
# Generate code only
fhir-synth codegen "Create 50 patients" --out code.py

# Generate and execute
fhir-synth codegen "Create 50 patients" --out code.py --execute

# Execute with Docker isolation
fhir-synth codegen "Create 50 patients" --out code.py --execute --executor docker
```

---

## `fhir-synth optimize`

Optimize the two-stage DSPy pipeline using `BootstrapFewShot`. Produces a compiled program with few-shot demos that improves generation quality for your specific domain.

```bash
# Default — BootstrapFewShot (fast, ~$2 with gpt-4o)
fhir-synth optimize --provider gpt-4o

# More demos, custom training dir
fhir-synth optimize --provider gpt-4o --max-demos 5 --training-dir runs/my_training

# MIPROv2 — optimizes instructions, better for domain-specific use (~$0.80 with DeepSeek)
fhir-synth optimize --optimizer miprov2 --provider deepseek/deepseek-chat --num-trials 10

# MIPROv2 medium (more thorough)
fhir-synth optimize --optimizer miprov2 --provider deepseek/deepseek-chat --num-trials 25

# Save to a custom path
fhir-synth optimize --provider deepseek/deepseek-chat --output runs/my_compiled.json
```

| Option | Default | Description |
|--------|---------|-------------|
| `--provider` / `-p` | `gpt-4o-mini` | LLM for optimization |
| `--optimizer` | `bootstrap` | `bootstrap` (BootstrapFewShot) or `miprov2` (optimizes instructions) |
| `--max-demos` | `3` | Max bootstrapped few-shot demos |
| `--num-trials` | `10` | Number of optimization trials (MIPROv2 only) |
| `--training-dir` / `-t` | auto | Directory with `*_prompt.txt` training pairs |
| `--output` / `-o` | `runs/optimized_pipeline.json` | Output path for compiled program |

DSPy (`>=3.2.1`) ships as a core dependency, so no extra install is needed.

---

## `fhir-synth bundle`

Create a FHIR Bundle from existing NDJSON resources.

```bash
fhir-synth bundle --resources data.ndjson --out bundle.json --type transaction
```
