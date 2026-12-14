"""run_generator: the one operation every surface shares."""

from __future__ import annotations

import json
from pathlib import Path

from fhir_synth.runner import run_generator, write_run


def test_good_generator_ok(good_generator: str) -> None:
    r = run_generator(good_generator)
    assert r.ok and r.stage == "done" and r.deterministic is True
    assert r.validation["resource_counts"] == {"Patient": 3, "Encounter": 3, "Observation": 3}


def test_n_and_seed(good_generator: str) -> None:
    a = run_generator(good_generator, n=10, seed=1)
    b = run_generator(good_generator, n=10, seed=1)
    c = run_generator(good_generator, n=10, seed=2)
    assert a.validation["resource_counts"]["Patient"] == 10
    assert a.resources == b.resources
    assert a.resources != c.resources


def test_static_problems_stop_before_running() -> None:
    r = run_generator(
        "import uuid\ndef generate_resources(n=1, seed=0):\n    return [uuid.uuid4()]"
    )
    assert not r.ok and r.stage == "checks" and "uuid4" in r.problems[0]


def test_runtime_nondeterminism_caught_by_double_run() -> None:
    # `from random import random` slips past the static check; the second run catches it.
    code = (
        "from random import random\n"
        "def generate_resources(n=1, seed=0):\n"
        "    return [{'resourceType': 'Patient', 'id': str(random())[2:12]}]"
    )
    r = run_generator(code)
    assert not r.ok and r.stage == "determinism" and r.deterministic is False
    assert "seed=0" in r.problems[0]


def test_execution_error_reported() -> None:
    r = run_generator("def generate_resources(n=1, seed=0):\n    return 1 / 0")
    assert not r.ok and r.stage == "execute" and "division by zero" in r.problems[0]


def test_invalid_resource_reported() -> None:
    code = "def generate_resources(n=1, seed=0):\n    return [{'resourceType': 'Patient', 'id': 'p', 'birthDate': 'yesterday'}]"
    r = run_generator(code)
    assert not r.ok and r.stage == "validate" and "Patient/p" in r.problems[0]


def test_dangling_reference_repaired() -> None:
    code = (
        "def generate_resources(n=1, seed=0):\n"
        "    return [{'resourceType': 'Patient', 'id': 'p1'},\n"
        "            {'resourceType': 'Observation', 'id': 'o1', 'status': 'final',\n"
        "             'code': {'text': 'x'}, 'subject': {'reference': 'Patient/missing'}}]"
    )
    r = run_generator(code)
    assert r.ok and r.references_repaired == 1
    assert r.repair_details == ["Patient/missing → Patient/p1"]


def test_meta_stamped(good_generator: str) -> None:
    meta = {"meta": {"tag": [{"system": "http://example.org/tags", "code": "synthetic"}]}}
    r = run_generator(good_generator, meta=meta)
    assert all(res["meta"]["tag"][0]["code"] == "synthetic" for res in r.resources)


def test_write_run(tmp_path: Path, good_generator: str) -> None:
    r = run_generator(good_generator, n=2)
    out = write_run(r, good_generator, tmp_path / "run", bundles=True)
    lines = (out / "resources.ndjson").read_text().splitlines()
    assert len(lines) == 6 and json.loads(lines[0])["resourceType"] == "Patient"
    assert (out / "generator.py").read_text() == good_generator
    assert json.loads((out / "run.json").read_text())["ok"] is True
    bundles = sorted((out / "bundles").glob("*.json"))
    assert len(bundles) == 2
    assert json.loads(bundles[0].read_text())["type"] == "transaction"


def test_prompt_preview_and_offline_replay(tmp_path: Path, good_generator: str) -> None:
    from typer.testing import CliRunner

    from fhir_synth.cli import app

    script = tmp_path / "source.py"
    script.write_text(good_generator)
    first, replay = tmp_path / "first", tmp_path / "replay"
    args = ["-n", "2", "--seed", "7"]
    cli = CliRunner()
    result = cli.invoke(
        app,
        [
            "run",
            str(script),
            *args,
            "--out",
            str(first),
            "--prompt",
            "Two patients",
            "--sample",
            "2",
        ],
    )
    assert result.exit_code == 0, result.output
    assert len(json.loads(result.stdout)["sample"]) == 2
    assert (first / "prompt.txt").read_text() == "Two patients"
    result = cli.invoke(app, ["run", str(first / "generator.py"), *args, "--out", str(replay)])
    assert result.exit_code == 0, result.output
    assert "sample" not in json.loads(result.stdout)
    assert not (replay / "prompt.txt").exists()
    assert (first / "resources.ndjson").read_bytes() == (replay / "resources.ndjson").read_bytes()


def test_non_json_value_is_a_problem_not_a_crash() -> None:
    code = (
        "import datetime\n"
        "def generate_resources(n=1, seed=0):\n"
        "    return [{'resourceType': 'Patient', 'id': 'p1',\n"
        "             'birthDate': datetime.date(1970, 1, 1)}]"
    )
    r = run_generator(code)
    assert not r.ok and r.stage == "execute"
    assert "birthDate is a date" in r.problems[0] and "isoformat" in r.problems[0]
