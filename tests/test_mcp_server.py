"""MCP server over the real protocol, in-process."""

import asyncio
import hashlib
import json
from pathlib import Path
from typing import Any, Literal

import pytest

pytest.importorskip("mcp")

from mcp import Client  # noqa: E402
from mcp_types import PaginatedRequestParams, Request  # noqa: E402
from pydantic import TypeAdapter  # noqa: E402

from fhir_synth.mcp_server import SKILLS_EXTENSION, GetSkillParams, build_server  # noqa: E402


class ListSkills(Request[PaginatedRequestParams | None, Literal["skills/list"]]):
    method: Literal["skills/list"] = "skills/list"
    params: PaginatedRequestParams | None = None


class GetSkill(Request[GetSkillParams, Literal["skills/get"]]):
    method: Literal["skills/get"] = "skills/get"
    params: GetSkillParams


_DICT = TypeAdapter(dict[str, Any])


def _run(coro_fn: Any, tmp_path: Path) -> Any:
    async def main() -> Any:
        async with Client(build_server(runs_dir=tmp_path / "runs")) as client:
            return await coro_fn(client)

    return asyncio.run(main())


def _text(result: Any) -> str:
    return "".join(c.text for c in result.content if getattr(c, "text", None))


def _json(result: Any) -> Any:
    if result.structured_content is not None:
        sc = result.structured_content
        return sc.get("result", sc) if isinstance(sc, dict) else sc
    return json.loads(_text(result))


def test_advertises_skills_extension(tmp_path: Path) -> None:
    caps = _run(lambda c: asyncio.sleep(0, c.server_capabilities), tmp_path)
    assert caps.resources is not None
    assert SKILLS_EXTENSION in (caps.extensions or {})


def test_skills_list_matches_sep_2640(tmp_path: Path) -> None:
    result = _run(lambda c: c.session.send_request(ListSkills(), _DICT), tmp_path)
    assert result["resultType"] == "complete" and result["cacheScope"] == "public"
    by_name = {s["frontmatter"]["name"]: s for s in result["skills"]}
    meta = by_name["fhir-synth"]
    assert meta["uri"] == "skill://fhir-synth/SKILL.md"
    uris = {r["uri"] for r in meta["resources"]}
    assert "skill://fhir-synth/references/terminology.md" in uris
    entry = next(r for r in meta["resources"] if r["uri"] == meta["uri"])
    on_disk = (
        Path(__file__).parents[1] / "src/fhir_synth/skills/builtin/fhir-synth/SKILL.md"
    ).read_bytes()
    assert entry["digest"] == "sha256:" + hashlib.sha256(on_disk).hexdigest()
    assert entry["size"] == len(on_disk)


def test_skills_get_and_unknown_uri(tmp_path: Path) -> None:
    async def go(c: Client) -> tuple[dict[str, Any], str]:
        ok = await c.session.send_request(
            GetSkill(params=GetSkillParams(uri="skill://empi/SKILL.md")), _DICT
        )
        try:
            await c.session.send_request(
                GetSkill(params=GetSkillParams(uri="skill://nope/SKILL.md")), _DICT
            )
            err = ""
        except Exception as exc:  # noqa: BLE001
            err = str(exc)
        return ok, err

    ok, err = _run(go, tmp_path)
    assert ok["skill"]["frontmatter"]["name"] == "empi"
    assert "Unknown skill URI" in err


def test_skill_resource_readable(tmp_path: Path) -> None:
    result = _run(lambda c: c.read_resource("skill://fhir-synth/SKILL.md"), tmp_path)
    assert "generate_resources(n: int" in result.contents[0].text


def test_tool_fallbacks_for_skills(tmp_path: Path) -> None:
    async def go(c: Client) -> tuple[Any, str]:
        listed = await c.call_tool("list_skills", {})
        body = await c.call_tool(
            "get_skill", {"name": "fhir-synth", "file": "references/reference-map.md"}
        )
        return _json(listed), _text(body)

    listed, body = _run(go, tmp_path)
    assert any(s["name"] == "fhir-synth" for s in listed)
    assert "Encounter.subject" in body


def test_fhir_spec_tool(tmp_path: Path) -> None:
    text = _text(
        _run(lambda c: c.call_tool("fhir_spec", {"resource_types": ["Encounter"]}), tmp_path)
    )
    assert "class_fhir" in text and "from fhir.resources.R4B.encounter import Encounter" in text


def test_run_generator_tool_by_path(tmp_path: Path, good_generator: str) -> None:
    script = tmp_path / "gen.py"
    script.write_text(good_generator)
    out = _json(
        _run(
            lambda c: c.call_tool(
                "run_generator", {"path": str(script), "n": 2, "seed": 5, "prompt": "Two patients"}
            ),
            tmp_path,
        )
    )
    assert out["ok"] and out["resource_count"] == 6 and len(out["sample"]) == 3
    assert out["anchor"] == "2025-01-01"
    assert (Path(out["run_dir"]) / "resources.ndjson").exists()
    assert (Path(out["run_dir"]) / "prompt.txt").read_text() == "Two patients"


def test_run_generator_tool_reports_problems(tmp_path: Path) -> None:
    code = "def generate_resources():\n    return []"
    out = _json(_run(lambda c: c.call_tool("run_generator", {"code": code}), tmp_path))
    assert not out["ok"] and out["stage"] == "checks" and "run_dir" not in out


# Fine for the first 150 patients; patient 150 onward hits a made-up SNOMED code.
RARE_BRANCH = """
def generate_resources(n: int = 3, seed: int = 0) -> list[dict]:
    out = [{"resourceType": "Patient", "id": f"p{i}", "gender": "male",
            "birthDate": "1970-01-01"} for i in range(n)]
    if n > 150:
        out.append({"resourceType": "Condition", "id": "c", "subject": {"reference": "Patient/p0"},
                    "code": {"coding": [{"system": "http://snomed.info/sct", "code": "85221008"}]}})
    return out
"""


def test_run_generator_tool_reruns_at_200_patients(tmp_path: Path) -> None:
    out = _json(
        _run(lambda c: c.call_tool("run_generator", {"code": RARE_BRANCH, "n": 5}), tmp_path)
    )
    assert not out["ok"] and "n=200, seed=1 (it passed with n=5, seed=0)" in out["stage"]
    assert any("85221008" in p for p in out["problems"])
    assert "run_dir" in out  # the data asked for is still written


def test_validate_fhir_tool(tmp_path: Path) -> None:
    payload = json.dumps({"resourceType": "Patient", "id": "p", "birthDate": "yesterday"})
    out = _json(_run(lambda c: c.call_tool("validate_fhir", {"payload": payload}), tmp_path))
    assert not out["ok"] and out["invalid"] == 1


def test_run_generator_tool_runs_skill_checks(tmp_path: Path) -> None:
    import sys

    sys.path.insert(0, str(Path(__file__).parent))
    from test_skill_checks import note_gen

    async def go(c: Client) -> tuple[Any, Any]:
        listed = await c.call_tool("list_skills", {})
        args = {"code": note_gen(key=False), "n": 2, "checks": ["notes"]}
        return _json(listed), _json(await c.call_tool("run_generator", args))

    listed, out = _run(go, tmp_path)
    assert next(s for s in listed if s["name"] == "clinical-notes")["checks"] == ["notes"]
    assert not out["ok"] and out["stage"] == "skill checks"
