"""Executor protocol, result type and backend factory."""

from __future__ import annotations

import enum
import json
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Protocol, runtime_checkable


@dataclass
class ExecutionResult:
    """What a backend returns: the list `generate_resources()` produced, and the script's
    module-level ANCHOR as an ISO date (None when it declares none)."""

    resources: list[dict[str, Any]] = field(default_factory=list)
    anchor: str | None = None


def iso_date(value: Any) -> str | None:
    """ANCHOR as read inside the sandbox (its isoformat() or str()) → "YYYY-MM-DD", or None."""
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value[:10]).isoformat()
    except ValueError:
        return None


@runtime_checkable
class Executor(Protocol):
    def execute(
        self, code: str, kwargs: dict[str, int] | None = None, timeout: int = 60
    ) -> ExecutionResult:
        """Run `generate_resources(**kwargs)` from *code*.

        Raises:
            TimeoutError: execution exceeded *timeout* seconds.
            RuntimeError: the code raised, or returned something that isn't list[dict].
        """
        ...


class Backend(enum.StrEnum):
    LOCAL = "local"  # smolagents AST interpreter: import allowlist, no I/O. Default.
    DOCKER = "docker"  # container, no network, read-only FS. Use for untrusted prompts.
    PROCESS = "process"  # plain Python subprocess. Only for scripts you've reviewed.


def get_executor(backend: str | Backend = Backend.LOCAL) -> Executor:
    try:
        backend = Backend(str(backend).lower())
    except ValueError:
        valid = ", ".join(b.value for b in Backend)
        raise ValueError(f"Unknown executor {backend!r}. Choose from: {valid}")

    if backend is Backend.DOCKER:
        from fhir_synth.sandbox.docker import DockerExecutor

        return DockerExecutor()
    if backend is Backend.PROCESS:
        from fhir_synth.sandbox.process import ProcessExecutor

        return ProcessExecutor()
    from fhir_synth.sandbox.local import LocalExecutor

    return LocalExecutor()


def parse_output(output: Any) -> ExecutionResult:
    """Normalise a backend's raw output into a checked ExecutionResult."""
    data = json.loads(output) if isinstance(output, str) else output
    anchor = None
    if isinstance(data, dict) and "__resources__" in data:  # resources + ANCHOR
        anchor, data = iso_date(data.get("__anchor__")), data["__resources__"]
    if isinstance(data, dict) and "__error__" in data:
        raise RuntimeError(data["__error__"])
    if not isinstance(data, list):
        raise RuntimeError(f"generate_resources() must return a list, got {type(data).__name__}")
    if not data:
        raise RuntimeError("generate_resources() returned an empty list")
    for i, r in enumerate(data):
        if not isinstance(r, dict):
            raise RuntimeError(
                f"Item {i} is {type(r).__name__}, expected dict — "
                'call .model_dump(exclude_none=True, mode="json") on each model'
            )
        if "resourceType" not in r:
            raise RuntimeError(
                f"Item {i} has no resourceType (keys: {list(r)[:5]}) — "
                'call .model_dump(exclude_none=True, mode="json") on each model'
            )
    return ExecutionResult(resources=data, anchor=anchor)
