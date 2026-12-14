---
name: careplan-goals
description: Generate CarePlan, Goal, and ServiceRequest resources with proper status, intent, categories, targets, and linked conditions. Use when user mentions care plan, goals, service request, referral, orders, lab orders, imaging orders, or care coordination.
resource_types: [CarePlan, Goal, ServiceRequest]
always: false
---

# Care Plans, Goals, and Service Requests

## Care Plan
- Status: draft, active, on-hold, revoked, completed, entered-in-error.
- Intent: proposal, plan, order, option.
- Categories: assess-plan, longitudinal, encounter-specific.
- Include CarePlan.activity with detail (scheduled procedures, medication reviews, referrals).
- Link to Conditions via CarePlan.addresses[].
- Link to Goals via CarePlan.goal[].
- Link the team via CarePlan.careTeam[], a list of `Reference(CareTeam)`. Build the CareTeam
  as its own resource (see the `care-team` skill); don't put `participant` inside the plan.

### Codes (SNOMED CT, checked against SNOMED CT International)
| Use | Code | Display |
|---|---|---|
| CarePlan.category | 734163000 | Care plan |
| CarePlan.category, asthma | 699728000 | Asthma self management |
| CarePlan.category, diabetes | 735985000 | Diabetes self management plan |
| activity: asthma education | 401135008 | Asthma education |
| activity: self-management education | 698605001 | Education about asthma self management |
| activity: asthma action plan | 716542004 | Asthma action care planning |
| activity: inhaler technique check | 170614009 | Inhaler technique observed |
| activity: diabetes education | 698610002 | Education about self management of diabetes |
| activity: dietitian referral | 103699006 | Referral to dietitian |
| activity: social worker referral | 308440001 | Referral to social worker |
| activity: flu shot | 86198006 | Administration of influenza vaccine |
| activity: smoking cessation | 225323000 | Smoking cessation education |

For an activity not listed, `detail.code` can be text only: `{"text": "Daily peak flow log"}`.

## Goals
- lifecycleStatus: proposed, planned, accepted, active, on-hold, completed, cancelled.
- achievementStatus: in-progress, improving, worsening, no-change, achieved, not-achieved.
- Include target with detailQuantity, dueDate:
  * HbA1c < 7.0%, BP < 140/90, LDL < 100, BMI < 30, weight loss X lbs by date.
- Priority: high-priority, medium-priority, low-priority.
- `description` is what the goal is. Most goals have no good SNOMED concept, so **write it as
  text**: `{"text": "Asthma well controlled (ACT score 20 or more)"}`. Code it only from this
  list: food security `1078229009`, well controlled type 2 diabetes `444110003`. Don't make
  up a code for a goal: a text-only description is valid FHIR.

## Service Requests
- Status: draft, active, completed, revoked, entered-in-error.
- Intent: order, plan, proposal, directive, reflex-order, filler-order.
- Categories: laboratory, imaging, procedure, referral, counseling.
- Priority: routine, urgent, asap, stat.
- Common orders: Lab panels, imaging (X-ray, CT, MRI), specialist referrals,
  physical therapy, dietary counseling.

