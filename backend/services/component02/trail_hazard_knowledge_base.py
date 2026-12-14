from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from services.component02.hazard_taxonomy import HAZARD_TAXONOMY
from services.component02.trail_locations import TRAIL_COORDINATES, TRAIL_TERRAIN


BACKEND_ROOT = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_ROOT.parent
NORMALIZED_EVIDENCE_FILE = (
    REPO_ROOT
    / "ML_models"
    / "component02"
    / "outputs"
    / "normalized_evidence_records.json"
)
RELIABILITY_FILE = (
    REPO_ROOT
    / "ML_models"
    / "component02"
    / "outputs"
    / "social_evidence_reliability.json"
)

EVIDENCE_BASES = {
    "authoritative_external_research",
    "local_historical_evidence",
    "observed_trail_evidence",
    "hypothesis_requiring_validation",
    "unsupported_relationship",
}


def _read_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as file:
        value = json.load(file)
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return value


def _as_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value]
    if not isinstance(value, str) or not value.strip():
        return []
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return []
    return [str(item) for item in parsed] if isinstance(parsed, list) else []


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-")


def _trail_entities() -> tuple[list[dict[str, Any]], dict[str, str]]:
    trails: list[dict[str, Any]] = []
    trail_ids_by_name: dict[str, str] = {}
    for trail_name, (latitude, longitude) in TRAIL_COORDINATES.items():
        terrain = TRAIL_TERRAIN.get(trail_name)
        if terrain is None:
            raise ValueError(f"Trail terrain is missing for catalog trail {trail_name}")

        trail_id = f"TRL-{_slug(trail_name)}"
        if trail_id in {trail["trail_id"] for trail in trails}:
            raise ValueError(f"Generated duplicate trail ID for {trail_name}")
        trail_ids_by_name[trail_name.casefold()] = trail_id

        feature_values = {
            "latitude": latitude,
            "longitude": longitude,
            "elevation_m": terrain["elevation_m"],
            "slope_degrees": terrain["slope_degrees"],
            "terrain_type": terrain["terrain"],
        }
        registry_features = HAZARD_TAXONOMY.feature_registry["features"]
        missing_available_values = sorted(
            feature
            for feature, definition in registry_features.items()
            if definition["status"] == "AVAILABLE" and feature not in feature_values
        )
        trails.append(
            {
                "trail_id": trail_id,
                "trail_name": trail_name,
                "geographic_information": {
                    "latitude": latitude,
                    "longitude": longitude,
                    "source": "backend/services/component02/trail_locations.py",
                },
                "terrain_characteristics": {
                    "elevation_m": terrain["elevation_m"],
                    "slope_degrees": terrain["slope_degrees"],
                    "terrain_type": terrain["terrain"],
                    "source": "backend/services/component02/trail_locations.py",
                },
                "environmental_characteristics": {
                    "values": {},
                    "status": "time_scoped_values_not_attached",
                },
                "feature_values": feature_values,
                "data_availability": {
                    "available_features_missing_values": missing_available_values,
                    "planned_and_unavailable_features_have_no_values": True,
                    "limitations": [
                        "Only values present in the existing backend trail catalog are attached.",
                        "Weather values are time-scoped and are not copied into this static trail entity.",
                        "The terrain workbook has numeric IDs but no trail names and conflicts with catalog values; it is not joined to named trails.",
                    ],
                },
            }
        )
    return trails, trail_ids_by_name


def _hazard_entities() -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    hazards: list[dict[str, Any]] = []
    by_id: dict[str, dict[str, Any]] = {}
    ecological_registry = HAZARD_TAXONOMY.ecological_evidence["hazards"]
    feature_registry = HAZARD_TAXONOMY.feature_registry["features"]

    for entry in HAZARD_TAXONOMY.all():
        ecology = ecological_registry.get(entry.hazard_id)
        status = (
            ecology["assessment_status"]
            if ecology
            else "NOT_ASSESSED"
        )
        feature_groups = {
            "environmental": entry.environmental_features,
            "terrain": entry.terrain_features,
            "ecological": entry.ecological_features,
        }
        relevant_features = [
            {
                "feature_id": feature,
                "feature_group": group,
                "availability_status": feature_registry[feature]["status"],
                "requirement": "relevance_defined_requirement_unspecified",
            }
            for group, features in feature_groups.items()
            for feature in features
        ]
        hazard = {
            "hazard_id": entry.hazard_id,
            "hazard_name": entry.name,
            "category": entry.hazard_group,
            "description": entry.description,
            "assessment_support_status": status,
            "required_features": [],
            "optional_features": [],
            "feature_requirement_note": (
                "Phase 1 lists relevant features but does not classify individual features "
                "as required or optional."
            ),
            "relevant_features": relevant_features,
            "registered_source_types": list(entry.relevant_input_sources),
            "weather_dependency": entry.weather_dependency,
        }
        hazards.append(hazard)
        by_id[entry.hazard_id] = hazard
    return hazards, by_id


def _feature_relationships(
    hazards_by_id: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], int]:
    relationships: list[dict[str, Any]] = []
    excluded_unsupported = 0
    registry = HAZARD_TAXONOMY.feature_registry["features"]

    for entry in HAZARD_TAXONOMY.all():
        hazard = hazards_by_id[entry.hazard_id]
        if hazard["assessment_support_status"] == "NOT_SUPPORTED":
            excluded_unsupported += (
                len(entry.environmental_features)
                + len(entry.terrain_features)
                + len(entry.ecological_features)
            )
            continue

        groups = (
            ("environmental", entry.environmental_features),
            ("terrain", entry.terrain_features),
            ("ecological", entry.ecological_features),
        )
        for group, features in groups:
            for feature in features:
                status = registry[feature]["status"]
                ecology_blocked = entry.hazard_group == "ecological_biological"
                relationships.append(
                    {
                        "relationship_id": (
                            f"REL-FEATURE-{entry.hazard_id}-{group.upper()}-{feature}"
                        ),
                        "source": {"entity_type": "hazard", "entity_id": entry.hazard_id},
                        "target": {"entity_type": "feature", "entity_id": feature},
                        "relationship_type": "candidate_feature_association",
                        "direction": "hazard_to_candidate_feature",
                        "explanation": (
                            f"Phase 1 lists {feature} as a relevant {group} feature for "
                            f"{entry.name}; this is a candidate association, not a validated "
                            "causal relationship."
                        ),
                        "evidence_basis": "hypothesis_requiring_validation",
                        "evidence_references": [
                            {
                                "reference_type": "phase1_taxonomy_entry",
                                "reference_id": entry.hazard_id,
                                "role": "defines candidate relevance only; not independent validation",
                            }
                        ],
                        "evidence_strength": None,
                        "confidence": None,
                        "feature_availability_status": status,
                        "validation_status": "hypothesis_requires_validation",
                        "activation_status": (
                            "inactive_not_supported"
                            if hazard["assessment_support_status"] == "NOT_SUPPORTED"
                            else "inactive_planned_feature"
                            if status == "PLANNED"
                            else "inactive_unavailable_feature"
                            if status == "UNAVAILABLE"
                            else "blocked_ecological_evidence"
                            if ecology_blocked
                            else "inactive_hypothesis_not_validated"
                        ),
                        "ecological_gate": (
                            "blocked_ecological_evidence"
                            if ecology_blocked
                            else "not_applicable"
                        ),
                        "applicability_limitations": [
                            "No causal strength is assigned.",
                            "Availability is not evidence that a value exists for a trail or time.",
                            "PLANNED and UNAVAILABLE feature values must not be synthesized.",
                            (
                                "Ecological context features cannot establish species presence or an attack."
                                if ecology_blocked
                                else "This knowledge-base relation does not make a hazard assessment."
                            ),
                        ],
                    }
                )
    return relationships, excluded_unsupported


def _evidence_links(
    normalized_path: Path,
    reliability_path: Path,
    trail_ids_by_name: dict[str, str],
    valid_hazard_ids: set[str],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    links: list[dict[str, Any]] = []
    source_status: dict[str, Any] = {}
    records: list[dict[str, Any]] = []
    reliability_assessments: dict[tuple[str, str], dict[str, Any]] = {}

    if normalized_path.is_file():
        normalized = _read_json(normalized_path)
        records = normalized.get("records", [])
        if not isinstance(records, list):
            raise ValueError("Normalized evidence records must be a JSON array")
        source_status["normalized_evidence"] = {
            "status": "available",
            "record_count": len(records),
        }
    else:
        source_status["normalized_evidence"] = {
            "status": "not_generated",
            "record_count": 0,
        }

    if reliability_path.is_file():
        reliability = _read_json(reliability_path)
        assessments = reliability.get("assessments", [])
        if not isinstance(assessments, list):
            raise ValueError("Reliability assessments must be a JSON array")
        for assessment in assessments:
            key = (str(assessment["record_id"]), str(assessment["hazard_id"]))
            if key in reliability_assessments:
                raise ValueError(f"Duplicate reliability assessment key: {key}")
            reliability_assessments[key] = assessment
        source_status["social_reliability"] = {
            "status": "available",
            "assessment_count": len(assessments),
            "use": "evidence_quality_metadata_only",
        }
    else:
        source_status["social_reliability"] = {
            "status": "not_generated",
            "assessment_count": 0,
            "use": "evidence_quality_metadata_only",
        }

    seen_record_ids: set[str] = set()
    for record in records:
        record_id = str(record["record_id"])
        if record_id in seen_record_ids:
            raise ValueError(f"Duplicate normalized evidence record ID: {record_id}")
        seen_record_ids.add(record_id)
        hazard_ids = _as_list(record.get("hazard_ids"))
        trail_name = record.get("trail_name")
        trail_id = (
            trail_ids_by_name.get(str(trail_name).casefold())
            if trail_name
            else None
        )
        for hazard_id in hazard_ids:
            if hazard_id not in valid_hazard_ids:
                continue
            assessment = reliability_assessments.get((record_id, hazard_id))
            verified = bool(record.get("verified_incident"))
            evidence_status = str(record.get("evidence_status", "unknown"))
            basis = (
                "observed_trail_evidence"
                if verified and trail_id
                else "local_historical_evidence"
                if verified and evidence_status == "verified_incident"
                else "hypothesis_requiring_validation"
            )
            if basis in {"observed_trail_evidence", "local_historical_evidence"}:
                validation_status = "verified_incident"
            else:
                validation_status = "unverified_evidence_record"
            links.append(
                {
                    "relationship_id": f"REL-EVIDENCE-{record_id}-{hazard_id}",
                    "source": {"entity_type": "hazard", "entity_id": hazard_id},
                    "target": {"entity_type": "evidence_record", "entity_id": record_id},
                    "target_trail_id": trail_id,
                    "relationship_type": (
                        "verified_incident_record"
                        if verified
                        else "nlp_hazard_mention"
                        if evidence_status == "nlp_hazard_mention"
                        else "unverified_historical_or_report"
                    ),
                    "direction": "hazard_to_evidence_record",
                    "evidence_basis": basis,
                    "evidence_status": evidence_status,
                    "verified_incident": verified,
                    "confidence": None,
                    "validation_status": validation_status,
                    "source_type": record.get("source_type"),
                    "source_reference": {
                        "source_identifier": record.get("source_identifier"),
                        "source_file": record.get("source_file"),
                    },
                    "publication_date": record.get("publication_date"),
                    "publication_precision": record.get("publication_precision"),
                    "incident_date": record.get("incident_date"),
                    "incident_precision": record.get("incident_precision"),
                    "incident_verification_status": record.get(
                        "incident_verification_status"
                    ),
                    "date_substitution_used": bool(
                        record.get("date_substitution_used", False)
                    ),
                    "reliability_assessment": (
                        {
                            "status": assessment.get("reliability_status"),
                            "score": assessment.get("evidence_reliability_score"),
                            "dimension_scores": assessment.get("dimension_scores"),
                            "dimension_statuses": assessment.get("dimension_statuses"),
                            "dimension_explanations": assessment.get(
                                "dimension_explanations"
                            ),
                            "corroboration_status": assessment.get("corroboration_status"),
                            "is_hazard_risk_or_probability": False,
                        }
                        if assessment
                        else None
                    ),
                    "limitations": [
                        "An NLP mention or unverified historical record is not a verified incident.",
                        "Reliability scores describe evidence quality and are not relationship confidence.",
                        "Trail association is added only for an exact catalog trail-name match.",
                    ],
                }
            )

    source_status["evidence_link_count"] = len(links)
    source_status["reliability_assessments_without_matching_record_hazard"] = len(
        set(reliability_assessments)
        - {
            (link["target"]["entity_id"], link["source"]["entity_id"])
            for link in links
        }
    )
    return links, source_status


def build_knowledge_base(
    *,
    normalized_evidence_path: Path = NORMALIZED_EVIDENCE_FILE,
    reliability_path: Path = RELIABILITY_FILE,
) -> dict[str, Any]:
    hazards, hazards_by_id = _hazard_entities()
    trails, trail_ids_by_name = _trail_entities()
    valid_hazard_ids = set(hazards_by_id)
    relationships, excluded_unsupported = _feature_relationships(hazards_by_id)
    evidence_links, evidence_sources = _evidence_links(
        normalized_evidence_path,
        reliability_path,
        trail_ids_by_name,
        valid_hazard_ids,
    )
    if any(item["evidence_basis"] not in EVIDENCE_BASES for item in relationships):
        raise ValueError("Knowledge-base relationship has an invalid evidence basis")

    relationship_counts = {
        "authoritative_external_research": 0,
        "local_historical_evidence": 0,
        "observed_trail_evidence": 0,
        "hypothesis_requiring_validation": sum(
            item["evidence_basis"] == "hypothesis_requiring_validation"
            for item in relationships
        ),
        "unsupported_relationships_excluded": excluded_unsupported,
        "emitted_relationship_count": len(relationships),
    }
    limitations = [
        "No relationship is supported by authoritative external research in the integrated repository.",
        "Historical records are unverified and NLP mentions remain separate from verified incidents.",
        "Taxonomy feature relationships are hypotheses; no numerical causal strengths are assigned.",
        "Environmental weather values are time-scoped and are not attached to static trail entities.",
        "The terrain workbook has no trail names and has conflicting values; it is preserved but not joined to the named catalog.",
        "The existing 15-trail catalog contains no route-segment geometry.",
    ]
    return {
        "schema_version": "phase4-1.0",
        "hazards": hazards,
        "trails": trails,
        "source_registry": HAZARD_TAXONOMY.source_registry["sources"],
        "source_aliases": HAZARD_TAXONOMY.source_registry["aliases"],
        "feature_registry": HAZARD_TAXONOMY.feature_registry["features"],
        "ecological_evidence_registry": HAZARD_TAXONOMY.ecological_evidence,
        "relationships": relationships,
        "evidence_links": evidence_links,
        "relationship_counts": relationship_counts,
        "data_sources": {
            "hazard_taxonomy": {
                "path": "config/hazard_taxonomy.json",
                "hazard_count": len(hazards),
            },
            "feature_registry": {"path": "config/feature_registry.json"},
            "source_registry": {"path": "config/source_registry.json"},
            "ecological_evidence_registry": {
                "path": "config/ecological_evidence_registry.json"
            },
            "trail_catalog": {
                "path": "backend/services/component02/trail_locations.py",
                "trail_count": len(trails),
            },
            **evidence_sources,
        },
        "limitations": limitations,
    }
