"""Default backend: smolagents' AST interpreter.

Interprets the script node by node with an import allowlist and no file,
network or process access. A guardrail against accidents, not a security
boundary against a hostile author — use the docker backend for that.
"""

from __future__ import annotations

from smolagents.local_python_executor import (
    BASE_BUILTIN_MODULES,
    BASE_PYTHON_TOOLS,
    ExecutionTimeoutError,
    InterpreterError,
    evaluate_python_code,
)

from fhir_synth.sandbox.base import ExecutionResult, parse_output
from fhir_synth.sandbox.checks import ALLOWED_MODULE_PREFIXES, ALLOWED_MODULES

_AUTHORIZED_IMPORTS: list[str] = (
    list(BASE_BUILTIN_MODULES)
    + sorted(ALLOWED_MODULES)
    + [f"{p}.*" for p in ALLOWED_MODULE_PREFIXES]
)


class LocalExecutor:
    def execute(
        self, code: str, kwargs: dict[str, int] | None = None, timeout: int = 60
    ) -> ExecutionResult:
        call = f"\n_fs_result = generate_resources(**{kwargs or {}!r})\n_fs_result\n"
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
            # smolagents wraps the real error: "... due to: ErrorType: message"
            raise RuntimeError(msg.split("due to:", 1)[-1].strip()) from exc
        return parse_output(output)
