from __future__ import annotations

import json
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from typing import Any

from services.component02.hazard_taxonomy import HAZARD_TAXONOMY


BACKEND_ROOT = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_ROOT.parent
FUSION_CONFIG_FILE = REPO_ROOT / "config" / "adaptive_fusion.json"
FUSION_STRATEGIES = {
    "environmental_only",
    "terrain_environment",
    "social_only",
    "environmental_social",
    "evidence_insufficient",
}
RULE_STATUSES = {
    "SUPPORTED",
    "PROVISIONAL",
    "INSUFFICIENT_EVIDENCE",
    "NOT_SUPPORTED",
}
FEATURE_SOURCE_IDS = {
    "weather_service": "weather",
    "trail_catalog": "terrain",
}


def _validate_config(config: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(config, dict):
        raise ValueError("Adaptive fusion configuration must be a JSON object")

    hazards = config.get("hazards")
    taxonomy_ids = {entry.hazard_id for entry in HAZARD_TAXONOMY.all()}
    if not isinstance(hazards, dict) or set(hazards) != taxonomy_ids:
        raise ValueError("Fusion configuration must contain each taxonomy hazard exactly once")

    valid_sources = set(HAZARD_TAXONOMY.source_registry["sources"])
    source_groups = config.get("source_groups", {})
    if not isinstance(source_groups, dict) or any(
        not isinstance(source_ids, list) or not set(source_ids) <= valid_sources
        for source_ids in source_groups.values()
    ):
        raise ValueError("Fusion source groups must use registered source identifiers")
    definitions = config.get("strategy_definitions", {})
    if set(definitions) != FUSION_STRATEGIES:
        raise ValueError("Fusion configuration must define every supported strategy")
    for strategy_name, policy in definitions.items():
        required_groups = policy.get("required_source_groups", [])
        allowed_groups = policy.get("allowed_source_groups", [])
        minimum_features = policy.get("minimum_feature_groups", {})
        minimum_social_records = policy.get("minimum_verified_social_records")
        if (
            not isinstance(required_groups, list)
            or not isinstance(allowed_groups, list)
            or not set(required_groups) <= set(allowed_groups)
            or not set(allowed_groups) <= set(source_groups)
            or not isinstance(minimum_features, dict)
            or any(
                group not in {"environmental", "terrain"}
                or not isinstance(count, int)
                or isinstance(count, bool)
                or count < 0
                for group, count in minimum_features.items()
            )
            or not isinstance(minimum_social_records, int)
            or isinstance(minimum_social_records, bool)
            or minimum_social_records < 0
        ):
            raise ValueError(f"{strategy_name} has invalid minimum evidence requirements")

    for strategy, entry in hazards.items():
        policy = definitions.get(entry.get("strategy"))
        if policy is None:
            raise ValueError(f"{strategy} references an unknown fusion strategy")
        required_sources = entry.get("required_sources", [])
        if not isinstance(required_sources, list) or not set(required_sources) <= valid_sources:
            raise ValueError(f"{strategy} contains an unregistered required source")
        taxonomy_entry = HAZARD_TAXONOMY.get_by_id(strategy)
        if taxonomy_entry is None or not set(required_sources) <= set(
            taxonomy_entry.relevant_input_sources
        ):
            raise ValueError(
                f"{strategy} requires a source not registered for that taxonomy category"
            )
        required_groups = policy.get("required_source_groups", [])
        allowed_groups = policy.get("allowed_source_groups", [])
        if not set(required_groups) <= set(allowed_groups):
            raise ValueError(f"{entry['strategy']} contains an unknown source group")

    evidence_policy = config.get("evidence_policy", {})
    if evidence_policy.get("minimum_reliability_score") is not None:
        raise ValueError("No unvalidated social reliability threshold may be configured")
    if (
        evidence_policy.get("require_exact_trail_geography") is not True
        or evidence_policy.get("require_incident_temporal_relevance") is not True
        or evidence_policy.get("require_verified_incident") is not True
    ):
        raise ValueError("Social evidence requires verified exact-trail incident-date relevance")
    if evidence_policy.get("publication_date_substitution_allowed") is not False:
        raise ValueError("Publication dates must not substitute for incident dates")
    if evidence_policy.get("duplicate_reports_are_independent") is not False:
        raise ValueError("Duplicate reports cannot be counted as independent evidence")
    if evidence_policy.get("eligible_rule_statuses") != ["SUPPORTED"]:
        raise ValueError("Only SUPPORTED rule statuses are eligible for Phase 6 assessment")
    for hazard_id, settings in hazards.items():
        hazard = HAZARD_TAXONOMY.get_by_id(hazard_id)
        if (
            hazard is not None
            and hazard.hazard_group == "ecological_biological"
            and set(settings.get("required_sources", [])) & {"weather", "terrain"}
        ):
            raise ValueError(
                f"Ecological hazard {hazard_id} cannot require weather or terrain sources"
            )

    return config


def load_fusion_config(path: Path = FUSION_CONFIG_FILE) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"Adaptive fusion configuration not found: {path}")
    with path.open("r", encoding="utf-8") as file:
        config = json.load(file)
    return _validate_config(config)


def _feature_groups(entry: Any) -> dict[str, list[str]]:
    return {
        "environmental": list(entry.environmental_features),
        "terrain": list(entry.terrain_features),
        "ecological": list(entry.ecological_features),
    }


def build_fusion_registry(
    config: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    config = _validate_config(config or load_fusion_config())
    feature_registry = HAZARD_TAXONOMY.feature_registry["features"]
    source_registry = HAZARD_TAXONOMY.source_registry["sources"]
    ecological_registry = HAZARD_TAXONOMY.ecological_evidence["hazards"]
    rows: list[dict[str, Any]] = []

    for hazard in HAZARD_TAXONOMY.all():
        settings = config["hazards"][hazard.hazard_id]
        strategy = settings["strategy"]
        required_sources = list(settings.get("required_sources", []))
        eligible_sources = list(hazard.relevant_input_sources)
        if hazard.hazard_group == "ecological_biological":
            eligible_sources = [
                source
                for source in eligible_sources
                if source not in {"weather", "terrain"}
            ]
        feature_groups = _feature_groups(hazard)
        feature_dependencies = [
            {
                "feature_id": feature_id,
                "feature_group": group,
                "availability_status": feature_registry[feature_id]["status"],
                "source_id": feature_registry[feature_id]["source"],
            }
            for group, feature_ids in feature_groups.items()
            for feature_id in feature_ids
        ]
        registered_sources = [
            {
                "source_id": source_id,
                "implemented": bool(source_registry[source_id]["implemented"]),
            }
            for source_id in eligible_sources
        ]
        allowed_source_groups = set(
            config["strategy_definitions"][strategy]["allowed_source_groups"]
        )
        permitted_sources = [
            item
            for item in registered_sources
            if any(
                item["source_id"] in config["source_groups"][group]
                for group in allowed_source_groups
            )
        ]
        rows.append(
            {
                "hazard_id": hazard.hazard_id,
                "hazard_name": hazard.name,
                "hazard_group": hazard.hazard_group,
                "configured_fusion_strategy": strategy,
                "registered_sources": registered_sources,
                "permitted_sources": permitted_sources,
                "eligible_sources": [
                    item for item in permitted_sources if item["implemented"]
                ],
                "unavailable_sources": [
                    item for item in registered_sources if not item["implemented"]
                ],
                "excluded_strategy_sources": [
                    item
                    for item in registered_sources
                    if item not in permitted_sources
                ],
                "required_sources": required_sources,
                "optional_sources": [
                    item["source_id"]
                    for item in permitted_sources
                    if item["implemented"] and item["source_id"] not in required_sources
                ],
                "feature_dependencies": feature_dependencies,
                "required_source_groups": list(
                    config["strategy_definitions"][strategy]["required_source_groups"]
                ),
                "allowed_source_groups": list(
                    config["strategy_definitions"][strategy]["allowed_source_groups"]
                ),
                "minimum_evidence_requirements": dict(
                    config["strategy_definitions"][strategy]
                ),
                "evidence_reliability_requirements": dict(
                    config["evidence_policy"]
                ),
                "temporal_relevance_requirement": "incident_date_relevance_required",
                "geographic_relevance_requirement": "exact_trail_required",
                "applicable_rule_statuses": list(
                    config["evidence_policy"]["eligible_rule_statuses"]
                ),
                "assessment_eligibility": {
                    "requires_applicable_rule_status": True,
                    "requires_minimum_evidence": True,
                    "requires_no_unresolved_conflicts": True,
                },
                "weather_dependency": hazard.weather_dependency,
                "ecological_assessment_status": (
                    ecological_registry.get(hazard.hazard_id, {}).get(
                        "assessment_status"
                    )
                ),
                "limitations": list(config.get("limitations", [])),
            }
        )
    return rows


def _canonical_source(source_id: str) -> str:
    aliases = HAZARD_TAXONOMY.source_registry.get("aliases", {})
    return FEATURE_SOURCE_IDS.get(source_id, aliases.get(source_id, source_id))


def _rule_required_features(hazard_assessment: dict[str, Any]) -> set[str]:
    required: set[str] = set()
    for key in ("rule_evaluations", "excluded_rules"):
        for rule in hazard_assessment.get(key, []):
            required.update(str(item) for item in rule.get("required_features", []))
    return required


def _feature_records(
    hazard: Any,
    hazard_assessment: dict[str, Any],
    required_feature_ids: set[str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    feature_registry = HAZARD_TAXONOMY.feature_registry["features"]
    groups = _feature_groups(hazard)
    relevant = {
        feature_id: group
        for group, feature_ids in groups.items()
        for feature_id in feature_ids
    }
    observations: dict[str, list[dict[str, Any]]] = {}
    for feature_group in hazard_assessment.get(
        "supporting_feature_observations", []
    ):
        for observation in feature_group.get("observations", []):
            feature_id = str(observation.get("feature_id", ""))
            feature_group_name = relevant.get(feature_id)
            if (
                hazard.hazard_group == "ecological_biological"
                and feature_group_name in {"environmental", "terrain"}
            ):
                continue
            if (
                feature_group_name is not None
                and feature_registry.get(feature_id, {}).get("status") == "AVAILABLE"
                and observation.get("value") is not None
            ):
                observations.setdefault(feature_id, []).append(dict(observation))

    available: list[dict[str, Any]] = []
    missing: list[dict[str, Any]] = []
    for feature_id, group in relevant.items():
        definition = feature_registry[feature_id]
        found = observations.get(feature_id, [])
        ecological_exclusion = (
            hazard.hazard_group == "ecological_biological"
            and group in {"environmental", "terrain"}
        )
        record = {
            "feature_id": feature_id,
            "feature_group": group,
            "availability_status": definition["status"],
            "required_by_rule": (
                feature_id in required_feature_ids and not ecological_exclusion
            ),
            "observations": found,
        }
        if found:
            available.append(record)
        else:
            missing.append(
                {
                    **record,
                    "reason": (
                        "excluded_by_ecological_safeguard"
                        if ecological_exclusion
                        else (
                            "feature_value_not_supplied"
                            if definition["status"] == "AVAILABLE"
                            else f"feature_{definition['status'].lower()}_not_eligible"
                        )
                    ),
                }
            )
    return available, missing, observations


def _verified_evidence(
    hazard_assessment: dict[str, Any],
    eligible_sources: set[str],
    registered_sources: set[str],
    permitted_sources: set[str],
    config: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    policy = config["evidence_policy"]
    selected: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    seen_record_ids: set[str] = set()

    for evidence in hazard_assessment.get("supporting_evidence_references", []):
        record_id = str(evidence.get("record_id") or "")
        source_id = _canonical_source(str(evidence.get("source_type") or ""))
        reliability = evidence.get("reliability_assessment") or {}
        temporal = evidence.get("temporal_relevance") or {}
        reason = None
        if source_id not in registered_sources:
            reason = "source_not_relevant_to_hazard"
        elif source_id not in permitted_sources:
            reason = "source_not_permitted_by_fusion_strategy"
        elif source_id not in eligible_sources:
            reason = "source_not_implemented"
        elif record_id in seen_record_ids:
            reason = "duplicate_record_id_excluded"
        elif (
            policy["require_verified_incident"]
            and not evidence.get("verified_incident")
        ):
            reason = "incident_not_verified"
        elif reliability.get("status") != policy["social_reliability_status"]:
            reason = "reliability_assessment_not_scored"
        elif (
            policy["require_exact_trail_geography"]
            and reliability.get("dimension_statuses", {}).get(
                "geographic_relevance"
            )
            != "exact_trail"
        ):
            reason = "geographic_relevance_not_exact_trail"
        elif (
            policy["require_incident_temporal_relevance"]
            and not evidence.get("incident_date")
        ):
            reason = "incident_date_missing_publication_date_not_substituted"
        elif (
            policy["require_incident_temporal_relevance"]
            and temporal.get("score") is None
        ):
            reason = "incident_temporal_relevance_missing"

        if reason:
            excluded.append(
                {
                    "record_id": record_id or None,
                    "source_id": source_id or None,
                    "reason": reason,
                    "reliability_assessment": reliability,
                    "temporal_relevance": temporal,
                }
            )
            continue
        seen_record_ids.add(record_id)
        selected.append(
            {
                "record_id": record_id,
                "source_id": source_id,
                "incident_date": evidence["incident_date"],
                "incident_precision": evidence.get("incident_precision"),
                "evidence_status": evidence.get("evidence_status"),
                "reliability_assessment": reliability,
                "temporal_relevance": temporal,
                "independence_status": reliability.get("corroboration_status", "uncertain"),
            }
        )

    for candidate in hazard_assessment.get("candidate_evidence_references", []):
        excluded.append(
            {
                "record_id": candidate.get("record_id"),
                "source_id": _canonical_source(
                    str(candidate.get("source_type") or "")
                ),
                "reason": "unverified_candidate_not_counted_as_incident",
                "reliability_assessment": candidate.get("reliability_assessment"),
                "temporal_relevance": candidate.get("temporal_relevance"),
            }
        )
    for item in hazard_assessment.get("excluded_evidence", []):
        excluded.append(
            {
                "record_id": item.get("record_id"),
                "source_id": _canonical_source(
                    str(
                        (item.get("reliability_assessment") or {}).get(
                            "source_type"
                        )
                        or ""
                    )
                ) or None,
                "reason": item.get("reason", "phase5_evidence_excluded"),
                "reliability_assessment": item.get("reliability_assessment"),
                "temporal_relevance": item.get("temporal_status"),
            }
        )
    return selected, excluded


def _source_contributions(
    selected_sources: set[str],
    observations: dict[str, list[dict[str, Any]]],
    evidence: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    contributions: list[dict[str, Any]] = []
    for source_id in sorted(selected_sources):
        feature_ids = sorted(
            feature_id
            for feature_id, items in observations.items()
            if any(
                _canonical_source(str(item.get("source") or "")) == source_id
                for item in items
            )
        )
        records = sorted(
            {item["record_id"] for item in evidence if item["source_id"] == source_id}
        )
        independent_record_ids = sorted(
            {
                item["record_id"]
                for item in evidence
                if item["source_id"] == source_id
                and item["independence_status"] == "independent"
            }
        )
        contributions.append(
            {
                "source_id": source_id,
                "feature_ids": feature_ids,
                "verified_record_ids": records,
                "independently_corroborated_record_ids": independent_record_ids,
                "feature_count": len(feature_ids),
                "verified_record_count": len(records),
                "independently_corroborated_record_count": len(independent_record_ids),
                "role": "evidence_reference_only",
                "numeric_weight": None,
                "used_for_occurrence_probability": False,
            }
        )
    return contributions


def _assess_hazard(
    *,
    hazard: Any,
    hazard_assessment: dict[str, Any],
    registry_row: dict[str, Any],
    config: dict[str, Any],
) -> dict[str, Any]:
    required_feature_ids = _rule_required_features(hazard_assessment)
    available_features, missing_features, observations = _feature_records(
        hazard, hazard_assessment, required_feature_ids
    )
    conflicts = list(hazard_assessment.get("conflicts", []))
    conflict_feature_ids = {
        str(item.get("feature_id"))
        for item in conflicts
        if item.get("feature_id")
    }
    if conflict_feature_ids:
        for feature in list(available_features):
            if feature["feature_id"] not in conflict_feature_ids:
                continue
            available_features.remove(feature)
            observations.pop(feature["feature_id"], None)
            missing_features.append(
                {
                    **feature,
                    "observations": [],
                    "reason": "conflicting_feature_values",
                }
            )
    registered_sources = {
        item["source_id"] for item in registry_row["registered_sources"]
    }
    permitted_sources = {
        item["source_id"] for item in registry_row["permitted_sources"]
    }
    eligible_sources = {
        item["source_id"] for item in registry_row["eligible_sources"]
    }
    rule_status = hazard_assessment["assessment_status"]
    if rule_status == "NOT_SUPPORTED":
        verified_evidence = []
        excluded_evidence = [
            {
                "record_id": item.get("record_id"),
                "source_id": _canonical_source(
                    str(item.get("source_type") or "")
                ) or None,
                "reason": "hazard_category_not_supported",
            }
            for item in (
                hazard_assessment.get("supporting_evidence_references", [])
                + hazard_assessment.get("candidate_evidence_references", [])
            )
        ]
    else:
        verified_evidence, excluded_evidence = _verified_evidence(
            hazard_assessment,
            eligible_sources,
            registered_sources,
            permitted_sources,
            config,
        )
    selected_sources: set[str] = set()
    for feature_id, feature_observations in observations.items():
        definition = HAZARD_TAXONOMY.feature_registry["features"][feature_id]
        source_id = _canonical_source(str(definition["source"]))
        if source_id in eligible_sources and any(
            _canonical_source(str(item.get("source") or "")) == source_id
            for item in feature_observations
        ):
            selected_sources.add(source_id)
    selected_sources.update(
        item["source_id"] for item in verified_evidence
        if item["source_id"] in eligible_sources
    )

    excluded_sources: list[dict[str, Any]] = []
    for source_id in registry_row["registered_sources"]:
        canonical_id = _canonical_source(source_id["source_id"])
        if canonical_id in selected_sources:
            continue
        if not source_id["implemented"]:
            reason = "source_not_implemented"
        elif canonical_id not in permitted_sources:
            reason = "source_not_permitted_by_fusion_strategy"
        elif canonical_id == "weather":
            reason = "no_relevant_available_weather_value_supplied"
        elif canonical_id == "terrain":
            reason = "no_relevant_available_terrain_value_supplied"
        elif any(
            item.get("source_id") == canonical_id for item in excluded_evidence
        ):
            reason = "evidence_failed_reliability_verification_or_temporal_gate"
        else:
            reason = "no_eligible_verified_evidence_from_source"
        excluded_sources.append({"source_id": canonical_id, "reason": reason})

    strategy = registry_row["configured_fusion_strategy"]
    strategy_definition = config["strategy_definitions"][strategy]
    source_groups = config["source_groups"]
    missing_groups = [
        group
        for group in strategy_definition["required_source_groups"]
        if not (selected_sources & set(source_groups[group]))
    ]
    feature_counts = {
        group: sum(
            1
            for feature_id in observations
            if next(
                (
                    item["feature_group"]
                    for item in registry_row["feature_dependencies"]
                    if item["feature_id"] == feature_id
                ),
                None,
            )
            == group
        )
        for group in ("environmental", "terrain")
    }
    missing_feature_groups = [
        group
        for group, minimum in strategy_definition["minimum_feature_groups"].items()
        if feature_counts.get(group, 0) < minimum
    ]
    social_records = [
        item for item in verified_evidence
        if item["source_id"] in source_groups["social"]
    ]
    if len(social_records) < strategy_definition["minimum_verified_social_records"]:
        missing_groups.append("verified_social_evidence")
    missing_required_sources = [
        source_id
        for source_id in registry_row["required_sources"]
        if source_id not in selected_sources
    ]

    eligibility_reasons: list[str] = []
    if rule_status not in registry_row["applicable_rule_statuses"]:
        eligibility_reasons.append("rule_status_not_eligible")
    if missing_groups:
        eligibility_reasons.extend(
            f"required_source_group_missing:{group}"
            for group in dict.fromkeys(missing_groups)
        )
    eligibility_reasons.extend(
        f"required_source_missing:{source_id}"
        for source_id in missing_required_sources
    )
    if missing_feature_groups:
        eligibility_reasons.extend(
            f"minimum_feature_group_not_met:{group}"
            for group in missing_feature_groups
        )
    if conflicts:
        eligibility_reasons.append("unresolved_feature_conflicts")
    if strategy == "evidence_insufficient":
        eligibility_reasons.append("configured_strategy_evidence_insufficient")
    ecology_status = registry_row["ecological_assessment_status"]
    if ecology_status == "NOT_SUPPORTED":
        eligibility_reasons.append("ecological_category_not_supported")
    if ecology_status == "INSUFFICIENT_EVIDENCE":
        eligibility_reasons.append("ecological_evidence_registry_insufficient")

    assessment_eligible = not eligibility_reasons
    selected_strategy = (
        strategy
        if (
            not missing_groups
            and not missing_feature_groups
            and not missing_required_sources
            and not conflicts
            and ecology_status != "NOT_SUPPORTED"
        )
        else "evidence_insufficient"
    )

    reliability_metadata = list(
        hazard_assessment.get("reliability_metadata", [])
    ) + [
        {
            "record_id": item["record_id"],
            "source_id": item["source_id"],
            **item["reliability_assessment"],
        }
        for item in verified_evidence
    ]
    contributions = _source_contributions(
        selected_sources, observations, verified_evidence
    )
    if rule_status == "NOT_SUPPORTED":
        explanation = "The taxonomy marks this category as NOT_SUPPORTED; no fusion assessment is produced."
    elif assessment_eligible:
        explanation = (
            "Configured evidence requirements and a SUPPORTED rule are satisfied. "
            "This is an evidence assessment, not an occurrence probability."
        )
    elif rule_status == "PROVISIONAL":
        explanation = (
            "Evidence sources are reported without hazard inference; the Phase 5 rule status is PROVISIONAL."
        )
    else:
        explanation = (
            "Available evidence does not meet the configured source, feature, or rule-status requirements."
        )

    return {
        "trail_id": hazard_assessment["trail_id"],
        "trail_name": hazard_assessment["trail_name"],
        "hazard_id": hazard.hazard_id,
        "assessment_timestamp": hazard_assessment["assessment_timestamp"],
        "forecast_date": hazard_assessment["forecast_date"],
        "configured_fusion_strategy": strategy,
        "selected_fusion_strategy": selected_strategy,
        "eligible_sources": [
            item["source_id"] for item in registry_row["eligible_sources"]
        ],
        "required_sources": list(registry_row["required_sources"]),
        "optional_sources": list(registry_row["optional_sources"]),
        "feature_dependencies": list(registry_row["feature_dependencies"]),
        "minimum_evidence_requirements": dict(
            registry_row["minimum_evidence_requirements"]
        ),
        "evidence_reliability_requirements": dict(
            registry_row["evidence_reliability_requirements"]
        ),
        "temporal_relevance_requirement": registry_row[
            "temporal_relevance_requirement"
        ],
        "geographic_relevance_requirement": registry_row[
            "geographic_relevance_requirement"
        ],
        "applicable_rule_statuses": list(registry_row["applicable_rule_statuses"]),
        "selected_evidence_sources": sorted(selected_sources),
        "excluded_sources": excluded_sources,
        "excluded_evidence": excluded_evidence,
        "available_features": available_features,
        "missing_features": missing_features,
        "rule_engine_status": rule_status,
        "assessment_status": rule_status,
        "evidence_reliability_metadata": reliability_metadata,
        "source_contributions": contributions,
        "conflicts": conflicts,
        "assessment_eligible": assessment_eligible,
        "eligibility_reasons": list(dict.fromkeys(eligibility_reasons)),
        "explanation": explanation,
        "limitations": list(registry_row["limitations"])
        + [
            "Correlated feature values are listed separately and are never summed into a composite score.",
            "Only distinct verified record IDs are counted; uncertain corroboration is not treated as independence.",
        ],
        "is_occurrence_probability": False,
    }


def fuse_rule_assessments(
    rule_result: dict[str, Any],
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    config = config or load_fusion_config()
    registry = build_fusion_registry(config)
    registry_by_id = {item["hazard_id"]: item for item in registry}
    hazards_by_id = {item.hazard_id: item for item in HAZARD_TAXONOMY.all()}
    hazard_results = rule_result.get("hazard_assessments", [])
    results_by_id = {item["hazard_id"]: item for item in hazard_results}
    if len(hazard_results) != len(registry_by_id) or set(results_by_id) != set(
        registry_by_id
    ):
        raise ValueError("Phase 5 result must include exactly the configured taxonomy hazards")

    assessments = [
        _assess_hazard(
            hazard=hazards_by_id[hazard_id],
            hazard_assessment=results_by_id[hazard_id],
            registry_row=registry_by_id[hazard_id],
            config=config,
        )
        for hazard_id in registry_by_id
    ]
    return {
        "schema_version": "phase6-1.0",
        "trail_id": rule_result["trail_id"],
        "trail_name": rule_result["trail_name"],
        "assessment_timestamp": rule_result["assessment_timestamp"],
        "forecast_date": rule_result["forecast_date"],
        "assessment_scope": (
            "Category-specific evidence selection; no fusion score or occurrence probability."
        ),
        "hazard_assessments": assessments,
        "configured_strategy_counts": dict(
            Counter(item["configured_fusion_strategy"] for item in assessments)
        ),
        "selected_strategy_counts": dict(
            Counter(item["selected_fusion_strategy"] for item in assessments)
        ),
        "data_sources": dict(rule_result.get("data_sources", {})),
        "limitations": list(config.get("limitations", []))
        + [
            "Baseline A/B/C implementations and trained artifacts are not changed by Phase 6.",
            "No Phase 6 comparative performance evaluation has been conducted.",
        ],
    }


def assess_adaptive_fusion(
    trail_name: str,
    forecast_date: date,
    *,
    assessment_timestamp: datetime | None = None,
) -> dict[str, Any]:
    from services.component02.hazard_rule_engine import assess_trail_hazards

    rule_result = assess_trail_hazards(
        trail_name,
        forecast_date,
        assessment_timestamp=assessment_timestamp,
    )
    return fuse_rule_assessments(rule_result)
