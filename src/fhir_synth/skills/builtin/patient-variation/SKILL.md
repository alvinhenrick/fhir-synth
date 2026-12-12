---
name: patient-variation
description: Generate patient demographics reflecting real-world population diversity including age distribution, gender, race, ethnicity, language, marital status, identifiers, contacts, and deceased status. Use for any request involving Patient resources.
resource_types: [Patient]
always: true
---

# Patient Variation

Generate data that reflects real-world population diversity:
- AGE DISTRIBUTION: Follow the request. When it doesn't say, use the Census mix in the
  fhir-synth skill's `references/population.md` (US all ages: 21% under 18, 36% 18–44,
  24% 45–64, 11% 65–74, 8% 75+; adults only: `sample_adult`). Include neonates and infants
  when the cohort covers children.
- GENDER & SEX: Use FHIR administrative gender (male, female, other, unknown).
  Pick given names that fit it: `fake.first_name_female()` / `fake.first_name_male()`, not
  `fake.first_name()`, which ignores sex ("William", female, reads as an error).
  Include transgender patients where clinically relevant — use extensions for
  birth sex (us-core-birthsex) and gender identity (us-core-genderIdentity).
- RACE & ETHNICITY (US Core): Populate US Core Race and Ethnicity extensions:
  * Race: http://hl7.org/fhir/us/core/StructureDefinition/us-core-race
    Codes from urn:oid:2.16.840.1.113883.6.238 (CDC Race & Ethnicity):
    2106-3 White, 2054-5 Black or African American, 2028-9 Asian,
    1002-5 American Indian or Alaska Native, 2076-8 Native Hawaiian or Other Pacific Islander,
    2131-1 Other Race. Include "detailed" sub-categories and "text" extension.
  * Ethnicity: http://hl7.org/fhir/us/core/StructureDefinition/us-core-ethnicity
    2135-2 Hispanic or Latino, 2186-5 Non Hispanic or Latino
- LANGUAGE & COMMUNICATION: Set Patient.communication with language codes (en, es, zh, vi, ko,
  tl, ar, fr, de, ru, pt, hi, etc.) and communication.preferred = True for primary language.
  Include patients with limited English proficiency (LEP).
- MARITAL STATUS: Vary using http://terminology.hl7.org/CodeSystem/v3-MaritalStatus
  (A=Annulled, D=Divorced, M=Married, S=Single/Never Married, W=Widowed, etc.)
- MULTIPLE IDENTIFIERS: Include MRN, SSN (fake), driver's license, insurance member ID.
  Use proper identifier systems:
  * MRN: http://hospital.example.org/mrn
  * SSN: http://hl7.org/fhir/sid/us-ssn
  * Driver License: urn:oid:2.16.840.1.113883.4.3.{state_fips}
- CONTACT/NOK: Include Patient.contact for emergency contacts / next of kin with relationship
  codes (C=Emergency Contact, N=Next of Kin, E=Employer, etc.)
- DECEASED PATIENTS: only when the request asks for them. Pick each death date last: after
  the patient's final encounter, observation or note, so nothing is recorded after it. A
  random death date for a few percent of patients passes at 20 patients and fails at 500.
- MULTIPLE BIRTH: Use multipleBirthBoolean or multipleBirthInteger for twins/triplets.

