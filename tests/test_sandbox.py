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
