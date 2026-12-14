# Phase 6: Category-Specific Adaptive Multi-Source Fusion

## Scope and architecture

Phase 6 adds a separate evidence-selection layer. It consumes the Phase 5 per-trail hazard assessments and reuses the Phase 1 taxonomy, source registry, feature availability registry, ecological evidence registry, and Phase 3 reliability metadata. It does not alter the legacy fusion pipeline, forecast service, trained artifacts, normalized datasets, or Baselines A/B/C.

The read-only endpoint is:

```text
GET /api/v1/hazards/adaptive-fusion?trail_name=<name>&forecast_date=YYYY-MM-DD
```

The implementation is in `backend/services/component02/adaptive_fusion.py`, its typed response schema is in `backend/schemas/component02/adaptive_fusion.py`, and per-hazard choices are in `config/adaptive_fusion.json`.

## Existing fusion architecture and preserved baselines

The existing offline pipeline in `ML_models/component02/adaptive_fusion.py` writes three datasets:

| Baseline | Existing inputs |
|---|---|
| A: environmental-only | Environmental/terrain numeric features, rule-triggered hours, environmental extremity |
| B: fixed multi-source | Baseline A plus unweighted raw social features and mention count |
| C: reliability-aware adaptive | Baseline A plus reliability-weighted social features, per-hazard fused proxies, reliability/credibility means, and adaptive environmental/social weights |

Baseline C uses existing heuristic values such as an environmental extremity proxy and bounded dynamic social/environmental weights. Those heuristics and the original datasets are preserved and are not reused as Phase 6 weights.

The live `forecast_service.py` independently builds a Baseline C feature vector and uses the existing model/heuristic path. The current model artifacts and endpoint behavior remain unchanged. The separate Phase 6 endpoint does not call or alter that prediction path.

The stored A/B/C datasets each contain 200 rows, 11 label types, and the same chronological split (147 training, 53 test). These are not 27 independent, validated hazard-category datasets. Existing model artifacts and historical metric output files were preserved; no Phase 6 models were trained and no Phase 6 performance comparison was performed.

## Category-specific strategy registry

`config/adaptive_fusion.json` contains one strategy entry for each Phase 1 hazard ID. The service expands each entry with taxonomy-owned source lists and feature dependencies, then validates IDs and source identifiers against the Phase 1 registries.

| Configured strategy | Categories | Selection requirements |
|---|---:|---|
| `environmental_only` | 5 | At least one relevant, available environmental feature from the weather source |
| `terrain_environment` | 7 | At least one relevant environmental feature and one relevant terrain feature |
| `social_only` | 14 | At least one verified social/report record meeting the reliability, temporal, and geographic gates |
| `environmental_social` | 1 | At least one relevant environmental feature and one eligible verified social/report record |
| `evidence_insufficient` | Runtime fallback | Minimum configured source groups or feature requirements are not met |

`evidence_insufficient` is a runtime fallback, not an assigned category default. The `required_sources`, source-group requirements, minimum feature groups, reliability requirements, incident-date requirement, geographic requirement, and applicable rule statuses are exposed in the expanded registry data structure.

Only taxonomy-listed sources are considered. The source registry's `implemented` flag controls whether a registered source is currently eligible; unintegrated sources are explicitly excluded. Category membership does not automatically make a source an actual contribution.

Each strategy also defines allowed source groups. For example, an `environmental_only` category cannot silently consume a social report, and `social_only` cannot consume a weather value. Registered sources outside the configured strategy remain visible as exclusions. Historical, ecological, and operational source groups are registered but are not enabled by the current four category strategies; they require an evidence-supported configuration before contributing.

## Adaptive source selection

For each hazard, the service:

1. Finds the matching Phase 5 assessment and retains its exact rule status.
2. Derives environmental, terrain, and ecological feature dependencies from the Phase 1 taxonomy.
3. Accepts a feature only if it is `AVAILABLE`, has an actual value in the Phase 5 result, and its source is registered and relevant to that category.
4. Excludes planned/unavailable features and lists them with their registry status and reason.
5. Accepts social/historical report evidence only when Phase 5 identified a verified incident with a scored reliability assessment, exact-trail geographic status, a usable incident date, and non-null temporal relevance.
6. Excludes unverified candidate evidence, duplicate record IDs, stale/unscored/geographically unmatched evidence, and sources without integrated implementations.
7. Chooses the configured strategy when its minimum evidence groups are present; otherwise it returns `evidence_insufficient`.

`assessment_eligible` is a separate, stricter result. It requires a Phase 5 `SUPPORTED` status, all configured source/feature requirements, no unresolved conflicts, and no ecological `NOT_SUPPORTED` or `INSUFFICIENT_EVIDENCE` gate. A `PROVISIONAL` Phase 5 status is never upgraded by source selection.

## Reliability, time, and geography

The Phase 3 evidence-reliability service is reused as metadata. Phase 6 does not recompute reliability or convert a reliability score into a hazard score.

- A social record must have `reliability_status == scored`.
- Geographic relevance must be explicitly `exact_trail`.
- Temporal relevance must be calculated from Phase 2 incident-date fields.
- A publication date is never substituted for an incident date.
- An unverified report or NLP mention is not treated as a verified incident.
- Duplicate record IDs are counted once. Phase 3 corroboration marked `uncertain` is retained as uncertain and is not counted as independent.
- There is no minimum reliability-score cutoff; such a cutoff has not been validated.

## Missing values, duplicate/correlated evidence, and conflicts

Missing feature values remain missing; the service does not zero-fill, infer, or synthesize measurements. Planned and unavailable dependencies remain inactive and are listed with reasons. A source may be present in a registry but excluded because its implementation or eligible evidence is missing.

Feature contributions are represented by distinct feature IDs. Repeated observations of the same feature do not increase its feature count. Related or correlated features are displayed separately and are never summed into a composite. Social evidence is represented by distinct verified record IDs; only records marked `independent` by Phase 3 are listed as independently corroborated.

Phase 5 feature conflicts are carried into the Phase 6 output unchanged. Conflicting feature observations are withheld from contributions and block assessment eligibility. The service does not select a preferred observation.

## Ecological safeguards

For ecological categories, environmental and terrain features are explicitly excluded from source selection, even if a related feature is marked `AVAILABLE` elsewhere in the registry. Species presence requires appropriate verified, species-specific trail evidence. Sightings do not imply attack or aggression. The taxonomy's `NOT_SUPPORTED` and `INSUFFICIENT_EVIDENCE` statuses are preserved; Phase 6 cannot promote either to an eligible hazard assessment.

## Output semantics

Each result contains the trail/hazard IDs, assessment time, configured and selected strategy, selected sources, excluded sources/evidence, available and missing features, preserved Phase 5 status, reliability metadata, source contribution references, conflicts, eligibility reasons, explanation, and limitations.

The source contribution fields are traceability counts only. There is no fusion weight, aggregate fusion score, severity score, or occurrence probability. `is_occurrence_probability` is always false.

## Experimental comparison plan

Baselines A, B, and C remain the existing comparison arms. The proposed Phase 6 method is an evidence-selection protocol, not a separately trained classifier.

Before any comparative metric is reported:

1. Freeze a versioned evidence/feature snapshot with stable record IDs and verified labels; keep incident dates separate from publication dates.
2. Use the same trail/hazard/date sample IDs and one identical chronological train/validation/test assignment for every arm. Report the intersection cohort when any arm lacks a feature; do not zero-fill missing inputs to claim a compatible comparison.
3. Evaluate per category only when there are enough independently validated positive and negative examples. Mark unsupported or under-labeled categories `NOT_EVALUABLE`/`INSUFFICIENT_EVIDENCE`; do not pool them into an apparently meaningful 27-category score.
4. Predefine classification metrics and calibration checks before evaluating a probability model. Do not compare Phase 6 evidence reliability or eligibility with occurrence-probability metrics.
5. Preserve existing baseline outputs and report new results separately with dataset, split, label provenance, and configuration hashes.

Current baselines contain 200 rows, a balanced 100/100 hazard/calm sample, 11 label types, and a 147/53 time split. This does not establish adequate validated examples for all 27 Phase 1 hazards. Existing stored metrics are historical baseline outputs only; Phase 6 has not claimed an improvement.

## Current validation and limitations

The mocked Pidurangala API integration selected 5 environmental-only, 1 terrain+environmental, and 21 evidence-insufficient strategies. Its inherited Phase 5 statuses were 12 provisional, 14 insufficient-evidence, and 1 not-supported; 0 of 27 assessments were eligible. This is expected because the Phase 4 knowledge base contains zero validated relationships.

The tests cover all 27 category configurations, source/feature availability, missing and planned fields, verified social selection, temporal/geographic/reliability gates, duplicate records, correlated feature handling, conflicts, ecological safeguards, reproducibility, and a typed HTTP response. Existing source workbooks, normalized evidence outputs, reliability sidecars, knowledge base, rule engine, forecasts, baselines, models, and Flutter files remain unchanged.

Remaining research needs include externally validated hazard relationships, verified incident dates and labels, trail-segment-level terrain/environment data, authoritative ecological and operational sources, adequate per-category evaluation samples, and a preregistered experiment on a compatible dataset.
