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
