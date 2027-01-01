"""fhir-synth MCP server: knowledge and a judge, no LLM of its own.

The host model (Claude Code, Codex, Cursor, Copilot, ...) writes the generator;
this server gives it the domain skills, FHIR field lookups, and a deterministic
`run_generator` that executes, checks and validates the script.

Skills are served three ways, same content:
  * SEP-2640 skills extension (`io.modelcontextprotocol/skills`): skills/list, skills/get
  * plain resources at skill://<name>/<file>
  * tools `list_skills` / `get_skill`, for clients that support neither of the above

Run with `fhir-synth mcp` (see `fhir-synth mcp --help` for flags).
"""

import hashlib
import json
import mimetypes
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mcp.server.extension import Extension, MethodBinding, ResourceBinding
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.resources.types import TextResource
from mcp.shared.exceptions import MCPError
from mcp_types import INVALID_PARAMS, PaginatedRequestParams, RequestParams

from fhir_synth import __version__
from fhir_synth.naming import create_run_dir
from fhir_synth.output import read_resources
from fhir_synth.runner import probe_at_scale, write_run
from fhir_synth.runner import run_generator as _run_generator
from fhir_synth.skills import Skill, SkillLoader
from fhir_synth.spec import import_guide, set_fhir_version, spec_summary
from fhir_synth.validation import parse_payload, validate

SKILLS_EXTENSION = "io.modelcontextprotocol/skills"
_TTL_MS = 3_600_000
_SKIP = {"__init__.py", "__pycache__"}


@dataclass(frozen=True)
class SkillFile:
    uri: str
    path: Path
    data: bytes

    @property
    def entry(self) -> dict[str, Any]:
        return {
            "uri": self.uri,
            "digest": "sha256:" + hashlib.sha256(self.data).hexdigest(),
            "size": len(self.data),
        }


def _skill_files(skill: Skill) -> list[SkillFile]:
    root = Path(skill.path).parent
    files = [
        p
        for p in sorted(root.rglob("*"))
        if p.is_file() and not (set(p.relative_to(root).parts) & _SKIP)
    ]
    return [
        SkillFile(f"skill://{skill.name}/{p.relative_to(root).as_posix()}", p, p.read_bytes())
        for p in files
    ]


class SkillCatalog:
    """Built-in + user skills with their files, addressable by skill:// URI."""

    def __init__(self, skill_dirs: list[Path] | None = None) -> None:
        self.skills = SkillLoader(user_dirs=skill_dirs).discover()
        self.files = {s.name: _skill_files(s) for s in self.skills}

    def entry(self, skill: Skill) -> dict[str, Any]:
        frontmatter: dict[str, Any] = {"name": skill.name, "description": skill.description}
        if skill.resource_types:
            frontmatter["resource_types"] = list(skill.resource_types)
        return {
            "uri": f"skill://{skill.name}/SKILL.md",
            "frontmatter": frontmatter,
            "resources": [f.entry for f in self.files[skill.name]],
        }

    def by_uri(self, uri: str) -> Skill | None:
        return next((s for s in self.skills if f"skill://{s.name}/SKILL.md" == uri), None)

    def read(self, name: str, file: str = "SKILL.md") -> str:
        for f in self.files.get(name, []):
            if f.uri == f"skill://{name}/{file}":
                return f.data.decode("utf-8")
        raise ValueError(f"No file {file!r} in skill {name!r}")


class GetSkillParams(RequestParams):
    uri: str


class SkillsExtension(Extension):
    """SEP-2640: serve agentskills.io skills over MCP resources."""

    identifier = SKILLS_EXTENSION

    def __init__(self, catalog: SkillCatalog) -> None:
        self.catalog = catalog

    def resources(self) -> Sequence[ResourceBinding]:
        out = []
        for skill in self.catalog.skills:
            for f in self.catalog.files[skill.name]:
                mime = (
                    "text/markdown"
                    if f.path.suffix == ".md"
                    else (mimetypes.guess_type(f.path.name)[0] or "text/plain")
                )
                out.append(
                    ResourceBinding(
                        TextResource(
                            uri=f.uri,
                            name=f"{skill.name}/{f.path.name}",
                            description=skill.description if f.path.name == "SKILL.md" else None,
                            mime_type=mime,
                            text=f.data.decode("utf-8"),
                        )
                    )
                )
        return out

    def methods(self) -> Sequence[MethodBinding]:
        async def list_skills(ctx: Any, params: PaginatedRequestParams | None) -> dict[str, Any]:
            return {
                "skills": [self.catalog.entry(s) for s in self.catalog.skills],
                "ttlMs": _TTL_MS,
                "cacheScope": "public",
                "resultType": "complete",
            }

        async def get_skill(ctx: Any, params: GetSkillParams) -> dict[str, Any]:
            skill = self.catalog.by_uri(params.uri)
            if skill is None:
                raise MCPError(INVALID_PARAMS, f"Unknown skill URI: {params.uri}")
            return {
                "skill": self.catalog.entry(skill),
                "ttlMs": _TTL_MS,
                "cacheScope": "public",
                "resultType": "complete",
            }

        return (
            MethodBinding("skills/list", PaginatedRequestParams, list_skills),
            MethodBinding("skills/get", GetSkillParams, get_skill),
        )


INSTRUCTIONS = """\
Generate synthetic FHIR test data by writing a Python generator script.
1. Read the `fhir-synth` skill first (get_skill("fhir-synth")): the contract
   generate_resources(n, seed), sandbox rules, and the field-name traps.
2. Read only the domain skills that match the request (list_skills).
3. Look up fields you're unsure about with fhir_spec. Don't guess.
4. Call run_generator (prefer `path` to a gen.py in the user's repo), passing the
   `checks` of the skills you used (list_skills shows them). Fix what it reports and
   re-run until ok is true. The script is the deliverable: it replays with
   any n/seed, without an LLM.
"""


def build_server(
    *,
    runs_dir: Path = Path("runs"),
    executor: str = "local",
    skill_dirs: list[Path] | None = None,
) -> MCPServer:
    catalog = SkillCatalog(skill_dirs)
    mcp = MCPServer(
        "fhir-synth",
        version=__version__,
        instructions=INSTRUCTIONS,
        extensions=[SkillsExtension(catalog)],
    )

    @mcp.tool()
    def list_skills() -> list[dict[str, Any]]:
        """List the clinical-domain skills (name, description, resource types).

        Read `fhir-synth` first; then only the skills relevant to the request.
        """
        return [
            {
                "name": s.name,
                "description": s.description,
                "resource_types": list(s.resource_types),
                "checks": list(s.checks),
                "files": [f.uri for f in catalog.files[s.name]],
            }
            for s in catalog.skills
        ]

    @mcp.tool()
    def get_skill(name: str, file: str = "SKILL.md") -> str:
        """Return a skill's SKILL.md (or a supporting file, e.g. references/terminology.md)."""
        return catalog.read(name, file)

    @mcp.tool()
    def fhir_spec(resource_types: list[str], fhir_version: str = "R4B") -> str:
        """Exact Python field names, types, cardinality, required fields and import paths
        for FHIR resource types, as the `fhir.resources` models accept them
        (e.g. Encounter.class is `class_fhir`). Use instead of guessing."""
        set_fhir_version(fhir_version)
        return f"{spec_summary(resource_types)}\n\n{import_guide(resource_types)}"

    @mcp.tool()
    def run_generator(
        path: str | None = None,
        code: str | None = None,
        n: int | None = None,
        seed: int = 0,
        fhir_version: str = "R4B",
        meta: dict[str, Any] | None = None,
        bundles: bool = False,
        prompt: str | None = None,
        checks: list[str] | None = None,
    ) -> dict[str, Any]:
        """Check, run (twice, for determinism), repair references and validate a generator.

        Pass `path` to a gen.py on disk (preferred) or the source as `code`.
        `n` = number of patients (default: the script's own default); `seed` makes it
        reproducible. `meta` is a FHIR Meta fragment stamped on every resource
        ({"security": [...], "tag": [...], "profile": [...], "source": "..."}).
        Optional `prompt` saves the synthetic scenario in prompt.txt. Omit private details.
        `checks` runs the named skill checks (the `checks` list_skills shows for the skills
        you used, e.g. ["notes"] for clinical-notes); their problems fail the run.
        A run that passes below 200 patients is run again at 200 with seed + 1, because
        branches only some patients reach can fail; its problems fail the run too.
        Returns ok, the stage it stopped at, problems to fix, counts, a 3-resource sample
        and the run directory holding generator.py, resources.ndjson and run.json.
        """
        if path:
            src = Path(path).expanduser().read_text()
        elif code:
            src = code
        else:
            raise ValueError("Pass either path or code")
        report = _run_generator(
            src,
            n=n,
            seed=seed,
            fhir_version=fhir_version,
            executor=executor,
            meta=meta,
            checks=checks,
        )
        result = report.summary(sample=3)
        if report.ok:
            where, problems = probe_at_scale(
                src, report, n=n, seed=seed, fhir_version=fhir_version, executor=executor, meta=meta
            )
            if problems:
                result.update(ok=False, stage=f"{where} (it passed with n={n}, seed={seed})")
                result["problems"] = problems
        if report.resources:
            run_dir = write_run(
                report, src, create_run_dir(runs_dir), bundles=bundles, prompt=prompt
            )
            result["run_dir"] = str(run_dir.resolve())
        return result

    @mcp.tool()
    def validate_fhir(
        payload: str | dict[str, Any] | list[dict[str, Any]] | None = None,
        path: str | None = None,
    ) -> dict[str, Any]:
        """Validate existing FHIR data: a Bundle, a JSON list, one resource, or NDJSON —
        inline as `payload` or a file `path`. Model validity, reference integrity, US Core."""
        if path:
            resources = read_resources(Path(path).expanduser())
        elif payload:
            # The SDK may hand us JSON already decoded; normalise back to text.
            text = payload if isinstance(payload, str) else json.dumps(payload)
            resources = parse_payload(text)
        else:
            raise ValueError("Pass either payload or path")
        return validate(resources)

    return mcp
