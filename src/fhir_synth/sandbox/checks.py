"""Static checks on a generator script, before anything runs.

Fast, deterministic feedback for the author (human or agent): syntax, the
`generate_resources(n, seed)` contract, sources of non-determinism, and
`fhir.resources` import paths. Security is enforced at run time by the sandbox,
not here.
"""

from __future__ import annotations

import ast
import importlib.util
import re
import textwrap

from fhir_synth.spec import class_to_module

# Modules generator code may import (the sandbox enforces this; listed here for messages).
ALLOWED_MODULES: frozenset[str] = frozenset(
    {
        "base64",
        "collections",
        "copy",
        "datetime",
        "decimal",
        "enum",
        "faker",
        "functools",
        "hashlib",
        "itertools",
        "json",
        "math",
        "random",
        "re",
        "string",
        "time",
        "typing",
        "uuid",
    }
)
ALLOWED_MODULE_PREFIXES: tuple[str, ...] = ("dateutil", "fhir.resources", "pydantic")

# Calls that make output differ between runs with the same seed.
_NONDETERMINISTIC = {
    "uuid4": "use ids from a seeded rng: uuid.UUID(int=rng.getrandbits(128), version=4)",
    "uuid1": "use ids from a seeded rng: uuid.UUID(int=rng.getrandbits(128), version=4)",
    "now": "use a fixed ANCHOR datetime instead of datetime.now()",
    "today": "use a fixed ANCHOR date instead of date.today()",
    "utcnow": "use a fixed ANCHOR datetime instead of datetime.utcnow()",
}


def check_script(code: str) -> list[str]:
    """Return contract / determinism / import problems. Empty list = looks fine."""
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return [f"SyntaxError line {exc.lineno}: {exc.msg}"]

    errors: list[str] = []

    fn = next(
        (n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "generate_resources"),
        None,
    )
    if fn is None:
        errors.append("Define a top-level `def generate_resources(n: int = ..., seed: int = 0)`.")
    else:
        params = {a.arg for a in fn.args.args + fn.args.kwonlyargs}
        missing = [p for p in ("n", "seed") if p not in params]
        if missing:
            errors.append(
                f"generate_resources() must accept {', '.join(missing)} — "
                "signature: generate_resources(n: int = <count>, seed: int = 0)."
            )

    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = (
                node.func.attr
                if isinstance(node.func, ast.Attribute)
                else node.func.id
                if isinstance(node.func, ast.Name)
                else None
            )
            if name in _NONDETERMINISTIC:
                errors.append(
                    f"line {node.lineno}: {name}() is non-deterministic — {_NONDETERMINISTIC[name]}."
                )
            if (
                isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "random"
                and node.func.attr not in ("Random", "SystemRandom")
            ):
                errors.append(
                    f"line {node.lineno}: random.{node.func.attr}() uses the global RNG — "
                    "use rng = random.Random(seed) and call rng."
                    f"{node.func.attr}()."
                )
        if (
            isinstance(node, ast.ImportFrom)
            and node.module
            and node.module.startswith("fhir.resources")
        ):
            if importlib.util.find_spec(node.module) is None:
                hint = ""
                for alias in node.names:
                    mod = class_to_module(alias.name)
                    if mod:
                        hint = f" — {alias.name} lives in fhir.resources.<version>.{mod}"
                        break
                errors.append(f"line {node.lineno}: no module {node.module}{hint}.")

    return errors


# ── Auto-fixes that are always safe ────────────────────────────────────────

_IMPORT_RE = re.compile(r"^(from fhir\.resources\.\w+\.)(\w+)(\s+import\s+)(.+)$", re.MULTILINE)


def strip_future_imports(code: str) -> str:
    """Drop `from __future__ import ...` — the sandbox forbids it and 3.12 doesn't need it."""
    return "".join(
        line
        for line in code.splitlines(keepends=True)
        if not line.lstrip().startswith("from __future__")
    )


def fix_common_imports(code: str) -> str:
    """Rewrite `from fhir.resources.R4B.<wrong> import Cls` to the module that defines Cls."""

    def _fix_line(match: re.Match[str]) -> str:
        prefix, current_mod, import_kw, names_str = match.groups()
        by_mod: dict[str, list[str]] = {}
        for cls_name in (n.strip() for n in names_str.split(",") if n.strip()):
            by_mod.setdefault(class_to_module(cls_name) or current_mod, []).append(cls_name)
        return "\n".join(
            f"{prefix}{mod}{import_kw}{', '.join(classes)}"
            for mod, classes in sorted(by_mod.items())
        )

    return strip_future_imports(_IMPORT_RE.sub(_fix_line, code))


# ── Runner script shared by the out-of-process backends ────────────────────

_RUNNER_TEMPLATE = textwrap.dedent("""\
    import json as _json
    import sys as _sys

    _glb = {{"__name__": "__fhir_synth__"}}
    exec(compile({code!r}, "<generator>", "exec"), _glb)
    _fn = _glb.get("generate_resources")
    if _fn is None:
        print(_json.dumps({{"__error__": "Code must define generate_resources()"}}))
        _sys.exit(1)
    _result = _fn(**{kwargs!r})
    print(_json.dumps(_result, default=str))
""")


def build_runner_script(code: str, kwargs: dict[str, int]) -> str:
    """Wrap *code* so running it prints `generate_resources(**kwargs)` as JSON."""
    return _RUNNER_TEMPLATE.format(code=code, kwargs=kwargs)
