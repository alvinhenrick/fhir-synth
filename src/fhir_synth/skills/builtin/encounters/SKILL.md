---
name: encounters
description: Generate realistic clinical encounters with class codes, types, status, hospitalization details, discharge disposition, telehealth, and longitudinal care. Use when user mentions encounters, visits, admission, discharge, ER, emergency, inpatient, outpatient, telehealth, or hospital.
resource_types: [Encounter]
always: false
---

# Encounter Realism

Model real clinical workflows:
- CLASS codes (http://terminology.hl7.org/CodeSystem/v3-ActCode):
  AMB (ambulatory), IMP (inpatient), EMER (emergency), HH (home health),
  VR (virtual/telehealth), OBSENC (observation encounter), SS (short stay),
  PRENC (pre-admission), ACUTE (inpatient acute), NONAC (inpatient non-acute)
- TYPES (SNOMED): 308335008 (office visit), 183452005 (ER visit), 32485007 (hospital admission),
  185347001 (encounter for problem), 270427003 (routine child health), 185349003 (well woman),
  410620009 (well child), 11429006 (consultation), 371883000 (outpatient procedure),
  424441002 (prenatal initial visit), 424619006 (prenatal visit)
- SERVICE TYPE: `serviceType` uses http://terminology.hl7.org/CodeSystem/service-type or
  text, not a SNOMED code. Prenatal care goes in `type` (above).
- EMERGENCY visits, checked SNOMED CT codes:
  * Presenting complaint (`reasonCode`): chest pain 29857009, dyspnea 267036007, abdominal
    pain 21522001, fever 386661006, cough 49727002, nausea 422587007, vomiting 422400008,
    headache 25064002, dizziness 404640003, syncope 271594007, palpitations 80313002
  * Diagnosis (Condition): pneumonia 233604007, sepsis 91302008, acute myocardial infarction
    57054005, COPD exacerbation 195951007, congestive heart failure 42343007, urinary tract
    infection 68566005, cellulitis 128045006, diabetic ketoacidosis 420422005, stroke 230690007
  * Workup (Procedure): chest X-ray 399208008, ECG 29303009, blood culture 30088009
- STATUS: planned, arrived, triaged, in-progress, onleave, finished, cancelled, entered-in-error
- HOSPITALIZATION: Include admit/discharge details with admitSource and dischargeDisposition:
  * admitSource: home, er, born-in-hospital, transfer
  * dischargeDisposition: home, snf (skilled nursing), rehab, expired, hospice
- REASON codes: Use Encounter.reasonCode with appropriate SNOMED/ICD-10 codes.
- LENGTH: Realistic Encounter.period — office visits ~15–60 min, ER 2–8 hrs,
  inpatient 1–14 days, ICU 3–30 days.
- TELEHEALTH: Mark virtual encounters with serviceType and use VR class code.
  Add location with type "VR" (virtual).
- MULTIPLE ENCOUNTERS per patient: Generate longitudinal care with follow-ups.

