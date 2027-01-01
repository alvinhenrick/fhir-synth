"""fhir-synth CLI.

fhir-synth run gen.py -n 100 --seed 7      # check + run + validate a generator
fhir-synth validate data.ndjson            # validate existing FHIR
fhir-synth spec Encounter Observation      # exact field names / imports
fhir-synth skills [name]                   # list or print domain skills
fhir-synth generate "10 diabetic patients" --model <litellm-model>   # needs [llm]
fhir-synth mcp                             # MCP server over stdio
"""

import json
import sys
from pathlib import Path
from typing import Annotated, Any

import typer
import yaml

from fhir_synth.naming import create_run_dir

app = typer.Typer(
    help="Deterministic synthetic FHIR data from generator scripts.",
    no_args_is_help=True,
    add_completion=False,
)


def _version(value: bool) -> None:
    if value:
        from fhir_synth import __version__

        typer.echo(f"fhir-synth {__version__}")
        raise typer.Exit()


@app.callback()
def _root(
    version: Annotated[
        bool,
        typer.Option("--version", callback=_version, is_eager=True, help="Show the version."),
    ] = False,
) -> None:
    """Deterministic synthetic FHIR data from generator scripts."""


FhirVersion = Annotated[str, typer.Option("--fhir-version", "-v", help="R4B or STU3.")]
Executor = Annotated[
    str,
    typer.Option(
        "--executor", "-e", help="local (sandboxed), docker (isolated), process (trusted, fast)."
    ),
]


def _emit(obj: Any) -> None:
    typer.echo(json.dumps(obj, indent=2, default=str))


def _load_meta(path: Path | None) -> dict[str, Any] | None:
    return yaml.safe_load(path.read_text()) if path else None


@app.command()
def run(
    script: Annotated[Path, typer.Argument(exists=True, dir_okay=False, help="Generator .py")],
    n: Annotated[int | None, typer.Option("-n", help="Patients. Default: script's own.")] = None,
    seed: Annotated[int, typer.Option(help="Same seed ⇒ same data.")] = 0,
    fhir_version: FhirVersion = "R4B",
    executor: Executor = "local",
    out: Annotated[Path | None, typer.Option(help="Output dir. Default: runs/<name>.")] = None,
    bundles: Annotated[
        bool, typer.Option(help="Also write per-patient transaction bundles.")
    ] = False,
    meta: Annotated[Path | None, typer.Option(help="YAML with FHIR meta to stamp.")] = None,
    prompt: Annotated[
        str | None, typer.Option(help="Save this synthetic scenario in prompt.txt.")
    ] = None,
    sample: Annotated[int, typer.Option(min=0, help="Preview the first N resources.")] = 0,
    determinism_check: Annotated[bool, typer.Option(help="Run twice and compare.")] = True,
    timeout: Annotated[int, typer.Option(help="Seconds per execution.")] = 120,
    check: Annotated[
        list[str] | None,
        typer.Option(help="Skill check to run (repeatable), e.g. --check notes."),
    ] = None,
    probe_n: Annotated[
        int,
        typer.Option(min=0, help="Rerun a pass at this many patients, seed + 1. 0 = off."),
    ] = 200,
) -> None:
    """Check, run and validate a generator script; write NDJSON. Exit 1 if not ok.

    A run below --probe-n patients that passes is run again at --probe-n with seed + 1,
    because code in a branch only some patients reach fails only in bigger runs.
    """
    from fhir_synth.runner import probe_at_scale, run_generator, write_run

    code = script.read_text()
    report = run_generator(
        code,
        n=n,
        seed=seed,
        fhir_version=fhir_version,
        executor=executor,
        check_determinism=determinism_check,
        meta=_load_meta(meta),
        timeout=timeout,
        checks=check,
    )
    summary = report.summary(sample=sample)
    if report.ok:
        where, problems = probe_at_scale(
            code,
            report,
            n=n,
            seed=seed,
            probe_n=probe_n,
            fhir_version=fhir_version,
            executor=executor,
            meta=_load_meta(meta),
            timeout=timeout,
        )
        if problems:
            summary.update(ok=False, stage=f"{where} (it passed with n={n}, seed={seed})")
            summary["problems"] = problems
    if report.resources:
        summary["run_dir"] = str(
            write_run(report, code, out or create_run_dir(), bundles=bundles, prompt=prompt)
        )
    _emit(summary)
    raise typer.Exit(0 if summary["ok"] else 1)


@app.command()
def validate(
    path: Annotated[Path, typer.Argument(exists=True, dir_okay=False, help="NDJSON/JSON/Bundle")],
) -> None:
    """Validate existing FHIR data. Exit 1 if any resource is invalid."""
    from fhir_synth.output import read_resources
    from fhir_synth.validation import validate as _validate

    report = _validate(read_resources(path))
    _emit(report)
    raise typer.Exit(0 if report["ok"] else 1)


@app.command()
def spec(
    resource_types: Annotated[list[str], typer.Argument(help="e.g. Encounter Observation")],
    fhir_version: FhirVersion = "R4B",
) -> None:
    """Print exact field names, types and import paths for resource types."""
    from fhir_synth.spec import import_guide, set_fhir_version, spec_summary

    set_fhir_version(fhir_version)
    typer.echo(spec_summary(resource_types))
    typer.echo()
    typer.echo(import_guide(resource_types))


@app.command()
def skills(
    name: Annotated[str | None, typer.Argument(help="Print this skill.")] = None,
    file: Annotated[str, typer.Option(help="Supporting file inside the skill.")] = "SKILL.md",
    skills_dir: Annotated[list[Path] | None, typer.Option(help="Extra skill folders.")] = None,
) -> None:
    """List skills, or print one (start with `fhir-synth skills fhir-synth`)."""
    from fhir_synth.skills import SkillLoader

    loader = SkillLoader(user_dirs=skills_dir)
    if name is None:
        for s in loader.discover():
            typer.echo(f"{s.name:28} {s.description[:100]}")
        return
    skill = loader.get(name)
    if skill is None:
        typer.echo(f"No skill named {name!r}", err=True)
        raise typer.Exit(1)
    typer.echo((Path(skill.path).parent / file).read_text())


@app.command()
def generate(
    prompt: Annotated[str, typer.Argument(help="What data you need, in plain English.")],
    model: Annotated[str, typer.Option(help="Any LiteLLM model string.")],
    n: Annotated[int | None, typer.Option("-n")] = None,
    seed: int = 0,
    fhir_version: FhirVersion = "R4B",
    executor: Executor = "local",
    out: Annotated[Path | None, typer.Option()] = None,
    bundles: bool = False,
    meta: Annotated[Path | None, typer.Option(help="YAML with FHIR meta to stamp.")] = None,
    skills_dir: Annotated[list[Path] | None, typer.Option()] = None,
    max_attempts: int = 3,
    sample: Annotated[int, typer.Option(min=0, help="Preview the first N resources.")] = 0,
    probe_n: Annotated[
        int, typer.Option(help="Also check the generator at this many patients (0 = off).")
    ] = 200,
) -> None:
    """Have an LLM write the generator (needs the `llm` extra). Saves it under runs/."""
    from dotenv import load_dotenv

    from fhir_synth.generate import generate as _generate
    from fhir_synth.runner import write_run

    load_dotenv()
    result = _generate(
        prompt,
        model=model,
        n=n,
        seed=seed,
        fhir_version=fhir_version,
        executor=executor,
        skill_dirs=skills_dir,
        max_attempts=max_attempts,
        meta=_load_meta(meta),
        probe_n=probe_n,
    )
    run_dir = write_run(
        result.report, result.code, out or create_run_dir(), bundles=bundles, prompt=prompt
    )
    summary = result.report.summary(sample=sample)
    summary.update(run_dir=str(run_dir), attempts=result.attempts, skills=result.skills)
    if result.probe_problems:
        summary["probe_problems"] = result.probe_problems[:15]
    _emit(summary)
    raise typer.Exit(0 if result.report.ok else 1)


@app.command()
def mcp(
    runs_dir: Annotated[Path, typer.Option(help="Where run_generator writes runs.")] = Path("runs"),
    executor: Executor = "local",
    skills_dir: Annotated[list[Path] | None, typer.Option(help="Extra skill folders.")] = None,
) -> None:
    """Serve skills, fhir_spec, run_generator and validate_fhir over MCP (stdio)."""
    try:
        from fhir_synth.mcp_server import build_server
    except ImportError:
        typer.echo('MCP needs: pip install "fhir-synth[mcp]"', err=True)
        raise typer.Exit(1)
    build_server(runs_dir=runs_dir, executor=executor, skill_dirs=skills_dir).run()


def main() -> None:  # pragma: no cover
    app(sys.argv[1:])


if __name__ == "__main__":  # pragma: no cover
    main()
