"""Static checks and execution backends."""

from __future__ import annotations

import pytest

from fhir_synth.sandbox import check_script, fix_common_imports, get_executor, strip_future_imports
from fhir_synth.sandbox.base import parse_output

MINIMAL = """
def generate_resources(n: int = 2, seed: int = 0) -> list[dict]:
    return [{"resourceType": "Patient", "id": f"p{i}-{seed}"} for i in range(n)]
"""


class TestCheckScript:
    def test_good_script_passes(self, good_generator: str) -> None:
        assert check_script(good_generator) == []

    def test_syntax_error(self) -> None:
        assert check_script("def generate_resources(:")[0].startswith("SyntaxError")

    def test_missing_function(self) -> None:
        assert "generate_resources" in check_script("x = 1")[0]

    def test_signature_needs_n_and_seed(self) -> None:
        errors = check_script("def generate_resources():\n    return []")
        assert any("n, seed" in e for e in errors)

    @pytest.mark.parametrize(
        "call",
        ["uuid.uuid4()", "uuid4()", "datetime.now()", "date.today()", "datetime.utcnow()"],
    )
    def test_nondeterministic_calls_flagged(self, call: str) -> None:
        code = f"def generate_resources(n=1, seed=0):\n    x = {call}\n    return []"
        assert any("non-deterministic" in e for e in check_script(code))

    def test_global_random_flagged_but_seeded_rng_allowed(self) -> None:
        bad = "import random\ndef generate_resources(n=1, seed=0):\n    return [random.choice([1])]"
        good = (
            "import random\ndef generate_resources(n=1, seed=0):\n"
            "    rng = random.Random(seed)\n    return [rng.choice([1])]"
        )
        assert any("global RNG" in e for e in check_script(bad))
        assert check_script(good) == []

    @pytest.mark.parametrize("call", ["obs(new_id(), 5)", "obs(value=5, new_id=new_id())"])
    def test_passing_a_result_where_a_function_is_called_is_flagged(self, call: str) -> None:
        # Seen in eval generators: a helper takes the id function and calls it, but one
        # call site passes new_id() (a str) and the run dies with 'str' is not callable.
        code = f"""
def generate_resources(n=1, seed=0):
    counter = iter(range(10**6))

    def new_id():
        return f"id-{{next(counter)}}"

    def obs(new_id, value):
        return {{"resourceType": "Observation", "id": new_id(), "value": value}}

    return [obs(new_id, 1), {call}]
"""
        errors = check_script(code)
        assert len(errors) == 1, errors
        assert "line 11" in errors[0] and "obs()" in errors[0] and "new_id()" in errors[0]

    def test_passing_the_function_or_a_plain_value_is_fine(self) -> None:
        code = """
def make_id(i):
    return f"id-{i}"

def obs(new_id, label):
    return {"id": new_id(), "label": label}

def tag(label):
    return label.upper()

def generate_resources(n=1, seed=0):
    return [obs(make_id, tag("a")), obs(new_id=lambda: "x", label=tag("b"))]
"""
        assert check_script(code) == []

    def test_bad_fhir_import_points_at_right_module(self) -> None:
        code = (
            "from fhir.resources.R4B.nope import Patient\n"
            "def generate_resources(n=1, seed=0):\n    return []"
        )
        errors = check_script(code)
        assert any("no module fhir.resources.R4B.nope" in e and "patient" in e for e in errors)


def test_fix_common_imports_rewrites_module() -> None:
    fixed = fix_common_imports("from fhir.resources.R4B.wrong import Patient")
    assert fixed == "from fhir.resources.R4B.patient import Patient"


def test_strip_future_imports() -> None:
    assert strip_future_imports("from __future__ import annotations\nx = 1\n") == "x = 1\n"


class TestParseOutput:
    def test_rejects_non_list(self) -> None:
        with pytest.raises(RuntimeError, match="must return a list"):
            parse_output({"resourceType": "Patient"})

    def test_rejects_empty(self) -> None:
        with pytest.raises(RuntimeError, match="empty"):
            parse_output([])

    def test_rejects_model_objects(self) -> None:
        with pytest.raises(RuntimeError, match="model_dump"):
            parse_output([{"id": "x"}])

    def test_surfaces_runner_error(self) -> None:
        with pytest.raises(RuntimeError, match="boom"):
            parse_output('{"__error__": "boom"}')


@pytest.mark.parametrize("backend", ["local", "process"])
class TestBackends:
    def test_passes_n_and_seed(self, backend: str) -> None:
        res = get_executor(backend).execute(MINIMAL, {"n": 3, "seed": 9}).resources
        assert [r["id"] for r in res] == ["p0-9", "p1-9", "p2-9"]

    def test_uses_script_default_n(self, backend: str) -> None:
        assert len(get_executor(backend).execute(MINIMAL, {"seed": 0}).resources) == 2

    def test_runtime_error_is_reported(self, backend: str) -> None:
        code = "def generate_resources(n=1, seed=0):\n    raise ValueError('bad field')"
        with pytest.raises(RuntimeError, match="bad field"):
            get_executor(backend).execute(code, {})


def test_local_sandbox_blocks_os_but_allows_base64() -> None:
    ex = get_executor("local")
    with pytest.raises(RuntimeError, match="os"):
        ex.execute("import os\ndef generate_resources(n=1, seed=0):\n    return []", {})
    ok = (
        "import base64\ndef generate_resources(n=1, seed=0):\n"
        "    return [{'resourceType': 'Binary', 'id': 'b', 'data': base64.b64encode(b'x').decode()}]"
    )
    assert ex.execute(ok, {}).resources[0]["data"] == "eA=="


def test_unknown_backend() -> None:
    with pytest.raises(ValueError, match="Choose from"):
        get_executor("e2b")


class TestLocalErrorMessages:
    """The interpreter's errors name the generator line and say what to import."""

    def run(self, code: str) -> str:
        with pytest.raises(RuntimeError) as info:
            get_executor("local").execute(code, {})
        return str(info.value)

    def test_error_names_the_innermost_line(self) -> None:
        code = (
            "def helper(d):\n"
            "    x = 1\n"
            "    return d['missing']\n"
            "\n"
            "def generate_resources(n=1, seed=0):\n"
            "    return [helper({'a': 1})]\n"
        )
        assert self.run(code).startswith("line 3 `return d['missing']`:")

    def test_huge_values_are_shortened_but_keep_the_cause(self) -> None:
        code = (
            "BIG = {f'key{i}': 'x' * 50 for i in range(200)}\n"
            "def generate_resources(n=1, seed=0):\n"
            "    return [BIG['nope']]\n"
        )
        msg = self.run(code)
        assert len(msg) < 600
        assert " … " in msg and "nope" in msg

    def test_missing_fhir_import_says_what_to_import(self) -> None:
        code = "def generate_resources(n=1, seed=0):\n    return [Identifier(value='1')]\n"
        assert "from fhir.resources.R4B.identifier import Identifier" in self.run(code)

    def test_nested_class_says_it_is_a_class_of_its_own(self) -> None:
        code = (
            "from fhir.resources.R4B.careteam import CareTeam\n"
            "def generate_resources(n=1, seed=0):\n"
            "    return [CareTeam.CareTeamParticipant()]\n"
        )
        msg = self.run(code)
        assert "line 3" in msg
        assert "from fhir.resources.R4B.careteam import CareTeamParticipant" in msg

    @pytest.mark.parametrize(
        ("module", "parent", "attr", "cls"),
        [
            ("observation", "Observation", "Component", "ObservationComponent"),
            ("encounter", "Encounter", "Participant", "EncounterParticipant"),
        ],
    )
    def test_nested_class_by_short_name_gets_its_full_name(
        self, module: str, parent: str, attr: str, cls: str
    ) -> None:
        code = (
            f"from fhir.resources.R4B.{module} import {parent}\n"
            "def generate_resources(n=1, seed=0):\n"
            f"    return [{parent}.{attr}()]\n"
        )
        assert f"from fhir.resources.R4B.{module} import {cls}" in self.run(code)
