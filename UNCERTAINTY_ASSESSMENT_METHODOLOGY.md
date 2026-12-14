# Phase 8 Uncertainty Assessment Methodology

## Scope and safeguards

Phase 8 adds a transparent uncertainty summary to each Phase 7 hybrid hazard assessment. It reuses Phase 1-7 fields and does not compute numerical uncertainty, confidence, intervals, or distributions. It does not alter `assessment_status`, `assessment_eligible`, or `prediction_eligibility`, and it does not change the forecast endpoint.

The existing Phase 7 route remains:

```text
GET /api/v1/hazards/hybrid-assessments
    ?trail_name=Pidurangala
    &forecast_date=2026-12-14
```

The response adds `uncertainty_assessment` to each per-hazard item. No new request parameters are required.

## Existing fields reused

- **Phase 1:** feature availability (`AVAILABLE`, `PLANNED`, `UNAVAILABLE`), taxonomy, and ecological support restrictions.
- **Phase 2:** incident and publication dates/precision, verification, evidence status, and the prohibition on publication-date substitution.
- **Phase 3:** source/reliability dimension statuses, including geographic relevance, NLP extraction calibration state, and independent corroboration.
- **Phase 4:** evidence links, exact trail mappings, relationship validation/evidence basis, feature availability, and `confidence: null`.
- **Phase 5:** rule status, missing information, verified/candidate/excluded social evidence, and conflicts.
- **Phase 6:** selected/excluded sources, deduplicated contributions, feature availability/missingness, and eligibility reasons.
- **Phase 7:** forecast/static-catalog value kinds, assessment status, prediction eligibility, and per-stage explanations.

Phase 4 evidence-link reliability metadata now passes through Phase 3 `dimension_statuses` and `dimension_explanations` unchanged. The uncertainty service does not rerun or rescore Phase 3 reliability.

## Dimension classification rules

All statuses are categorical and dimension-specific. No `LOW`, `MODERATE`, or `HIGH` severity class is used because there is no validated uncertainty classification scale.

### Evidence uncertainty

The service counts linked records, verified incidents, unverified records, incomplete source provenance, missing reliability assessments, uncalibrated NLP status, corroboration status, and duplicate/repeated record IDs.

| Status | Rule |
|---|---|
| `NO_LINKED_EVIDENCE` | No evidence link applies to the hazard and requested trail context |
| `EVIDENCE_LIMITATIONS_PRESENT` | At least one record is unverified, lacks provenance/reliability, has uncalibrated NLP status, uncertain independence, or is duplicate/repeated |
| `NO_FLAGGED_EVIDENCE_LIMITATION` | Linked records have none of the listed metadata limitations; this is not a low-uncertainty or reliability claim |
| `NOT_SUPPORTED` | The Phase 7 category status is `NOT_SUPPORTED`; evidence is not interpreted for occurrence |

Uncalibrated NLP scores are identified by their existing Phase 3 status only; their numeric values are not copied as uncertainty or occurrence confidence. Duplicate record IDs are counted uniquely and remain excluded by Phase 6. Independence is described using existing statuses, never assumed from multiple posts.

### Temporal uncertainty

Incident and publication precision are counted independently using the Phase 2 values `exact`, `approximate`, `date_only`, `month`, `year`, and `unknown`.

| Status | Rule |
|---|---|
| `NO_LINKED_EVIDENCE` | No applicable evidence links |
| `INCIDENT_DATE_MISSING_OR_COARSE` | Any incident date is approximate, month/year-level, unknown, or publication-only |
| `DATE_ONLY_INCIDENT_DATES` | Applicable incident dates are date-only and none are coarse/unknown |
| `EXACT_INCIDENT_DATES` | Applicable incident dates are exact and none are coarse/unknown |
| `NOT_SUPPORTED` | Date metadata is not interpreted for a `NOT_SUPPORTED` category |

`incident_age_by_record` contains age in days only where a valid `exact` or `date_only` incident date exists, calculated relative to the assessment timestamp's calendar date. Records flagged with `date_substitution_used` are classified as unknown for incident-precision counts and do not receive a point-age estimate. Approximate, month, year, and unknown dates also do not receive a point-age estimate. Future incident dates are flagged with no age value. Publication dates are counted separately and are never substituted for missing incident dates.

### Geographic uncertainty

The summary uses Phase 3's explicit `exact_trail`, `known_trail_section`, `nearby_area`, `broad_region`, and `unknown` statuses, plus the Phase 4 exact trail-ID mapping. Phase 3's additional `insufficient_evidence` state remains visible in raw status counts and maps to the descriptive `unknown` bucket for the five-level count table.

| Status | Rule |
|---|---|
| `NO_GEOGRAPHIC_EVIDENCE` | No applicable evidence links |
| `EXACT_TRAIL_MATCHES` | Every applicable record has exact trail relevance and exact trail-ID mapping |
| `MIXED_GEOGRAPHIC_RELEVANCE` | Exact and non-exact/unknown classifications coexist |
| `NON_EXACT_OR_UNKNOWN_GEOGRAPHY` | Records exist, but no exact trail mapping is established |
| `NOT_SUPPORTED` | Geographic records are not interpreted as occurrence support for a `NOT_SUPPORTED` category |

No coordinates, trail sections, distances, or nearby/broad relations are inferred. Geography affects source eligibility only according to Phase 6's exact-trail requirement.

### Feature uncertainty

The service describes Phase 6 available features with actual Phase 5 values and missing-feature records, including availability statuses and feature group. It separately counts observation `value_kind` values, so weather forecasts are not represented as field measurements and static terrain catalog values are not represented as segment surveys.

| Status | Rule |
|---|---|
| `FEATURE_GAPS_PRESENT` | One or more category-relevant feature values are missing, planned, unavailable, or excluded by a safeguard |
| `AVAILABLE_FEATURE_VALUES_PRESENT` | At least one available feature value exists and no missing feature is listed |
| `NO_FEATURE_OBSERVATIONS` | No available feature observations and no missing-feature entries are present |
| `ECOLOGICAL_FEATURE_EVIDENCE_MISSING` | An assessable ecological category has no available ecological feature value |
| `NOT_SUPPORTED` | The category is `NOT_SUPPORTED`; feature values are not interpreted for occurrence |

The Phase 1 `feature_group` identifies incomplete terrain inputs. Ecological safeguards remain in force; weather/terrain features excluded by Phase 6 are not interpreted as wildlife presence.

### Relationship uncertainty

The service counts Phase 4 relationship validation statuses and evidence bases and retains the Phase 5 rule status.

| Status | Rule |
|---|---|
| `NOT_SUPPORTED` | Phase 1/Phase 7 marks the category `NOT_SUPPORTED` |
| `SUPPORTED` | Phase 7 assessment is eligible under its supported-rule and validated-relationship gate |
| `PROVISIONAL` | A Phase 5 rule or Phase 4 relationship remains provisional/unvalidated |
| `INSUFFICIENT_EVIDENCE` | No supported or provisional relationship assessment is available |
| `UNKNOWN` | Existing relationship and rule metadata do not match a known state |

Taxonomy hypotheses are never upgraded. A validated relationship must still meet the Phase 7 relationship-evidence gate.

### Model uncertainty

Model uncertainty is `NOT_APPLICABLE` because Phase 7 invokes no validated category-specific predictive model and produces no occurrence probability. No model confidence, prediction interval, or distribution is calculated. Existing baseline artifacts are not treated as calibrated prediction models for every hazard.

## Overall uncertainty summary

The `overall` object lists only Phase 6 eligibility reasons and Phase 7 relationship gates that apply to assessment eligibility. Evidence, temporal, and geographic dimensions are listed as eligibility limitations only when the corresponding social evidence gate is missing and its existing exclusion reason identifies that dimension. Feature limitations are listed only when Phase 6 reports a missing source/feature group and that group has missing features. Unvalidated relationships are reported as a limiting dimension when Phase 7 eligibility is false.

The separate prediction-limiting dimension list reflects the existing Phase 7 predictive gate. It is not a ranking. The summary is a transparent explanation of relevant gates, not a weighted average, composite score, or severity ordering. No uncertainty value silently changes assessment or prediction status.

## Current sidecar state and limitations

The current normalized evidence sidecar contains 241 records: 100 `date_only` and 141 `unknown` incident-date precision; publication precision is 141 `date_only` and 100 `unknown`. These are repository record counts, not verified incident counts. Current Phase 3 status rows include 762 `exact_trail`, 224 `insufficient_evidence`, and 22 `unknown` geographic statuses; NLP extraction status rows include 714 `uncalibrated_model_score`, 224 `insufficient_evidence`, and 70 `missing`. These Phase 3 counts are per record-hazard assessment and must not be interpreted as independent incidents or confidence.

The current Phase 4 knowledge base still has zero validated relationships. Some terrain and ecological feature sources are missing, planned, or unavailable; existing terrain values are limited static catalog fields. No validated model uncertainty is available. Additional evidence provenance, verified incident dates, independently corroborated reports, trail/section mapping, route-segment field observations, validated relationships, representative target labels, and model calibration are future research requirements.

## Testing

Tests cover all six temporal precision types, publication-only dates, age calculations, all documented geographic levels, unverified/missing-source/uncalibrated/duplicate evidence, missing/planned/unavailable features, provisional and unsupported relationship states, model `NOT_APPLICABLE`, overall eligibility explanations, and Phase 7 response integration. Existing Phase 1-7 tests remain part of the Component 2 suite.
