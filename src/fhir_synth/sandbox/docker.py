"""Isolated backend: one throwaway container per run.

`docker run --rm --network none --read-only` with CPU/memory caps; the script
arrives on stdin, resources leave on stdout. Needs only the docker CLI and a
running daemon. The image (python-slim + fhir.resources + faker + dateutil) is
built once on first use.
"""

from __future__ import annotations

import shutil
import subprocess
from importlib.metadata import version

from fhir_synth.sandbox.base import ExecutionResult, parse_output
from fhir_synth.sandbox.checks import build_runner_script

IMAGE = "fhir-synth-sandbox"

_DOCKERFILE = """\
FROM python:3.12-slim
RUN pip install --no-cache-dir "fhir.resources=={fhir}" "faker=={faker}" "python-dateutil=={dateutil}"
USER nobody
"""


def _image_tag() -> str:
    return f"{IMAGE}:{version('fhir.resources')}-{version('faker')}"


class DockerExecutor:
    def __init__(self, memory: str = "1g", cpus: str = "1") -> None:
        if shutil.which("docker") is None:
            raise RuntimeError("docker CLI not found — install Docker or use --executor local")
        self.memory = memory
        self.cpus = cpus

    def _ensure_image(self) -> str:
        tag = _image_tag()
        if subprocess.run(["docker", "image", "inspect", tag], capture_output=True).returncode == 0:
            return tag
        dockerfile = _DOCKERFILE.format(
            fhir=version("fhir.resources"),
            faker=version("faker"),
            dateutil=version("python-dateutil"),
        )
        build = subprocess.run(
            ["docker", "build", "-t", tag, "-"], input=dockerfile, capture_output=True, text=True
        )
        if build.returncode != 0:
            raise RuntimeError(f"docker build failed: {build.stderr[-1000:]}")
        return tag

    def execute(
        self, code: str, kwargs: dict[str, int] | None = None, timeout: int = 120
    ) -> ExecutionResult:
        tag = self._ensure_image()
        cmd = [
            "docker", "run", "--rm", "-i",
            "--network", "none", "--read-only", "--tmpfs", "/tmp",
            "--memory", self.memory, "--cpus", self.cpus, "--pids-limit", "128",
            tag, "python", "-I", "-",
        ]  # fmt: skip
        try:
            proc = subprocess.run(
                cmd,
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
