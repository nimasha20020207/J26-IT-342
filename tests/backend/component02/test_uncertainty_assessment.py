import sys
from pathlib import Path
from unittest import TestCase


REPO_ROOT = Path(__file__).resolve().parents[3]
BACKEND_ROOT = REPO_ROOT / "backend"
sys.path.insert(0, str(BACKEND_ROOT))

from services.component02.uncertainty_assessment import assess_uncertainty


ASSESSMENT_DATE = "2026-12-14T08:00:00+00:00"
TRAIL_ID = "TRL-pidurangala"
HAZARD_ID = "HZ-WTH-001"


def _assessment():
    return {
        "trail_id": TRAIL_ID,
        "hazard_id": HAZARD_ID,
        "assessment_timestamp": ASSESSMENT_DATE,
        "assessment_status": "PROVISIONAL",
        "assessment_eligible": False,
        "rule_engine_status": "PROVISIONAL",
        "prediction_eligibility": {
            "eligible": False,
            "status": "NOT_ELIGIBLE",
        },
        "environmental_observations": [],
        "terrain_observations": [],
        "missing_inputs": [],
        "social_evidence_references": {
            "verified_incidents": [],
            "unverified_candidates": [],
            "excluded_evidence": [],
        },
        "knowledge_base_relationship_references": [
            {
                "validation_status": "hypothesis_requires_validation",
                "evidence_basis": "hypothesis_requiring_validation",
            }
        ],
    }


def _link(
    record_id,
    *,
    incident_precision="exact",
    incident_date="2026-12-10",
    publication_precision="date_only",
    publication_date="2026-12-11",
    geographic_status="exact_trail",
    corroboration_status="independent",
    nlp_status="uncalibrated_model_score",
    verified=True,
    source_type="hiking_reviews",
    source_identifier="review-source",
    source_file="reviews.xlsx",
    target_trail_id=TRAIL_ID,
):
    return {
        "source": {"entity_type": "hazard", "entity_id": HAZARD_ID},
        "target": {"entity_type": "evidence_record", "entity_id": record_id},
        "target_trail_id": target_trail_id,
        "source_type": source_type,
        "source_reference": {
            "source_identifier": source_identifier,
            "source_file": source_file,
        },
        "verified_incident": verified,
        "incident_date": incident_date,
        "incident_precision": incident_precision,
        "publication_date": publication_date,
        "publication_precision": publication_precision,
        "date_substitution_used": False,
        "reliability_assessment": {
            "corroboration_status": corroboration_status,
            "dimension_statuses": {
                "geographic_relevance": geographic_status,
                "nlp_extraction_confidence": nlp_status,
            },
        },
    }


def _dimension(result, dimension):
    return next(
        item for item in result["dimensions"] if item["dimension"] == dimension
    )


class UncertaintyAssessmentTests(TestCase):
    def test_temporal_dimension_preserves_all_precision_and_never_substitutes_dates(self):
        links = [
            _link(
                "exact",
                incident_precision="exact",
                publication_precision="exact",
            ),
            _link(
                "approximate",
                incident_precision="approximate",
                publication_precision="approximate",
            ),
            _link(
                "date-only",
                incident_precision="date_only",
                incident_date="2026-12-09",
                publication_precision="date_only",
            ),
            _link(
                "month",
                incident_precision="month",
                incident_date="2026-12-01",
                publication_precision="month",
            ),
            _link(
                "year",
                incident_precision="year",
                incident_date="2026-01-01",
                publication_precision="year",
            ),
            _link(
                "unknown-publication-only",
                incident_precision="unknown",
                incident_date=None,
                publication_precision="date_only",
                publication_date="2026-12-12",
            ),
            _link(
                "unknown-dates",
                incident_precision="unknown",
                incident_date=None,
                publication_precision="unknown",
                publication_date=None,
            ),
            {
                **_link("substituted-date"),
                "date_substitution_used": True,
            },
        ]
        result = assess_uncertainty(_assessment(), {}, links)
        temporal = _dimension(result, "temporal")
        self.assertEqual(
            temporal["supporting_metadata"]["incident_precision_counts"],
            {
                "exact": 1,
                "approximate": 1,
                "date_only": 1,
                "month": 1,
                "year": 1,
                "unknown": 3,
            },
        )
        self.assertEqual(
            temporal["supporting_metadata"]["publication_precision_counts"],
            {
                "exact": 1,
                "approximate": 1,
                "date_only": 3,
                "month": 1,
                "year": 1,
                "unknown": 1,
            },
        )
        self.assertEqual(
            temporal["supporting_metadata"]["publication_date_only_record_ids"],
            ["unknown-publication-only"],
        )
        ages = temporal["supporting_metadata"]["incident_age_by_record"]
        self.assertEqual(ages["exact"]["age_days"], 4)
        self.assertEqual(ages["date-only"]["age_days"], 5)
        self.assertIsNone(ages["unknown-publication-only"]["age_days"])
        self.assertIsNone(ages["substituted-date"]["age_days"])
        self.assertEqual(
            temporal["supporting_metadata"]["date_substitution_record_ids"],
            ["substituted-date"],
        )
        self.assertEqual(
            temporal["uncertainty_status"],
            "INCIDENT_DATE_MISSING_OR_COARSE",
        )
        self.assertIn(
            "publication dates are not substituted",
            " ".join(temporal["missing_information"]),
        )

    def test_geographic_dimension_reports_each_explicit_relevance_level(self):
        levels = (
            "exact_trail",
            "known_trail_section",
            "nearby_area",
            "broad_region",
            "unknown",
        )
        links = [
            _link(
                level,
                geographic_status=level,
                target_trail_id=TRAIL_ID if level == "exact_trail" else None,
            )
            for level in levels
        ]
        geographic = _dimension(
            assess_uncertainty(_assessment(), {}, links),
            "geographic",
        )
        self.assertEqual(
            geographic["supporting_metadata"]["geographic_relevance_counts"],
            {level: 1 for level in levels},
        )
        self.assertFalse(geographic["supporting_metadata"]["coordinates_inferred"])
        self.assertEqual(geographic["uncertainty_status"], "MIXED_GEOGRAPHIC_RELEVANCE")

    def test_evidence_dimension_surfaces_unverified_missing_uncalibrated_and_duplicate_records(self):
        assessment = _assessment()
        assessment["social_evidence_references"]["excluded_evidence"] = [
            {
                "record_id": "duplicate",
                "reason": "duplicate_record_id_excluded",
            }
        ]
        links = [
            _link(
                "independent",
                corroboration_status="uncertain",
                verified=True,
            ),
            _link(
                "duplicate",
                corroboration_status="duplicate_or_repeated",
                verified=False,
                nlp_status="missing",
                source_identifier=None,
                source_file=None,
            ),
        ]
        evidence = _dimension(
            assess_uncertainty(assessment, {}, links),
            "evidence",
        )
        metadata = evidence["supporting_metadata"]
        self.assertEqual(metadata["verified_incident_count"], 1)
        self.assertEqual(metadata["unverified_record_count"], 1)
        self.assertEqual(metadata["missing_source_information_count"], 1)
        self.assertEqual(metadata["uncalibrated_nlp_status_count"], 1)
        self.assertEqual(metadata["uncertain_source_independence_count"], 1)
        self.assertEqual(metadata["duplicate_or_repeated_record_count"], 1)
        self.assertEqual(evidence["uncertainty_status"], "EVIDENCE_LIMITATIONS_PRESENT")

    def test_feature_dimension_distinguishes_values_forecasts_and_inactive_features(self):
        assessment = _assessment()
        assessment["environmental_observations"] = [
            {
                "feature_id": "temperature_c",
                "observations": [
                    {"value": 28.0, "value_kind": "forecast"}
                ],
            }
        ]
        assessment["terrain_observations"] = [
            {
                "feature_id": "slope_degrees",
                "observations": [
                    {"value": 25.0, "value_kind": "static_catalog"}
                ],
            }
        ]
        assessment["missing_inputs"] = [
            {
                "source": "phase1_feature_registry",
                "feature_id": "rainfall_24h_mm",
                "feature_group": "environmental",
                "availability_status": "AVAILABLE",
            },
            {
                "source": "phase1_feature_registry",
                "feature_id": "surface_type",
                "feature_group": "terrain",
                "availability_status": "PLANNED",
            },
            {
                "source": "phase1_feature_registry",
                "feature_id": "stream_level",
                "feature_group": "terrain",
                "availability_status": "UNAVAILABLE",
            },
        ]
        features = _dimension(assess_uncertainty(assessment, {}, []), "features")
        metadata = features["supporting_metadata"]
        self.assertEqual(metadata["available_feature_count"], 2)
        self.assertEqual(
            metadata["missing_feature_availability_counts"],
            {"AVAILABLE": 1, "PLANNED": 1, "UNAVAILABLE": 1},
        )
        self.assertEqual(metadata["missing_terrain_feature_count"], 2)
        self.assertTrue(metadata["weather_values_are_forecasts"])
        self.assertTrue(metadata["terrain_values_are_static_catalog"])
        self.assertEqual(features["uncertainty_status"], "FEATURE_GAPS_PRESENT")

    def test_relationship_and_model_dimensions_respect_unsupported_and_no_model_states(self):
        assessment = _assessment()
        result = assess_uncertainty(assessment, {}, [])
        self.assertEqual(_dimension(result, "relationships")["uncertainty_status"], "PROVISIONAL")
        model = _dimension(result, "model")
        self.assertEqual(model["uncertainty_status"], "NOT_APPLICABLE")
        self.assertFalse(model["supporting_metadata"]["model_uncertainty_calculated"])

        unsupported = _assessment()
        unsupported["hazard_id"] = "HZ-ECO-004"
        unsupported["assessment_status"] = "NOT_SUPPORTED"
        unsupported["rule_engine_status"] = "NOT_SUPPORTED"
        unsupported["prediction_eligibility"]["status"] = "NOT_SUPPORTED"
        unsupported_result = assess_uncertainty(unsupported, {}, [])
        self.assertEqual(
            _dimension(unsupported_result, "evidence")["uncertainty_status"],
            "NOT_SUPPORTED",
        )
        self.assertEqual(
            _dimension(unsupported_result, "relationships")["uncertainty_status"],
            "NOT_SUPPORTED",
        )
        self.assertEqual(
            _dimension(unsupported_result, "temporal")["uncertainty_status"],
            "NOT_SUPPORTED",
        )
        self.assertEqual(
            _dimension(unsupported_result, "geographic")["uncertainty_status"],
            "NOT_SUPPORTED",
        )
        self.assertEqual(
            _dimension(unsupported_result, "features")["uncertainty_status"],
            "NOT_SUPPORTED",
        )
        self.assertIn(
            "Retain the ecological restriction",
            _dimension(unsupported_result, "features")[
                "recommended_data_improvement"
            ],
        )

    def test_relationship_dimension_classifies_supported_and_insufficient_states(self):
        supported = _assessment()
        supported.update(
            {
                "assessment_status": "ASSESSMENT_ELIGIBLE",
                "assessment_eligible": True,
                "rule_engine_status": "SUPPORTED",
                "knowledge_base_relationship_references": [
                    {
                        "validation_status": "validated",
                        "evidence_basis": "authoritative_external_research",
                    }
                ],
            }
        )
        supported_dimension = _dimension(
            assess_uncertainty(supported, {}, []),
            "relationships",
        )
        self.assertEqual(supported_dimension["uncertainty_status"], "SUPPORTED")

        insufficient = _assessment()
        insufficient["rule_engine_status"] = "INSUFFICIENT_EVIDENCE"
        insufficient["knowledge_base_relationship_references"] = []
        insufficient_dimension = _dimension(
            assess_uncertainty(insufficient, {}, []),
            "relationships",
        )
        self.assertEqual(
            insufficient_dimension["uncertainty_status"],
            "INSUFFICIENT_EVIDENCE",
        )

    def test_overall_summary_lists_existing_gates_without_composite_uncertainty(self):
        assessment = _assessment()
        assessment["missing_inputs"] = [
            {
                "source": "phase1_feature_registry",
                "feature_id": "rainfall_24h_mm",
                "feature_group": "environmental",
                "availability_status": "AVAILABLE",
            }
        ]
        assessment["social_evidence_references"]["excluded_evidence"] = [
            {
                "record_id": "unknown-date",
                "reason": "incident_date_missing_publication_date_not_substituted",
            },
            {"record_id": "regional", "reason": "geographic_relevance_not_exact_trail"},
        ]
        result = assess_uncertainty(
            assessment,
            {
                "eligibility_reasons": [
                    "required_source_group_missing:environmental",
                    "minimum_feature_group_not_met:environmental",
                    "required_source_group_missing:verified_social_evidence",
                ]
            },
            [],
        )
        overall = result["overall"]
        self.assertEqual(
            set(overall["dimensions_limiting_assessment_eligibility"]),
            {"features", "evidence", "temporal", "geographic", "relationships"},
        )
        self.assertIn("No weighted average", overall["methodology"])
        self.assertNotIn("uncertainty_score", overall)

    def test_missing_evidence_and_unavailable_model_are_categorical_not_numeric(self):
        assessment = _assessment()
        result = assess_uncertainty(assessment, {}, [])
        evidence = _dimension(result, "evidence")
        temporal = _dimension(result, "temporal")
        geography = _dimension(result, "geographic")
        model = _dimension(result, "model")
        self.assertEqual(evidence["uncertainty_status"], "NO_LINKED_EVIDENCE")
        self.assertEqual(temporal["uncertainty_status"], "NO_LINKED_EVIDENCE")
        self.assertEqual(geography["uncertainty_status"], "NO_GEOGRAPHIC_EVIDENCE")
        self.assertFalse(model["supporting_metadata"]["validated_predictive_model_invoked"])
        all_statuses = {item["uncertainty_status"] for item in result["dimensions"]}
        self.assertFalse(all_statuses & {"LOW", "MODERATE", "HIGH"})
