# Metadata

## YAML config file

Stamp `meta.security`, `meta.tag`, `meta.profile` or `meta.source` on every resource a
generator produces, without touching the generator. Write a YAML file and pass it to
`fhir-synth run --meta` (MCP: the `meta` argument of `run_generator`). Entries are merged
with whatever the generator already set, and duplicates are dropped.

Those four keys are the only ones read. Anything else in the file, such as `versionId` or
`lastUpdated`, is ignored.

**meta-normal.yaml:**
```yaml
meta:
  security:
    - system: "http://terminology.hl7.org/CodeSystem/v3-Confidentiality"
      code: "N"
      display: "Normal"
  tag:
    - system: "http://example.org/tags"
      code: "synthetic-data"
      display: "Synthetic Test Data"
  source: "http://example.org/fhir-synth"
```

**Usage:**
```bash
fhir-synth run gen.py --meta examples/meta-normal.yaml
```

---

## Common metadata patterns

### Security labels (confidentiality)

```yaml
# Normal confidentiality
security:
  - system: "http://terminology.hl7.org/CodeSystem/v3-Confidentiality"
    code: "N"
    display: "Normal"

# Restricted access
security:
  - system: "http://terminology.hl7.org/CodeSystem/v3-Confidentiality"
    code: "R"
    display: "Restricted"

# Very restricted (sensitive)
security:
  - system: "http://terminology.hl7.org/CodeSystem/v3-Confidentiality"
    code: "V"
    display: "Very restricted"
```

### Tags (classification)

```yaml
# Synthetic data tag
tag:
  - system: "http://example.org/tags"
    code: "synthetic-data"
    display: "Synthetic Test Data"

# Study enrollment tag
tag:
  - system: "http://example.org/study"
    code: "STUDY-2026-001"
    display: "Clinical Study 2026-001"

# Data classification tag
tag:
  - system: "http://example.org/data-classification"
    code: "test-only"
    display: "Test Data Only"
```

### Profiles (conformance)

A profile in the file goes on **every** resource, whatever its type. Put
`us-core-patient` here and every Observation and Condition claims to be a US Core Patient.
Only list a profile that every resource in the run conforms to. Type-specific profiles,
like the US Core ones, belong in the generator, set on each resource as it's built:

```python
Observation(meta={"profile": ["http://hl7.org/fhir/us/core/StructureDefinition/us-core-observation-lab"]}, ...)
```

### Source system

```yaml
# EHR system
source: "http://hospital-ehr.example.org/fhir"

# Lab system
source: "http://lab-system.example.org/fhir"

# Research database
source: "http://research-db.example.org/fhir"
```

## Example configs

### examples/meta-restricted.yaml (sensitive data)
```yaml
meta:
  security:
    - system: "http://terminology.hl7.org/CodeSystem/v3-Confidentiality"
      code: "R"
      display: "Restricted"
    - system: "http://terminology.hl7.org/CodeSystem/v3-ActCode"
      code: "HIV"
      display: "HIV/AIDS Information"
  tag:
    - system: "http://example.org/data-classification"
      code: "sensitive"
      display: "Sensitive Information"
  source: "http://hospital-ehr.example.org/fhir"
```

**Usage:**
```bash
fhir-synth run gen.py --meta examples/meta-restricted.yaml
```

## Output example

```json
{
  "resourceType": "Patient",
  "id": "abc-123",
  "name": [{"family": "Smith", "given": ["John"]}],
  "meta": {
    "security": [
      {
        "system": "http://terminology.hl7.org/CodeSystem/v3-Confidentiality",
        "code": "N",
        "display": "Normal"
      }
    ],
    "tag": [
      {
        "system": "http://example.org/study",
        "code": "DIABETES-2026",
        "display": "Diabetes Study 2026"
      }
    ],
    "source": "http://hospital.example.org/fhir"
  }
}
```

## More examples

See:
- `examples/meta-normal.yaml`: normal confidentiality
- `examples/meta-restricted.yaml`: restricted security for sensitive data
