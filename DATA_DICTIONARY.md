# Component 2 Data Dictionary

## Canonical registries

| File | Purpose |
|---|---|
| [config/hazard_taxonomy.json](config/hazard_taxonomy.json) | 27 category definitions, IDs, groups, sources, features, weather dependency, and methodology |
| [config/source_registry.json](config/source_registry.json) | Canonical source identifiers and aliases |
| [config/feature_registry.json](config/feature_registry.json) | Feature availability classifications |
| [config/ecological_evidence_registry.json](config/ecological_evidence_registry.json) | Sri Lankan ecological evidence status and fail-closed assessment rules |

## Source identifiers

| Identifier | Status | Notes |
|---|---|---|
| `weather` | Implemented | Live Open-Meteo and 2025 historical weather CSV |
| `terrain` | Implemented partly | Coordinates/elevation/slope/terrain text exist; segment GIS fields do not |
| `historical_disaster_records` | Implemented partly | 100-record workbook exists; provenance and independent verification require review |
| `social_media_posts` | Implemented partly | Facebook workbook and NLP pipeline exist |
| `news_articles` | Implemented partly | News workbook and NLP pipeline exist |
| `hiking_reviews` | Implemented partly | TripAdvisor and hiking-source workbooks exist |
| `collected_user_reports` | Not integrated | No Google Form workbook or structured response dataset is in the repository |
| `ecological_records` | Not integrated | No authoritative species/sighting/trail ecological dataset |
| `maintenance_records` | Not integrated | No maintenance or closure dataset |
| `park_authority` | Not integrated | No official park-authority notice feed |

## Feature status

The feature registry uses three statuses:

- `AVAILABLE`: the implementation has an existing live or historical source.
- `PLANNED`: conceptually required but not normalized or integrated.
- `UNAVAILABLE`: no identified source or implementation.

The feature classifications are mutually exclusive. Phase 1 feature audit counts are generated from [config/feature_registry.json](config/feature_registry.json):

- Available: 20
- Planned: 10
- Unavailable: 80

These counts include all 110 registry entries. The registry has 110 entries because it includes:

- 105 unique features referenced by the 27-category taxonomy.
- 5 additional implemented terrain fields: `elevation_m`, `latitude`, `longitude`, `terrain_type`, and `aspect_degrees`.

No feature has overlapping status classifications and no duplicate JSON keys exist.

## Examples of available features

| Feature | Source | Notes |
|---|---|---|
| `temperature_c` | Weather | Historical CSV and live forecast |
| `apparent_temperature_c` | Weather | Live Open-Meteo |
| `relative_humidity_pct` | Weather | Historical CSV; live noon value |
| `precipitation_sum_mm` | Weather | Live Open-Meteo daily sum |
| `rainfall_24h_mm` | Weather | Offline 24-hour engineered feature |
| `rainfall_72h_mm` | Weather | Offline 72-hour engineered feature |
| `rainfall_3h_mm` | Weather | Offline 3-hour engineered feature |
| `wind_speed_kmh` | Weather | Historical/live |
| `wind_gust_kmh` | Weather | Historical/live |
| `wind_direction_degrees` | Weather | Historical |
| `weather_code` | Weather | Historical/live |
| `dew_point_depression_c` | Weather | Offline derived feature |
| `precipitation_probability` | Weather | Live Open-Meteo |
| `slope_degrees` | Terrain | Workbook and backend catalog |
| `elevation_m` | Terrain | Workbook and backend catalog |
| `terrain_type` | Terrain | Free-text/normalized terrain description |
| `latitude` | Terrain | Trail coordinates |
| `longitude` | Terrain | Trail coordinates |

## Examples of planned or unavailable features

| Feature | Status | Reason |
|---|---|---|
| `visibility_m` | UNAVAILABLE | Live service does not request measured visibility |
| `lightning_probability` | UNAVAILABLE | Not requested from the weather provider |
| `soil_moisture` | UNAVAILABLE | No soil-moisture source |
| `upstream_rainfall` | UNAVAILABLE | No catchment/upstream network |
| `stream_level` | UNAVAILABLE | No gauge or direct observation |
| `confirmed_species_sighting` | UNAVAILABLE | No authoritative ecological-sighting source |
| `nest_locations` | UNAVAILABLE | No nest registry |
| `plant_species` | UNAVAILABLE | No credible named plant registry |
| `bridge_condition` | UNAVAILABLE | No infrastructure inspection source |
| `closure_status` | UNAVAILABLE | No park-authority closure feed |

Missing feature values must remain absent or produce `INSUFFICIENT_EVIDENCE`/`NOT_SUPPORTED`. They must not be zero-filled in a way that fabricates evidence.

## Ecological evidence fields

Ecological evidence checks use:

| Field | Meaning |
|---|---|
| `trail_name` | Trail or route segment under assessment |
| `trail_evidence_verified` | Authoritative or independently verified trail presence |
| `confirmed_species_sighting` | Verified identification and sighting |
| `event_type` | `sighting`, `presence`, `attack`, or `aggressive_encounter` |

Attack/aggression evidence is separate from a sighting. It must not be inferred from presence or a species label.

## Assessment status values

| Status | Meaning |
|---|---|
| `AVAILABLE` | Feature source exists and can be used after validation |
| `PLANNED` | Feature is conceptual or partially integrated |
| `UNAVAILABLE` | Feature source/implementation is missing |
| `INSUFFICIENT_EVIDENCE` | No supported assessment can be generated |
| `NOT_SUPPORTED` | The combination/species relationship is not credible for Sri Lanka |
| `SIGHTING_EVIDENCE` | Verified sighting/presence evidence only |

## Existing data files

| File | Data |
|---|---|
| `ML_models/component02/data/historical_hazards.xlsx` | 100 historical records; provenance is not independently verified in the repository |
| `ML_models/component02/data/weather_observations.csv` | 131,400 hourly observations across 15 trails for 2025 |
| `ML_models/component02/data/trail_terrain.xlsx` | 15 terrain records |
| `ML_models/component02/data/facebook.xlsx` | 16 collected social posts |
| `ML_models/component02/data/tripadvisor.xlsx` | 43 collected reviews |
| `ML_models/component02/data/hikingsources.xlsx` | 68 hiking-source records |
| `ML_models/component02/data/news.xlsx` | 14 collected news articles |

## Phase 3 social reliability data

The new Phase 3 evaluator produces a separate row for each normalized source-record/hazard-ID pair:

| Field | Meaning |
|---|---|
| `record_id` | Phase 2 normalized source record identifier |
| `hazard_id` | Stable Phase 1 taxonomy ID |
| `source_type`, `source_identifier` | Canonical source class and source dataset identity |
| `reliability_status` | `scored`, `insufficient_evidence`, `duplicate_or_repeated`, `not_supported`, or another explicit state |
| `evidence_reliability_score` | Weighted evidence reliability/relevance score in [0,1], or null |
| `dimension_scores` | JSON mapping of the six dimensions to score or null |
| `dimension_statuses` | JSON mapping with per-dimension state |
| `dimension_explanations` | JSON mapping with reproducible rationale |
| `available_dimension_count` | Count of scoreable dimensions |
| `missing_required_dimensions` | Required dimensions preventing scoring |
| `corroboration_status` | `independent`, `uncertain`, or `duplicate_or_repeated` |
| `independent_corroboration_count` | Distinct corroborating records meeting independence criteria |
| `configuration_version` | Reliability configuration version |
| `assessment_as_of` | Date used for temporal decay |
| `is_hazard_risk_or_probability` | Always false; reliability is not hazard risk/probability |

Configuration is stored in `config/social_reliability_config.json`. Method and limitations are documented in [SOCIAL_RELIABILITY_METHODOLOGY.md](SOCIAL_RELIABILITY_METHODOLOGY.md).

New sidecar outputs:

- `ML_models/component02/outputs/social_evidence_reliability.csv`
- `ML_models/component02/outputs/social_evidence_reliability.json`

The JSON includes a full configuration snapshot and SHA-256 hash for reproducibility. These outputs do not replace the legacy `social_reliability_evaluated.csv` or `trail_social_hazard_matrix.csv`. They are consumed as reliability metadata by the separate Phase 5 rule engine and Phase 6 evidence-selection service, but do not alter the legacy fusion/model feature inputs.

## Phase 4 Trail Hazard Knowledge Base

The read-only `GET /api/v1/hazards/knowledge-base` endpoint returns the assembled knowledge base described in [HAZARD_KNOWLEDGE_BASE.md](HAZARD_KNOWLEDGE_BASE.md).

| Entity or field | Meaning |
|---|---|
| `hazards[].hazard_id` | Canonical Phase 1 stable hazard ID |
| `hazards[].assessment_support_status` | Ecological registry state or `NOT_ASSESSED` where no assessment-support state is defined |
| `hazards[].relevant_features` | Taxonomy features with feature group, availability status, and unspecified per-feature requirement |
| `hazards[].required_features`, `optional_features` | Empty because Phase 1 does not distinguish feature-level mandatory/optional inputs |
| `trails[].trail_id` | Deterministic `TRL-<slug>` derived from the existing trail catalog name |
| `trails[].feature_values` | Only existing catalog values: coordinates, elevation, slope, and terrain text |
| `trails[].data_availability` | Missing AVAILABLE feature values and known source limitations |
| `relationships[]` | Taxonomy-derived candidate hazard-to-feature relationships; evidence basis, reference, feature status, validation, activation, confidence, and limitations are explicit |
| `evidence_links[]` | Hazard-to-normalized-record references; no NLP mention is converted into a verified incident |
| `evidence_links[].reliability_assessment` | Phase 3 quality metadata only, never hazard risk, probability, or relationship confidence |
| `relationship_counts` | Supported, hypothetical, excluded unsupported, and emitted relationship counts |
| `data_sources` | Availability and record counts for registries/catalog/sidecars |

Phase 4 currently emits 207 hypothetical feature relationships, excludes 7 feature associations for unsupported sloth bears, and asserts 0 relationships as externally supported, verified historical, or verified observed-trail evidence. The 1,008 evidence links from 241 records are unverified. Missing normalized/reliability outputs are marked `not_generated`. The terrain workbook is not joined to named trails because its numeric IDs cannot be mapped safely and some values conflict with the backend catalog.

## Phase 5 Hazard Relationship Rule Engine

`GET /api/v1/hazards/rule-assessments?trail_name=<name>&forecast_date=YYYY-MM-DD` returns typed per-hazard rule assessments. See [HAZARD_RULE_ENGINE_METHODOLOGY.md](HAZARD_RULE_ENGINE_METHODOLOGY.md) for rule eligibility and limitations.

| Output field | Meaning |
|---|---|
| `trail_id`, `hazard_id` | Phase 4 trail ID and Phase 1 stable hazard ID |
| `assessment_timestamp`, `forecast_date` | Time of assessment and requested weather forecast date |
| `assessment_status` | `SUPPORTED`, `PROVISIONAL`, `INSUFFICIENT_EVIDENCE`, or `NOT_SUPPORTED` |
| `evaluated_rule_ids` | Rules with all required feature inputs available |
| `rule_evaluations` | Rule/relationship ID, rule status, conditions satisfied/not satisfied, and observation-only result |
| `excluded_rules` | Rule definitions/references and explicit exclusion reason/missing inputs |
| `supporting_feature_observations` | Available values from existing services, including source and `forecast`/`static_catalog` value kind |
| `supporting_evidence_references` | Verified incidents only; currently empty because no normalized record is verified |
| `candidate_evidence_references` | Unverified records eligible by exact trail, incident-date relevance, and Phase 3 status |
| `excluded_evidence` | Duplicate, stale, geographically unmatched, temporally unknown, or otherwise ineligible records with reasons |
| `reliability_metadata` | Phase 3 quality scores/statuses; explicitly not risk or occurrence probability |
| `missing_information`, `conflicts` | Required inputs absent and contradictory structured feature values; conflicts are not resolved automatically |
| `is_occurrence_probability` | Always false |

Current derived rule counts: 0 supported, 18 provisional, 189 insufficient-evidence, and 0 emitted `NOT_SUPPORTED` rules. Unsupported sloth-bear relationships remain excluded in Phase 4, while its hazard assessment remains `NOT_SUPPORTED`. The eight bound features are `temperature_c`, `apparent_temperature_c`, `relative_humidity_pct`, `precipitation_sum_mm`, `precipitation_probability`, `wind_speed_kmh`, `wind_gust_kmh`, and `slope_degrees`. No numeric hazard thresholds or social reliability cutoff is configured.

## Phase 6 Adaptive Fusion

`GET /api/v1/hazards/adaptive-fusion?trail_name=<name>&forecast_date=YYYY-MM-DD` returns category-specific source selection and eligibility results. Its configuration is in `config/adaptive_fusion.json`; hazard names, source lists, feature dependencies, and availability are resolved from the Phase 1 registries rather than duplicated.

| Output field | Meaning |
|---|---|
| `configured_fusion_strategy` | Per-category strategy from the Phase 6 registry |
| `selected_fusion_strategy` | Configured strategy when minimum evidence groups are present; otherwise `evidence_insufficient` |
| `eligible_sources`, `required_sources`, `optional_sources` | Strategy-permitted and currently implemented source IDs, split by configured requirement |
| `feature_dependencies` | Taxonomy-derived feature IDs, groups, source IDs, and Phase 1 availability status |
| `minimum_evidence_requirements`, `evidence_reliability_requirements` | Explicit group counts and reliability gates; no reliability score threshold |
| `temporal_relevance_requirement`, `geographic_relevance_requirement`, `applicable_rule_statuses` | Required incident-date, exact-trail, and Phase 5 rule-status policy |
| `selected_evidence_sources` | Registered sources with an eligible feature value or qualifying verified incident |
| `excluded_sources`, `excluded_evidence` | Source and record exclusions with explicit reasons |
| `available_features`, `missing_features` | Category-relevant features with registry status, actual observations, or missing/inactive reason |
| `rule_engine_status`, `assessment_status` | Preserved Phase 5 status; Phase 6 does not upgrade it |
| `evidence_reliability_metadata` | Phase 3 evidence-quality metadata, not risk/probability |
| `source_contributions` | Unique feature and verified-record references; no numeric weights or aggregate score |
| `conflicts` | Unresolved Phase 5 feature conflicts |
| `assessment_eligible` | True only when a configured `SUPPORTED` rule, minimum source/features, and conflict/ecological gates all pass |
| `is_occurrence_probability` | Always false |

Configured strategy counts are 5 environmental-only, 7 terrain+environmental, 14 social-only, and 1 environmental+social. `evidence_insufficient` is a runtime fallback rather than a category's configured strategy. The environmental+social configuration uses only Phase 1-listed sources; no strategy adds a new source to a category.

Social contribution requires a verified incident, exact-trail geographic relevance, non-null incident-date temporal relevance, and a scored Phase 3 assessment. Publication-only dates and unverified NLP/report candidates are not counted. Duplicate record IDs are deduplicated; uncertain corroboration remains uncertain and is not counted as independent. There is no minimum reliability score, fusion weight, composite fusion score, or occurrence-probability estimate.

In the mocked Pidurangala API integration check, 5 categories selected environmental-only, 1 selected terrain+environmental, and 21 returned `evidence_insufficient`; rule statuses were 12 provisional, 14 insufficient-evidence, and 1 not-supported. No category was assessment-eligible because Phase 4 has zero validated relationships. Baseline A/B/C datasets, models, metric outputs, and forecast behavior remain unchanged; no Phase 6 comparative performance evaluation has been conducted. See [ADAPTIVE_FUSION_METHODOLOGY.md](ADAPTIVE_FUSION_METHODOLOGY.md).

## Phase 7 Hybrid Assessment

`GET /api/v1/hazards/hybrid-assessments?trail_name=<name>&forecast_date=YYYY-MM-DD` returns the unified Phase 1-6 assessment for all categories. Add `hazard_id=<taxonomy-id>` to return one category; an optional timezone-aware `assessment_timestamp` supports reproducible evaluation. Unknown trails or hazard IDs return HTTP 422. This read-only route does not modify or call the legacy forecast endpoint.

| Output field | Meaning |
|---|---|
| `assessment_status` | Unified status: `ASSESSMENT_ELIGIBLE`, `PROVISIONAL`, `INSUFFICIENT_EVIDENCE`, `NOT_SUPPORTED`, or `CONFLICTING_EVIDENCE` |
| `assessment_eligible` | True only for a supported Phase 5 rule with a validated Phase 4 relationship used by the rule and Phase 6 eligibility |
| `rule_engine_status` | The unchanged Phase 5 status, separate from the unified assessment status |
| `selected_evidence_strategy`, `selected_sources`, `excluded_sources` | Phase 6 strategy and source decisions, including source exclusion explanations |
| `environmental_observations`, `terrain_observations` | Actual Phase 5 observations split by Phase 1 feature group; weather values are forecasts and terrain values are static catalog values |
| `social_evidence_references` | Separate verified incidents, unverified candidates, and excluded evidence; these are references, not probabilities |
| `evidence_reliability_metadata` | Phase 3 quality metadata, separate from hazard confidence or occurrence probability |
| `rule_evaluation_results` | Evaluated rule IDs, evaluations, and excluded rules |
| `knowledge_base_relationship_references` | Phase 4 relationship IDs, evidence basis/references, validation, availability, activation, and confidence metadata |
| `missing_inputs`, `conflicting_evidence` | Explicit missing-input details and unresolved conflicts |
| `prediction_eligibility` | Separate predictive gate and unmet requirements; all current categories are ineligible |
| `stages` | Per-stage output and completion/partial status for the orchestration |
| `is_occurrence_probability` | Always false |

`ASSESSMENT_ELIGIBLE` is gated by a Phase 5 `SUPPORTED` status, a validated and appropriately evidenced Phase 4 relationship referenced by an evaluated rule, and Phase 6 eligibility. A Phase 4 hypothesis cannot be upgraded by orchestration. Prediction eligibility additionally requires category-specific verified labels, representative training data, validated features, temporal/geographic alignment, and a suitable evaluation. No category currently meets these criteria; probabilities and numeric risk scores are not emitted. See [HYBRID_ASSESSMENT_METHODOLOGY.md](HYBRID_ASSESSMENT_METHODOLOGY.md).

## Phase 8 Uncertainty Assessment

Phase 8 adds `uncertainty_assessment` to each `hazard_assessments[]` entry returned by the existing hybrid assessment endpoint. It does not change assessment status, prediction eligibility, forecast behavior, or the endpoint request parameters.

| Output field | Meaning |
|---|---|
| `dimensions[]` | One descriptive uncertainty assessment for evidence, temporal, geographic, features, relationships, and model |
| `uncertainty_status` | Dimension-specific categorical state; no generic `LOW`/`MODERATE`/`HIGH` rating or numeric score |
| `supporting_metadata` | Existing status counts, precision counts, feature availability, relationship validation, and source metadata |
| `missing_information` | Information gaps retained explicitly |
| `reason` | Classification rationale, including safeguards against date substitution, geospatial inference, and probability claims |
| `effect_on_assessment_eligibility` | Describes the existing Phase 5/6/7 gate; uncertainty does not change the gate |
| `recommended_data_improvement` | Data collection or validation needed to reduce the stated limitation |
| `overall` | Summary and the existing pipeline dimensions limiting assessment/prediction eligibility; no ranking or aggregation score |

Temporal precision uses the Phase 2 categories `exact`, `approximate`, `date_only`, `month`, `year`, and `unknown`. Incident and publication precision are counted separately. `incident_age_by_record` is computed only for valid exact/date-only incident dates relative to the assessment date; records flagged with `date_substitution_used` are treated as unknown and excluded. This is descriptive age metadata, not risk. Publication-only dates remain publication-only.

Geographic classifications use explicit Phase 3 statuses (`exact_trail`, `known_trail_section`, `nearby_area`, `broad_region`, `unknown`) and exact Phase 4 trail mapping. No coordinates or missing locations are inferred. Feature summaries reuse Phase 6 `AVAILABLE` values and missing-feature status, preserving `forecast` and `static_catalog` value kinds. Relationship summaries retain Phase 4 validation status and Phase 5 rule status. `model` is `NOT_APPLICABLE`: the hybrid assessment invokes no validated category-specific prediction model, so it computes no model uncertainty.

The overall summary uses existing Phase 6 eligibility reasons and Phase 7 validation gates only. Its dimension lists are not severity rankings. For ecological categories marked `NOT_SUPPORTED`, evidence, temporal, and geographic metadata are not interpreted as evidence of presence; no uncertainty classification can override that restriction. See [UNCERTAINTY_ASSESSMENT_METHODOLOGY.md](UNCERTAINTY_ASSESSMENT_METHODOLOGY.md).
