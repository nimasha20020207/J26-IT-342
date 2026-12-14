import sys
from pathlib import Path
from unittest import TestCase


REPO_ROOT = Path(__file__).resolve().parents[3]
BACKEND_ROOT = REPO_ROOT / "backend"
sys.path.insert(0, str(BACKEND_ROOT))

from services.component02.hazard_taxonomy import HAZARD_TAXONOMY


class HazardTaxonomyTests(TestCase):
    def test_registry_contains_requested_categories(self):
        names = set(HAZARD_TAXONOMY.names())

        required = {
            "Heavy rainfall",
            "Strong winds",
            "Dense fog or poor visibility",
            "Thunderstorms and lightning",
            "Heat exposure and dehydration risk",
            "Slippery or muddy trails",
            "Landslides",
            "Rockfalls",
            "Flash floods and stream overflow",
            "Unstable ground",
            "Trail erosion",
            "River-crossing hazards",
            "High leech activity",
            "Wildlife encounters",
            "Leopard sightings",
            "Sloth bear encounters",
            "Wild boar encounters",
            "Elephant encounters",
            "Monkey sightings",
            "Snake encounters",
            "Wasps and other stinging insects",
            "Tick and mosquito activity",
            "Toxic or irritating plants",
            "Trail obstructions",
            "Fallen trees and branches",
            "Damaged trail infrastructure",
            "Maintenance-related hazards",
        }

        self.assertEqual(required - names, set())

    def test_all_entries_have_required_metadata(self):
        for entry in HAZARD_TAXONOMY.all():
            self.assertTrue(entry.hazard_id)
            self.assertTrue(entry.name)
            self.assertTrue(entry.description)
            self.assertTrue(entry.hazard_group)
            self.assertTrue(entry.relevant_input_sources)
            self.assertTrue(entry.assessment_methodology)
            self.assertIn(entry.weather_dependency, {"required", "conditional", "indirect", "none"})

    def test_lookup_is_case_insensitive(self):
        entry = HAZARD_TAXONOMY.get_by_name("landslides")
        self.assertIsNotNone(entry)
        self.assertEqual(entry.hazard_id, "HZ-TEN-002")

    def test_every_category_has_unique_stable_id_and_prefix(self):
        entries = HAZARD_TAXONOMY.all()
        ids = [entry.hazard_id for entry in entries]

        self.assertEqual(len(entries), 27)
        self.assertEqual(len(set(ids)), 27)
        prefix_counts = {
            "HZ-WTH-": 0,
            "HZ-TEN-": 0,
            "HZ-ECO-": 0,
            "HZ-OPS-": 0,
        }
        for entry in entries:
            matching = [prefix for prefix in prefix_counts if entry.hazard_id.startswith(prefix)]
            self.assertEqual(len(matching), 1)
            prefix_counts[matching[0]] += 1

        self.assertEqual(prefix_counts["HZ-WTH-"], 5)
        self.assertEqual(prefix_counts["HZ-TEN-"], 7)
        self.assertEqual(prefix_counts["HZ-ECO-"], 11)
        self.assertEqual(prefix_counts["HZ-OPS-"], 4)

    def test_source_registry_is_consistent(self):
        valid_sources = set(HAZARD_TAXONOMY.source_registry["sources"])
        for entry in HAZARD_TAXONOMY.all():
            for source in entry.relevant_input_sources:
                self.assertIn(source, valid_sources)

        aliases = HAZARD_TAXONOMY.source_registry["aliases"]
        for alias, canonical in aliases.items():
            self.assertIsInstance(alias, str)
            self.assertIn(canonical, valid_sources)

    def test_feature_registry_covers_every_taxonomy_feature(self):
        registry = HAZARD_TAXONOMY.feature_registry["features"]
        audit = HAZARD_TAXONOMY.feature_audit()

        self.assertEqual(set(audit), {"AVAILABLE", "PLANNED", "UNAVAILABLE"})
        for entry in HAZARD_TAXONOMY.all():
            for feature in (
                *entry.environmental_features,
                *entry.terrain_features,
                *entry.ecological_features,
            ):
                self.assertIn(feature, registry)
                self.assertIn(
                    registry[feature]["status"],
                    {"AVAILABLE", "PLANNED", "UNAVAILABLE"},
                )

    def test_weather_dependency_definitions_are_valid_and_ecological_weather_is_disabled(self):
        allowed = {"required", "conditional", "indirect", "none"}
        for entry in HAZARD_TAXONOMY.all():
            self.assertIn(entry.weather_dependency, allowed)
            if entry.hazard_group == "ecological_biological":
                self.assertNotEqual(entry.weather_dependency, "indirect")
                self.assertNotEqual(entry.weather_dependency, "required")

    def test_missing_and_unavailable_features_are_reported_without_values(self):
        result = HAZARD_TAXONOMY.missing_features(
            "HZ-WTH-001",
            provided_features={"precipitation_sum_mm"},
        )
        self.assertIn("rainfall_24h_mm", result["missing"])
        self.assertTrue(result["unavailable"] or result["missing"])

    def test_sloth_bear_is_not_supported_in_sri_lanka(self):
        result = HAZARD_TAXONOMY.ecological_assessment_status(
            "HZ-ECO-004",
            trail_name="Any Sri Lankan trail",
            evidence_context={
                "trail_evidence_verified": True,
                "confirmed_species_sighting": True,
                "event_type": "sighting",
            },
        )
        self.assertEqual(result["status"], "NOT_SUPPORTED")

    def test_species_sighting_without_trail_verification_returns_insufficient_evidence(self):
        result = HAZARD_TAXONOMY.ecological_assessment_status(
            "HZ-ECO-003",
            trail_name="Pidurangala",
            evidence_context={
                "trail_evidence_verified": False,
                "confirmed_species_sighting": True,
                "event_type": "sighting",
            },
        )
        self.assertEqual(result["status"], "INSUFFICIENT_EVIDENCE")

    def test_verified_sighting_is_not_converted_to_attack_or_attack_probability(self):
        result = HAZARD_TAXONOMY.ecological_assessment_status(
            "HZ-ECO-003",
            trail_name="Verified habitat trail",
            evidence_context={
                "trail_evidence_verified": True,
                "confirmed_species_sighting": True,
                "event_type": "attack",
            },
        )
        self.assertEqual(result["status"], "INSUFFICIENT_EVIDENCE")
        self.assertIn("attack/aggression", result["reason"].lower())

    def test_verified_ecological_sighting_is_explicitly_labeled_as_sighting_evidence(self):
        result = HAZARD_TAXONOMY.ecological_assessment_status(
            "HZ-ECO-003",
            trail_name="Verified habitat trail",
            evidence_context={
                "trail_evidence_verified": True,
                "confirmed_species_sighting": True,
                "event_type": "sighting",
            },
        )
        self.assertEqual(result["status"], "SIGHTING_EVIDENCE")
        self.assertIn("not an attack", result["reason"])
