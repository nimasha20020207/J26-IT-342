# Hazard Taxonomy

## Purpose

This document defines the Component 2 Phase 1 hazard taxonomy. The canonical machine-readable registry is [config/hazard_taxonomy.json](config/hazard_taxonomy.json).

The implementation retains 27 categories. A category in the taxonomy is an assessment definition, not an active or confirmed hazard assessment.

## Taxonomy Version

- Taxonomy version: 1.1
- Stable IDs: `HZ-WTH-*`, `HZ-TEN-*`, `HZ-ECO-*`, `HZ-OPS-*`
- IDs are not reused or renamed.
- A category added later must receive a new ID and a new registry entry.

## Weather-dependent hazards

| ID | Hazard |
|---|---|
| HZ-WTH-001 | Heavy rainfall |
| HZ-WTH-002 | Strong winds |
| HZ-WTH-003 | Dense fog or poor visibility |
| HZ-WTH-004 | Thunderstorms and lightning |
| HZ-WTH-005 | Heat exposure and dehydration risk |

## Weather and terrain-dependent hazards

| ID | Hazard |
|---|---|
| HZ-TEN-001 | Slippery or muddy trails |
| HZ-TEN-002 | Landslides |
| HZ-TEN-003 | Rockfalls |
| HZ-TEN-004 | Flash floods and stream overflow |
| HZ-TEN-005 | Unstable ground |
| HZ-TEN-006 | Trail erosion |
| HZ-TEN-007 | River-crossing hazards |

## Ecological and biological hazards

| ID | Hazard |
|---|---|
| HZ-ECO-001 | High leech activity |
| HZ-ECO-002 | Wildlife encounters |
| HZ-ECO-003 | Leopard sightings |
| HZ-ECO-004 | Sloth bear encounters |
| HZ-ECO-005 | Wild boar encounters |
| HZ-ECO-006 | Elephant encounters |
| HZ-ECO-007 | Monkey sightings |
| HZ-ECO-008 | Snake encounters |
| HZ-ECO-009 | Wasps and other stinging insects |
| HZ-ECO-010 | Tick and mosquito activity |
| HZ-ECO-011 | Toxic or irritating plants |

Species-specific categories were introduced so the system can distinguish different ecological relationships, trail habitats, evidence quality, and safety guidance. Generic wildlife text must not be automatically assigned to every species.

## Ecological evidence policy

Ecological categories are fail closed:

- `NOT_SUPPORTED`: no credible Sri Lankan presence evidence supports assessment.
- `INSUFFICIENT_EVIDENCE`: Sri Lankan presence may be credible, but verified trail/species/sighting evidence is missing.
- `SIGHTING_EVIDENCE`: a confirmed species/presence sighting exists. This is not an attack probability.
- No attack, aggression, or injury probability is generated from a sighting.

Sloth bear is retained as a category for taxonomy stability but is marked `NOT_SUPPORTED` for Sri Lanka because credible evidence does not support the species' presence.

Leopard, elephant, wild boar, monkey, snake, insect, leech, and general wildlife categories are not automatically risk-assessed because trail-level ecological evidence is absent in the repository.

Toxic or irritating plants remain insufficient evidence until named species and credible trail-presence records are added.

## Operational hazards

| ID | Hazard |
|---|---|
| HZ-OPS-001 | Trail obstructions |
| HZ-OPS-002 | Fallen trees and branches |
| HZ-OPS-003 | Damaged trail infrastructure |
| HZ-OPS-004 | Maintenance-related hazards |

## Weather dependency meanings

| Dependency | Meaning |
|---|---|
| `required` | Weather is an essential input for the assessment. |
| `conditional` | Weather is a conditional contributing factor; terrain or direct evidence remains primary. |
| `indirect` | Weather may modify ecological suitability only if documented evidence supports the relationship. |
| `none` | Weather must not be used for this category. |

No ecological category currently has `indirect` or `required` weather dependency. Ecological relationships can only be enabled after documented evidence is added to the ecological evidence registry.

## Source registry

The canonical source registry is [config/source_registry.json](config/source_registry.json).

Original approved source types:

- `weather`
- `terrain`
- `historical_disaster_records`
- `social_media_posts`
- `news_articles`
- `hiking_reviews`
- `collected_user_reports`

Additional formal types:

- `ecological_records`
- `maintenance_records`
- `park_authority`

Dataset identifiers such as Facebook, TripAdvisor, hiking sources, and news worksheets map to the canonical types through the source registry.

The repository has no Google Form/collected-user-report dataset and no implemented ecological, maintenance, or park-authority source. These sources remain valid registry identifiers but are currently not integrated.

## Feature availability

The canonical feature audit is [config/feature_registry.json](config/feature_registry.json).

At Phase 1:

- `AVAILABLE`: live or historical implementation exists.
- `PLANNED`: conceptually needed, but normalization or integration is incomplete.
- `UNAVAILABLE`: no identified implemented source.

Missing, planned, and unavailable features must be reported rather than assigned fabricated values. Assessment logic must check feature availability before use.

## Hazard ID stability

The four prefixes remain reserved:

- `HZ-WTH-*` weather-dependent
- `HZ-TEN-*` weather/terrain-dependent
- `HZ-ECO-*` ecological/biological
- `HZ-OPS-*` trail condition/operational

The existing IDs are used by the backend taxonomy endpoint, NLP registry configuration, ecological evidence registry, and documentation.
