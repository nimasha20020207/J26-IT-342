# Social Evidence Reliability Methodology

## Scope and separation

Phase 3 adds a separate research assessment for the reliability and relevance of each evidence-record/hazard pair. It does not estimate hazard risk, hazard occurrence probability, or model performance. It does not replace or call the legacy `social_reliability.py`, adaptive fusion pipeline, or live inference service.

The implementation is in:

- `backend/services/component02/social_evidence_reliability.py`
- `config/social_reliability_config.json`
- `ML_models/component02/evidence/assess_social_reliability.py`

The assessment consumes the Phase 2 normalized evidence output and the existing NLP output's `hazard_scores`. It writes new sidecar files:

- `ML_models/component02/outputs/social_evidence_reliability.csv`
- `ML_models/component02/outputs/social_evidence_reliability.json`

Existing normalized files and legacy reliability outputs remain unchanged.

## Dimension weights and composite

The six configurable dimensions each have weight `1/6`:

| Dimension | Weight | Range |
|---|---:|---:|
| Source credibility | 1/6 | 0–1 or missing |
| Geographic relevance | 1/6 | 0–1 or missing |
| Temporal relevance | 1/6 | 0–1 or missing |
| NLP extraction confidence | 1/6 | 0–1 or missing |
| Evidence specificity | 1/6 | 0–1 or missing |
| Independent corroboration | 1/6 | 0–1 or missing |

Equal weights are an explicit initial research configuration, not weights fitted or optimized on the small collected dataset. Source priors retain the earlier project values for comparison; they are provisional assumptions and not probabilities that an individual report is true.

For available dimensions `A`, score:

`R = sum(w_i * s_i for i in A) / sum(w_i for i in A)`

Missing dimensions are `null`, excluded from numerator and denominator, and listed with explanations. A score is emitted only when at least four dimensions are available and all three required dimensions—source credibility, geographic relevance, and evidence specificity—are available. Otherwise, state is `insufficient_evidence`. Exact/near duplicate reports have `duplicate_or_repeated` state and no composite score.

No score is automatically converted into a risk level or occurrence probability.

## 1. Source credibility

Configured source priors:

| Source identifier | Prior |
|---|---:|
| `news` | 0.90 |
| `hiking_sources` | 0.85 |
| `tripadvisor` | 0.70 |
| `facebook` | 0.50 |

These are retained legacy research priors for comparability, exposed in configuration, and explicitly provisional. They are not validated against a sufficiently large labeled dataset. A source identifier without a configured prior yields `null`, never zero or one.

Input requirements: `source_identifier`.

Limitations: source-level authority does not prove a specific claim, identity, observation, or incident.

## 2. Geographic relevance

| Relation | Score |
|---|---:|
| Exact configured trail | 1.00 |
| Known trail section | 0.85 |
| Nearby area | 0.65 |
| Broad region | 0.40 |
| Unknown | `null` |

An exact relation is assigned only when location text exactly matches a configured trail name. Other relations require explicit `geographic_relation` metadata; the service does not infer a nearby trail, trail section, or coordinates from vague text. Corroboration also requires matching geographic scope.

Input requirements: explicit location text, or an explicitly supplied geographic relation and scope.

Limitations: exact trail-name matching is not route-segment localization.

## 3. Temporal relevance

Only Phase 2 incident-date fields are used. Publication date is never substituted for incident date.

| Precision | Factor |
|---|---:|
| Exact | 1.00 |
| Date only | 0.85 |
| Approximate | 0.70 |
| Month | 0.55 |
| Year | 0.35 |
| Unknown | `null` |

Formula:

`T = precision_factor * 2 ** (-age_days / half_life_days)`

The configurable initial half-life is 30 days. Approximate date ranges use their midpoint when both boundaries exist. Invalid, missing, or future incident dates are not scored. Month/year records have lower precision factors; the stored date anchor is not treated as an exact incident date.

Input requirements: incident date/range and precision.

Limitations: the 30-day half-life and precision factors are provisional research parameters, not empirically calibrated.

## 4. NLP extraction confidence

The evaluator joins a record's hazard-specific raw zero-shot score from `bertopic_hazards_integrated.csv`, using source identifier, record ID, and hazard ID. Multiple hazard mentions on one source record produce separate record/hazard assessments but never multiple source reports.

Input requirements: matching per-hazard NLP score in the existing NLP artifact.

Limitations: scores are uncalibrated model extraction scores. They are not occurrence probabilities, and keyword-only mentions without matching scores remain missing for this dimension.

## 5. Evidence specificity

The implementation classifies record text into:

| Class | Score |
|---|---:|
| Direct observation | 0.90 |
| News incident description | 0.85 |
| General trail-condition description | 0.60 |
| Historical reference | 0.50 |
| Opinion/speculation | 0.30 |
| Unknown | `null` |
| Duplicate/repeated content | `null` and no composite |

The first-person/direct and news patterns are rule-based and their classes and explanations are retained. The classification never marks an incident verified; a news incident class is not a verification status.

Input requirements: source type, evidence status, and text.

Limitations: rule-based language patterns may misclassify context, negation, translated text, sarcasm, or quotations. Manual review remains important.

## 6. Independent corroboration

Corroboration is assessed by hazard ID, not by trail-wide report count.

1. Repeated hazard labels within the same source record are represented once per record/hazard pair.
2. Exact or near-identical text for the same hazard is marked `duplicate_or_repeated` and receives no corroboration boost.
3. Distinct content remains `uncertain` unless evidence establishes all of:
   - Same hazard ID
   - Compatible geographic relationship and same geographic scope
   - Compatible incident dates within the configured seven-day tolerance
   - Different source identifiers
   - Distinct source references
   - Distinct author identities
4. If these conditions are met, `independent_count` is scored as `n / (n + 1)`.
5. Unknown date or absent authorship/reference data yields `uncertain` and a `null` score.

Input requirements: source identity/reference, author identity, content, hazard ID, location/scope, and incident-date evidence.

Limitations: the current normalized dataset does not contain author IDs or source references. Consequently, its corroboration will commonly remain uncertain rather than assuming independence. Text-similarity detection uses a configurable character-sequence threshold and is a duplicate warning, not proof of shared authorship.

## Ecological safeguards

The Phase 1 ecological registry is consulted before any dimension score is produced. `NOT_SUPPORTED` and `INSUFFICIENT_EVIDENCE` are preserved as assessment states; the reliability score is `null`. Weather/NLP mention scores do not establish species presence. A sighting is not an aggressive encounter or attack.

## Reproducibility

The JSON output stores:

- Assessment date
- Configuration version and full configuration snapshot
- Configuration SHA-256
- Per-dimension scores, statuses, and explanations
- Available dimension count and missing required dimensions
- Corroboration status and independent count

To reproduce the run, preserve the normalized evidence and NLP input files and run:

```powershell
python ML_models/component02/evidence/assess_social_reliability.py --as-of YYYY-MM-DD
```

## API and fusion integration

No API or live forecast response changes are made in Phase 3. The new assessment is an offline sidecar only. Existing reliability outputs and their consumers remain available for comparison; Phase 3 values are not fed into adaptive fusion or model inference.
