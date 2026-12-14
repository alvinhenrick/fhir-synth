# Real-world population numbers

Use these when the request doesn't say. **The request always wins**: "30% hypertension"
means 30%, whatever the table says. When the request is silent ("a representative sample of
adults", "a primary care panel"), take the age mix, prevalence and lab control from here
instead of guessing. Unanchored guesses come out wrong: disease flat across ages, or
everyone sick.

Copy the block into `gen.py` as is. It runs in the sandbox, and its one import is inside it.

```python
# Sources: Census Bureau Vintage 2025 national estimates (age x sex); NHIS 2025 diagnosed
# prevalence by age band; NHANES 2015-2018 HbA1c control (Fang et al., NEJM 2021).
# Numbers are shares of people, not percentages.
from datetime import timedelta

ALL_AGES = [(0, 17, 0.2107), (18, 44, 0.3623), (45, 64, 0.2379), (65, 74, 0.1073), (75, 99, 0.0817)]

# US adults 18+: share of all adults in each (sex, age band). Sums to 1.
ADULTS = [
    ("male", 18, 44, 0.2310),
    ("male", 45, 64, 0.1467),
    ("male", 65, 74, 0.0635),
    ("male", 75, 99, 0.0442),
    ("female", 18, 44, 0.2280),
    ("female", 45, 64, 0.1548),
    ("female", 65, 74, 0.0725),
    ("female", 75, 99, 0.0594),
]
# Within 75+: 75-79, 80-84, 85+ (Census, same vintage).
OVER_75 = [(75, 79, 0.464), (80, 84, 0.284), (85, 99, 0.252)]

# Diagnosed prevalence by age band 18-44, 45-64, 65-74, 75+. Differences by sex are small
# (under 2 points), so model age only. Diabetes is all types as NHIS reports it; most is type 2.
BANDS = [(18, 44), (45, 64), (65, 74), (75, 200)]
PREVALENCE = {
    "hypertension": [0.079, 0.338, 0.550, 0.638],
    "diabetes": [0.029, 0.127, 0.188, 0.205],
    "copd": [0.010, 0.047, 0.097, 0.119],
}
CONDITION_CODES = {  # (SNOMED CT, ICD-10-CM, display)
    "hypertension": ("59621000", "I10", "Essential hypertension"),
    "diabetes": ("44054006", "E11.9", "Type 2 diabetes mellitus"),
    "copd": ("13645005", "J44.9", "Chronic obstructive pulmonary disease"),
}

# About half of adults with diagnosed diabetes have HbA1c under 7% (LOINC 4548-4).
A1C_UNDER_7 = 0.505


def _overlap(lo, hi, min_age, max_age):
    """Share of the band lo-hi that falls inside [min_age, max_age]."""
    return max(0, min(hi, max_age) - max(lo, min_age) + 1) / (hi - lo + 1)


def sample_adult(rng, min_age=18, max_age=99):
    """(sex, age) for one adult, following the Census mix within [min_age, max_age].

    A band the range only partly covers counts only for the part it covers, so
    "40 to 80" doesn't pile the whole 18-44 share onto ages 40-44.
    """
    over75 = [w * _overlap(lo, hi, min_age, max_age) for lo, hi, w in OVER_75]
    weights = [
        w * (sum(over75) if lo == 75 else _overlap(lo, hi, min_age, max_age))
        for _, lo, hi, w in ADULTS
    ]
    sex, lo, hi, _ = rng.choices(ADULTS, weights=weights)[0]
    if lo == 75:
        lo, hi, _ = rng.choices(OVER_75, weights=over75)[0]
    return sex, rng.randint(max(lo, min_age), min(hi, max_age))


def birth_date(rng, age, anchor):
    """A birthDate (a date) that makes the patient exactly `age` years old on `anchor`."""
    if hasattr(anchor, "hour"):  # a datetime: birthDate is date-only
        anchor = anchor.date()
    last_birthday = anchor.replace(year=anchor.year - age, day=min(anchor.day, 28))
    born = last_birthday - timedelta(days=rng.randint(0, 360))
    if (born.month, born.day) == (2, 29):  # born.year + 18 would have no Feb 29
        born -= timedelta(days=1)
    return born


def has_condition(rng, condition, age):
    """Draw whether a patient of this age has the condition, at the diagnosed rate."""
    for i, (lo, hi) in enumerate(BANDS):
        if lo <= age <= hi:
            return rng.random() < PREVALENCE[condition][i]
    return False


def a1c_value(rng):
    """One diabetic's latest HbA1c (%): about half under 7, the rest spread above."""
    if rng.random() < A1C_UNDER_7:
        return round(rng.uniform(5.7, 6.9), 1)
    return round(rng.uniform(7.0, 11.0), 1)  # spread above 7 isn't sourced; keep it plain
```

How to use it:

- **Age and sex:** for a general adult cohort, `sex, age = sample_adult(rng)`; for "65 and
  over", `sample_adult(rng, min_age=65)`; for "aged 40 to 80", `sample_adult(rng, min_age=40,
  max_age=80)`. For all ages, pick a band from `ALL_AGES` first.
- **Birth date:** `birthDate=birth_date(rng, age, ANCHOR).isoformat()`. Not
  `date(ANCHOR.year - age, month, day)`: with a January anchor that makes almost everyone a
  year younger than `age`, so a cohort "aged 40 to 80" gets 39-year-olds.
- **Conditions:** call `has_condition(rng, name, age)` for each condition, independently. Use
  the codes in `CONDITION_CODES`.
- **Healthy people have no conditions.** "Each with their active conditions" lists what each
  patient has, which can be nothing. Never give a patient a default disease so their record
  isn't empty: one generator gave hypertension to everyone who drew none, and its 65-74
  prevalence came out 88% against 55%.
- **Request-specified rates win.** If the prompt says "about 30% have hypertension", draw
  with 0.30 instead.
- **Cohorts defined by a condition** ("adults with diabetes"): every patient has it, so skip
  prevalence. Ages skew older, and HbA1c control still follows `a1c_value`.
- **What's not here:** comorbidity overlap (how often conditions occur together), other
  conditions and other labs. For those, use clinical judgement, and keep values consistent
  with the conditions.
