from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import date, datetime, timezone, timedelta
from math import isfinite
from pathlib import Path
from typing import Any

from services.component02.hazard_taxonomy import HAZARD_TAXONOMY
from services.component02.trail_hazard_knowledge_base import (
    NORMALIZED_EVIDENCE_FILE,
    RELIABILITY_FILE,
    build_knowledge_base,
)


BACKEND_ROOT = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_ROOT.parent
RULE_CONFIG_FILE = REPO_ROOT / "config" / "hazard_rule_engine.json"
SRI_LANKA_TIMEZONE = timezone(timedelta(hours=5, minutes=30))
RULE_STATUSES = {
    "SUPPORTED",
    "PROVISIONAL",
    "INSUFFICIENT_EVIDENCE",
    "NOT_SUPPORTED",
}


def load_rule_config(path: Path = RULE_CONFIG_FILE) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"Hazard rule configuration not found: {path}")
    with path.open("r", encoding="utf-8") as file:
        config = json.load(file)
    if not isinstance(config, dict):
        raise ValueError("Hazard rule configuration must be a JSON object")
    if config.get("evaluation_policy", {}).get("hazard_thresholds") != {}:
        raise ValueError("No hazard thresholds are supported without validation evidence")
    if config.get("evaluation_policy", {}).get(
        "feature_presence_is_hazard_confirmation"
    ) is not False:
        raise ValueError("Feature presence cannot be configured as hazard confirmation")
    if config.get("evaluation_policy", {}).get(
        "ecological_weather_or_terrain_inference"
    ) is not False:
        raise ValueError("Weather or terrain cannot establish ecological presence")
    if config.get("social_evidence_policy", {}).get(
        "reliability_score_threshold"
    ) is not None:
        raise ValueError("No social reliability cutoff is validated for hazard assessment")

    registry = HAZARD_TAXONOMY.feature_registry["features"]
    for feature_id, binding in config.get("feature_bindings", {}).items():
        if feature_id not in registry:
            raise ValueError(f"Rule binding references unknown feature: {feature_id}")
        if registry[feature_id]["status"] != "AVAILABLE":
            raise ValueError(
                f"Rule binding cannot activate {registry[feature_id]['status']} feature "
                f"{feature_id}"
            )
        if binding.get("source") not in {"weather_service", "trail_catalog"}:
            raise ValueError(f"Unsupported feature source for {feature_id}")
    return config


def _validated_supported_override(
    relationship: dict[str, Any],
    override: dict[str, Any] | None,
    config: dict[str, Any],
) -> dict[str, Any] | None:
    if override is None:
        return None
    status = override.get("status")
    if status not in RULE_STATUSES:
        raise ValueError(f"Invalid rule status override: {status}")
    if status != "SUPPORTED":
        raise ValueError("Only evidence-validated SUPPORTED overrides may be configured")

    evidence_basis = override.get("evidence_basis")
    if (
        evidence_basis not in config["supported_evidence_bases"]
        or override.get("validation_status") != "validated"
    ):
        raise ValueError(
            "SUPPORTED rules require explicit validated evidence and an approved evidence basis"
        )
    references = override.get("evidence_references", [])
    if not references or not any(
        reference.get("reference_type") == evidence_basis
        and reference.get("reference_id")
        for reference in references
    ):
        raise ValueError("SUPPORTED rules require an explicit validated evidence reference")
    if not override.get("evaluation_conditions") or not override.get("evidence_requirements"):
        raise ValueError(
            "SUPPORTED rules require configured evaluation conditions and evidence requirements"
        )
    if any(
        condition.get("condition") != "available_feature_value_present"
        for condition in override["evaluation_conditions"]
    ):
        raise ValueError(
            "Only explicitly implemented feature-presence conditions can be evaluated"
        )
    feature_id = relationship["target"]["entity_id"]
    if feature_id not in config["feature_bindings"] or any(
        condition.get("feature_id") != feature_id
        for condition in override["evaluation_conditions"]
    ):
        raise ValueError(
            "SUPPORTED rule conditions must use the relationship's AVAILABLE bound feature"
        )
    return override


def _classify_rule(
    relationship: dict[str, Any],
    hazard: dict[str, Any],
    config: dict[str, Any],
) -> tuple[str, dict[str, Any] | None]:
    if hazard["category"] == "ecological_biological":
        return "INSUFFICIENT_EVIDENCE", None
    override = config.get("supported_relationship_overrides", {}).get(
        relationship["relationship_id"]
    )
    validated_override = _validated_supported_override(relationship, override, config)
    if validated_override:
        return str(validated_override["status"]), validated_override

    feature_id = relationship["target"]["entity_id"]
    if (
        relationship["feature_availability_status"] == "AVAILABLE"
        and feature_id in config["feature_bindings"]
        and relationship["evidence_basis"] == "hypothesis_requiring_validation"
    ):
        return "PROVISIONAL", None
    return "INSUFFICIENT_EVIDENCE", None


def build_rules(
    knowledge_base: dict[str, Any] | None = None,
    config: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    knowledge_base = knowledge_base or build_knowledge_base()
    config = config or load_rule_config()
    hazards = {item["hazard_id"]: item for item in knowledge_base["hazards"]}
    relationships_by_id = {
        relationship["relationship_id"]: relationship
        for relationship in knowledge_base["relationships"]
    }
    configured_overrides = config.get("supported_relationship_overrides", {})
    unknown_overrides = set(configured_overrides) - set(relationships_by_id)
    if unknown_overrides:
        raise ValueError(
            "Supported rule overrides reference unknown relationships: "
            + ", ".join(sorted(unknown_overrides))
        )
    for relationship_id in configured_overrides:
        hazard_id = relationships_by_id[relationship_id]["source"]["entity_id"]
        if hazards[hazard_id]["category"] == "ecological_biological":
            raise ValueError(
                "Ecological rules require the species-specific evidence registry and cannot use general overrides"
            )
    rules: list[dict[str, Any]] = []
    for relationship in knowledge_base["relationships"]:
        hazard_id = relationship["source"]["entity_id"]
        hazard = hazards[hazard_id]
        feature_id = relationship["target"]["entity_id"]
        status, override = _classify_rule(relationship, hazard, config)
        binding = config["feature_bindings"].get(feature_id)
        feature_group = next(
            (
                item["feature_group"]
                for item in hazard["relevant_features"]
                if item["feature_id"] == feature_id
            ),
            "unknown",
        )
        if override:
            conditions = override["evaluation_conditions"]
            requirements = override["evidence_requirements"]
            evidence_basis = override["evidence_basis"]
            evidence_references = override["evidence_references"]
        elif status == "PROVISIONAL":
            conditions = [
                {
                    "condition": "available_feature_value_present",
                    "feature_id": feature_id,
                    "meaning": "Input presence only; no hazard threshold or confirmation.",
                }
            ]
            requirements = [
                "Feature value must come from its configured existing service binding.",
                "Independent validation is required before this relationship can be SUPPORTED.",
            ]
            evidence_basis = relationship["evidence_basis"]
            evidence_references = relationship["evidence_references"]
        else:
            conditions = [
                {
                    "condition": "required_inputs_available",
                    "feature_id": feature_id,
                    "meaning": "The required feature source/value is not currently eligible.",
                }
            ]
            requirements = [
                "Insufficient evidence or an eligible feature source prevents assessment."
            ]
            evidence_basis = relationship["evidence_basis"]
            evidence_references = relationship["evidence_references"]

        rules.append(
            {
                "rule_id": f"RULE-{relationship['relationship_id']}",
                "related_hazard_id": hazard_id,
                "required_features": [feature_id],
                "optional_features": [],
                "relationship_id": relationship["relationship_id"],
                "evidence_requirements": requirements,
                "applicable_trail_conditions": {
                    "catalogued_trail_required": True,
                    "feature_group": feature_group,
                    "weather_dependency": hazard["weather_dependency"],
                },
                "rule_status": status,
                "evidence_basis": evidence_basis,
                "evidence_references": evidence_references,
                "evaluation_conditions": conditions,
                "explanation": (
                    relationship["explanation"]
                    if status == "PROVISIONAL"
                    else (
                        "A validated relationship override was explicitly configured."
                        if status == "SUPPORTED"
                        else "This relationship cannot be assessed with current evidence or eligible inputs."
                    )
                ),
                "limitations": list(relationship["applicability_limitations"])
                + [
                    "Feature presence records an input only; it is not evidence that the hazard occurred."
                ],
                "feature_availability_status": relationship[
                    "feature_availability_status"
                ],
                "feature_binding": binding,
                "ecological_gate": relationship.get(
                    "ecological_gate", "not_applicable"
                ),
            }
        )
    return rules


def _validate_feature_observations(
    observations: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    registry = HAZARD_TAXONOMY.feature_registry["features"]
    accepted: list[dict[str, Any]] = []
    rejected: list[dict[str, str]] = []
    for observation in observations:
        feature_id = str(observation.get("feature_id") or "")
        feature = registry.get(feature_id)
        if feature is None:
            rejected.append(
                {"feature_id": feature_id, "reason": "feature_not_registered"}
            )
            continue
        if feature["status"] != "AVAILABLE":
            rejected.append(
                {
                    "feature_id": feature_id,
                    "reason": f"feature_status_{feature['status'].lower()}",
                }
            )
            continue
        value = observation.get("value")
        if value is None:
            rejected.append(
                {"feature_id": feature_id, "reason": "feature_value_missing"}
            )
            continue
        valid_type = isinstance(value, (str, int, float, bool))
        valid_number = not isinstance(value, (int, float)) or isinstance(
            value, bool
        ) or isfinite(float(value))
        if not valid_type or not valid_number:
            rejected.append(
                {"feature_id": feature_id, "reason": "feature_value_invalid"}
            )
            continue
        accepted.append(dict(observation))
    return accepted, rejected


def _feature_conflicts(
    observations: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for observation in observations:
        grouped[observation["feature_id"]].append(observation)
    conflicts: dict[str, dict[str, Any]] = {}
    for feature_id, candidates in grouped.items():
        values: list[Any] = []
        for candidate in candidates:
            if not any(candidate["value"] == value for value in values):
                values.append(candidate["value"])
        if len(values) > 1:
            conflicts[feature_id] = {
                "feature_id": feature_id,
                "values": [
                    {
                        "value": candidate["value"],
                        "source": candidate.get("source"),
                        "value_kind": candidate.get("value_kind"),
                    }
                    for candidate in candidates
                ],
                "resolution": "unresolved_no_source_precedence",
            }
    return conflicts


def _load_optional_json(path: Path, list_key: str) -> tuple[list[dict[str, Any]], bool]:
    if not path.is_file():
        return [], False
    with path.open("r", encoding="utf-8") as file:
        document = json.load(file)
    values = document.get(list_key, [])
    if not isinstance(values, list):
        raise ValueError(f"{list_key} must be a JSON array in {path}")
    return values, True


def _reliability_metadata(assessment: dict[str, Any] | None) -> dict[str, Any] | None:
    if assessment is None:
        return None
    return {
        "status": assessment.get("reliability_status"),
        "score": assessment.get("evidence_reliability_score"),
        "dimension_scores": assessment.get("dimension_scores"),
        "dimension_statuses": assessment.get("dimension_statuses"),
        "corroboration_status": assessment.get("corroboration_status"),
        "assessment_as_of": assessment.get("assessment_as_of"),
        "is_hazard_risk_or_probability": False,
    }


def _assess_social_evidence(
    *,
    hazard_id: str,
    trail_id: str,
    evidence_links: list[dict[str, Any]],
    records_by_id: dict[str, dict[str, Any]],
    assessments_by_key: dict[tuple[str, str], dict[str, Any]],
    as_of: date,
    reliability_config: dict[str, Any],
    policy: dict[str, Any],
    reliability_metadata: list[dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    from services.component02.social_evidence_reliability import temporal_relevance

    eligible: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    for link in evidence_links:
        if link["source"]["entity_id"] != hazard_id:
            continue
        record_id = link["target"]["entity_id"]
        record = records_by_id.get(record_id)
        assessment = assessments_by_key.get((record_id, hazard_id))
        metadata = _reliability_metadata(assessment)
        if link.get("target_trail_id") == trail_id and assessment is not None:
            reliability_metadata.append(
                {
                    "record_id": record_id,
                    "reliability_assessment": metadata,
                }
            )
        if link.get("target_trail_id") != trail_id:
            reason = "evidence_not_exactly_mapped_to_requested_trail"
            temporal = {"score": None, "status": "not_evaluated"}
        elif assessment is None:
            reason = "reliability_assessment_missing"
            temporal = {"score": None, "status": "not_evaluated"}
        elif assessment.get("corroboration_status") in policy["duplicate_statuses"]:
            reason = "duplicate_evidence_excluded"
            temporal = {"score": None, "status": "duplicate_or_repeated"}
        elif assessment.get("reliability_status") != policy["eligible_reliability_status"]:
            reason = "reliability_status_not_scored"
            temporal = {"score": None, "status": "not_scored"}
        elif assessment.get("dimension_statuses", {}).get(
            "geographic_relevance"
        ) != policy["eligible_geographic_status"]:
            reason = "geographic_relevance_not_exact_trail"
            temporal = {"score": None, "status": "not_exact_trail"}
        elif record is None:
            reason = "normalized_evidence_record_missing"
            temporal = {"score": None, "status": "not_found"}
        else:
            temporal = temporal_relevance(record, reliability_config, as_of)
            if policy["require_incident_temporal_relevance"] and temporal["score"] is None:
                reason = "incident_temporal_relevance_unavailable"
            elif assessment.get("assessment_as_of") != as_of.isoformat():
                reason = "reliability_assessment_stale"
            else:
                evidence = {
                    "record_id": record_id,
                    "hazard_id": hazard_id,
                    "source_type": record.get("source_type"),
                    "source_identifier": record.get("source_identifier"),
                    "source_file": record.get("source_file"),
                    "incident_date": record.get("incident_date"),
                    "incident_precision": record.get("incident_precision"),
                    "evidence_status": record.get("evidence_status"),
                    "verified_incident": bool(record.get("verified_incident")),
                    "temporal_relevance": temporal,
                    "reliability_assessment": metadata,
                }
                eligible.append(evidence)
                continue

        excluded.append(
            {
                "record_id": record_id,
                "hazard_id": hazard_id,
                "reason": reason,
                "incident_date": record.get("incident_date") if record else None,
                "incident_precision": record.get("incident_precision") if record else None,
                "temporal_status": temporal["status"],
                "reliability_assessment": metadata,
            }
        )

    supporting = [
        item for item in eligible if item["verified_incident"]
    ]
    candidates = [
        item for item in eligible if not item["verified_incident"]
    ]
    return {
        "supporting": supporting,
        "candidates": candidates,
        "excluded": excluded,
        "reliability_metadata": reliability_metadata,
    }


def _rule_exclusion_reason(rule: dict[str, Any]) -> str:
    if rule["ecological_gate"] == "blocked_ecological_evidence":
        return "ecological_assessment_requires_verified_species_specific_trail_evidence"
    if rule["feature_availability_status"] == "PLANNED":
        return "feature_is_planned_not_active"
    if rule["feature_availability_status"] == "UNAVAILABLE":
        return "feature_is_unavailable"
    if rule["feature_binding"] is None:
        return "no_existing_service_provides_this_feature"
    return "rule_status_insufficient_evidence"


def _excluded_rule(rule: dict[str, Any], reason: str) -> dict[str, Any]:
    return {
        "rule_id": rule["rule_id"],
        "relationship_id": rule["relationship_id"],
        "rule_status": rule["rule_status"],
        "required_features": rule["required_features"],
        "optional_features": rule["optional_features"],
        "evidence_requirements": rule["evidence_requirements"],
        "applicable_trail_conditions": rule["applicable_trail_conditions"],
        "evaluation_conditions": rule["evaluation_conditions"],
        "conditions_satisfied": [],
        "conditions_not_satisfied": [reason],
        "required_inputs_missing": rule["required_features"],
        "evidence_basis": rule["evidence_basis"],
        "evidence_references": rule["evidence_references"],
        "reason": reason,
        "limitations": rule["limitations"],
    }


def _evaluate_assessment(
    *,
    trail_id: str,
    trail_name: str,
    forecast_date: date,
    assessment_timestamp: datetime,
    feature_observations: list[dict[str, Any]],
    rejected_feature_observations: list[dict[str, str]],
    rules: list[dict[str, Any]],
    knowledge_base: dict[str, Any],
    normalized_records: list[dict[str, Any]],
    reliability_assessments: list[dict[str, Any]],
    reliability_config: dict[str, Any],
    social_evidence_policy: dict[str, Any],
    source_status: dict[str, bool],
) -> dict[str, Any]:
    accepted, rejected = _validate_feature_observations(feature_observations)
    rejected.extend(rejected_feature_observations)
    conflicts_by_feature = _feature_conflicts(accepted)
    observations_by_feature: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for observation in accepted:
        observations_by_feature[observation["feature_id"]].append(observation)
    records_by_id = {str(record["record_id"]): record for record in normalized_records}
    assessments_by_key = {
        (str(item["record_id"]), str(item["hazard_id"])): item
        for item in reliability_assessments
    }
    hazards_by_id = {item["hazard_id"]: item for item in knowledge_base["hazards"]}
    ecological_registry = HAZARD_TAXONOMY.ecological_evidence["hazards"]
    results: list[dict[str, Any]] = []

    for hazard_id in (item["hazard_id"] for item in knowledge_base["hazards"]):
        hazard = hazards_by_id[hazard_id]
        hazard_rules = [rule for rule in rules if rule["related_hazard_id"] == hazard_id]
        ecology = ecological_registry.get(hazard_id)
        reliability_metadata: list[dict[str, Any]] = []
        evidence = _assess_social_evidence(
            hazard_id=hazard_id,
            trail_id=trail_id,
            evidence_links=knowledge_base["evidence_links"],
            records_by_id=records_by_id,
            assessments_by_key=assessments_by_key,
            as_of=assessment_timestamp.astimezone(SRI_LANKA_TIMEZONE).date(),
            reliability_config=reliability_config,
            policy=social_evidence_policy,
            reliability_metadata=reliability_metadata,
        )
        evaluated_rule_ids: list[str] = []
        rule_evaluations: list[dict[str, Any]] = []
        excluded_rules: list[dict[str, Any]] = []
        supporting_features: dict[str, dict[str, Any]] = {}
        missing_information: list[str] = []
        relevant_conflicts: list[dict[str, Any]] = []

        if ecology and ecology["assessment_status"] == "NOT_SUPPORTED":
            status = "NOT_SUPPORTED"
            excluded_rules = [
                _excluded_rule(rule, "hazard_category_not_supported")
                for rule in hazard_rules
            ]
            missing_information.append(ecology["reason"])
        elif hazard["category"] == "ecological_biological":
            status = "INSUFFICIENT_EVIDENCE"
            excluded_rules = [
                _excluded_rule(
                    rule,
                    "ecological_assessment_requires_verified_species_specific_trail_evidence",
                )
                for rule in hazard_rules
            ]
            missing_information.append(
                "Verified species-specific trail evidence is not available; weather and terrain cannot establish species presence."
            )
        else:
            for rule in hazard_rules:
                feature_id = rule["required_features"][0]
                if rule["rule_status"] not in {"SUPPORTED", "PROVISIONAL"}:
                    excluded_rules.append(_excluded_rule(rule, _rule_exclusion_reason(rule)))
                    missing_information.append(
                        f"Required feature '{feature_id}' is not eligible for this rule."
                    )
                    continue
                if feature_id in conflicts_by_feature:
                    conflict = conflicts_by_feature[feature_id]
                    relevant_conflicts.append(conflict)
                    excluded_rules.append(_excluded_rule(rule, "conflicting_feature_values"))
                    missing_information.append(
                        f"Conflicting values prevent evaluation of '{feature_id}'."
                    )
                    continue
                feature_values = observations_by_feature.get(feature_id, [])
                if not feature_values:
                    excluded_rules.append(_excluded_rule(rule, "required_feature_value_missing"))
                    missing_information.append(
                        f"No current value was provided for '{feature_id}'."
                    )
                    continue
                evaluated_rule_ids.append(rule["rule_id"])
                rule_evaluations.append(
                    {
                        "rule_id": rule["rule_id"],
                        "rule_status": rule["rule_status"],
                        "relationship_id": rule["relationship_id"],
                        "required_features": rule["required_features"],
                        "optional_features": rule["optional_features"],
                        "evidence_requirements": rule["evidence_requirements"],
                        "applicable_trail_conditions": rule[
                            "applicable_trail_conditions"
                        ],
                        "evaluation_conditions": rule["evaluation_conditions"],
                        "evidence_basis": rule["evidence_basis"],
                        "evidence_references": rule["evidence_references"],
                        "evaluation_status": "observation_available_no_hazard_inference",
                        "conditions_satisfied": [
                            f"An AVAILABLE value for '{feature_id}' was supplied by its configured source."
                        ],
                        "conditions_not_satisfied": [],
                        "required_inputs_missing": [],
                        "explanation": (
                            "The input is recorded as an environmental forecast or static terrain value. "
                            "No threshold or validated hazard inference is configured."
                        ),
                        "limitations": rule["limitations"],
                    }
                )
                supporting_features[feature_id] = {
                    "feature_id": feature_id,
                    "observations": feature_values,
                }

            if any(item["rule_status"] == "SUPPORTED" for item in rule_evaluations):
                status = "SUPPORTED"
            elif rule_evaluations:
                status = "PROVISIONAL"
            else:
                status = "INSUFFICIENT_EVIDENCE"

        if evidence["excluded"]:
            unknown_dates = sum(
                item["reason"] == "incident_temporal_relevance_unavailable"
                for item in evidence["excluded"]
            )
            if unknown_dates:
                missing_information.append(
                    f"{unknown_dates} exact-trail evidence record(s) lack usable incident dates; publication dates were not substituted."
                )
        if not source_status["normalized_evidence"]:
            missing_information.append("Normalized evidence output is not available.")
        if not source_status["social_reliability"]:
            missing_information.append("Phase 3 reliability sidecar is not available.")

        if ecology and ecology["assessment_status"] != "NOT_SUPPORTED":
            missing_information.append(ecology["reason"])

        explanations = {
            "SUPPORTED": "The configured rule has documented validation for its intended use.",
            "PROVISIONAL": (
                "One or more candidate feature inputs are available, but relationships remain provisional. "
                "This is not a finding that a hazard is occurring."
            ),
            "INSUFFICIENT_EVIDENCE": (
                "No supported assessment can be made from eligible inputs and validated evidence."
            ),
            "NOT_SUPPORTED": "The ecological evidence registry does not support this category.",
        }
        results.append(
            {
                "trail_id": trail_id,
                "trail_name": trail_name,
                "hazard_id": hazard_id,
                "assessment_timestamp": assessment_timestamp.isoformat(),
                "forecast_date": forecast_date.isoformat(),
                "assessment_status": status,
                "evaluated_rule_ids": evaluated_rule_ids,
                "rule_evaluations": rule_evaluations,
                "excluded_rules": excluded_rules,
                "supporting_feature_observations": list(supporting_features.values()),
                "supporting_evidence_references": evidence["supporting"],
                "candidate_evidence_references": evidence["candidates"],
                "excluded_evidence": evidence["excluded"],
                "reliability_metadata": evidence["reliability_metadata"],
                "missing_information": list(dict.fromkeys(missing_information)),
                "conflicts": relevant_conflicts,
                "explanation": explanations[status],
                "limitations": [
                    "This rule engine does not estimate occurrence probability or severity.",
                    "Feature presence is not hazard confirmation.",
                    "Conflicting observations are reported without selecting a preferred source.",
                    "Social reliability is not hazard risk or probability.",
                ],
                "is_occurrence_probability": False,
            }
        )

    return {
        "schema_version": "phase5-1.0",
        "trail_id": trail_id,
        "trail_name": trail_name,
        "assessment_timestamp": assessment_timestamp.isoformat(),
        "forecast_date": forecast_date.isoformat(),
        "assessment_scope": "Relationship-rule evaluation only; no occurrence probability.",
        "hazard_assessments": results,
        "rule_counts_by_status": dict(
            {
                status: Counter(rule["rule_status"] for rule in rules).get(status, 0)
                for status in sorted(RULE_STATUSES)
            }
        ),
        "rejected_feature_observations": rejected,
        "data_sources": {
            **source_status,
            "weather_value_kind": "forecast",
            "terrain_value_kind": "static_catalog",
        },
        "limitations": [
            "The Phase 4 knowledge base contains no validated hazard relationships.",
            "Weather service values are forecasts, not field observations.",
            "Only feature values explicitly supplied by configured existing services are considered.",
            "No hazard thresholds have been configured or inferred.",
        ],
    }


def assess_trail_hazards(
    trail_name: str,
    forecast_date: date,
    *,
    assessment_timestamp: datetime | None = None,
    knowledge_base: dict[str, Any] | None = None,
) -> dict[str, Any]:
    from services.component02.forecast_service import get_trail_catalog
    from services.component02.social_evidence_reliability import load_config as load_reliability_config
    from services.component02.weather_service import get_trail_weather

    from services.component02.trail_locations import TRAIL_COORDINATES

    configured_trail_names = {name.casefold(): name for name in TRAIL_COORDINATES}
    canonical_name = configured_trail_names.get(trail_name.casefold())
    if canonical_name is None:
        raise ValueError(f"Unknown trail '{trail_name}'.")
    timestamp = assessment_timestamp or datetime.now(timezone.utc)
    if timestamp.tzinfo is None:
        raise ValueError("assessment_timestamp must include a timezone")

    if knowledge_base is None:
        knowledge_base = build_knowledge_base()
    trail = next(
        item for item in knowledge_base["trails"]
        if item["trail_name"] == canonical_name
    )
    weather = get_trail_weather(canonical_name, forecast_date)
    terrain = next(
        item for item in get_trail_catalog()
        if item.trail_name == canonical_name
    )
    config = load_rule_config()
    observations: list[dict[str, Any]] = []
    sources = {
        "weather_service": weather,
        "trail_catalog": terrain,
    }
    for feature_id, binding in config["feature_bindings"].items():
        source = sources[binding["source"]]
        value = getattr(source, binding["field"], None)
        if value is None:
            continue
        if isinstance(value, (date, datetime)):
            value = value.isoformat()
        observations.append(
            {
                "feature_id": feature_id,
                "value": value,
                "source": binding["source"],
                "source_label": getattr(source, "source", binding["source"]),
                "value_kind": binding["value_kind"],
                "valid_for": (
                    forecast_date.isoformat()
                    if binding["source"] == "weather_service"
                    else None
                ),
            }
        )

    normalized_records, normalized_available = _load_optional_json(
        NORMALIZED_EVIDENCE_FILE, "records"
    )
    reliability_assessments, reliability_available = _load_optional_json(
        RELIABILITY_FILE, "assessments"
    )
    rules = build_rules(knowledge_base, config)
    result = _evaluate_assessment(
        trail_id=trail["trail_id"],
        trail_name=canonical_name,
        forecast_date=forecast_date,
        assessment_timestamp=timestamp,
        feature_observations=observations,
        rejected_feature_observations=[],
        rules=rules,
        knowledge_base=knowledge_base,
        normalized_records=normalized_records,
        reliability_assessments=reliability_assessments,
        reliability_config=load_reliability_config(),
        social_evidence_policy=config["social_evidence_policy"],
        source_status={
            "normalized_evidence": normalized_available,
            "social_reliability": reliability_available,
        },
    )
    return result
