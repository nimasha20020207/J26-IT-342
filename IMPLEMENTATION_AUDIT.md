# Implementation Audit

## 1. Audit Scope

This audit covers the tracked repository implementation for Component 2:

- Backend FastAPI application
- Flutter mobile application
- Component 02 data, feature-engineering, NLP, reliability, fusion, and model scripts
- Existing datasets and generated outputs
- Database configuration
- Tests and documentation

Generated virtual environments, build directories, and Flutter caches were excluded from implementation review. Existing unrelated working-tree changes to generated Linux, macOS, and Windows plugin registrant files were not modified.

## 2. Executive Summary

The project has a complete demonstration path for a Sri Lankan hiking-trail hazard forecast:

`Flutter trip planning -> FastAPI forecast endpoint -> Open-Meteo live weather -> terrain/profile lookup -> Baseline 03 model inference -> hazard dashboard, map, trends, social signals, and recommendations`

The repository already contains a useful multi-source research pipeline, but it is not yet a dependable category-specific hazard forecasting system. The current implementation has several material limitations:

1. Forecasting is organized around 10 generic categories, not the full configurable hazard taxonomy requested for the redesign.
2. One generic adaptive-fusion feature vector and one generic risk regressor/classifier are used across all hazard categories.
3. Social publication dates are used or displayed as though they represented recent hazard observations without a clear incident-date distinction.
4. Reliability scoring is implemented, but corroboration is currently based on the number of reports for a trail rather than independent reports for the same hazard, location, and time.
5. The social/NLP implementation has not been fully integrated into a live pipeline; an active later implementation is present, but much of the earlier pipeline file is retained as commented code.
6. The historical event dataset is small and may not have independently verifiable incident provenance.
7. No persistent hazard, source-evidence, model-version, or prediction database tables are implemented.
8. Several frontend trend statements and heat-map fallback values are presentation placeholders rather than measured forecasts.
9. The model and rule outputs should not yet be presented as validated operational probabilities.

## 3. Existing Modules

| Area | Module | Current functionality | Classification |
|---|---|---|---|
| Backend app | `backend/main.py` | Creates FastAPI app, enables CORS, registers Component 02 routes, exposes health and database checks | Retain |
| Forecast API | `backend/api/component02/forecasts.py` | `POST /api/v1/forecasts`, `GET /api/v1/weather`, heat-zone and trail-catalog endpoints | Improve |
| Forecast service | `backend/services/component02/forecast_service.py` | Live Open-Meteo lookup, terrain lookup, social matrix lookup, adaptive weights, model inference, fallback rules, generated trends | Modify |
| Weather service | `backend/services/component02/weather_service.py` | Open-Meteo forecast request and daily/12:00 weather parsing | Retain, extend |
| Trail catalog | `backend/services/component02/trail_locations.py` | 15 representative trail coordinates and terrain summaries | Improve |
| Pydantic schemas | `backend/schemas/component02/forecast.py` | API request, hazard, weather, social, trend, heat-zone, and trail response models | Modify |
| Database setup | `backend/database.py` | PostgreSQL configuration with fallback SQLite; no application models or migrations | Improve |
| Flutter entry | `frontend/venture_mobileapp/lib/main.dart` | App route setup and Component 02 screen navigation | Retain |
| Trip planning | `frontend/venture_mobileapp/lib/screens/component02/trip_planning.dart` | Trail/date selection and live weather preview | Retain |
| Processing | `frontend/venture_mobileapp/lib/screens/component02/processing.dart` | Calls forecast API and handles loading/retry states | Improve |
| Dashboard | `frontend/venture_mobileapp/lib/screens/component02/dashboard.dart` | Displays overall risk, weather, hazards, and recommendations | Modify |
| Heat map | `frontend/venture_mobileapp/lib/screens/component02/heatmap.dart` | Flutter Map/OpenStreetMap markers and API/fallback heat zones | Modify |
| Temporal trends | `frontend/venture_mobileapp/lib/screens/component02/temporal_trends.dart` | Displays hourly and daily risk arrays | Modify |
| Social intelligence | `frontend/venture_mobileapp/lib/screens/component02/social_intelligence.dart` | Displays social/news/report text and reliability labels | Improve |
| Final assessment | `frontend/venture_mobileapp/lib/screens/component02/final_assessment.dart` | Displays action, summary, precautions, and request metadata | Retain |
| API client | `frontend/venture_mobileapp/lib/services/api_service.dart` | Dio API calls and offline cache fallback | Retain, extend |
| Flutter models | `frontend/venture_mobileapp/lib/models/component02/hazard_data.dart` | JSON decoders for forecast and heat-zone responses | Modify |
| Offline cache | `frontend/venture_mobileapp/lib/services/offline_cache.dart` | Stores and retrieves API JSON by forecast/weather cache key | Retain |

## 4. Existing Data Assets

| Dataset | Location | Observed shape/content | Assessment |
|---|---|---|---|
| Historical hazard records | `ML_models/component02/data/historical_hazards.xlsx` | 100 records; 10 records for each of 10 categories; 15 trails; 2025-01-01 to 2025-10-25 | Improve/provenance required |
| Facebook posts | `ML_models/component02/data/facebook.xlsx` | 16 records; record ID, date, location, content | Improve |
| TripAdvisor reviews | `ML_models/component02/data/tripadvisor.xlsx` | 43 records | Improve |
| Hiking source reviews | `ML_models/component02/data/hikingsources.xlsx` | 68 records | Improve |
| News articles | `ML_models/component02/data/news.xlsx` | 14 records | Improve |
| Trail terrain | `ML_models/component02/data/trail_terrain.xlsx` | 15 trails; elevation, slope, aspect, terrain | Retain, verify |
| Hourly weather observations | `ML_models/component02/data/weather_observations.csv` | 131,400 rows across 15 trails for 2025 | Retain, validate provenance |
| Duplicate datasets copy | `datasets/component02/*.xlsx` | Facebook, news, and TripAdvisor copies | Retain; do not overwrite |

No Google Form response file or Google survey dataset was found in the tracked repository. No dedicated source-provenance or incident-date evidence file was found.

The 100 historical records contain exactly 10 examples for each of 10 hazard categories. This regular structure and the lack of source/link/provenance columns mean it should not be presented as an independently validated historical-disaster dataset until provenance is established.

## 5. Database Structure

The repository has no SQLAlchemy hazard domain models and no migration/schema implementation. `database.py`:

- Configures PostgreSQL from environment variables.
- Provides a SQLAlchemy session dependency.
- Falls back to `venture_local.db` SQLite when PostgreSQL setup fails.
- Does not create domain tables or persist forecasts.

PostgreSQL/PostGIS schema and the database folders contain `.gitkeep` placeholders. Heat zones and forecasts are currently produced from files or memory rather than a persistent database.

## 6. Weather API Integration

The live integration is implemented in `backend/services/component02/weather_service.py`:

- Uses Open-Meteo forecast API.
- Uses Sri Lanka timezone (`Asia/Colombo`).
- Restricts dates to today through 15 days ahead.
- Requests daily temperature, apparent temperature, precipitation probability/amount, wind/gust, weather code, and noon humidity.
- Maps weather codes to human-readable conditions.
- Raises typed provider errors for HTTP or incomplete-data failures.

Strengths:

- Clear provider attribution.
- Date-window validation.
- Unit tests mock Open-Meteo and verify parsing/rejection behavior.

Gaps:

- The forecast point is representative of the trail/area, not route-wide.
- Hourly and route-segment weather are not represented.
- The live forecast is not connected to a persistent weather observation store.
- The backend only consumes maximum/summary variables for hazard assessment.

## 7. Terrain Pipeline

The implementation contains two terrain representations:

- `ML_models/component02/data/trail_terrain.xlsx`: detailed trail data used by offline processing.
- `backend/services/component02/trail_locations.py`: coordinates and elevation/slope/terrain strings used by API forecasts.

The offline terrain file includes 15 trails and elevation/slope/aspect/terrain fields, but several slope/aspect values may be incomplete. The backend values are representative and are not segment-level GIS data. The API does not currently use trail-route geometry, soil, drainage, exposure, or trail-segment features.

## 8. Social and NLP Implementation

The repository contains 141 source records:

- 16 Facebook
- 43 TripAdvisor
- 68 hiking-source records
- 14 news records

An active BERTopic pipeline exists after line 473 of `ML_models/component02/bertopic/bertopic_pipeline.py`. Its earlier implementation is retained as comments. The active pipeline:

- Loads the four source datasets.
- Normalizes record ID, date, location, and content.
- Uses keyword/negation-aware hazard mention extraction.
- Optionally uses zero-shot or embedding/topic components for classification.
- Outputs integrated and hazard-detail CSV files.
- Uses a 12-category configuration.

The existing BERT/NLP artifacts include a `bertopic_hiking_model` directory and topic extraction outputs. The active keyword implementation and the current hazard labels should be kept distinct:

- Keyword mention extraction does not establish a confirmed incident.
- Publication date does not establish hazard occurrence date.
- Location matching does not establish route-level or time-specific relevance.
- Animal mention or sighting text must not be converted into attack probability.

## 9. Existing Social Reliability Score

`social_reliability.py` calculates a record-level reliability score as:

`R = 0.35 x source credibility + 0.25 x geo relevance + 0.20 x NLP confidence + 0.20 x corroboration`

Source credibility is:

- News: 0.90
- Hiking sources: 0.85
- TripAdvisor: 0.70
- Facebook: 0.50

Geo relevance is 1.0 for matched trail-name, 0.6 for partial/region match, and 0.2 otherwise.

NLP confidence uses the maximum non-null hazard score in the generated JSON.

Corroboration is currently derived from the total number of all reports for a trail. The formula saturates at 1.0 after approximately five reports. It does not verify independent sources, duplicate text, hazard identity, location segment, or publication/incident time overlap.

The trail-level matrix also uses the maximum reliability-weighted hazard score rather than a frequency-aware aggregate with source and time context.

## 10. Existing Prediction and Fusion Logic

### Offline research baselines

`adaptive_fusion.py` builds three baselines:

1. Environmental-only features.
2. Fixed multi-source features with raw social values.
3. Reliability-aware adaptive weighting.

The evaluation dataset combines 100 historical positive events and 100 sampled calm weather observations. It uses a chronological split at 2025-07-31.

The adaptive weights use:

- Environmental extremity derived from rainfall, wind, and rule-triggered hours.
- Social reliability.
- A social weight capped from 0.05 to 0.45.

Each category currently receives the following generic environmental proxies:

- Rainfall proxy for slippery/muddy trails, landslides, and heavy rain.
- Humidity proxy for fog.
- Wind proxy for strong winds.
- Rule-triggered hours or zero-equivalent fallback for remaining categories.

### Trained models

The repository includes Random Forest hazard classifiers and Gradient Boosting risk regressors for three baselines. Baseline 03 models are used by the live service and spatial-risk generator.

The live model inference in `forecast_service.py`:

- Fetches one live weather summary.
- Uses terrain elevation/slope.
- Uses mean trail reliability and source credibility.
- Creates generic fused category features.
- Runs a generic classifier and risk regressor.
- Uses hard-coded probability boosts for four weather conditions.
- Generates fixed hourly trend adjustments and a five-row daily trend list.

The daily trend list is not limited to the actual requested date range, and two trend arrays are synthetic presentation transformations rather than daily model forecasts.

### Weather rule baseline

`weather_rule_baseline.py` provides category-specific experimental rules for:

- Landslide
- Rockfall
- Slippery trail
- Dense fog
- Leech activity
- Heavy rain
- Strong wind
- Trail obstruction

The configuration is explicitly labeled provisional. Some thresholds are not validated evidence thresholds. Rule statuses are indicators, not confirmed incidents or calibrated probabilities.

## 11. Existing Frontend Pages

The Flutter application contains:

- Trip planning and live weather preview
- Processing/loading screen
- Overall trail overview/dashboard
- OpenStreetMap heat-zone view
- Hourly/daily trend view
- Social intelligence report view
- Final recommendation/precaution view

The UI is coherent and already consumes the backend schema. Missing improvements include category metadata, evidence provenance, publication-versus-incident date, uncertainty/confidence, source independence, and explicit non-operational disclaimers.

## 12. Testing and Validation

Existing tests:

- One backend weather-service test module covering Open-Meteo parsing and forecast-window rejection.
- Flutter API and widget tests are present, with the exact scope to be validated in a later test run.

No known tests currently cover:

- Category taxonomy
- Category-specific assessment logic
- Social reliability formula and weighting
- Publication/incident date separation
- Historical data provenance
- Probability calibration
- Temporal trends
- Heat-zone category correctness
- Database persistence

## 13. Missing Functionality

The redesign is missing or incomplete in the following areas:

- Centralized, configurable taxonomy for all requested hazard categories
- Explicit hazard weather, terrain, ecological, and operational dependencies
- Category-specific assessment engines
- Assessment methods for hazards that do not depend on weather
- Reliability-aware source records with publication and incident-date fields
- Independent corroboration logic
- Google Form/report ingestion and validation
- Traceable historical records and confirmed ground truth
- Calibrated probability estimation only where sufficient validation exists
- Route-segment spatial features and environmental heat zones
- Temporal trend generation from model or validated observation evidence
- Database persistence of evidence, predictions, and model versions
- Credible Sri Lankan ecological presence data and uncertainty treatment
- API fields for evidence, confidence, data sufficiency, and methodology
- Explicit UI distinction between live weather, model output, proxy rule, and report

## 14. Required Modifications

### Retain

- FastAPI and Flutter architecture
- Open-Meteo live weather integration
- 15-trail catalog concept
- Offline cache behavior
- Existing offline datasets
- Existing trained artifacts as fallback/research baselines
- Existing test infrastructure

### Improve

- Trail catalog and coordinates
- Social reliability methodology
- Social report display and source provenance
- Heat-map presentation and fallback behavior
- Temporal trend presentation
- Database setup and data schemas

### Modify

- Forecast API and response schema
- Forecast service
- Flutter hazard and forecast models
- Three-baseline model and feature pipeline
- NLP category configuration
- Weather rule configuration
- Hazard dashboard, trends, and heat-zone views

### Replace Only if Necessary

- Generic 10-category hard-coded hazard list
- Generic adaptive fusion formula
- Generic multi-hazard classifier/regressor when category-specific validation data becomes available
- Synthetic daily/hourly trend transformations
- Hard-coded heat-zone fallback values

## 15. Evidence and Uncertainty Constraints

The implementation must:

- Preserve the distinction between report publication date and inferred or verified hazard occurrence date.
- Never present NLP mention counts as confirmed incidents.
- Never interpret animal sightings as attacks.
- Use species and ecological hazards only where credible Sri Lankan evidence supports them.
- Use synthetic data only for testing and label it clearly.
- Do not report model performance numbers as factual without retaining the corresponding evaluation result and dataset definition.
- Present probabilities only when a calibrated, sufficient, and validated dataset exists; otherwise return risk indicators and evidence status.

## 16. Proposed Changes Before Implementation

The following plan is proposed after this audit:

### Phase 1: Centralized taxonomy

- Add a Python taxonomy registry containing every requested category and required metadata.
- Add stable hazard IDs and configurable source/feature dependencies.
- Use it across backend, model pipelines, and API responses.

### Phase 2: Evidence and temporal data model

- Add explicit fields for publication date, incident date/status, source, location, hazard, evidence confidence, corroboration, and record provenance.
- Preserve small datasets and existing workbook formats.
- Separate report recency from the inferred hazard occurrence period.

### Phase 3: Reliability assessment

- Replace trail-only corroboration with hazard/location/time-aware corroboration.
- Deduplicate repeated text.
- Prevent source publication date from being interpreted as incident date.
- Expose formula components and reliability tier in API/UI.

### Phase 4: Category-specific assessment

- Implement one or more assessors per hazard group rather than a single generic formula.
- Keep ecological and operational categories independent of weather unless a configured relationship exists.
- Add data-sufficiency and evidence-status fields.
- Keep existing Baseline 03 artifacts as fallback baselines until replacements are validated.

### Phase 5: Probability and trend handling

- Calibrate category probabilities only for categories with sufficient ground truth.
- Keep rule scores and model scores separate from validated probabilities.
- Generate requested daily trends by bounded date range and data availability.
- Remove misleading fixed trend transformations and peak-hazard text.

### Phase 6: Persistence and visualization

- Add persistent source, evidence, prediction, and heat-zone records when project database use is approved.
- Keep existing API response compatibility where practical.
- Add category metadata, evidence, uncertainty, and methodology to Flutter screens.

### Phase 7: Validation

- Add focused backend and Flutter tests for taxonomy, date handling, reliability, category routing, trend bounds, and API compatibility.
- Test negative cases and missing data.
- Clearly label synthetic test fixtures.

## 17. Phase 1 Implementation Status

Phase 1 is implemented:

- Added a canonical registry at `config/hazard_taxonomy.json`.
- Added 27 configurable entries covering all requested weather, terrain/weather, ecological/biological, and operational categories.
- Added stable hazard IDs, descriptions, source dependencies, environmental/terrain/ecological features, weather dependency, and assessment methodology.
- Added a validated backend taxonomy loader.
- Added `GET /api/v1/hazards/taxonomy`.
- Updated NLP category configuration to load categories from the canonical registry, adding "no relevant hiking hazard" only as a non-hazard control category.
- Added focused taxonomy tests.

Live forecast behavior is intentionally unchanged in Phase 1. Category-specific assessment and probability behavior belong to later phases.
