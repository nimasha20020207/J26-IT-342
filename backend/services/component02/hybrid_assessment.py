from __future__ import annotations

from collections import Counter
from datetime import date, datetime
from typing import Any

from services.component02.adaptive_fusion import fuse_rule_assessments
from services.component02.hazard_rule_engine import assess_trail_hazards
from services.component02.hazard_taxonomy import HAZARD_TAXONOMY
from services.component02.trail_hazard_knowledge_base import build_knowledge_base
from services.component02.uncertainty_assessment import assess_uncertainty


ASSESSMENT_STATUSES = {
    "ASSESSMENT_ELIGIBLE",
    "PROVISIONAL",
    "INSUFFICIENT_EVIDENCE",
    "NOT_SUPPORTED",
    "CONFLICTING_EVIDENCE",
}
VALIDATED_EVIDENCE_BASES = {
    "authoritative_external_research",
    "local_historical_evidence",
    "observed_trail_evidence",
}
PREDICTION_REQUIREMENTS = [
    (
        "verified_category_specific_target_labels",
        "No adequate, independently verified target-label set is established for this category.",
    ),
    (
        "representative_category_specific_training_data",
        "The existing 11 label types do not establish representative training data for all 27 hazard categories.",
    ),
    (
        "validated_feature_inputs",
        "Feature availability and provisional rule inputs do not validate predictive relationships.",
    ),
    (
        "temporal_and_geographic_alignment",
        "Current evidence does not establish sufficient verified incident-date and trail-level alignment.",
    ),
    (
        "appropriate_evaluation_design",
        "No Phase 7 category-specific evaluation has been conducted on a compatible validated dataset.",
    ),
]


def _relationship_references(
    knowledge_base: dict[str, Any],
    hazard_id: str,
) -> list[dict[str, Any]]:
    return [
        {
            "relationship_id": relationship["relationship_id"],
            "source": relationship["source"],
            "target": relationship["target"],
            "relationship_type": relationship["relationship_type"],
            "evidence_basis": relationship["evidence_basis"],
            "evidence_references": relationship["evidence_references"],
            "validation_status": relationship["validation_status"],
            "feature_availability_status": relationship[
                "feature_availability_status"
            ],
            "activation_status": relationship["activation_status"],
            "confidence": relationship["confidence"],
        }
        for relationship in knowledge_base["relationships"]
        if relationship["source"]["entity_id"] == hazard_id
    ]


def _used_relationship_ids(rule_assessment: dict[str, Any]) -> set[str]:
    return {
        str(item["relationship_id"])
        for key in ("rule_evaluations", "excluded_rules")
        for item in rule_assessment.get(key, [])
        if item.get("relationship_id")
    }


def _has_validated_rule_relationship(
    rule_assessment: dict[str, Any],
    relationship_references: list[dict[str, Any]],
) -> bool:
    used_ids = _used_relationship_ids(rule_assessment)
    return any(
        item["relationship_id"] in used_ids
        and item["validation_status"] == "validated"
        and item["evidence_basis"] in VALIDATED_EVIDENCE_BASES
        for item in relationship_references
    )


def _assessment_status(
    rule_assessment: dict[str, Any],
    fusion_assessment: dict[str, Any],
    relationship_references: list[dict[str, Any]],
    ecological_status: str | None,
) -> str:
    rule_status = rule_assessment["assessment_status"]
    if rule_status == "NOT_SUPPORTED" or ecological_status == "NOT_SUPPORTED":
        return "NOT_SUPPORTED"
    if rule_assessment.get("conflicts") or fusion_assessment.get("conflicts"):
        return "CONFLICTING_EVIDENCE"
    if (
        rule_status == "SUPPORTED"
        and fusion_assessment.get("assessment_eligible")
        and _has_validated_rule_relationship(
            rule_assessment,
            relationship_references,
        )
    ):
        return "ASSESSMENT_ELIGIBLE"
    if rule_status == "PROVISIONAL" or (
        rule_status == "SUPPORTED"
        and not _has_validated_rule_relationship(
            rule_assessment,
            relationship_references,
        )
    ):
        return "PROVISIONAL"
    return "INSUFFICIENT_EVIDENCE"


def _prediction_eligibility(
    assessment_status: str,
) -> dict[str, Any]:
    if assessment_status == "NOT_SUPPORTED":
        return {
            "eligible": False,
            "status": "NOT_SUPPORTED",
            "requirements": [],
            "reasons": ["The Phase 1 ecological registry does not support this category."],
            "occurrence_probability_produced": False,
        }

    requirements = [
        {
            "requirement": name,
            "status": "not_established",
            "explanation": explanation,
        }
        for name, explanation in PREDICTION_REQUIREMENTS
    ]
    requirements.append(
        {
            "requirement": "probability_calibration",
            "status": "not_applicable",
            "explanation": (
                "No occurrence-probability model or probability output is produced; "
                "calibration would be mandatory before a future probability claim."
            ),
        }
    )
    return {
        "eligible": False,
        "status": "NOT_ELIGIBLE",
        "requirements": requirements,
        "reasons": [
            "Validated category-specific labels, representative training data, and a compatible evaluation are not established."
        ],
        "occurrence_probability_produced": False,
    }


def _social_evidence_references(
    rule_assessment: dict[str, Any],
    fusion_assessment: dict[str, Any],
) -> dict[str, list[dict[str, Any]]]:
    selected_record_ids = {
        str(record_id)
        for contribution in fusion_assessment.get("source_contributions", [])
        for record_id in contribution.get("verified_record_ids", [])
    }
    verified_incidents: list[dict[str, Any]] = []
    seen_record_ids: set[str] = set()
    for evidence in rule_assessment.get("supporting_evidence_references", []):
        record_id = str(evidence.get("record_id") or "")
        if record_id and record_id in selected_record_ids and record_id not in seen_record_ids:
            verified_incidents.append(dict(evidence))
            seen_record_ids.add(record_id)
    return {
        "verified_incidents": verified_incidents,
        "unverified_candidates": list(
            rule_assessment.get("candidate_evidence_references", [])
        ),
        "excluded_evidence": list(fusion_assessment.get("excluded_evidence", [])),
    }


def _stage(
    name: str,
    status: str,
    output: dict[str, Any],
    explanation: str,
) -> dict[str, Any]:
    return {
        "stage": name,
        "status": status,
        "output": output,
        "explanation": explanation,
    }


def _assemble_hazard_assessment(
    *,
    hazard_id: str,
    rule_assessment: dict[str, Any],
    fusion_assessment: dict[str, Any],
    knowledge_base: dict[str, Any],
    data_sources: dict[str, Any],
) -> dict[str, Any]:
    hazard = HAZARD_TAXONOMY.get_by_id(hazard_id)
    if hazard is None:
        raise ValueError(f"Unknown hazard ID '{hazard_id}'.")
    ecological_status = (
        HAZARD_TAXONOMY.ecological_evidence["hazards"]
        .get(hazard_id, {})
        .get("assessment_status")
    )
    relationships = _relationship_references(knowledge_base, hazard_id)
    assessment_status = _assessment_status(
        rule_assessment,
        fusion_assessment,
        relationships,
        ecological_status,
    )
    validated_relationship_ids = [
        item["relationship_id"]
        for item in relationships
        if item["validation_status"] == "validated"
        and item["evidence_basis"] in VALIDATED_EVIDENCE_BASES
    ]
    assessment_eligible = (
        assessment_status == "ASSESSMENT_ELIGIBLE"
        and fusion_assessment.get("assessment_eligible") is True
        and rule_assessment["assessment_status"] == "SUPPORTED"
        and bool(validated_relationship_ids)
    )

    features = fusion_assessment.get("available_features", [])
    environmental_observations = [
        item for item in features if item.get("feature_group") == "environmental"
    ]
    terrain_observations = [
        item for item in features if item.get("feature_group") == "terrain"
    ]
    social_references = _social_evidence_references(
        rule_assessment,
        fusion_assessment,
    )

    missing_inputs = [
        {
            "source": "phase5_rule_engine",
            "reason": "missing_information",
            "detail": item,
        }
        for item in rule_assessment.get("missing_information", [])
    ]
    missing_inputs.extend(
        {
            "source": "phase1_feature_registry",
            "feature_id": item.get("feature_id"),
            "feature_group": item.get("feature_group"),
            "availability_status": item.get("availability_status"),
            "reason": item.get("reason"),
        }
        for item in fusion_assessment.get("missing_features", [])
    )
    missing_inputs = list(
        {
            (
                item.get("source"),
                item.get("feature_id"),
                item.get("reason"),
                item.get("detail"),
            ): item
            for item in missing_inputs
        }.values()
    )
    conflicts = list(rule_assessment.get("conflicts", []))
    if not conflicts:
        conflicts = list(fusion_assessment.get("conflicts", []))

    prediction = _prediction_eligibility(assessment_status)
    reliability_metadata = list(
        fusion_assessment.get("evidence_reliability_metadata", [])
    )
    used_rule_evaluations = {
        "evaluated_rule_ids": list(rule_assessment.get("evaluated_rule_ids", [])),
        "evaluations": list(rule_assessment.get("rule_evaluations", [])),
        "excluded_rules": list(rule_assessment.get("excluded_rules", [])),
    }
    relationship_counts = dict(
        Counter(item["validation_status"] for item in relationships)
    )
    stages = [
        _stage(
            "trail_and_hazard_identification",
            "complete",
            {
                "trail_id": rule_assessment["trail_id"],
                "trail_name": rule_assessment["trail_name"],
                "hazard_id": hazard_id,
                "hazard_name": hazard.name,
            },
            "Trail and hazard IDs were validated against the existing catalogs.",
        ),
        _stage(
            "environmental_and_terrain_retrieval",
            "complete" if environmental_observations or terrain_observations else "partial",
            {
                "environmental_observations": environmental_observations,
                "terrain_observations": terrain_observations,
                "missing_feature_count": len(fusion_assessment.get("missing_features", [])),
                "weather_value_kind": data_sources.get("weather_value_kind"),
                "terrain_value_kind": data_sources.get("terrain_value_kind"),
            },
            "Values are reused from Phase 5 and retain their forecast or static-catalog kind; no values are synthesized.",
        ),
        _stage(
            "social_evidence_retrieval",
            "complete"
            if data_sources.get("normalized_evidence")
            else "partial",
            {
                "verified_incident_count": len(
                    social_references["verified_incidents"]
                ),
                "unverified_candidate_count": len(
                    social_references["unverified_candidates"]
                ),
                "excluded_evidence_count": len(social_references["excluded_evidence"]),
            },
            "Phase 5 evidence references are retained with verified incidents separate from unverified candidates.",
        ),
        _stage(
            "reliability_assessment_retrieval",
            "complete"
            if data_sources.get("social_reliability")
            else "partial",
            {"assessment_count": len(reliability_metadata)},
            "Phase 3 reliability outputs are attached as evidence-quality metadata only.",
        ),
        _stage(
            "knowledge_base_relationship_lookup",
            "complete",
            {
                "relationship_count": len(relationships),
                "validation_status_counts": relationship_counts,
                "validated_relationship_ids": validated_relationship_ids,
            },
            "Phase 4 relationship references and validation states are retained; hypotheses are not promoted.",
        ),
        _stage(
            "rule_engine_evaluation",
            "complete",
            {
                "rule_status": rule_assessment["assessment_status"],
                "evaluated_rule_count": len(rule_assessment.get("evaluated_rule_ids", [])),
                "excluded_rule_count": len(rule_assessment.get("excluded_rules", [])),
            },
            "The Phase 5 status and rule evaluations are preserved without adding thresholds or probability.",
        ),
        _stage(
            "adaptive_source_selection",
            "complete",
            {
                "strategy": fusion_assessment["selected_fusion_strategy"],
                "selected_sources": list(fusion_assessment["selected_evidence_sources"]),
                "excluded_source_count": len(fusion_assessment.get("excluded_sources", [])),
                "eligibility_reasons": list(
                    fusion_assessment.get("eligibility_reasons", [])
                ),
            },
            "Phase 6 source and evidence selection is reused unchanged.",
        ),
        _stage(
            "assessment_and_prediction_eligibility",
            "complete",
            {
                "assessment_status": assessment_status,
                "assessment_eligible": assessment_eligible,
                "prediction_eligibility": prediction["status"],
            },
            "Assessment eligibility is separate from predictive eligibility; no occurrence probability is generated.",
        ),
    ]

    explanation_by_status = {
        "ASSESSMENT_ELIGIBLE": (
            "A supported rule, validated Phase 4 relationship, and Phase 6 evidence requirements are satisfied. "
            "This is not a validated occurrence probability."
        ),
        "PROVISIONAL": (
            "Candidate inputs or a rule are provisional, or a Phase 4 relationship has not been validated."
        ),
        "INSUFFICIENT_EVIDENCE": (
            "Available inputs do not satisfy the evidence, rule, relationship, or prediction requirements."
        ),
        "NOT_SUPPORTED": "The Phase 1 ecological evidence registry does not support this category.",
        "CONFLICTING_EVIDENCE": (
            "Conflicting structured inputs were retained and prevent assessment eligibility."
        ),
    }
    limitations = list(rule_assessment.get("limitations", []))
    limitations.extend(fusion_assessment.get("limitations", []))
    limitations.extend(
        [
            "Assessment eligibility does not establish a validated occurrence probability.",
            "Prediction eligibility is false until category-specific labels, representative data, and evaluation evidence are established.",
        ]
    )
    assessment = {
        "trail_id": rule_assessment["trail_id"],
        "trail_name": rule_assessment["trail_name"],
        "hazard_id": hazard_id,
        "hazard_name": hazard.name,
        "assessment_timestamp": rule_assessment["assessment_timestamp"],
        "forecast_date": rule_assessment["forecast_date"],
        "assessment_status": assessment_status,
        "assessment_eligible": assessment_eligible,
        "selected_evidence_strategy": fusion_assessment[
            "selected_fusion_strategy"
        ],
        "rule_engine_status": rule_assessment["assessment_status"],
        "environmental_observations": environmental_observations,
        "terrain_observations": terrain_observations,
        "social_evidence_references": social_references,
        "evidence_reliability_metadata": reliability_metadata,
        "rule_evaluation_results": used_rule_evaluations,
        "knowledge_base_relationship_references": relationships,
        "selected_sources": list(fusion_assessment["selected_evidence_sources"]),
        "excluded_sources": list(fusion_assessment.get("excluded_sources", [])),
        "missing_inputs": missing_inputs,
        "conflicting_evidence": conflicts,
        "prediction_eligibility": prediction,
        "stages": stages,
        "explanation": explanation_by_status[assessment_status],
        "limitations": list(dict.fromkeys(limitations)),
        "is_occurrence_probability": False,
    }
    relevant_evidence_links = [
        item
        for item in knowledge_base.get("evidence_links", [])
        if item["source"]["entity_id"] == hazard_id
        and item.get("target_trail_id") in {None, rule_assessment["trail_id"]}
    ]
    assessment["uncertainty_assessment"] = assess_uncertainty(
        assessment,
        fusion_assessment,
        relevant_evidence_links,
    )
    return assessment


def assemble_hybrid_assessments(
    rule_result: dict[str, Any],
    fusion_result: dict[str, Any],
    knowledge_base: dict[str, Any],
    *,
    hazard_id: str | None = None,
) -> dict[str, Any]:
    if hazard_id is not None and HAZARD_TAXONOMY.get_by_id(hazard_id) is None:
        raise ValueError(f"Unknown hazard ID '{hazard_id}'.")

    rule_assessments = {
        item["hazard_id"]: item for item in rule_result.get("hazard_assessments", [])
    }
    fusion_assessments = {
        item["hazard_id"]: item for item in fusion_result.get("hazard_assessments", [])
    }
    if set(rule_assessments) != set(fusion_assessments):
        raise ValueError("Phase 5 and Phase 6 results must cover the same hazard IDs")
    selected_ids = (
        [hazard_id]
        if hazard_id is not None
        else [item.hazard_id for item in HAZARD_TAXONOMY.all()]
    )
    missing_ids = set(selected_ids) - set(rule_assessments)
    if missing_ids:
        raise ValueError(
            "Assessment results are missing taxonomy hazards: "
            + ", ".join(sorted(missing_ids))
        )

    data_sources = dict(rule_result.get("data_sources", {}))
    assessments = [
        _assemble_hazard_assessment(
            hazard_id=selected_id,
            rule_assessment=rule_assessments[selected_id],
            fusion_assessment=fusion_assessments[selected_id],
            knowledge_base=knowledge_base,
            data_sources=data_sources,
        )
        for selected_id in selected_ids
    ]
    return {
        "schema_version": "phase7-1.0",
        "trail_id": rule_result["trail_id"],
        "trail_name": rule_result["trail_name"],
        "assessment_timestamp": rule_result["assessment_timestamp"],
        "forecast_date": rule_result["forecast_date"],
        "hazard_assessments": assessments,
        "assessment_status_counts": dict(
            Counter(item["assessment_status"] for item in assessments)
        ),
        "prediction_eligibility_counts": dict(
            Counter(item["prediction_eligibility"]["status"] for item in assessments)
        ),
        "data_sources": data_sources,
        "limitations": list(
            dict.fromkeys(
                list(rule_result.get("limitations", []))
                + list(fusion_result.get("limitations", []))
                + [
                    "This endpoint does not invoke trained models or produce a numeric risk score.",
                    "Baseline A/B/C and forecast endpoint behavior are unchanged.",
                ]
            )
        ),
    }


def assess_hybrid_hazards(
    trail_name: str,
    forecast_date: date,
    *,
    hazard_id: str | None = None,
    assessment_timestamp: datetime | None = None,
) -> dict[str, Any]:
    if hazard_id is not None and HAZARD_TAXONOMY.get_by_id(hazard_id) is None:
        raise ValueError(f"Unknown hazard ID '{hazard_id}'.")

    knowledge_base = build_knowledge_base()
    rule_result = assess_trail_hazards(
        trail_name,
        forecast_date,
        assessment_timestamp=assessment_timestamp,
        knowledge_base=knowledge_base,
    )
    fusion_result = fuse_rule_assessments(rule_result)
    return assemble_hybrid_assessments(
        rule_result,
        fusion_result,
        knowledge_base,
        hazard_id=hazard_id,
    )
