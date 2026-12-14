# Evidence-Based Hazard Relationship Rule Engine

## Scope and epistemic boundary

Phase 5 evaluates candidate relationships from the Phase 4 knowledge base. It does not convert a taxonomy association into a validated hazard rule. The current Phase 4 knowledge base has **zero validated relationships**; the engine retains that fact and configures no `SUPPORTED` production rules.

The service is separate from the forecast/model pipeline. Its structured output is a relationship-rule assessment, not an occurrence probability, severity, or forecast. No existing forecast, adaptive fusion, or model inference code is changed.

## Architecture

- `config/hazard_rule_engine.json` configures eligible feature-to-service bindings, status policy, social evidence filters, and conflict policy. No hazard thresholds or reliability cutoffs are configured.
- `backend/services/component02/hazard_rule_engine.py` derives stable rules from the Phase 4 relationship IDs, obtains values from the existing weather and trail services, joins Phase 2 records to Phase 3 assessments, and evaluates each trail/hazard pair.
- `backend/schemas/component02/hazard_rule_engine.py` defines the response schema.
- `GET /api/v1/hazards/rule-assessments?trail_name=<name>&forecast_date=YYYY-MM-DD` returns a typed assessment for every taxonomy hazard on the selected trail.
- Phase 1 taxonomy, feature/source/ecological registries and Phase 4 relationships remain the authoritative sources; no second hazard taxonomy or relationship list is introduced.

### Rule fields

Each derived rule includes:

- Stable `rule_id` and its Phase 4 `relationship_id`.
- `related_hazard_id`, `required_features`, and `optional_features`.
- Evidence basis/references and explicit evidence requirements.
- Catalog-trail applicability, rule status, input evaluation conditions, explanation, and limitations.

The relationship's target feature is the single required input for evaluating that candidate association. Phase 1 does not define feature-level optional inputs, so optional features remain empty rather than being inferred.

## Rule status and current counts

| Status | Meaning | Current rules |
|---|---|---:|
| `SUPPORTED` | Relationship has explicit validated evidence and configured evaluation conditions | 0 |
| `PROVISIONAL` | Taxonomy hypothesis has an AVAILABLE feature and an existing service binding; input presence only | 18 |
| `INSUFFICIENT_EVIDENCE` | Feature is planned/unavailable, no service binding exists, or ecological evidence is insufficient | 189 |
| `NOT_SUPPORTED` | The category/relationship is prohibited | 0 rules |

Phase 4 excluded seven feature associations for unsupported sloth bears, so they do not become rules. The category still receives a `NOT_SUPPORTED` hazard assessment. The other ecological categories remain `INSUFFICIENT_EVIDENCE`.

A taxonomy hypothesis alone cannot become supported. A supported override is accepted only when configuration explicitly names a validated evidence basis, a matching non-empty reference, evidence requirements, and an implemented condition. Such references require human research validation; the engine does not independently verify external citations. Ecological relationships cannot use the general override path.

## Features actually evaluated

Only features both AVAILABLE in Phase 1 and bound to values returned by existing services are eligible:

| Feature | Existing service field | Value kind |
|---|---|---|
| `temperature_c` | Weather summary `temperature_c` | Forecast |
| `apparent_temperature_c` | Weather summary `feels_like_c` | Forecast |
| `relative_humidity_pct` | Weather summary noon `humidity` | Forecast |
| `precipitation_sum_mm` | Weather summary `precipitation_mm` | Forecast |
| `precipitation_probability` | Weather summary `rain_chance` | Forecast |
| `wind_speed_kmh` | Weather summary `wind_speed_kmh` | Forecast |
| `wind_gust_kmh` | Weather summary `wind_gust_kmh` | Forecast |
| `slope_degrees` | Named trail catalog | Static catalog value |

The weather service returns forecasts, not field observations; every weather value is marked `forecast` and scoped to the requested forecast date. Terrain slope is catalog context, not a time-varying observation. `weather_code` is not used because the current service does not expose the numeric code. Rainfall windows, visibility, stream/soil measures, terrain GIS, and ecological features remain unbound.

The engine only records feature presence for provisional relationships. It does not invent thresholds or infer that heavy rainfall, a steep slope, or any single feature means a landslide, flood, or other hazard is occurring. A provisional result explicitly states that no hazard inference was made.

## Social evidence and reliability

Evidence links are selected only for an exact catalog trail match and matching hazard. Duplicate/repeated content is excluded. Evidence must have a Phase 3 `scored` status, exact-trail geographic relevance, and a usable incident-date temporal relevance score. Temporal relevance is recalculated from Phase 2 incident-date fields for the assessment date; publication dates are never substituted. A stale Phase 3 sidecar is excluded.

Reliability scores and component dimensions remain quality metadata; no score cutoff is used and no reliability score becomes hazard probability. NLP mentions and other unverified records may be shown as candidates but are not supporting verified incidents. Only verified incidents can appear in `supporting_evidence_references`.

Current Phase 3 output has 527 scored exact-trail record/hazard pairs with unknown incident dates. They are excluded from current supporting evidence. The current normalized evidence set has zero verified incidents. Duplicate reports do not count as independent corroboration.

## Missing values and conflicts

- Missing inputs produce `INSUFFICIENT_EVIDENCE` for the affected rule and are listed with rule IDs and missing required feature IDs.
- PLANNED, UNAVAILABLE, unknown, null, and non-finite numeric values are rejected and reported.
- Multiple unequal structured observations for the same feature are reported as conflicts. No source is preferred and affected rules are excluded.
- The engine does not infer contradictions from free-text or NLP mentions; those remain evidence candidates, not structured observations.
- If normalized evidence or the Phase 3 sidecar is missing, the assessment reports the missing source and does not synthesize records.

## Ecological safeguards

`NOT_SUPPORTED` is preserved for sloth bears; no rule is emitted for their excluded Phase 4 relationships. Other ecological hazards remain `INSUFFICIENT_EVIDENCE` without verified species-specific trail evidence. Weather and terrain values are never used to infer species presence. Sighting evidence is not treated as an aggressive encounter or attack.

## Output

The response contains a `hazard_assessments` entry for each of the 27 categories, including trail/hazard IDs, timestamp and forecast date, assessment status, evaluated rule IDs and details, excluded rules, feature observations, verified evidence references, unverified candidates, reliability metadata, missing information, conflicts, explanation, and limitations. `is_occurrence_probability` is always false.

## Limitations and open research questions

- No verified hazard relationship or incident is currently integrated; therefore no rule is supported.
- The service exposes daily forecasts, not local sensor observations or field measurements.
- The current catalog lacks route segments; a point coordinate and trail-wide slope cannot establish where a hazard applies.
- The social dataset lacks verifiable incident dates for current scored exact-trail entries; they cannot support current-condition assessments.
- No empirical basis exists for hazard thresholds, social reliability cutoffs, or numeric causal strengths. Thresholds require authoritative research and independently verified, trail-specific data.
- Conflict detection compares structured values only and uses no measurement tolerance. Future multi-source observations need documented units, timestamps, uncertainty, and conflict tolerances.
- Before enabling ecological rules, integrate authoritative species-specific trail observations with verification, event type, and separate sighting/aggression fields.
- Questions for later research include validation of weather/terrain relationships, trail-segment mapping, sensor/inspection data integration, verified incident chronology, and calibration against a sufficiently large independent dataset.

No datasets, source workbooks, Phase 2 normalized outputs, Phase 3 reliability outputs, Phase 4 knowledge-base definitions, forecast behavior, fusion, model artifacts, or Flutter files are modified by this phase.
