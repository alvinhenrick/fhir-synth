"""run_generator: the one operation every surface shares."""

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


def test_run_command_reruns_at_200_patients(tmp_path: Path) -> None:
    from typer.testing import CliRunner

    from fhir_synth.cli import app

    # Fine for 150 patients; past that it adds a made-up SNOMED code.
    script = tmp_path / "gen.py"
    script.write_text(
        "def generate_resources(n: int = 3, seed: int = 0) -> list[dict]:\n"
        "    out = [{'resourceType': 'Patient', 'id': f'p{i}', 'gender': 'male',\n"
        "            'birthDate': '1970-01-01'} for i in range(n)]\n"
        "    if n > 150:\n"
        "        out.append({'resourceType': 'Condition', 'id': 'c',\n"
        "                    'subject': {'reference': 'Patient/p0'},\n"
        "                    'code': {'coding': [{'system': 'http://snomed.info/sct',\n"
        "                                         'code': '85221008'}]}})\n"
        "    return out\n"
    )
    base = ["run", str(script), "-n", "5", "--out", str(tmp_path / "out")]
    result = CliRunner().invoke(app, base)
    assert result.exit_code == 1
    out = json.loads(result.stdout)
    assert "n=200, seed=1 (it passed with n=5, seed=0)" in out["stage"]
    assert any("85221008" in p for p in out["problems"]) and "run_dir" in out
    assert CliRunner().invoke(app, [*base, "--probe-n", "0"]).exit_code == 0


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


NO_ANCHOR = """
def generate_resources(n: int = 1, seed: int = 0) -> list[dict]:
    return [{"resourceType": "Patient", "id": f"p{i}", "gender": "female"} for i in range(n)]
"""

STORY_EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "patient_story.py"


def test_anchor_recorded_as_an_iso_date(tmp_path: Path, good_generator: str) -> None:
    r = run_generator(good_generator, n=1)
    assert r.anchor == "2025-01-01"
    assert r.summary()["anchor"] == "2025-01-01"
    out = write_run(r, good_generator, tmp_path / "run")
    assert json.loads((out / "run.json").read_text())["anchor"] == "2025-01-01"


def test_anchor_is_null_when_the_script_declares_none(tmp_path: Path) -> None:
    r = run_generator(NO_ANCHOR, n=1)
    assert r.ok and r.anchor is None
    out = write_run(r, NO_ANCHOR, tmp_path / "run")
    assert json.loads((out / "run.json").read_text())["anchor"] is None


def test_anchor_read_by_the_process_executor(good_generator: str) -> None:
    assert run_generator(good_generator, n=1, executor="process").anchor == "2025-01-01"
    assert run_generator(NO_ANCHOR, n=1, executor="process").anchor is None


def test_story_check_stops_a_run_that_breaks_a_rule(good_generator: str) -> None:
    r = run_generator(good_generator, n=2, checks=["story"])
    assert not r.ok and r.stage == "skill checks"
    assert any("2 Patient resources" in p for p in r.problems)


def test_story_check_without_anchor_stops_the_run() -> None:
    r = run_generator(NO_ANCHOR, n=1, checks=["story"])
    assert not r.ok and r.stage == "skill checks"
    assert any("ANCHOR" in p for p in r.problems)


def test_clean_single_patient_story_passes() -> None:
    r = run_generator(STORY_EXAMPLE.read_text(), n=1, checks=["story"])
    assert r.ok, r.problems
    assert r.stage == "done" and r.anchor is not None
