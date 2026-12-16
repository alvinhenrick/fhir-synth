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

    return errors + _results_passed_as_functions(tree)


def _results_passed_as_functions(tree: ast.Module) -> list[str]:
    """Calls like `obs(new_id(), ...)` where obs() calls its `new_id` parameter.

    Passing the result (a str) where the helper expects the function fails at run time
    with "'str' object is not callable", often only in the branch that call sits in.
    """
    defs: dict[str, list[ast.FunctionDef]] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            defs.setdefault(node.name, []).append(node)

    errors: list[str] = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)):
            continue
        fns = defs.get(node.func.id, [])
        if len(fns) != 1:  # unknown or redefined: can't tell which signature applies
            continue
        fn = fns[0]
        params = [a.arg for a in fn.args.posonlyargs + fn.args.args]
        names = set(params) | {a.arg for a in fn.args.kwonlyargs}
        called = {
            c.func.id
            for c in ast.walk(fn)
            if isinstance(c, ast.Call) and isinstance(c.func, ast.Name) and c.func.id in names
        }
        if not called:
            continue
        positional = []
        for arg in node.args:
            if isinstance(arg, ast.Starred):
                break
            positional.append(arg)
        bound = list(zip(params, positional, strict=False)) + [
            (k.arg, k.value) for k in node.keywords if k.arg
        ]
        for param, arg in bound:
            if (
                param in called
                and isinstance(arg, ast.Call)
                and isinstance(arg.func, ast.Name)
                and arg.func.id == param
            ):
                errors.append(
                    f"line {node.lineno}: {fn.name}() calls its parameter {param}(), but this "
                    f"call passes {param}(), its result. Pass {param} without the parentheses."
                )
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
    _anchor = _glb.get("ANCHOR")
    _anchor = _anchor.isoformat() if hasattr(_anchor, "isoformat") else _anchor
    print(_json.dumps({{"__resources__": _result, "__anchor__": _anchor}}, default=str))
""")


def declares_anchor(code: str) -> bool:
    """Whether *code* assigns a module-level ANCHOR. Only whether: its value is read inside
    the sandbox, after the script runs."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return False
    for node in tree.body:
        targets = node.targets if isinstance(node, ast.Assign) else []
        if isinstance(node, ast.AnnAssign):
            targets = [node.target]
        if any(isinstance(t, ast.Name) and t.id == "ANCHOR" for t in targets):
            return True
    return False


def build_runner_script(code: str, kwargs: dict[str, int]) -> str:
    """Wrap *code* so running it prints `generate_resources(**kwargs)` as JSON."""
    return _RUNNER_TEMPLATE.format(code=code, kwargs=kwargs)
