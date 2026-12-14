import sys
import tempfile
from pathlib import Path
from unittest import TestCase


REPO_ROOT = Path(__file__).resolve().parents[3]
BACKEND_ROOT = REPO_ROOT / "backend"
sys.path.insert(0, str(BACKEND_ROOT))

from api.component02.forecasts import get_hazard_knowledge_base
from services.component02.hazard_taxonomy import HAZARD_TAXONOMY
from services.component02.trail_hazard_knowledge_base import build_knowledge_base
from services.component02.trail_locations import TRAIL_COORDINATES


class TrailHazardKnowledgeBaseTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.knowledge_base = build_knowledge_base()
        cls.taxonomy_ids = {entry.hazard_id for entry in HAZARD_TAXONOMY.all()}
        cls.feature_ids = set(HAZARD_TAXONOMY.feature_registry["features"])

    def test_all_27_taxonomy_categories_are_entities_with_registered_sources(self):
        hazards = self.knowledge_base["hazards"]
        self.assertEqual(len(hazards), 27)
        self.assertEqual({hazard["hazard_id"] for hazard in hazards}, self.taxonomy_ids)
        registered_sources = set(self.knowledge_base["source_registry"])
        for hazard in hazards:
            self.assertTrue(hazard["registered_source_types"])
            self.assertTrue(set(hazard["registered_source_types"]) <= registered_sources)
            self.assertEqual(hazard["required_features"], [])
            self.assertEqual(hazard["optional_features"], [])

    def test_trails_reuse_the_15_catalog_records_without_invented_values(self):
        trails = self.knowledge_base["trails"]
        self.assertEqual(len(trails), 15)
        self.assertEqual({trail["trail_name"] for trail in trails}, set(TRAIL_COORDINATES))
        ids = [trail["trail_id"] for trail in trails]
        self.assertEqual(len(ids), len(set(ids)))
        for trail in trails:
            values = trail["feature_values"]
            self.assertEqual(
                (values["latitude"], values["longitude"]),
                TRAIL_COORDINATES[trail["trail_name"]],
            )
            self.assertNotIn("aspect_degrees", values)
            for feature in values:
                self.assertEqual(
                    self.knowledge_base["feature_registry"][feature]["status"],
                    "AVAILABLE",
                )
            self.assertEqual(trail["environmental_characteristics"]["values"], {})
            self.assertTrue(
                trail["data_availability"]["planned_and_unavailable_features_have_no_values"]
            )

    def test_feature_relationship_ids_endpoints_and_evidence_references_are_valid(self):
        relationships = self.knowledge_base["relationships"]
        ids = [relationship["relationship_id"] for relationship in relationships]
        self.assertEqual(len(ids), len(set(ids)))
        for relationship in relationships:
            self.assertIn(relationship["source"]["entity_id"], self.taxonomy_ids)
            self.assertEqual(relationship["target"]["entity_type"], "feature")
            self.assertIn(relationship["target"]["entity_id"], self.feature_ids)
            self.assertTrue(relationship["evidence_references"])
            self.assertEqual(relationship["evidence_basis"], "hypothesis_requiring_validation")
            self.assertIsNone(relationship["confidence"])
            self.assertIsNone(relationship["evidence_strength"])

    def test_relationship_evidence_status_counts_do_not_overstate_support(self):
        counts = self.knowledge_base["relationship_counts"]
        self.assertEqual(counts["authoritative_external_research"], 0)
        self.assertEqual(counts["local_historical_evidence"], 0)
        self.assertEqual(counts["observed_trail_evidence"], 0)
        self.assertEqual(
            counts["hypothesis_requiring_validation"],
            counts["emitted_relationship_count"],
        )
        self.assertEqual(counts["unsupported_relationships_excluded"], 7)

    def test_evidence_links_preserve_phase3_uncertainty_dimension_metadata(self):
        assessed_link = next(
            item
            for item in self.knowledge_base["evidence_links"]
            if item["reliability_assessment"] is not None
        )
        reliability = assessed_link["reliability_assessment"]
        self.assertIn("dimension_statuses", reliability)
        self.assertIn("dimension_explanations", reliability)
        self.assertIn(
            "nlp_extraction_confidence",
            reliability["dimension_statuses"],
        )

    def test_planned_unavailable_and_ecological_relationships_are_inactive(self):
        for relationship in self.knowledge_base["relationships"]:
            feature_status = relationship["feature_availability_status"]
            activation_status = relationship["activation_status"]
            if feature_status == "PLANNED":
                self.assertEqual(activation_status, "inactive_planned_feature")
            elif feature_status == "UNAVAILABLE":
                self.assertEqual(activation_status, "inactive_unavailable_feature")
            hazard = next(
                item for item in self.knowledge_base["hazards"]
                if item["hazard_id"] == relationship["source"]["entity_id"]
            )
            if hazard["category"] == "ecological_biological":
                self.assertEqual(
                    relationship["ecological_gate"],
                    "blocked_ecological_evidence",
                )

    def test_unsupported_sloth_bear_hazard_has_no_emitted_relationships(self):
        hazard = next(
            item for item in self.knowledge_base["hazards"]
            if item["hazard_id"] == "HZ-ECO-004"
        )
        self.assertEqual(hazard["assessment_support_status"], "NOT_SUPPORTED")
        self.assertFalse(
            any(
                relationship["source"]["entity_id"] == "HZ-ECO-004"
                for relationship in self.knowledge_base["relationships"]
            )
        )

    def test_evidence_links_keep_mentions_unverified_and_reliability_separate(self):
        links = self.knowledge_base["evidence_links"]
        self.assertEqual(len(links), 1008)
        self.assertTrue(all(not link["verified_incident"] for link in links))
        self.assertTrue(
            all(
                link["validation_status"] == "unverified_evidence_record"
                and link["confidence"] is None
                for link in links
            )
        )
        for link in links:
            self.assertFalse(link["date_substitution_used"])
            self.assertIn("publication_date", link)
            self.assertIn("incident_date", link)
            assessment = link["reliability_assessment"]
            if assessment is not None:
                self.assertFalse(assessment["is_hazard_risk_or_probability"])
                self.assertIn("score", assessment)
            self.assertIn(link["source"]["entity_id"], self.taxonomy_ids)

    def test_endpoint_exposes_read_only_knowledge_base_without_forecast_changes(self):
        response = get_hazard_knowledge_base()
        self.assertEqual(response["schema_version"], "phase4-1.0")
        self.assertEqual(len(response["hazards"]), 27)
        self.assertEqual(len(response["trails"]), 15)

    def test_missing_sidecars_are_reported_without_fabricated_evidence(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            missing = Path(temporary_directory) / "not-generated.json"
            knowledge_base = build_knowledge_base(
                normalized_evidence_path=missing,
                reliability_path=missing,
            )
        self.assertEqual(knowledge_base["evidence_links"], [])
        self.assertEqual(
            knowledge_base["data_sources"]["normalized_evidence"]["status"],
            "not_generated",
        )
        self.assertEqual(
            knowledge_base["data_sources"]["social_reliability"]["status"],
            "not_generated",
        )

