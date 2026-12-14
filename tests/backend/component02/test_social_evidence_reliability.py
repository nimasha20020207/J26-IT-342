import copy
import sys
from datetime import date, timedelta
from pathlib import Path
from unittest import TestCase


REPO_ROOT = Path(__file__).resolve().parents[3]
BACKEND_ROOT = REPO_ROOT / "backend"
sys.path.insert(0, str(BACKEND_ROOT))

from services.component02.social_evidence_reliability import (
    assess_records,
    classify_specificity,
    corroboration_assessments,
    geographic_relevance,
    load_config,
    temporal_relevance,
)


AS_OF = date(2026, 12, 14)


def record(
    record_id="facebook:1",
    hazard_ids=None,
    **overrides,
):
    value = {
        "record_id": record_id,
        "source_type": "social_media_posts",
        "source_identifier": "facebook",
        "source_file": "facebook.xlsx",
        "publication_date": "2026-12-14",
        "publication_precision": "date_only",
        "incident_date": "2026-12-14",
        "incident_precision": "exact",
        "incident_verification_status": "unverified",
        "hazard_ids": hazard_ids or ["HZ-TEN-001"],
        "hazard_mentions": hazard_ids or ["HZ-TEN-001"],
        "verified_incident": False,
        "evidence_status": "nlp_hazard_mention",
        "location_text": "Pidurangala",
        "trail_name": "Pidurangala",
        "raw_content": "I saw the trail was muddy during our hike.",
        "date_substitution_used": False,
    }
    value.update(overrides)
    return value


class SocialEvidenceReliabilityTests(TestCase):
    def setUp(self):
        self.config = load_config()

    def test_composite_is_bounded_and_uses_available_dimensions(self):
        result = assess_records(
            [record()],
            [
                {
                    "record_id": "1",
                    "source": "facebook",
                    "hazard_scores": '{"slippery or muddy trails": 0.8}',
                }
            ],
            as_of=AS_OF,
            config=self.config,
        )[0]
        self.assertEqual(result["reliability_status"], "scored")
        self.assertGreaterEqual(result["evidence_reliability_score"], 0.0)
        self.assertLessEqual(result["evidence_reliability_score"], 1.0)
        self.assertFalse(result["is_hazard_risk_or_probability"])

    def test_composite_zero_boundary(self):
        config = copy.deepcopy(self.config)
        config["source_credibility"]["scores_by_source_identifier"]["facebook"] = 0.0
        config["geographic_relevance"]["scores"]["exact_trail"] = 0.0
        config["temporal_relevance"]["precision_factors"]["exact"] = 0.0
        config["evidence_specificity"]["scores"]["direct_observation"] = 0.0
        result = assess_records(
            [record()],
            [{"record_id": "1", "source": "facebook", "hazard_scores": '{"slippery or muddy trails": 0.0}'}],
            as_of=AS_OF,
            config=config,
        )[0]
        self.assertEqual(result["evidence_reliability_score"], 0.0)

    def test_missing_dimensions_are_not_filled_and_can_be_insufficient(self):
        item = record(
            source_identifier="unregistered_source",
            location_text="",
            trail_name="",
            incident_date=None,
            incident_precision="unknown",
            raw_content="Unclassified text.",
        )
        result = assess_records([item], [], as_of=AS_OF, config=self.config)[0]
        self.assertEqual(result["reliability_status"], "insufficient_evidence")
        self.assertIsNone(result["dimension_scores"]["source_credibility"])
        self.assertIsNone(result["dimension_scores"]["geographic_relevance"])
        self.assertIsNone(result["dimension_scores"]["temporal_relevance"])
        self.assertIsNone(result["dimension_scores"]["nlp_extraction_confidence"])

    def test_exact_incident_date_has_full_precision_factor_on_assessment_day(self):
        result = temporal_relevance(record(), self.config, AS_OF)
        self.assertEqual(result["score"], 1.0)
        self.assertEqual(result["status"], "exact")

    def test_approximate_incident_date_has_reduced_confidence(self):
        item = record(incident_precision="approximate")
        result = temporal_relevance(item, self.config, AS_OF)
        self.assertEqual(result["score"], 0.7)

    def test_publication_date_only_is_not_incident_date_evidence(self):
        item = record(
            incident_date=None,
            incident_precision="unknown",
            publication_date="2026-12-14",
        )
        result = temporal_relevance(item, self.config, AS_OF)
        self.assertIsNone(result["score"])
        self.assertEqual(result["status"], "unknown_incident_date")
        self.assertIn("not used as a substitute", result["explanation"])

    def test_month_year_and_unknown_precision_have_explicit_handling(self):
        month = temporal_relevance(record(incident_precision="month"), self.config, AS_OF)
        year = temporal_relevance(record(incident_precision="year"), self.config, AS_OF)
        unknown = temporal_relevance(
            record(incident_date=None, incident_precision="unknown"),
            self.config,
            AS_OF,
        )
        self.assertEqual(month["score"], 0.55)
        self.assertEqual(year["score"], 0.35)
        self.assertIsNone(unknown["score"])

    def test_old_incident_is_decayed_using_configured_half_life(self):
        item = record(incident_date=(AS_OF - timedelta(days=30)).isoformat())
        result = temporal_relevance(item, self.config, AS_OF)
        self.assertEqual(result["score"], 0.5)

    def test_geographic_relevance_levels(self):
        expected = {
            "exact_trail": 1.0,
            "known_trail_section": 0.85,
            "nearby_area": 0.65,
            "broad_region": 0.4,
        }
        for relation, score in expected.items():
            with self.subTest(relation=relation):
                result = geographic_relevance(
                    record(geographic_relation=relation), self.config
                )
                self.assertEqual(result["score"], score)

    def test_unknown_geography_is_missing_not_inferred(self):
        result = geographic_relevance(
            record(location_text="somewhere near a mountain", trail_name=None),
            self.config,
        )
        self.assertIsNone(result["score"])
        self.assertEqual(result["status"], "unknown")

    def test_specificity_distinguishes_direct_general_historical_opinion_and_news(self):
        cases = [
            (record(raw_content="I saw a fallen tree during our hike."), "direct_observation"),
            (record(raw_content="The trail is muddy and slippery."), "general_trail_condition"),
            (record(raw_content="Historically, this route had flooding."), "historical_reference"),
            (record(raw_content="The trail could become dangerous."), "opinion_or_speculation"),
            (
                record(
                    source_type="news_articles",
                    raw_content="Hikers were trapped and rescued after flooding.",
                ),
                "news_incident",
            ),
        ]
        for item, expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(classify_specificity(item, config=self.config)["category"], expected)

    def test_exact_duplicate_reports_are_not_corroboration(self):
        first = record(record_id="facebook:1")
        second = record(record_id="tripadvisor:1", source_identifier="tripadvisor")
        second["source_type"] = "hiking_reviews"
        result = corroboration_assessments([first, second], self.config)
        self.assertEqual(result[("facebook:1", "HZ-TEN-001")]["status"], "duplicate_or_repeated")
        self.assertEqual(result[("tripadvisor:1", "HZ-TEN-001")]["score"], None)

    def test_near_duplicate_reports_are_not_independent(self):
        first = record(raw_content="I saw the muddy trail near the main climbing route and turned back.")
        second = record(
            record_id="tripadvisor:1",
            source_identifier="tripadvisor",
            source_type="hiking_reviews",
            raw_content="I saw the muddy trail near the main climbing route and turned back!",
        )
        result = corroboration_assessments([first, second], self.config)
        self.assertEqual(result[("facebook:1", "HZ-TEN-001")]["status"], "duplicate_or_repeated")

    def test_independent_corroboration_requires_source_author_and_reference_metadata(self):
        first = record(
            raw_content="I saw the muddy route during my climb.",
            source_reference="article-1",
            author_identity="writer-a",
        )
        second = record(
            record_id="news:2",
            source_type="news_articles",
            source_identifier="news",
            source_reference="article-2",
            author_identity="writer-b",
            raw_content="Hikers reported slick ground at the summit.",
        )
        result = corroboration_assessments([first, second], self.config)
        self.assertEqual(result[("facebook:1", "HZ-TEN-001")]["status"], "independent")
        self.assertEqual(result[("facebook:1", "HZ-TEN-001")]["score"], 0.5)

    def test_missing_independence_metadata_yields_uncertain(self):
        first = record(raw_content="I observed muddy ground during my climb.")
        second = record(
            record_id="news:2",
            source_type="news_articles",
            source_identifier="news",
            raw_content="Hikers reported slippery ground along this route.",
        )
        result = corroboration_assessments([first, second], self.config)
        self.assertEqual(result[("facebook:1", "HZ-TEN-001")]["status"], "uncertain")
        self.assertIsNone(result[("facebook:1", "HZ-TEN-001")]["score"])

    def test_equal_geographic_relation_on_different_trails_does_not_corroborate(self):
        first = record(
            source_reference="article-1",
            author_identity="writer-a",
            incident_date="2026-12-14",
        )
        second = record(
            record_id="news:2",
            source_type="news_articles",
            source_identifier="news",
            source_reference="article-2",
            author_identity="writer-b",
            trail_name="Sigiriya",
            location_text="Sigiriya",
            raw_content="Rescue workers reported slick ground at the summit.",
        )
        result = corroboration_assessments([first, second], self.config)
        self.assertEqual(result[("facebook:1", "HZ-TEN-001")]["status"], "uncertain")

    def test_multiple_nlp_mentions_from_one_record_are_not_multiple_reports(self):
        item = record(hazard_ids=["HZ-TEN-001", "HZ-TEN-002"])
        result = assess_records(
            [item],
            [
                {
                    "record_id": "1",
                    "source": "facebook",
                    "hazard_scores": (
                        '{"slippery or muddy trails": 0.8, "landslides": 0.6}'
                    ),
                }
            ],
            as_of=AS_OF,
            config=self.config,
        )
        self.assertEqual(len(result), 2)
        self.assertEqual({row["record_id"] for row in result}, {"facebook:1"})
        self.assertTrue(all(row["independent_corroboration_count"] == 0 for row in result))

    def test_unsupported_ecological_category_has_no_reliability_score(self):
        item = record(hazard_ids=["HZ-ECO-004"])
        result = assess_records(
            [item],
            [{"record_id": "1", "source": "facebook", "hazard_scores": '{"sloth bear encounters": 0.99}'}],
            as_of=AS_OF,
            config=self.config,
        )[0]
        self.assertEqual(result["reliability_status"], "not_supported")
        self.assertIsNone(result["evidence_reliability_score"])
        self.assertEqual(result["available_dimension_count"], 0)

    def test_ecological_category_without_trail_evidence_is_insufficient(self):
        item = record(hazard_ids=["HZ-ECO-003"])
        result = assess_records([item], [], as_of=AS_OF, config=self.config)[0]
        self.assertEqual(result["reliability_status"], "insufficient_evidence")
        self.assertIsNone(result["evidence_reliability_score"])

    def test_assessment_is_reproducible(self):
        records = [record()]
        nlp = [{"record_id": "1", "source": "facebook", "hazard_scores": '{"slippery or muddy trails": 0.8}'}]
        first = assess_records(records, nlp, as_of=AS_OF, config=self.config)
        second = assess_records(records, nlp, as_of=AS_OF, config=self.config)
        self.assertEqual(first, second)
