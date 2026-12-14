import copy
import sys
from datetime import date
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient


REPO_ROOT = Path(__file__).resolve().parents[3]
BACKEND_ROOT = REPO_ROOT / "backend"
sys.path.insert(0, str(BACKEND_ROOT))

from main import app
from schemas.component02.forecast import WeatherSummary
from schemas.component02.adaptive_fusion import AdaptiveFusionResponse
from services.component02.adaptive_fusion import (
    build_fusion_registry,
    fuse_rule_assessments,
    load_fusion_config,
)
from services.component02.hazard_taxonomy import HAZARD_TAXONOMY


FORECAST_DATE = date(2026, 12, 14)


def _empty_rule_result():
    ecological_registry = HAZARD_TAXONOMY.ecological_evidence["hazards"]
    return {
        "schema_version": "phase5-1.0",
        "trail_id": "TRL-pidurangala",
        "trail_name": "Pidurangala",
        "assessment_timestamp": "2026-12-14T08:00:00+00:00",
        "forecast_date": FORECAST_DATE.isoformat(),
        "data_sources": {
            "normalized_evidence": True,
            "social_reliability": True,
            "weather_value_kind": "forecast",
            "terrain_value_kind": "static_catalog",
        },
        "hazard_assessments": [
            {
                "trail_id": "TRL-pidurangala",
                "trail_name": "Pidurangala",
                "hazard_id": entry.hazard_id,
                "assessment_timestamp": "2026-12-14T08:00:00+00:00",
                "forecast_date": FORECAST_DATE.isoformat(),
                "assessment_status": ecological_registry.get(
                    entry.hazard_id, {}
                ).get("assessment_status", "INSUFFICIENT_EVIDENCE"),
                "supporting_feature_observations": [],
                "supporting_evidence_references": [],
                "candidate_evidence_references": [],
                "excluded_evidence": [],
                "reliability_metadata": [],
                "rule_evaluations": [],
                "excluded_rules": [],
                "conflicts": [],
            }
            for entry in HAZARD_TAXONOMY.all()
        ],
    }


def _hazard(result, hazard_id):
    return next(
        item
        for item in result["hazard_assessments"]
        if item["hazard_id"] == hazard_id
    )


class AdaptiveFusionTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = load_fusion_config()
        cls.registry = build_fusion_registry(cls.config)

    def test_all_taxonomy_categories_have_valid_category_specific_strategies(self):
        taxonomy_ids = {entry.hazard_id for entry in HAZARD_TAXONOMY.all()}
        configured_ids = {entry["hazard_id"] for entry in self.registry}
        source_registry = HAZARD_TAXONOMY.source_registry["sources"]
        feature_registry = HAZARD_TAXONOMY.feature_registry["features"]
        self.assertEqual(len(self.registry), 27)
        self.assertEqual(configured_ids, taxonomy_ids)
        counts = {}
        for entry in self.registry:
            strategy = entry["configured_fusion_strategy"]
            counts[strategy] = counts.get(strategy, 0) + 1
            eligible = {item["source_id"] for item in entry["registered_sources"]}
            self.assertTrue(set(entry["required_sources"]) <= eligible)
            self.assertTrue(
                all(item["implemented"] for item in entry["eligible_sources"])
            )
            self.assertTrue(
                all(not item["implemented"] for item in entry["unavailable_sources"])
            )
            self.assertTrue(
                all(
                    item["source_id"] in source_registry
                    for item in entry["feature_dependencies"]
                )
            )
            self.assertTrue(
                all(
                    item["availability_status"]
                    == feature_registry[item["feature_id"]]["status"]
                    for item in entry["feature_dependencies"]
                )
            )
            if entry["hazard_group"] == "ecological_biological":
                self.assertNotIn(
                    "weather",
                    {item["source_id"] for item in entry["eligible_sources"]},
                )
                self.assertNotIn(
                    "terrain",
                    {item["source_id"] for item in entry["eligible_sources"]},
                )
        self.assertEqual(
            counts,
            {
                "environmental_only": 5,
                "terrain_environment": 7,
                "social_only": 14,
                "environmental_social": 1,
            },
        )
        rainfall = next(
            item for item in self.registry if item["hazard_id"] == "HZ-WTH-001"
        )
        self.assertEqual(
            [item["source_id"] for item in rainfall["eligible_sources"]],
            ["weather"],
        )
        self.assertTrue(
            any(
                item["source_id"] == "hiking_reviews"
                for item in rainfall["excluded_strategy_sources"]
            )
        )

    def test_configuration_rejects_unknown_hazards_and_unvalidated_weights(self):
        config = copy.deepcopy(self.config)
        config["hazards"]["HZ-WTH-001"]["strategy"] = "unknown"
        with self.assertRaisesRegex(ValueError, "unknown fusion strategy"):
            build_fusion_registry(config)

        invalid = copy.deepcopy(self.config)
        invalid["evidence_policy"]["minimum_reliability_score"] = 0.8
        with self.assertRaisesRegex(ValueError, "threshold"):
            from services.component02.adaptive_fusion import _validate_config
            _validate_config(invalid)

    def test_available_features_select_only_relevant_sources_and_report_missing_fields(self):
        result = _empty_rule_result()
        fog = _hazard(result, "HZ-WTH-003")
        fog["assessment_status"] = "PROVISIONAL"
        fog["supporting_feature_observations"] = [
            {
                "feature_id": "relative_humidity_pct",
                "observations": [
                    {
                        "feature_id": "relative_humidity_pct",
                        "value": 78,
                        "source": "weather_service",
                        "value_kind": "forecast",
                    }
                ],
            },
            {
                "feature_id": "visibility_m",
                "observations": [
                    {
                        "feature_id": "visibility_m",
                        "value": 250,
                        "source": "weather_service",
                        "value_kind": "forecast",
                    }
                ],
            },
        ]
        fused = fuse_rule_assessments(result, self.config)
        assessment = _hazard(fused, "HZ-WTH-003")
        self.assertEqual(assessment["selected_evidence_sources"], ["weather"])
        self.assertIn(
            "relative_humidity_pct",
            {item["feature_id"] for item in assessment["available_features"]},
        )
        visibility = next(
            item
            for item in assessment["missing_features"]
            if item["feature_id"] == "visibility_m"
        )
        self.assertEqual(visibility["availability_status"], "UNAVAILABLE")
        self.assertFalse(assessment["assessment_eligible"])
        self.assertFalse(assessment["is_occurrence_probability"])

    def test_planned_feature_remains_inactive_and_missing_terrain_blocks_hybrid_strategy(self):
        result = _empty_rule_result()
        slippery = _hazard(result, "HZ-TEN-001")
        slippery["assessment_status"] = "PROVISIONAL"
        slippery["supporting_feature_observations"] = [
            {
                "feature_id": "rainfall_3h_mm",
                "observations": [
                    {
                        "feature_id": "rainfall_3h_mm",
                        "value": 3.0,
                        "source": "weather_service",
                        "value_kind": "forecast",
                    }
                ],
            }
        ]
        fused = fuse_rule_assessments(result, self.config)
        assessment = _hazard(fused, "HZ-TEN-001")
        surface = next(
            item
            for item in assessment["missing_features"]
            if item["feature_id"] == "surface_type"
        )
        self.assertEqual(surface["availability_status"], "PLANNED")
        self.assertEqual(surface["observations"], [])
        self.assertEqual(
            assessment["selected_fusion_strategy"],
            "evidence_insufficient",
        )
        self.assertTrue(
            any("terrain" in reason for reason in assessment["eligibility_reasons"])
        )

    def test_social_evidence_requires_verified_exact_trail_temporal_and_scored_reliability(self):
        result = _empty_rule_result()
        operational = _hazard(result, "HZ-OPS-003")
        operational["assessment_status"] = "SUPPORTED"
        operational["supporting_evidence_references"] = [
            {
                "record_id": "test-record-1",
                "source_type": "hiking_sources",
                "incident_date": "2026-12-12",
                "incident_precision": "date_only",
                "evidence_status": "verified_incident",
                "verified_incident": True,
                "temporal_relevance": {"score": 0.8, "status": "date_only"},
                "reliability_assessment": {
                    "status": "scored",
                    "score": 0.7,
                    "dimension_statuses": {
                        "geographic_relevance": "exact_trail",
                        "temporal_relevance": "date_only",
                    },
                    "corroboration_status": "uncertain",
                },
            }
        ]
        fused = fuse_rule_assessments(result, self.config)
        assessment = _hazard(fused, "HZ-OPS-003")
        self.assertEqual(assessment["selected_evidence_sources"], ["hiking_reviews"])
        self.assertEqual(assessment["selected_fusion_strategy"], "social_only")
        self.assertTrue(assessment["assessment_eligible"])
        contribution = assessment["source_contributions"][0]
        self.assertEqual(contribution["verified_record_count"], 1)
        self.assertEqual(contribution["independently_corroborated_record_count"], 0)
        self.assertIsNone(contribution["numeric_weight"])

    def test_unverified_candidates_and_duplicate_record_ids_are_not_double_counted(self):
        result = _empty_rule_result()
        operational = _hazard(result, "HZ-OPS-003")
        operational["assessment_status"] = "SUPPORTED"
        evidence = {
            "record_id": "same-record",
            "source_type": "hiking_reviews",
            "incident_date": "2026-12-12",
            "verified_incident": True,
            "temporal_relevance": {"score": 0.8},
            "reliability_assessment": {
                "status": "scored",
                "dimension_statuses": {"geographic_relevance": "exact_trail"},
                "corroboration_status": "uncertain",
            },
        }
        operational["supporting_evidence_references"] = [
            evidence,
            dict(evidence),
        ]
        operational["candidate_evidence_references"] = [
            {
                "record_id": "mention-only",
                "source_type": "news_articles",
                "publication_date": "2026-12-14",
            }
        ]
        fused = fuse_rule_assessments(result, self.config)
        assessment = _hazard(fused, "HZ-OPS-003")
        contribution = assessment["source_contributions"][0]
        self.assertEqual(contribution["verified_record_count"], 1)
        self.assertTrue(
            any(
                item.get("reason") == "duplicate_record_id_excluded"
                for item in assessment["excluded_evidence"]
            )
        )
        self.assertTrue(
            any(
                item.get("reason") == "unverified_candidate_not_counted_as_incident"
                for item in assessment["excluded_evidence"]
            )
        )
        self.assertNotIn(
            "news_articles",
            assessment["selected_evidence_sources"],
        )

    def test_publication_date_only_evidence_does_not_pass_incident_temporal_gate(self):
        result = _empty_rule_result()
        operational = _hazard(result, "HZ-OPS-003")
        operational["supporting_evidence_references"] = [
            {
                "record_id": "publication-only",
                "source_type": "news_articles",
                "publication_date": "2026-12-14",
                "incident_date": None,
                "verified_incident": True,
                "temporal_relevance": {"score": None, "status": "unknown"},
                "reliability_assessment": {
                    "status": "scored",
                    "dimension_statuses": {"geographic_relevance": "exact_trail"},
                },
            },
            {
                "record_id": "unscored-incident",
                "source_type": "news_articles",
                "incident_date": "2026-12-12",
                "verified_incident": True,
                "temporal_relevance": {"score": 0.8},
                "reliability_assessment": {
                    "status": "insufficient_evidence",
                    "dimension_statuses": {"geographic_relevance": "exact_trail"},
                },
            },
        ]
        assessment = _hazard(
            fuse_rule_assessments(result, self.config),
            "HZ-OPS-003",
        )
        self.assertEqual(assessment["selected_evidence_sources"], [])
        self.assertTrue(
            any(
                item["reason"]
                == "incident_date_missing_publication_date_not_substituted"
                for item in assessment["excluded_evidence"]
            )
        )
        self.assertTrue(
            any(
                item["reason"] == "reliability_assessment_not_scored"
                for item in assessment["excluded_evidence"]
            )
        )

    def test_correlated_feature_values_are_not_summed_or_counted_as_repeated_features(self):
        result = _empty_rule_result()
        winds = _hazard(result, "HZ-WTH-002")
        winds["assessment_status"] = "PROVISIONAL"
        winds["supporting_feature_observations"] = [
            {
                "feature_id": "wind_speed_kmh",
                "observations": [
                    {
                        "feature_id": "wind_speed_kmh",
                        "value": 20.0,
                        "source": "weather_service",
                        "value_kind": "forecast",
                    },
                    {
                        "feature_id": "wind_speed_kmh",
                        "value": 20.0,
                        "source": "weather_service",
                        "value_kind": "forecast",
                    },
                ],
            },
            {
                "feature_id": "wind_gust_kmh",
                "observations": [
                    {
                        "feature_id": "wind_gust_kmh",
                        "value": 32.0,
                        "source": "weather_service",
                        "value_kind": "forecast",
                    }
                ],
            },
        ]
        fused = fuse_rule_assessments(result, self.config)
        contribution = _hazard(fused, "HZ-WTH-002")["source_contributions"][0]
        self.assertEqual(contribution["feature_count"], 2)
        self.assertEqual(
            contribution["feature_ids"],
            ["wind_gust_kmh", "wind_speed_kmh"],
        )
        self.assertIsNone(contribution["numeric_weight"])

    def test_conflicts_block_eligibility_without_resolving_sources(self):
        result = _empty_rule_result()
        rainfall = _hazard(result, "HZ-WTH-001")
        rainfall["assessment_status"] = "SUPPORTED"
        rainfall["conflicts"] = [
            {
                "feature_id": "precipitation_sum_mm",
                "resolution": "unresolved_no_source_precedence",
            }
        ]
        rainfall["supporting_feature_observations"] = [
            {
                "feature_id": "precipitation_sum_mm",
                "observations": [
                    {
                        "feature_id": "precipitation_sum_mm",
                        "value": 10.0,
                        "source": "weather_service",
                        "value_kind": "forecast",
                    }
                ],
            }
        ]
        assessment = _hazard(fuse_rule_assessments(result, self.config), "HZ-WTH-001")
        self.assertFalse(assessment["assessment_eligible"])
        self.assertEqual(assessment["selected_fusion_strategy"], "evidence_insufficient")
        conflicting_feature = next(
            item
            for item in assessment["missing_features"]
            if item["feature_id"] == "precipitation_sum_mm"
        )
        self.assertEqual(
            conflicting_feature["reason"],
            "conflicting_feature_values",
        )
        self.assertEqual(
            assessment["conflicts"][0]["resolution"],
            "unresolved_no_source_precedence",
        )

    def test_ecological_weather_and_terrain_inputs_are_excluded_and_status_preserved(self):
        result = _empty_rule_result()
        snakes = _hazard(result, "HZ-ECO-008")
        snakes["supporting_feature_observations"] = [
            {
                "feature_id": "temperature_c",
                "observations": [
                    {
                        "feature_id": "temperature_c",
                        "value": 30,
                        "source": "weather_service",
                        "value_kind": "forecast",
                    }
                ],
            }
        ]
        sloth_bear = _hazard(result, "HZ-ECO-004")
        sloth_bear["supporting_evidence_references"] = [
            {
                "record_id": "unsupported-wildlife-record",
                "source_type": "hiking_reviews",
                "verified_incident": True,
                "incident_date": "2026-12-12",
                "temporal_relevance": {"score": 0.8},
                "reliability_assessment": {
                    "status": "scored",
                    "dimension_statuses": {"geographic_relevance": "exact_trail"},
                    "corroboration_status": "independent",
                },
            }
        ]
        fused = fuse_rule_assessments(result, self.config)
        assessment = _hazard(fused, "HZ-ECO-008")
        self.assertEqual(assessment["assessment_status"], "INSUFFICIENT_EVIDENCE")
        self.assertEqual(assessment["selected_evidence_sources"], [])
        self.assertFalse(assessment["assessment_eligible"])
        self.assertIn(
            "excluded_by_ecological_safeguard",
            {item["reason"] for item in assessment["missing_features"]},
        )

        unsupported = _hazard(fused, "HZ-ECO-004")
        self.assertEqual(unsupported["assessment_status"], "NOT_SUPPORTED")
        self.assertFalse(unsupported["assessment_eligible"])
        self.assertEqual(unsupported["selected_evidence_sources"], [])
        self.assertIn(
            "ecological_category_not_supported",
            unsupported["eligibility_reasons"],
        )

    def test_fusion_is_reproducible_and_duplicate_hazard_results_are_rejected(self):
        result = _empty_rule_result()
        first = fuse_rule_assessments(result, self.config)
        second = fuse_rule_assessments(result, self.config)
        self.assertEqual(first, second)
        broken = copy.deepcopy(result)
        broken["hazard_assessments"].append(
            copy.deepcopy(broken["hazard_assessments"][0])
        )
        with self.assertRaisesRegex(ValueError, "exactly the configured taxonomy hazards"):
            fuse_rule_assessments(broken, self.config)

    def test_read_only_api_returns_typed_phase6_result_with_mocked_weather(self):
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
            response = TestClient(app).get(
                "/api/v1/hazards/adaptive-fusion",
                params={
                    "trail_name": "Pidurangala",
                    "forecast_date": FORECAST_DATE.isoformat(),
                },
            )
        self.assertEqual(response.status_code, 200, response.text)
        validated = AdaptiveFusionResponse.model_validate(response.json())
        self.assertEqual(validated.schema_version, "phase6-1.0")
        self.assertEqual(len(validated.hazard_assessments), 27)
        self.assertEqual(
            validated.configured_strategy_counts["environmental_only"],
            5,
        )
        self.assertFalse(
            any(item.assessment_eligible for item in validated.hazard_assessments)
        )
