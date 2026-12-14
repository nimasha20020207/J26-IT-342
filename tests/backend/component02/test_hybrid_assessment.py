import sys
from datetime import date, datetime, timezone
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient


REPO_ROOT = Path(__file__).resolve().parents[3]
BACKEND_ROOT = REPO_ROOT / "backend"
sys.path.insert(0, str(BACKEND_ROOT))

from main import app
from schemas.component02.forecast import WeatherSummary
from schemas.component02.hybrid_assessment import HybridAssessmentResponse
from services.component02.hazard_taxonomy import HAZARD_TAXONOMY
from services.component02.hybrid_assessment import (
    _assessment_status,
    _prediction_eligibility,
    _social_evidence_references,
    assess_hybrid_hazards,
)


FORECAST_DATE = date(2026, 12, 14)
ASSESSMENT_TIMESTAMP = datetime(2026, 12, 14, 8, 0, tzinfo=timezone.utc)


class HybridAssessmentTests(TestCase):
    def setUp(self):
        self.weather = WeatherSummary(
            forecast_date=FORECAST_DATE,
            source="Open-Meteo",
            temperature_c=28.0,
            feels_like_c=31.0,
            condition="Partly cloudy",
            rain_chance=30,
            precipitation_mm=2.0,
            wind_speed_kmh=14.0,
            wind_gust_kmh=22.0,
            humidity=75,
        )

    def test_assessment_status_mapping_preserves_validation_and_conflicts(self):
        base_rule = {
            "assessment_status": "INSUFFICIENT_EVIDENCE",
            "evaluated_rule_ids": [],
            "rule_evaluations": [],
            "excluded_rules": [],
            "conflicts": [],
        }
        fusion = {"assessment_eligible": False, "conflicts": []}
        self.assertEqual(
            _assessment_status(base_rule, fusion, [], None),
            "INSUFFICIENT_EVIDENCE",
        )

        provisional = {**base_rule, "assessment_status": "PROVISIONAL"}
        self.assertEqual(
            _assessment_status(provisional, fusion, [], None),
            "PROVISIONAL",
        )

        unsupported = {**base_rule, "assessment_status": "NOT_SUPPORTED"}
        self.assertEqual(
            _assessment_status(unsupported, fusion, [], "NOT_SUPPORTED"),
            "NOT_SUPPORTED",
        )

        conflicted = {
            **base_rule,
            "assessment_status": "PROVISIONAL",
            "conflicts": [{"feature_id": "rainfall"}],
        }
        self.assertEqual(
            _assessment_status(conflicted, fusion, [], None),
            "CONFLICTING_EVIDENCE",
        )

        supported = {
            **base_rule,
            "assessment_status": "SUPPORTED",
            "rule_evaluations": [{"relationship_id": "rel-validated"}],
        }
        validated_relationship = [
            {
                "relationship_id": "rel-validated",
                "validation_status": "validated",
                "evidence_basis": "authoritative_external_research",
            }
        ]
        self.assertEqual(
            _assessment_status(
                supported,
                {**fusion, "assessment_eligible": True},
                validated_relationship,
                None,
            ),
            "ASSESSMENT_ELIGIBLE",
        )
        self.assertEqual(
            _assessment_status(
                supported,
                {**fusion, "assessment_eligible": True},
                [
                    {
                        **validated_relationship[0],
                        "validation_status": "hypothesis_requires_validation",
                        "evidence_basis": "taxonomy_derived_hypothesis",
                    }
                ],
                None,
            ),
            "PROVISIONAL",
        )

    def test_prediction_eligibility_is_separate_and_never_emits_probability(self):
        prediction = _prediction_eligibility("INSUFFICIENT_EVIDENCE")
        self.assertFalse(prediction["eligible"])
        self.assertEqual(prediction["status"], "NOT_ELIGIBLE")
        self.assertFalse(prediction["occurrence_probability_produced"])
        self.assertEqual(
            {item["status"] for item in prediction["requirements"]},
            {"not_established", "not_applicable"},
        )
        unsupported = _prediction_eligibility("NOT_SUPPORTED")
        self.assertEqual(unsupported["status"], "NOT_SUPPORTED")
        self.assertFalse(unsupported["eligible"])

    def test_social_references_only_include_unique_phase6_contributions(self):
        rule_assessment = {
            "supporting_evidence_references": [
                {"record_id": "record-1", "verified_incident": True},
                {"record_id": "record-1", "verified_incident": True},
                {"record_id": "record-2", "verified_incident": True},
            ],
            "candidate_evidence_references": [
                {"record_id": "mention-1", "verified_incident": False}
            ],
        }
        fusion_assessment = {
            "source_contributions": [
                {"verified_record_ids": ["record-1"]}
            ],
            "excluded_evidence": [
                {"record_id": "record-1", "reason": "duplicate_record_id_excluded"},
                {
                    "record_id": "mention-1",
                    "reason": "unverified_candidate_not_counted_as_incident",
                },
            ],
        }
        result = _social_evidence_references(rule_assessment, fusion_assessment)
        self.assertEqual(
            [item["record_id"] for item in result["verified_incidents"]],
            ["record-1"],
        )
        self.assertEqual(len(result["unverified_candidates"]), 1)
        self.assertEqual(len(result["excluded_evidence"]), 2)

    def test_hybrid_endpoint_orchestrates_all_categories_with_no_probability(self):
        with patch(
            "services.component02.weather_service.get_trail_weather",
            return_value=self.weather,
        ):
            result = assess_hybrid_hazards(
                "Pidurangala",
                FORECAST_DATE,
                assessment_timestamp=ASSESSMENT_TIMESTAMP,
            )
            repeated_result = assess_hybrid_hazards(
                "Pidurangala",
                FORECAST_DATE,
                assessment_timestamp=ASSESSMENT_TIMESTAMP,
            )
        validated = HybridAssessmentResponse.model_validate(result)
        self.assertEqual(result, repeated_result)
        self.assertEqual(validated.schema_version, "phase7-1.0")
        self.assertEqual(len(validated.hazard_assessments), 27)
        self.assertEqual(
            {item.hazard_id for item in validated.hazard_assessments},
            {item.hazard_id for item in HAZARD_TAXONOMY.all()},
        )
        self.assertEqual(
            sum(validated.assessment_status_counts.values()),
            27,
        )
        self.assertEqual(
            sum(validated.prediction_eligibility_counts.values()),
            27,
        )
        self.assertEqual(
            validated.assessment_status_counts,
            {
                "PROVISIONAL": 12,
                "INSUFFICIENT_EVIDENCE": 14,
                "NOT_SUPPORTED": 1,
            },
        )
        self.assertEqual(
            validated.prediction_eligibility_counts,
            {"NOT_ELIGIBLE": 26, "NOT_SUPPORTED": 1},
        )
        self.assertFalse(
            any(item.assessment_eligible for item in validated.hazard_assessments)
        )
        self.assertFalse(
            any(
                item.prediction_eligibility.eligible
                or item.is_occurrence_probability
                for item in validated.hazard_assessments
            )
        )
        self.assertTrue(
            all(
                len(item.uncertainty_assessment.dimensions) == 6
                for item in validated.hazard_assessments
            )
        )
        self.assertTrue(
            all(
                item.uncertainty_assessment.overall.methodology.startswith(
                    "Descriptive, dimension-wise classifications only."
                )
                for item in validated.hazard_assessments
            )
        )
        self.assertTrue(
            any(item.missing_inputs for item in validated.hazard_assessments)
        )
        unsupported = next(
            item
            for item in validated.hazard_assessments
            if item.hazard_id == "HZ-ECO-004"
        )
        self.assertEqual(unsupported.assessment_status, "NOT_SUPPORTED")
        self.assertEqual(unsupported.prediction_eligibility.status, "NOT_SUPPORTED")
        self.assertEqual(
            {
                dimension.dimension: dimension.uncertainty_status
                for dimension in unsupported.uncertainty_assessment.dimensions
            }["relationships"],
            "NOT_SUPPORTED",
        )
        self.assertEqual(
            {
                dimension.dimension: dimension.uncertainty_status
                for dimension in unsupported.uncertainty_assessment.dimensions
            }["model"],
            "NOT_APPLICABLE",
        )
        self.assertEqual(
            len(unsupported.knowledge_base_relationship_references),
            0,
        )
        self.assertEqual(
            {item.stage for item in validated.hazard_assessments[0].stages},
            {
                "trail_and_hazard_identification",
                "environmental_and_terrain_retrieval",
                "social_evidence_retrieval",
                "reliability_assessment_retrieval",
                "knowledge_base_relationship_lookup",
                "rule_engine_evaluation",
                "adaptive_source_selection",
                "assessment_and_prediction_eligibility",
            },
        )

    def test_api_filters_hazard_and_rejects_invalid_identifiers(self):
        with patch(
            "services.component02.weather_service.get_trail_weather",
            return_value=self.weather,
        ):
            response = TestClient(app).get(
                "/api/v1/hazards/hybrid-assessments",
                params={
                    "trail_name": "Pidurangala",
                    "forecast_date": FORECAST_DATE.isoformat(),
                    "hazard_id": "HZ-WTH-001",
                    "assessment_timestamp": ASSESSMENT_TIMESTAMP.isoformat(),
                },
            )
        self.assertEqual(response.status_code, 200, response.text)
        validated = HybridAssessmentResponse.model_validate(response.json())
        self.assertEqual(len(validated.hazard_assessments), 1)
        self.assertEqual(validated.hazard_assessments[0].hazard_id, "HZ-WTH-001")

        invalid_hazard = TestClient(app).get(
            "/api/v1/hazards/hybrid-assessments",
            params={
                "trail_name": "Pidurangala",
                "forecast_date": FORECAST_DATE.isoformat(),
                "hazard_id": "HZ-INVALID",
            },
        )
        self.assertEqual(invalid_hazard.status_code, 422)

        invalid_trail = TestClient(app).get(
            "/api/v1/hazards/hybrid-assessments",
            params={
                "trail_name": "Unknown Trail",
                "forecast_date": FORECAST_DATE.isoformat(),
            },
        )
        self.assertEqual(invalid_trail.status_code, 422)
