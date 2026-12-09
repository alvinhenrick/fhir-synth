"""Trusted backend: run the script with the current Python in a subprocess.

No import allowlist, full speed. For generator scripts you have reviewed and
committed — e.g. replaying one at n=50_000. Never for fresh LLM output.
"""

from __future__ import annotations

import subprocess
import sys

from fhir_synth.sandbox.base import ExecutionResult, parse_output
from fhir_synth.sandbox.checks import build_runner_script


class ProcessExecutor:
    def execute(
        self, code: str, kwargs: dict[str, int] | None = None, timeout: int = 600
    ) -> ExecutionResult:
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-"],
                input=build_runner_script(code, kwargs or {}),
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as exc:
            raise TimeoutError(f"Timed out after {timeout}s") from exc
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.strip().splitlines()[-1] if proc.stderr else proc.stdout)
        return parse_output(proc.stdout)
