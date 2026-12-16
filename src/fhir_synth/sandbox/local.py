"""Default backend: smolagents' AST interpreter.

Interprets the script node by node with an import allowlist and no file,
network or process access. A guardrail against accidents, not a security
boundary against a hostile author — use the docker backend for that.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Callable
from typing import Any

import smolagents.local_python_executor as _lpe
from smolagents.local_python_executor import (
    BASE_BUILTIN_MODULES,
    BASE_PYTHON_TOOLS,
    ExecutionTimeoutError,
    InterpreterError,
    evaluate_python_code,
)

from fhir_synth.sandbox.base import ExecutionResult, parse_output
from fhir_synth.sandbox.checks import ALLOWED_MODULE_PREFIXES, ALLOWED_MODULES, declares_anchor
from fhir_synth.spec import class_to_module, get_fhir_version

_AUTHORIZED_IMPORTS: list[str] = (
    list(BASE_BUILTIN_MODULES)
    + sorted(ALLOWED_MODULES)
    + [f"{p}.*" for p in ALLOWED_MODULE_PREFIXES]
)


MAX_MESSAGE = 400


def _track_lines(evaluate: Callable[..., Any]) -> Callable[..., Any]:
    """Tag an escaping exception with the innermost statement's line number.

    smolagents reports only the top-level statement, which for a generator is always the
    `generate_resources(...)` call. Its evaluator recurses through the module-level name, so
    wrapping that name sees every statement.
    """

    def wrapper(node: Any, *args: Any, **kwargs: Any) -> Any:
        try:
            return evaluate(node, *args, **kwargs)
        except Exception as exc:
            if isinstance(node, ast.stmt) and not hasattr(exc, "fs_lineno"):
                try:
                    exc.fs_lineno = node.lineno  # type: ignore[attr-defined]
                except AttributeError:  # some exception types refuse new attributes
                    pass
            raise

    return wrapper


if hasattr(_lpe, "evaluate_ast"):
    _lpe.evaluate_ast = _track_lines(_lpe.evaluate_ast)


def _line_of(exc: BaseException) -> int | None:
    seen: BaseException | None = exc
    while seen is not None:
        if isinstance(getattr(seen, "fs_lineno", None), int):
            return seen.fs_lineno  # type: ignore[attr-defined, no-any-return]
        seen = seen.__cause__ or seen.__context__
    return None


def _shorten(msg: str) -> str:
    """Keep both ends of a message that dumps a huge object: the cause is usually at the end."""
    if len(msg) <= MAX_MESSAGE:
        return msg
    return f"{msg[:250]} … {msg[-130:]}"


_UNDEFINED = re.compile(r"Forbidden function evaluation: '(\w+)' is not among")
_NESTED = re.compile(r"Object <class '[\w.]+\.(\w+)'> has no attribute (\w+)")


def _hint(msg: str) -> str:
    """Say what to do when the interpreter's wording hides a missing import."""
    if (m := _UNDEFINED.search(msg)) and (mod := class_to_module(m[1])):
        return (
            f" ({m[1]} isn't imported: from fhir.resources.{get_fhir_version()}.{mod} "
            f"import {m[1]})"
        )
    if m := _UNDEFINED.search(msg):
        return f" ({m[1]} isn't defined or imported)"
    if m := _NESTED.search(msg):
        parent, attr = m[1], m[2]
        # CareTeam.CareTeamParticipant, or Observation.Component for ObservationComponent
        for cls in (attr, parent + attr):
            if mod := class_to_module(cls):
                return (
                    f" ({cls} is a class of its own, not an attribute of {parent}: "
                    f"from fhir.resources.{get_fhir_version()}.{mod} import {cls})"
                )
    return ""


def error_message(code: str, exc: InterpreterError) -> str:
    """The real error, shortened, prefixed with the generator line it happened on."""
    msg = str(exc).split("due to:", 1)[-1].strip()
    msg = _shorten(msg) + _hint(msg)
    line = _line_of(exc)
    lines = code.splitlines()
    if line is None or not 1 <= line <= len(lines):
        return msg
    return f"line {line} `{lines[line - 1].strip()[:120]}`: {msg}"


class LocalExecutor:
    def execute(
        self, code: str, kwargs: dict[str, int] | None = None, timeout: int = 60
    ) -> ExecutionResult:
        call = f"\n_fs_result = generate_resources(**{kwargs or {}!r})\n"
        if declares_anchor(code):  # read ANCHOR here, in the interpreter, after the run
            call += (
                '_fs_anchor = ANCHOR.isoformat() if hasattr(ANCHOR, "isoformat") else ANCHOR\n'
                '{"__resources__": _fs_result, "__anchor__": _fs_anchor}\n'
            )
        else:
            call += "_fs_result\n"
        try:
            output, _ = evaluate_python_code(
                code + call,
                static_tools=dict(BASE_PYTHON_TOOLS),
                custom_tools={},
                authorized_imports=_AUTHORIZED_IMPORTS,
                timeout_seconds=timeout,
            )
        except ExecutionTimeoutError as exc:
            raise TimeoutError(
                f"Timed out after {timeout}s — infinite loop or n too large"
            ) from exc
        except InterpreterError as exc:
            msg = str(exc)
            if "timed out" in msg.lower():
                raise TimeoutError(f"Timed out after {timeout}s") from exc
            raise RuntimeError(error_message(code, exc)) from exc
        return parse_output(output)
