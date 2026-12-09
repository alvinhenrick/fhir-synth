"""fhir-synth: deterministic synthetic FHIR data from generator scripts.

An author (you, Claude Code, Codex, an IDE agent, or `fhir-synth generate`)
writes `generate_resources(n, seed) -> list[dict]`. fhir-synth checks it, runs
it in a sandbox, repairs dangling references, validates every resource, and
writes NDJSON / per-patient bundles.
"""

from fhir_synth.runner import RunReport, run_generator
from fhir_synth.spec import get_fhir_version, set_fhir_version, spec_summary
from fhir_synth.validation import validate

__version__ = "1.21.0"

__all__ = [
    "RunReport",
    "__version__",
    "get_fhir_version",
    "run_generator",
    "set_fhir_version",
    "spec_summary",
    "validate",
]
