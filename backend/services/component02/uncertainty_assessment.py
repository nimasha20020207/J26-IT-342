from __future__ import annotations

from collections import Counter
from datetime import date, datetime
from typing import Any

from services.component02.hazard_taxonomy import HAZARD_TAXONOMY


TEMPORAL_PRECISIONS = (
    "exact",
    "approximate",
    "date_only",
    "month",
    "year",
    "unknown",
)
GEOGRAPHIC_LEVELS = (
    "exact_trail",
    "known_trail_section",
    "nearby_area",
    "broad_region",
    "unknown",
)
SOCIAL_ELIGIBILITY_EXCLUSIONS = {
    "duplicate_record_id_excluded",
    "duplicate_evidence_excluded",
    "incident_not_verified",
    "unverified_candidate_not_counted_as_incident",
    "reliability_assessment_not_scored",
    "geographic_relevance_not_exact_trail",
    "incident_date_missing_publication_date_not_substituted",
    "incident_temporal_relevance_missing",
    "incident_temporal_relevance_unavailable",
}


def _as_date(value: Any) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, dict):
        value = value.get("date")
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _assessment_date(value: str) -> date:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed.date()


def _status_counts(values: list[str], allowed: tuple[str, ...]) -> dict[str, int]:
    counts = Counter(value if value in allowed else "unknown" for value in values)
    return {key: counts.get(key, 0) for key in allowed}


def _linked_evidence(
    assessment: dict[str, Any],
    evidence_links: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    trail_id = assessment["trail_id"]
    hazard_id = assessment["hazard_id"]
    return [
        link
        for link in evidence_links
        if link["source"]["entity_id"] == hazard_id
        and link.get("target_trail_id") in {None, trail_id}
    ]


def _evidence_dimension(
    assessment: dict[str, Any],
    links: list[dict[str, Any]],
) -> dict[str, Any]:
    if assessment["assessment_status"] == "NOT_SUPPORTED":
        return {
            "dimension": "evidence",
            "uncertainty_status": "NOT_SUPPORTED",
            "supporting_metadata": {
                "evidence_inspected_for_occurrence": False,
                "verified_incident_count": 0,
                "unverified_record_count": 0,
                "record_count": 0,
            },
            "missing_information": [
                "Evidence is not interpreted for a category marked NOT_SUPPORTED."
            ],
            "reason": (
                "The ecological registry prohibits an assessment for this category; "
                "evidence uncertainty cannot establish species presence."
            ),
            "effect_on_assessment_eligibility": (
                "The category remains NOT_SUPPORTED; uncertainty does not change this status."
            ),
            "recommended_data_improvement": (
                "Retain the registry restriction unless credible Sri Lankan evidence supports a change."
            ),
        }

    reliability_by_link = [
        link.get("reliability_assessment") or {} for link in links
    ]
    corroboration_statuses = [
        str(item.get("corroboration_status") or "unknown")
        for item in reliability_by_link
    ]
    nlp_statuses = [
        str(
            (item.get("dimension_statuses") or {}).get(
                "nlp_extraction_confidence"
            )
            or "unknown"
        )
        for item in reliability_by_link
    ]
    missing_source_count = sum(
        not link.get("source_type")
        or not (link.get("source_reference") or {}).get("source_identifier")
        or not (link.get("source_reference") or {}).get("source_file")
        for link in links
    )
    duplicate_ids = {
        str(link["target"]["entity_id"])
        for link, reliability in zip(links, reliability_by_link)
        if reliability.get("corroboration_status") == "duplicate_or_repeated"
    }
    duplicate_ids.update(
        str(item.get("record_id"))
        for item in assessment["social_evidence_references"]["excluded_evidence"]
        if item.get("reason")
        in {"duplicate_record_id_excluded", "duplicate_evidence_excluded"}
        and item.get("record_id")
    )
    unverified_count = sum(not bool(link.get("verified_incident")) for link in links)
    uncalibrated_nlp_count = nlp_statuses.count("uncalibrated_model_score")
    uncertain_independence_count = sum(
        status in {"uncertain", "unknown", "insufficient_evidence"}
        for status in corroboration_statuses
    )
    missing_reliability_count = sum(not item for item in reliability_by_link)
    no_evidence = not links
    has_limitations = bool(
        unverified_count
        or missing_source_count
        or uncalibrated_nlp_count
        or uncertain_independence_count
        or duplicate_ids
        or missing_reliability_count
    )
    return {
        "dimension": "evidence",
        "uncertainty_status": (
            "NO_LINKED_EVIDENCE"
            if no_evidence
            else "EVIDENCE_LIMITATIONS_PRESENT"
            if has_limitations
            else "NO_FLAGGED_EVIDENCE_LIMITATION"
        ),
        "supporting_metadata": {
            "record_count": len(links),
            "verified_incident_count": sum(
                bool(link.get("verified_incident")) for link in links
            ),
            "unverified_record_count": unverified_count,
            "missing_source_information_count": missing_source_count,
            "missing_reliability_assessment_count": missing_reliability_count,
            "uncalibrated_nlp_status_count": uncalibrated_nlp_count,
            "nlp_extraction_status_counts": dict(Counter(nlp_statuses)),
            "source_independence_status_counts": dict(
                Counter(corroboration_statuses)
            ),
            "uncertain_source_independence_count": uncertain_independence_count,
            "duplicate_or_repeated_record_count": len(duplicate_ids),
            "evidence_inspected_for_occurrence": True,
            "occurrence_probability_produced": False,
        },
        "missing_information": [
            message
            for condition, message in (
                (
                    no_evidence,
                    "No hazard-linked evidence records are available for this trail context.",
                ),
                (
                    missing_source_count > 0,
                    "Some evidence records lack source type, identifier, or source-file metadata.",
                ),
                (
                    missing_reliability_count > 0,
                    "Some evidence records have no matching Phase 3 reliability assessment.",
                ),
                (
                    uncalibrated_nlp_count > 0,
                    "Raw NLP extraction scores are uncalibrated and cannot be interpreted as hazard probability.",
                ),
                (
                    uncertain_independence_count > 0,
                    "Independent corroboration is uncertain or insufficient for some records.",
                ),
            )
            if condition
        ],
        "reason": (
            "Verification, source completeness, NLP calibration state, independence, and duplicates "
            "are summarized from existing Phase 3/4/6 metadata; no new reliability score is calculated."
        ),
        "effect_on_assessment_eligibility": (
            "Phase 6 controls which verified, relevant, non-duplicate records may contribute. "
            "This summary does not upgrade or downgrade Phase 7 eligibility."
        ),
        "recommended_data_improvement": (
            "Improve source provenance, incident verification, deduplication, and independent corroboration; "
            "calibrate NLP extraction separately before interpreting its scores."
        ),
    }


def _temporal_dimension(
    assessment: dict[str, Any],
    links: list[dict[str, Any]],
) -> dict[str, Any]:
    if assessment["assessment_status"] == "NOT_SUPPORTED":
        return {
            "dimension": "temporal",
            "uncertainty_status": "NOT_SUPPORTED",
            "supporting_metadata": {
                "evidence_temporality_interpreted_for_occurrence": False,
                "incident_precision_counts": _status_counts(
                    [],
                    TEMPORAL_PRECISIONS,
                ),
                "publication_precision_counts": _status_counts(
                    [],
                    TEMPORAL_PRECISIONS,
                ),
            },
            "missing_information": [
                "Temporal evidence is not interpreted for a category marked NOT_SUPPORTED."
            ],
            "reason": (
                "Temporal uncertainty cannot establish an occurrence for a category "
                "that the ecological registry does not support."
            ),
            "effect_on_assessment_eligibility": (
                "The category remains NOT_SUPPORTED; date precision does not override the ecological restriction."
            ),
            "recommended_data_improvement": (
                "Retain the registry restriction unless credible Sri Lankan evidence supports a change."
            ),
        }
    incident_precisions = [
        (
            "unknown"
            if link.get("date_substitution_used")
            else str(link.get("incident_precision") or "unknown").casefold()
        )
        for link in links
    ]
    publication_precisions = [
        str(link.get("publication_precision") or "unknown").casefold()
        for link in links
    ]
    incident_counts = _status_counts(incident_precisions, TEMPORAL_PRECISIONS)
    publication_counts = _status_counts(
        publication_precisions,
        TEMPORAL_PRECISIONS,
    )
    publication_only_ids = sorted(
        {
            str(link["target"]["entity_id"])
            for link in links
            if not link.get("incident_date") and link.get("publication_date")
        }
    )
    date_substitution_ids = sorted(
        {
            str(link["target"]["entity_id"])
            for link in links
            if link.get("date_substitution_used")
        }
    )
    as_of = _assessment_date(assessment["assessment_timestamp"])
    age_by_record: dict[str, dict[str, Any]] = {}
    future_date_ids: list[str] = []
    age_unavailable_ids: list[str] = []
    for link in links:
        record_id = str(link["target"]["entity_id"])
        precision = (
            "unknown"
            if link.get("date_substitution_used")
            else str(link.get("incident_precision") or "unknown").casefold()
        )
        incident_date = _as_date(link.get("incident_date"))
        age_days = None
        if (
            precision in {"exact", "date_only"}
            and incident_date is not None
            and not link.get("date_substitution_used")
        ):
            age_days = (as_of - incident_date).days
            if age_days < 0:
                future_date_ids.append(record_id)
                age_days = None
        else:
            age_unavailable_ids.append(record_id)
        age_by_record[record_id] = {
            "incident_precision": precision,
            "age_days": age_days,
            "date_substitution_used": bool(link.get("date_substitution_used")),
        }

    coarse_or_unknown = any(
        incident_counts[key] > 0
        for key in ("approximate", "month", "year", "unknown")
    )
    if not links:
        status = "NO_LINKED_EVIDENCE"
    elif coarse_or_unknown or publication_only_ids or date_substitution_ids:
        status = "INCIDENT_DATE_MISSING_OR_COARSE"
    elif incident_counts["date_only"]:
        status = "DATE_ONLY_INCIDENT_DATES"
    else:
        status = "EXACT_INCIDENT_DATES"
    missing_information = []
    if incident_counts["unknown"] or publication_only_ids:
        missing_information.append(
            "Unknown incident dates remain unknown; publication dates are not substituted."
        )
    if date_substitution_ids:
        missing_information.append(
            "Records flagged as using date substitution are excluded from incident-age calculations."
        )
    if any(incident_counts[key] for key in ("approximate", "month", "year")):
        missing_information.append(
            "Approximate, month-level, and year-level dates do not support exact age calculations."
        )
    if age_unavailable_ids:
        missing_information.append(
            "Evidence age in days is reported only for valid exact or date-only incident dates."
        )
    if future_date_ids:
        missing_information.append(
            "Future-dated incident records are flagged and have no non-negative age value."
        )
    return {
        "dimension": "temporal",
        "uncertainty_status": status,
        "supporting_metadata": {
            "incident_precision_counts": incident_counts,
            "publication_precision_counts": publication_counts,
            "publication_date_only_record_ids": publication_only_ids,
            "date_substitution_record_ids": date_substitution_ids,
            "incident_age_by_record": age_by_record,
            "future_incident_date_record_ids": sorted(set(future_date_ids)),
            "age_not_computed_record_ids": sorted(set(age_unavailable_ids)),
            "date_substitution_used_record_count": sum(
                bool(link.get("date_substitution_used")) for link in links
            ),
            "age_reference_date": as_of.isoformat(),
        },
        "missing_information": missing_information,
        "reason": (
            "Incident and publication precision are counted separately. Age is computed only from "
            "valid exact/date-only incident dates; publication dates never substitute for incident dates."
        ),
        "effect_on_assessment_eligibility": (
            "Phase 5/6 temporal gates may exclude records without usable incident dates; "
            "precision alone does not change the Phase 7 status."
        ),
        "recommended_data_improvement": (
            "Collect verified incident dates with precision and verification status, retaining publication dates separately."
        ),
    }


def _geographic_dimension(
    assessment: dict[str, Any],
    links: list[dict[str, Any]],
) -> dict[str, Any]:
    if assessment["assessment_status"] == "NOT_SUPPORTED":
        return {
            "dimension": "geographic",
            "uncertainty_status": "NOT_SUPPORTED",
            "supporting_metadata": {
                "geographic_evidence_interpreted_for_occurrence": False,
                "geographic_relevance_counts": _status_counts([], GEOGRAPHIC_LEVELS),
                "coordinates_inferred": False,
            },
            "missing_information": [
                "Geographic evidence is not interpreted for a category marked NOT_SUPPORTED."
            ],
            "reason": (
                "Geographic metadata cannot justify presence of a species or hazard "
                "that the ecological registry does not support."
            ),
            "effect_on_assessment_eligibility": (
                "The category remains NOT_SUPPORTED; location metadata does not override the ecological restriction."
            ),
            "recommended_data_improvement": (
                "Retain the registry restriction unless credible Sri Lankan evidence supports a change."
            ),
        }
    statuses = []
    exact_trail_links = 0
    for link in links:
        reliability = link.get("reliability_assessment") or {}
        status = (reliability.get("dimension_statuses") or {}).get(
            "geographic_relevance"
        )
        if status is None and link.get("target_trail_id") == assessment["trail_id"]:
            status = "exact_trail"
        status = str(status or "unknown").casefold()
        statuses.append(status)
        if link.get("target_trail_id") == assessment["trail_id"]:
            exact_trail_links += 1
    level_counts = _status_counts(statuses, GEOGRAPHIC_LEVELS)
    if not links:
        status = "NO_GEOGRAPHIC_EVIDENCE"
    elif (
        level_counts["exact_trail"] == len(links)
        and exact_trail_links == len(links)
    ):
        status = "EXACT_TRAIL_MATCHES"
    elif level_counts["exact_trail"]:
        status = "MIXED_GEOGRAPHIC_RELEVANCE"
    else:
        status = "NON_EXACT_OR_UNKNOWN_GEOGRAPHY"
    unknown_count = level_counts["unknown"]
    missing_information = (
        ["Some records do not have a known geographic relevance level."]
        if unknown_count
        else []
    )
    if not links:
        missing_information.append(
            "No linked evidence has a geographic relevance classification for this trail."
        )
    return {
        "dimension": "geographic",
        "uncertainty_status": status,
        "supporting_metadata": {
            "geographic_relevance_counts": level_counts,
            "phase3_geographic_status_counts": dict(Counter(statuses)),
            "exact_catalog_trail_mapping_count": exact_trail_links,
            "records_without_exact_catalog_trail_mapping_count": (
                len(links) - exact_trail_links
            ),
            "coordinates_inferred": False,
        },
        "missing_information": missing_information,
        "reason": (
            "Only explicit Phase 3 geographic statuses and exact Phase 4 trail-ID mappings are used. "
            "No coordinates, nearby relation, or trail section are inferred."
        ),
        "effect_on_assessment_eligibility": (
            "Phase 6 requires exact-trail social evidence for contribution; less-specific or unknown locations remain excluded."
        ),
        "recommended_data_improvement": (
            "Record an explicitly verified trail or trail-section association and preserve the original location description."
        ),
    }


def _feature_dimension(
    assessment: dict[str, Any],
    fusion_assessment: dict[str, Any],
) -> dict[str, Any]:
    if assessment["assessment_status"] == "NOT_SUPPORTED":
        return {
            "dimension": "features",
            "uncertainty_status": "NOT_SUPPORTED",
            "supporting_metadata": {
                "feature_values_interpreted_for_occurrence": False,
                "weather_or_terrain_inferred_presence": False,
            },
            "missing_information": [
                "Feature values are not interpreted for a category marked NOT_SUPPORTED."
            ],
            "reason": (
                "Feature uncertainty cannot establish an occurrence for a category "
                "that the taxonomy does not support."
            ),
            "effect_on_assessment_eligibility": (
                "The category remains NOT_SUPPORTED; no feature value overrides the ecological restriction."
            ),
            "recommended_data_improvement": (
                "Retain the ecological restriction unless credible Sri Lankan evidence supports a change."
            ),
        }
    hazard = HAZARD_TAXONOMY.get_by_id(assessment["hazard_id"])
    ecological = bool(
        hazard and hazard.hazard_group == "ecological_biological"
    )
    available: list[dict[str, Any]] | None = fusion_assessment.get(
        "available_features"
    )
    if available is None:
        available = (
            assessment["environmental_observations"]
            + assessment["terrain_observations"]
        )
    missing = assessment["missing_inputs"]
    phase6_missing = [
        item
        for item in missing
        if item.get("source") == "phase1_feature_registry"
    ]
    safeguard_excluded_count = sum(
        item.get("reason") == "excluded_by_ecological_safeguard"
        for item in phase6_missing
    )
    if ecological:
        available = [
            item for item in available if item.get("feature_group") == "ecological"
        ]
        phase6_missing = [
            item
            for item in phase6_missing
            if item.get("feature_group") == "ecological"
        ]
    availability_counts = Counter(
        str(item.get("availability_status") or "unknown")
        for item in phase6_missing
    )
    value_kind_counts = Counter(
        str(observation.get("value_kind") or "unknown")
        for feature in available
        for observation in feature.get("observations", [])
    )
    missing_terrain = [
        item
        for item in phase6_missing
        if item.get("feature_group") == "terrain"
        or item.get("source") == "terrain"
    ]
    if ecological and not available:
        status = "ECOLOGICAL_FEATURE_EVIDENCE_MISSING"
    elif phase6_missing:
        status = "FEATURE_GAPS_PRESENT"
    elif available:
        status = "AVAILABLE_FEATURE_VALUES_PRESENT"
    else:
        status = "NO_FEATURE_OBSERVATIONS"
    missing_information = []
    if phase6_missing:
        missing_information.append(
            "Some category-relevant features are missing, planned, unavailable, or excluded by a safeguard."
        )
    if missing_terrain:
        missing_information.append(
            "Terrain coverage is incomplete; current catalog fields are not route-segment field measurements."
        )
    if ecological and safeguard_excluded_count:
        missing_information.append(
            "Weather and terrain features excluded by ecological safeguards are not evidence of species presence."
        )
    return {
        "dimension": "features",
        "uncertainty_status": status,
        "supporting_metadata": {
            "available_feature_ids": sorted(
                str(item.get("feature_id")) for item in available
            ),
            "available_feature_count": len(available),
            "missing_feature_ids": sorted(
                str(item.get("feature_id"))
                for item in phase6_missing
                if item.get("feature_id")
            ),
            "missing_feature_availability_counts": dict(availability_counts),
            "missing_terrain_feature_count": len(missing_terrain),
            "ecological_safeguard_excluded_feature_count": safeguard_excluded_count,
            "observation_value_kind_counts": dict(value_kind_counts),
            "weather_values_are_forecasts": any(
                value_kind_counts.get(kind, 0)
                for kind in ("forecast", "weather_forecast")
            ),
            "terrain_values_are_static_catalog": any(
                value_kind_counts.get(kind, 0)
                for kind in ("static_catalog", "terrain_catalog")
            ),
        },
        "missing_information": missing_information,
        "reason": (
            "Only Phase 6 available features with actual Phase 5 values are counted. "
            "Planned, unavailable, and missing values remain absent."
        ),
        "effect_on_assessment_eligibility": (
            "Missing required inputs or minimum feature groups can restrict Phase 6 eligibility; "
            "this summary does not alter it."
        ),
        "recommended_data_improvement": (
            "Obtain credible, species-specific trail observations with verification; do not infer presence from weather or terrain."
            if ecological
            else "Add field-verified, trail-segment terrain measurements and improve currently missing feature sources."
        ),
    }


def _relationship_dimension(assessment: dict[str, Any]) -> dict[str, Any]:
    relationships = assessment["knowledge_base_relationship_references"]
    validation_counts = Counter(
        str(item.get("validation_status") or "unknown") for item in relationships
    )
    evidence_basis_counts = Counter(
        str(item.get("evidence_basis") or "unknown") for item in relationships
    )
    if assessment["assessment_status"] == "NOT_SUPPORTED":
        status = "NOT_SUPPORTED"
    elif assessment["assessment_eligible"]:
        status = "SUPPORTED"
    elif (
        assessment["rule_engine_status"] == "PROVISIONAL"
        or validation_counts.get("hypothesis_requires_validation", 0)
        or evidence_basis_counts.get("hypothesis_requiring_validation", 0)
    ):
        status = "PROVISIONAL"
    elif not relationships or assessment["rule_engine_status"] == "INSUFFICIENT_EVIDENCE":
        status = "INSUFFICIENT_EVIDENCE"
    else:
        status = "UNKNOWN"
    missing_information = []
    if validation_counts.get("hypothesis_requires_validation", 0):
        missing_information.append(
            "Taxonomy-derived relationships remain hypotheses and are not validated."
        )
    if assessment["assessment_status"] == "NOT_SUPPORTED":
        missing_information.append(
            "The Phase 1 ecological registry does not support this category."
        )
    if not relationships and status != "NOT_SUPPORTED":
        missing_information.append(
            "No emitted hazard-to-feature relationship is available for this category."
        )
    return {
        "dimension": "relationships",
        "uncertainty_status": status,
        "supporting_metadata": {
            "rule_engine_status": assessment["rule_engine_status"],
            "relationship_validation_status_counts": dict(validation_counts),
            "relationship_evidence_basis_counts": dict(evidence_basis_counts),
            "validated_relationship_count": validation_counts.get("validated", 0),
        },
        "missing_information": missing_information,
        "reason": (
            (
                "The Phase 1 ecological registry marks this category NOT_SUPPORTED; "
                "uncertainty cannot justify assessing species presence."
                if assessment["assessment_status"] == "NOT_SUPPORTED"
                else (
                    "Phase 4 validation and Phase 5 rule statuses are reported as configured; "
                    "taxonomy hypotheses are not promoted to supported relationships."
                )
            )
        ),
        "effect_on_assessment_eligibility": (
            (
                "The category remains NOT_SUPPORTED; no environmental, terrain, or social uncertainty can override the ecological restriction."
                if assessment["assessment_status"] == "NOT_SUPPORTED"
                else (
                    "Phase 7 eligibility requires a validated relationship used by a supported rule; "
                    "provisional or unvalidated relationships block that gate."
                )
            )
        ),
        "recommended_data_improvement": (
            (
                "Retain the ecological restriction unless credible Sri Lankan evidence supports a change."
                if assessment["assessment_status"] == "NOT_SUPPORTED"
                else "Validate hazard-feature relationships with authoritative research or independently verified trail incidents."
            )
        ),
    }


def _model_dimension(assessment: dict[str, Any]) -> dict[str, Any]:
    return {
        "dimension": "model",
        "uncertainty_status": "NOT_APPLICABLE",
        "supporting_metadata": {
            "validated_predictive_model_invoked": False,
            "model_uncertainty_calculated": False,
            "occurrence_probability_produced": False,
            "prediction_eligibility": assessment["prediction_eligibility"]["status"],
        },
        "missing_information": [
            "No validated category-specific predictive model is invoked by the hybrid assessment."
        ],
        "reason": (
            "No model confidence, prediction interval, or probability distribution is calculated "
            "because prediction eligibility is not established."
        ),
        "effect_on_assessment_eligibility": (
            "No effect on evidence assessment status; predictive eligibility remains governed by Phase 7 requirements."
        ),
        "recommended_data_improvement": (
            "Establish validated category-specific labels, representative training data, evaluation, and calibration before model uncertainty analysis."
        ),
    }


def assess_uncertainty(
    assessment: dict[str, Any],
    fusion_assessment: dict[str, Any],
    evidence_links: list[dict[str, Any]],
) -> dict[str, Any]:
    links = _linked_evidence(assessment, evidence_links)
    dimensions = [
        _evidence_dimension(assessment, links),
        _temporal_dimension(assessment, links),
        _geographic_dimension(assessment, links),
        _feature_dimension(assessment, fusion_assessment),
        _relationship_dimension(assessment),
        _model_dimension(assessment),
    ]

    eligibility_reasons = fusion_assessment.get("eligibility_reasons", [])
    limiting_dimensions = []
    feature_group_reasons = {
        str(reason).split(":", 1)[-1]
        for reason in eligibility_reasons
        if str(reason).startswith(
            (
                "required_source_group_missing:",
                "minimum_feature_group_not_met:",
            )
        )
    }
    if any(
        item.get("feature_group") in feature_group_reasons
        for item in assessment["missing_inputs"]
    ):
        limiting_dimensions.append("features")
    excluded_reasons = {
        str(item.get("reason"))
        for item in assessment["social_evidence_references"]["excluded_evidence"]
    }
    social_evidence_missing = any(
        str(reason).endswith(":verified_social_evidence")
        for reason in eligibility_reasons
    )
    if social_evidence_missing:
        limiting_dimensions.append("evidence")
    if social_evidence_missing and any(
        "incident_date" in reason or "temporal" in reason
        for reason in excluded_reasons & SOCIAL_ELIGIBILITY_EXCLUSIONS
    ):
        limiting_dimensions.append("temporal")
    if social_evidence_missing and any(
        "geographic" in reason or "trail" in reason
        for reason in excluded_reasons & SOCIAL_ELIGIBILITY_EXCLUSIONS
    ):
        limiting_dimensions.append("geographic")
    relationship_status = next(
        item["uncertainty_status"]
        for item in dimensions
        if item["dimension"] == "relationships"
    )
    if assessment["assessment_status"] == "NOT_SUPPORTED" or (
        not assessment["assessment_eligible"]
        and relationship_status not in {"SUPPORTED", "NOT_SUPPORTED"}
    ):
        limiting_dimensions.append("relationships")
    limiting_dimensions = list(dict.fromkeys(limiting_dimensions))

    prediction_limits = []
    if not assessment["prediction_eligibility"]["eligible"]:
        prediction_limits = [
            "evidence",
            "temporal",
            "geographic",
            "features",
            "relationships",
            "model",
        ]
    if limiting_dimensions:
        summary = (
            "Assessment eligibility is restricted by existing pipeline gates in: "
            + ", ".join(limiting_dimensions)
            + ". Dimensions are listed independently; no composite uncertainty score is calculated."
        )
    elif assessment["assessment_eligible"]:
        summary = (
            "No current uncertainty dimension is identified as blocking this assessment; "
            "this is not a low-uncertainty label or a probability claim."
        )
    else:
        summary = (
            "The assessment is not eligible under existing pipeline gates. "
            "See the per-dimension evidence; no composite uncertainty score is calculated."
        )
    return {
        "dimensions": dimensions,
        "overall": {
            "summary": summary,
            "dimensions_limiting_assessment_eligibility": limiting_dimensions,
            "dimensions_limiting_prediction_eligibility": prediction_limits,
            "methodology": (
                "Descriptive, dimension-wise classifications only. No weighted average, "
                "ordinal aggregation, numeric uncertainty score, or model uncertainty calculation."
            ),
        },
    }
