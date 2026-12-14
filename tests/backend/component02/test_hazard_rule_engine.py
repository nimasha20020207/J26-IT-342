import copy
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch


REPO_ROOT = Path(__file__).resolve().parents[3]
BACKEND_ROOT = REPO_ROOT / "backend"
sys.path.insert(0, str(BACKEND_ROOT))

from schemas.component02.forecast import WeatherSummary
from schemas.component02.hazard_rule_engine import HazardRuleEngineResponse
from services.component02.hazard_rule_engine import (
    _assess_social_evidence,
    _evaluate_assessment,
    _feature_conflicts,
    _validate_feature_observations,
    assess_trail_hazards,
    build_rules,
    load_rule_config,
)
from services.component02.hazard_taxonomy import HAZARD_TAXONOMY
from services.component02.social_evidence_reliability import load_config as load_reliability_config
from services.component02.trail_hazard_knowledge_base import (
    NORMALIZED_EVIDENCE_FILE,
    RELIABILITY_FILE,
    build_knowledge_base,
)
from services.component02.trail_locations import TRAIL_TERRAIN


ASSESSMENT_TIMESTAMP = datetime(2026, 12, 14, 8, 0, tzinfo=timezone.utc)
FORECAST_DATE = date(2026, 12, 14)


class HazardRuleEngineTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.knowledge_base = build_knowledge_base()
        cls.config = load_rule_config()
        cls.reliability_config = load_reliability_config()
        cls.rules = build_rules(cls.knowledge_base, cls.config)
        cls.normalized_records = json.loads(
            NORMALIZED_EVIDENCE_FILE.read_text(encoding="utf-8")
        )["records"]
        cls.reliability_assessments = json.loads(
            RELIABILITY_FILE.read_text(encoding="utf-8")
        )["assessments"]
        cls.trail = next(
            trail for trail in cls.knowledge_base["trails"]
            if trail["trail_name"] == "Pidurangala"
        )

    def evaluate(self, observations):
        return _evaluate_assessment(
            trail_id=self.trail["trail_id"],
            trail_name=self.trail["trail_name"],
            forecast_date=FORECAST_DATE,
            assessment_timestamp=ASSESSMENT_TIMESTAMP,
            feature_observations=observations,
            rejected_feature_observations=[],
            rules=self.rules,
            knowledge_base=self.knowledge_base,
            normalized_records=self.normalized_records,
            reliability_assessments=self.reliability_assessments,
            reliability_config=self.reliability_config,
            social_evidence_policy=self.config["social_evidence_policy"],
            source_status={
                "normalized_evidence": True,
                "social_reliability": True,
            },
        )

    def test_rule_status_counts_keep_phase4_hypotheses_unvalidated(self):
        from collections import Counter

        counts = Counter(rule["rule_status"] for rule in self.rules)
        self.assertEqual(len(self.rules), 207)
        self.assertEqual(
            counts,
            {
                "PROVISIONAL": 18,
                "INSUFFICIENT_EVIDENCE": 189,
            },
        )
        self.assertNotIn("SUPPORTED", counts)
        self.assertNotIn("NOT_SUPPORTED", counts)
        self.assertEqual(
            self.knowledge_base["relationship_counts"]["authoritative_external_research"],
            0,
        )

    def test_supported_override_is_rejected_for_unvalidated_phase4_hypothesis(self):
        relationship = self.knowledge_base["relationships"][0]
        config = copy.deepcopy(self.config)
        config["supported_relationship_overrides"] = {
            relationship["relationship_id"]: {
                "status": "SUPPORTED",
                "evaluation_conditions": [
                    {
                        "condition": "available_feature_value_present",
                        "feature_id": relationship["target"]["entity_id"],
                    }
                ],
                "evidence_requirements": ["validated evidence"],
            }
        }
        with self.assertRaisesRegex(ValueError, "explicit validated evidence"):
            build_rules(self.knowledge_base, config)

    def test_explicit_validated_supported_override_is_traceable(self):
        relationship = self.knowledge_base["relationships"][0]
        feature_id = relationship["target"]["entity_id"]
        config = copy.deepcopy(self.config)
        config["supported_relationship_overrides"] = {
            relationship["relationship_id"]: {
                "status": "SUPPORTED",
                "evidence_basis": "authoritative_external_research",
                "validation_status": "validated",
                "evidence_references": [
                    {
                        "reference_type": "authoritative_external_research",
                        "reference_id": "unit-test-reference",
                    }
                ],
                "evaluation_conditions": [
                    {
                        "condition": "available_feature_value_present",
                        "feature_id": feature_id,
                    }
                ],
                "evidence_requirements": ["Unit test validates the support gate."],
            }
        }
        rule = next(
            item for item in build_rules(self.knowledge_base, config)
            if item["relationship_id"] == relationship["relationship_id"]
        )
        self.assertEqual(rule["rule_status"], "SUPPORTED")
        self.assertEqual(
            rule["evidence_references"][0]["reference_id"],
            "unit-test-reference",
        )

    def test_actual_available_terrain_value_evaluates_only_as_provisional_input(self):
        slope = TRAIL_TERRAIN["Pidurangala"]["slope_degrees"]
        result = self.evaluate(
            [
                {
                    "feature_id": "slope_degrees",
                    "value": slope,
                    "source": "trail_catalog",
                    "value_kind": "static_catalog",
                }
            ]
        )
        landslide = next(
            item for item in result["hazard_assessments"]
            if item["hazard_id"] == "HZ-TEN-002"
        )
        self.assertEqual(landslide["assessment_status"], "PROVISIONAL")
        self.assertTrue(landslide["evaluated_rule_ids"])
        self.assertEqual(
            landslide["rule_evaluations"][0]["evaluation_status"],
            "observation_available_no_hazard_inference",
        )
        self.assertFalse(landslide["is_occurrence_probability"])
        self.assertFalse(landslide["supporting_evidence_references"])

    def test_missing_weather_inputs_are_insufficient_and_reported(self):
        result = self.evaluate([])
        rainfall = next(
            item for item in result["hazard_assessments"]
            if item["hazard_id"] == "HZ-WTH-001"
        )
        self.assertEqual(rainfall["assessment_status"], "INSUFFICIENT_EVIDENCE")
        self.assertTrue(
            any(
                item["reason"] == "required_feature_value_missing"
                for item in rainfall["excluded_rules"]
            )
        )
        self.assertTrue(rainfall["missing_information"])

    def test_planned_unavailable_unknown_and_null_values_are_rejected(self):
        observations = [
            {"feature_id": "temperature_change", "value": 4.0},
            {"feature_id": "visibility_m", "value": 100.0},
            {"feature_id": "unknown_feature", "value": 1.0},
            {"feature_id": "wind_speed_kmh", "value": None},
        ]
        accepted, rejected = _validate_feature_observations(observations)
        self.assertEqual(accepted, [])
        self.assertEqual(
            {item["reason"] for item in rejected},
            {
                "feature_status_planned",
                "feature_status_unavailable",
                "feature_not_registered",
                "feature_value_missing",
            },
        )

    def test_conflicting_values_are_reported_without_source_precedence(self):
        observations = [
            {
                "feature_id": "slope_degrees",
                "value": 25.0,
                "source": "trail_catalog",
                "value_kind": "static_catalog",
            },
            {
                "feature_id": "slope_degrees",
                "value": 31.0,
                "source": "second_measurement",
                "value_kind": "reported_measurement",
            },
        ]
        conflicts = _feature_conflicts(observations)
        self.assertIn("slope_degrees", conflicts)
        self.assertEqual(
            conflicts["slope_degrees"]["resolution"],
            "unresolved_no_source_precedence",
        )
        result = self.evaluate(observations)
        landslide = next(
            item for item in result["hazard_assessments"]
            if item["hazard_id"] == "HZ-TEN-002"
        )
        self.assertTrue(landslide["conflicts"])
        self.assertTrue(
            any(
                item["reason"] == "conflicting_feature_values"
                for item in landslide["excluded_rules"]
            )
        )

    def test_phase3_reliability_is_consumed_but_unknown_incident_dates_are_excluded(self):
        lakegala_id = next(
            trail["trail_id"] for trail in self.knowledge_base["trails"]
            if trail["trail_name"] == "Lakegala"
        )
        links = _assess_social_evidence(
            hazard_id="HZ-TEN-002",
            trail_id=lakegala_id,
            evidence_links=self.knowledge_base["evidence_links"],
            records_by_id={str(item["record_id"]): item for item in self.normalized_records},
            assessments_by_key={
                (str(item["record_id"]), str(item["hazard_id"])): item
                for item in self.reliability_assessments
            },
            as_of=date(2026, 12, 14),
            reliability_config=self.reliability_config,
            policy=self.config["social_evidence_policy"],
            reliability_metadata=[],
        )
        self.assertFalse(links["supporting"])
        self.assertFalse(links["candidates"])
        self.assertTrue(
            any(
                item["reason"] == "incident_temporal_relevance_unavailable"
                for item in links["excluded"]
            )
        )
        self.assertTrue(links["reliability_metadata"])
        self.assertFalse(
            any(item["reliability_assessment"]["is_hazard_risk_or_probability"]
                for item in links["reliability_metadata"])
        )

    def test_duplicate_social_evidence_is_never_used_as_independent_support(self):
        hanthana_id = next(
            trail["trail_id"] for trail in self.knowledge_base["trails"]
            if trail["trail_name"] == "Hanthana"
        )
        links = _assess_social_evidence(
            hazard_id="HZ-TEN-002",
            trail_id=hanthana_id,
            evidence_links=self.knowledge_base["evidence_links"],
            records_by_id={str(item["record_id"]): item for item in self.normalized_records},
            assessments_by_key={
                (str(item["record_id"]), str(item["hazard_id"])): item
                for item in self.reliability_assessments
            },
            as_of=date(2026, 12, 14),
            reliability_config=self.reliability_config,
            policy=self.config["social_evidence_policy"],
            reliability_metadata=[],
        )
        self.assertTrue(
            any(item["reason"] == "duplicate_evidence_excluded" for item in links["excluded"])
        )
        self.assertFalse(
            any(
                item["reliability_assessment"]["corroboration_status"]
                == "duplicate_or_repeated"
                for item in links["supporting"]
            )
        )

    def test_geographic_relevance_requires_exact_catalog_trail_mapping(self):
        lakegala_id = next(
            trail["trail_id"] for trail in self.knowledge_base["trails"]
            if trail["trail_name"] == "Lakegala"
        )
        links = _assess_social_evidence(
            hazard_id="HZ-TEN-002",
            trail_id=self.trail["trail_id"],
            evidence_links=self.knowledge_base["evidence_links"],
            records_by_id={str(item["record_id"]): item for item in self.normalized_records},
            assessments_by_key={
                (str(item["record_id"]), str(item["hazard_id"])): item
                for item in self.reliability_assessments
            },
            as_of=date(2026, 12, 14),
            reliability_config=self.reliability_config,
            policy=self.config["social_evidence_policy"],
            reliability_metadata=[],
        )
        self.assertTrue(
            any(
                item["reason"] == "evidence_not_exactly_mapped_to_requested_trail"
                for item in links["excluded"]
            )
        )
        self.assertNotEqual(lakegala_id, self.trail["trail_id"])
        self.assertFalse(links["supporting"])
        self.assertFalse(links["candidates"])

    def test_ecological_states_are_preserved_and_weather_never_evaluates_presence(self):
        result = self.evaluate(
            [
                {
                    "feature_id": "temperature_c",
                    "value": 31.0,
                    "source": "weather_service",
                    "value_kind": "forecast",
                }
            ]
        )
        by_hazard = {item["hazard_id"]: item for item in result["hazard_assessments"]}
        self.assertEqual(by_hazard["HZ-ECO-004"]["assessment_status"], "NOT_SUPPORTED")
        self.assertEqual(by_hazard["HZ-ECO-003"]["assessment_status"], "INSUFFICIENT_EVIDENCE")
        self.assertFalse(by_hazard["HZ-ECO-003"]["evaluated_rule_ids"])
        self.assertFalse(by_hazard["HZ-ECO-003"]["supporting_feature_observations"])

    def test_evaluation_is_reproducible_with_fixed_inputs_and_timestamp(self):
        observation = [
            {
                "feature_id": "slope_degrees",
                "value": TRAIL_TERRAIN["Pidurangala"]["slope_degrees"],
                "source": "trail_catalog",
                "value_kind": "static_catalog",
            }
        ]
        self.assertEqual(self.evaluate(observation), self.evaluate(observation))

    def test_existing_weather_and_terrain_services_supply_a_typed_response(self):
        weather = WeatherSummary(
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
        with patch(
            "services.component02.weather_service.get_trail_weather",
            return_value=weather,
        ):
            result = assess_trail_hazards(
                "Pidurangala",
                FORECAST_DATE,
                assessment_timestamp=ASSESSMENT_TIMESTAMP,
            )
        validated = HazardRuleEngineResponse.model_validate(result)
        self.assertEqual(validated.schema_version, "phase5-1.0")
        self.assertEqual(len(validated.hazard_assessments), 27)
        self.assertEqual(validated.data_sources["weather_value_kind"], "forecast")
        self.assertEqual(
            validated.rule_counts_by_status["PROVISIONAL"],
            18,
        )

