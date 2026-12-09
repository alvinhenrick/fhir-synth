"""Run generator scripts: static checks plus pluggable execution backends."""

from fhir_synth.sandbox.base import Backend, ExecutionResult, Executor, get_executor
from fhir_synth.sandbox.checks import check_script, fix_common_imports, strip_future_imports

__all__ = [
    "Backend",
    "ExecutionResult",
    "Executor",
    "check_script",
    "fix_common_imports",
    "get_executor",
    "strip_future_imports",
]
