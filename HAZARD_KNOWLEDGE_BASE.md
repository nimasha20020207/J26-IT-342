# Trail Hazard Knowledge Base

## Purpose and architecture

Phase 4 adds a read-only knowledge-base view over existing Component 2 data. It does not create a second taxonomy or trail catalog:

- Hazard entities are composed from `config/hazard_taxonomy.json` through the Phase 1 taxonomy service.
- Feature availability and source IDs come from the Phase 1 registries.
- Ecological support states come from `config/ecological_evidence_registry.json`.
- Trail entities reuse the 15 named records in `backend/services/component02/trail_locations.py`.
- Evidence links join Phase 2 normalized records and Phase 3 reliability assessments by `(record_id, hazard_id)`.
- `GET /api/v1/hazards/knowledge-base` serves the assembled structure. It is read-only and does not change forecast routes or behavior.

The terrain workbook contains 15 numeric-ID rows but no trail names. Its coordinates, elevations, and descriptions conflict with the named backend catalog for some rows; therefore, it is not guessed or joined to named trails. The workbook is preserved.

## Entity structures

### Hazard

Each hazard contains its stable taxonomy ID, name, group, description, ecological assessment support status, registered source types, weather dependency, and relevant features annotated with the feature registry's availability. Phase 1 does not specify which individual relevant features are mandatory or optional, so the entity leaves `required_features` and `optional_features` empty and explicitly marks those requirements as unspecified.

### Trail

Stable `TRL-<slug>` IDs are deterministically derived from the existing catalog names. Each trail exposes the catalog's coordinates, elevation, slope, and terrain description. Only existing values are attached. Per-trail missing available features are listed; weather values are left empty because they are time-scoped, and PLANNED/UNAVAILABLE features are never filled with placeholders.

## Relationships and evidence requirements

### Hazard–feature relationships

The service expands the Phase 1 taxonomy's relevant feature lists into candidate-feature relationships. Each has a stable ID, endpoint IDs, relationship type and direction, explanation, taxonomy reference, feature status, evidence basis, null confidence/strength, validation state, activation state, and limitations.

Taxonomy membership defines a research hypothesis, not a causal finding. These relations are never activated as assessments. PLANNED and UNAVAILABLE features are explicitly inactive. Ecological candidate relations have a separate blocked gate pending appropriate ecological evidence; the unsupported sloth-bear category's feature relations are excluded.

### Hazard–evidence links

Normalized records are linked to taxonomy hazards only where the record lists a valid stable hazard ID. A trail association is added only when `trail_name` exactly matches an existing catalog name. Source file/identifier and publication and incident dates/precision remain distinct in the link. NLP mentions and unverified historical records remain unverified; they do not become incidents or relationship proof.

Matched Phase 3 fields (reliability status/score, dimension scores, and corroboration status) are evidence-quality metadata only. They are never used as relationship confidence, causal strength, hazard risk, or occurrence probability.

Supported relationship classes are reserved for authoritative external research, verified local historical evidence, or verified observed trail evidence. No such relationship is currently asserted. No numerical causal strengths are assigned.

## Current inventory

At implementation time, the knowledge base contains:

- 27 hazard entities and 15 trail entities.
- 214 taxonomy hazard–feature associations in the source taxonomy.
- 207 emitted candidate relationships, all classified as `hypothesis_requiring_validation`.
- 7 unsupported feature associations excluded because they belong to the `NOT_SUPPORTED` sloth-bear category.
- 0 relationships supported by authoritative external research, verified local historical evidence, or verified observed trail evidence.
- 1,008 hazard–evidence links from 241 normalized records; the current normalized dataset has no verified incidents. Matching Phase 3 reliability metadata is attached where available.

Counts describe the available repository data and are recomputed by the service; they are not model performance or hazard-risk results.

## Feature availability and ecology safeguards

`config/feature_registry.json` remains authoritative. The knowledge base carries each feature status into the hazard–feature relationship and does not treat an AVAILABLE classification as proof that a trail/time-specific value exists. Existing catalog values are limited to coordinates, elevation, slope, and terrain text. Missing values remain missing.

The ecological registry controls support status. Unsupported species combinations are not emitted as relationships. Other ecological relations remain blocked until trail-appropriate evidence exists. Weather and terrain are not treated as proof of species presence; sightings are not attacks.

## API

`GET /api/v1/hazards/knowledge-base` returns the assembled hazards, trails, source/feature/ecological registries, candidate relationships, evidence links, data-source status, counts, and limitations. Missing normalized or reliability outputs are reported as `not_generated`; no evidence is synthesized.

## Limitations

- There are no integrated authoritative external relationship references.
- All 100 historical records remain unverified; all NLP/social/review evidence remains distinct from verified incidents.
- The terrain workbook cannot be safely reconciled with named trail entities from current identifiers.
- Static trail entities have no route segments; point coordinates do not establish that a hazard applies along a whole trail.
- Feature availability is not feature-value completeness or evidence of causality.
- No Phase 5 rule engine, forecast integration, fusion, model inference, or frontend was added.
