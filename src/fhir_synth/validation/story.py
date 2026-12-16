"""The patient-story skill's check: one placeholder Patient and the resources around it.

A story is loaded onto a patient that already exists in another system. The loader drops the
generated Patient, points every reference at the real patient, mints fresh ids and shifts every
date by its offset from the generator's ANCHOR. Each rule here is something that load would get
wrong: a second patient, a Person, a date with no day, the placeholder's name in free text, an
id copied where the loader won't rewrite it, an empty value.

Whether every reference resolves is the runner's own gate (reference repair and validation),
so it isn't repeated here.
"""

from __future__ import annotations

import base64
import binascii
import re
from collections.abc import Iterator
from typing import Any

Resources = list[dict[str, Any]]

# Fields holding a FHIR date, dateTime or instant whose names don't end in Date/DateTime/Instant.
_DATE_KEYS = frozenset(
    {
        "date",
        "start",
        "end",
        "issued",
        "recorded",
        "authoredOn",
        "created",
        "lastUpdated",
        "lastOccurrence",
        "dateWritten",
        "dateAsserted",
        "whenHandedOver",
        "whenPrepared",
        "sent",
        "received",
    }
)
_PARTIAL = re.compile(r"\d{4}(-\d{2})?")  # year or year-month, nothing more
_FULL = re.compile(r"\d{4}-\d{2}-\d{2}(T[\d:.]+(Z|[+-]\d{2}:\d{2})?)?")
_MIN_ID = 3  # shorter ids ("1", "p1") would match ordinary text
# A name element: Patient.name, a doctor's or relative's name, a clinic's name. Another
# person can share the placeholder's surname, so only text outside names is searched.
_IN_NAME = re.compile(r"(^|\.)name(\[|\.|$)")


def _is_date_key(key: str) -> bool:
    return key in _DATE_KEYS or key.endswith(("Date", "DateTime", "Instant"))


def _walk(node: Any, path: str = "") -> Iterator[tuple[str, str, Any, Any]]:
    """Every value under *node*: (path, key, parent, value), containers included."""
    items: Any = node.items() if isinstance(node, dict) else enumerate(node)
    for key, value in items:
        here = f"{path}[{key}]" if isinstance(key, int) else (f"{path}.{key}" if path else key)
        yield here, str(key), node, value
        if isinstance(value, dict | list):
            yield from _walk(value, here)


def _text(key: str, value: str) -> str:
    """The text a field holds: an attachment's base64 data decoded, anything else as is."""
    if key != "data":
        return value
    try:
        return base64.b64decode(value, validate=True).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError, ValueError):
        return ""


def _examples(items: list[str], k: int = 3) -> str:
    more = f" (and {len(items) - k} more)" if len(items) > k else ""
    return "; ".join(items[:k]) + more


def story_problems(res: Resources, anchor: str | None) -> list[str]:
    """The patient-story rules, worded for the model; empty when the story passes.

    *anchor* is the generator's ANCHOR as an ISO date, None when it declares none.
    """
    patients = [r for r in res if r.get("resourceType") == "Patient"]
    out: list[str] = []
    if len(patients) != 1:
        out.append(
            f"{len(patients)} Patient resources. A patient story has exactly one Patient, a "
            "placeholder the loader replaces with the real patient: generate for n = 1 and "
            "write every other resource about that one Patient."
        )
    if people := [f"Person/{r.get('id')}" for r in res if r.get("resourceType") == "Person"]:
        out.append(
            f"Remove {_examples(people)}: a patient story has no Person resource. Identity "
            "belongs to the system the story is loaded into."
        )
    if anchor is None:
        out.append(
            "The generator declares no module-level ANCHOR, so the loader can't shift its dates "
            "to the real patient's timeline. Declare ANCHOR = datetime(2025, 1, 1, "
            "tzinfo=UTC) at module level and compute every date from it, on or before it."
        )

    names = sorted(
        {
            word
            for p in patients
            for n in p.get("name", [])
            for part in [n.get("family", ""), *n.get("given", [])]
            if isinstance(part, str)
            for word in re.findall(r"[^\W\d_][\w'-]+", part)
        },
        key=len,
        reverse=True,
    )
    name_re = re.compile(r"\b(" + "|".join(map(re.escape, names)) + r")\b") if names else None
    ids = sorted(
        {r["id"] for r in res if isinstance(r.get("id"), str) and len(r["id"]) >= _MIN_ID},
        key=len,
        reverse=True,
    )
    id_re = (
        re.compile(r"(?<![\w.-])(" + "|".join(map(re.escape, ids)) + r")(?![\w.-])")
        if ids
        else None
    )

    partial: list[str] = []
    late: list[str] = []
    named: list[str] = []
    copied: list[str] = []
    empty: list[str] = []
    for r in res:
        where = f"{r.get('resourceType')}/{r.get('id')}"
        for path, key, parent, value in _walk(r):
            if value in ([], {}) or (isinstance(value, str) and not value.strip()):
                empty.append(f"{where} {path} ({value!r})")
                continue
            if not isinstance(value, str):
                continue
            if _is_date_key(key) and _PARTIAL.fullmatch(value):
                partial.append(f"{where} {path} {value!r}")
            elif anchor and (_is_date_key(key) or _FULL.fullmatch(value)):
                if _FULL.match(value) and value[:10] > anchor:
                    late.append(f"{where} {path} {value!r}")
            text = _text(key, value)
            reference_display = (
                key == "display"
                and isinstance(parent, dict)
                and str(parent.get("reference", "")).startswith("Patient/")
            )
            if (
                name_re
                and not _IN_NAME.search(path)
                and not reference_display
                and (m := name_re.search(text))
            ):
                named.append(f"{where} {path} {m.group(1)!r}")
            is_own_id = path == "id"
            if id_re and not is_own_id and key != "reference" and (m := id_re.search(text)):
                copied.append(f"{where} {path} {m.group(1)!r}")

    if partial:
        out.append(
            f"{len(partial)} date(s) aren't a full date: write YYYY-MM-DD or a full dateTime. "
            f"A year or year-month can't be shifted to a new anchor: {_examples(partial)}"
        )
    if late:
        out.append(
            f"{len(late)} date(s) are after ANCHOR ({anchor}). Every date in a story is on or "
            f"before ANCHOR, which stands for the day the story is loaded: {_examples(late)}"
        )
    if named:
        out.append(
            "The placeholder patient's name appears outside Patient.name: "
            f"{_examples(named)}. The loader replaces the Patient but not free text, so use the "
            "name only in Patient.name and the display of a reference to the Patient; in notes, "
            'narrative and other text write "the patient".'
        )
    if copied:
        out.append(
            f"Resource ids are copied into other fields: {_examples(copied)}. The loader mints "
            "new ids and rewrites only id and references, so a copy goes stale: use an id only "
            "as the resource's id and inside references to it, and give identifiers and URLs "
            "values of their own."
        )
    if empty:
        out.append(
            f"{len(empty)} field(s) are empty; omit a field instead of leaving it empty: "
            f"{_examples(empty)}"
        )
    return out
