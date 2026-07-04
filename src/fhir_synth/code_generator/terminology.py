"""Pure-Python terminology validation via a FHIR terminology server.

Checks each coding is a real, valid code in its system using ``$validate-code``.
This closes the #1 LLM failure mode — hallucinated LOINC/RxNorm/SNOMED/CVX codes
that are valid *strings* but not valid *codes* — which the Pydantic structural
layer cannot catch.

Network / terminology-server failures degrade gracefully: unresolved codes are
reported as ``unknown``, never crash the run. Uses stdlib HTTP only — no new
dependency. The ``http_get`` seam is injectable for hermetic tests.
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

from fhir_synth.code_generator.fhir_validation import ValidationResult

# Elements whose value is a CodeableConcept/Coding we should validate.
_CODE_FIELDS = ("code", "valueCodeableConcept", "medicationCodeableConcept", "class")


def extract_codings(
    resources: list[dict[str, Any]],
) -> list[tuple[str, str, dict[str, str]]]:
    """Return ``(resourceType, id, coding)`` triples for every coding found."""
    found: list[tuple[str, str, dict[str, str]]] = []
    for r in resources:
        rtype, rid = r.get("resourceType", "?"), r.get("id", "?")
        for field in _CODE_FIELDS:
            value = r.get(field)
            if isinstance(value, dict):
                for coding in value.get("coding", []):
                    if coding.get("system") and coding.get("code"):
                        found.append((rtype, rid, coding))
    return found


def _default_http_get(url: str) -> dict[str, Any]:
    with urllib.request.urlopen(url, timeout=15) as resp:  # noqa: S310 (fixed https tx server)
        return json.loads(resp.read().decode())  # type: ignore[no-any-return]


def _result_is_true(params: dict[str, Any]) -> bool:
    for p in params.get("parameter", []):
        if p.get("name") == "result":
            return bool(p.get("valueBoolean"))
    return False


def validate_terminology(
    resources: list[dict[str, Any]],
    *,
    tx_server: str = "https://tx.fhir.org/r4",
    offline_cache: dict[str, bool] | None = None,
    http_get: Callable[[str], dict[str, Any]] | None = None,
) -> ValidationResult:
    """Validate every coding against ``tx_server`` (or ``offline_cache``).

    Returns a :class:`ValidationResult` in the same shape as the other
    validators, so reporters and the quality dict stay uniform.
    """
    http_get = http_get or _default_http_get
    errors_by_res: dict[tuple[str, str], list[str]] = {}
    checked = 0

    for rtype, rid, coding in extract_codings(resources):
        checked += 1
        key = f"{coding['system']}|{coding['code']}"
        if offline_cache is not None and key in offline_cache:
            valid = offline_cache[key]
        else:
            url = f"{tx_server}/CodeSystem/$validate-code?" + urllib.parse.urlencode(
                {"url": coding["system"], "code": coding["code"]}
            )
            try:
                valid = _result_is_true(http_get(url))
            except Exception:
                errors_by_res.setdefault((rtype, rid), []).append(
                    f"code {coding['code']} ({coding['system']}) unknown — tx unavailable"
                )
                continue
        if not valid:
            errors_by_res.setdefault((rtype, rid), []).append(
                f"code {coding['code']} is not valid in {coding['system']}"
            )

    errors = [
        {"resourceType": rt, "id": rid, "errors": errs} for (rt, rid), errs in errors_by_res.items()
    ]
    invalid = len(errors)
    return ValidationResult(total=checked, valid=checked - invalid, invalid=invalid, errors=errors)


__all__ = ["validate_terminology", "extract_codings"]
