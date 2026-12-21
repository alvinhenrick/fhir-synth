# Python API

```python
from pathlib import Path

from fhir_synth import run_generator, validate
from fhir_synth.runner import write_run

code = Path("gen.py").read_text()
report = run_generator(code, n=100, seed=1, executor="local", meta={"source": "http://example.org"},
                       checks=["notes"])  # optional skill checks

report.ok                 # bool
report.stage              # checks | execute | determinism | validate | skill checks | done
report.problems           # list[str], each actionable
report.resources          # list[dict]
report.validation         # {"ok", "resource_counts", "errors", "us_core_compliance", ...}
report.deterministic      # True, False, or None if the check was skipped
report.anchor             # the generator's ANCHOR as "YYYY-MM-DD", or None

write_run(report, code, Path("runs/cohort"), bundles=True, prompt="the request, if you have it")

validate(resources)       # same summary shape for any list of resource dicts
```

Lower-level pieces, if you need them:

- `fhir_synth.sandbox`: `check_script`, `get_executor`
- `fhir_synth.output`: `write_ndjson`, `write_patient_bundles`, `transaction_bundle`, `apply_meta`
- `fhir_synth.spec`: `spec_summary`, `import_guide`, `set_fhir_version`
- `fhir_synth.skills`: `SkillLoader`
