import sys
import json
from datetime import date, datetime
from pathlib import Path
from unittest import TestCase


REPO_ROOT = Path(__file__).resolve().parents[3]
BACKEND_ROOT = REPO_ROOT / "backend"
sys.path.insert(0, str(BACKEND_ROOT))

from services.component02.evidence_temporal import (
    EvidenceRecord,
    EvidenceStatus,
    IncidentDate,
    PublicationDate,
    TemporalPrecision,
    VerificationStatus,
    parse_publication_date,
)


class TemporalEvidenceTests(TestCase):
    def test_exact_incident_date(self):
        incident = IncidentDate(
            date=date(2025, 1, 4),
            precision=TemporalPrecision.EXACT,
            verification_status=VerificationStatus.INDEPENDENTLY_VERIFIED,
        )
        self.assertEqual(incident.date, date(2025, 1, 4))

    def test_approximate_incident_range(self):
        incident = IncidentDate(
            start_date=date(2025, 1, 1),
            end_date=date(2025, 1, 7),
            precision=TemporalPrecision.APPROXIMATE,
        )
        self.assertLessEqual(incident.start_date, incident.end_date)

    def test_date_only_publication_and_incident(self):
        publication = parse_publication_date(datetime(2026, 1, 29))
        self.assertEqual(publication.precision, TemporalPrecision.DATE_ONLY)
        self.assertEqual(publication.date, date(2026, 1, 29))

    def test_month_precision(self):
        publication = parse_publication_date("2026-01")
        self.assertEqual(publication.precision, TemporalPrecision.MONTH)
        self.assertEqual(publication.date, date(2026, 1, 1))

    def test_year_precision(self):
        publication = parse_publication_date("2026")
        self.assertEqual(publication.precision, TemporalPrecision.YEAR)
        self.assertEqual(publication.date, date(2026, 1, 1))

    def test_unknown_missing_publication_date(self):
        publication = parse_publication_date(None)
        self.assertEqual(publication.precision, TemporalPrecision.UNKNOWN)
        self.assertIsNone(publication.date)

    def test_invalid_publication_text_is_unknown_not_fabricated(self):
        publication = parse_publication_date("not-a-date")
        self.assertEqual(publication.precision, TemporalPrecision.UNKNOWN)
        self.assertIsNone(publication.date)

    def test_exact_incident_requires_date(self):
        with self.assertRaises(ValueError):
            IncidentDate(precision=TemporalPrecision.EXACT)

    def test_approximate_incident_requires_range_or_date(self):
        with self.assertRaises(ValueError):
            IncidentDate(precision=TemporalPrecision.APPROXIMATE)

    def test_reversed_incident_range_is_invalid(self):
        with self.assertRaises(ValueError):
            IncidentDate(
                start_date=date(2025, 2, 1),
                end_date=date(2025, 1, 1),
                precision=TemporalPrecision.APPROXIMATE,
            )

    def test_publication_date_cannot_be_used_as_incident_date(self):
        with self.assertRaises(ValueError):
            EvidenceRecord(
                record_id="synthetic:1",
                source_type="hiking_reviews",
                source_identifier="synthetic",
                source_file="synthetic.xlsx",
                publication_date=PublicationDate(
                    date=date(2026, 1, 1),
                    precision=TemporalPrecision.DATE_ONLY,
                    source_timestamp_present=True,
                ),
                incident_date=IncidentDate(precision=TemporalPrecision.UNKNOWN),
                evidence_status=EvidenceStatus.UNVERIFIED_REPORT,
                date_substitution_used=True,
            )

    def test_nlp_mention_cannot_be_verified_incident(self):
        with self.assertRaises(ValueError):
            EvidenceRecord(
                record_id="synthetic:2",
                source_type="social_media_posts",
                source_identifier="synthetic",
                source_file="synthetic.xlsx",
                publication_date=PublicationDate(),
                incident_date=IncidentDate(
                    date=date(2026, 1, 1),
                    precision=TemporalPrecision.EXACT,
                ),
                evidence_status=EvidenceStatus.NLP_HAZARD_MENTION,
                hazard_mentions=["HZ-WTH-001"],
                verified_incident=True,
                hazard_ids=["HZ-WTH-001"],
            )

    def test_verified_incident_requires_hazard_and_temporal_precision(self):
        with self.assertRaises(ValueError):
            EvidenceRecord(
                record_id="synthetic:3",
                source_type="historical_disaster_records",
                source_identifier="synthetic",
                source_file="synthetic.xlsx",
                publication_date=PublicationDate(),
                incident_date=IncidentDate(precision=TemporalPrecision.UNKNOWN),
                evidence_status=EvidenceStatus.VERIFIED_INCIDENT,
                verified_incident=True,
            )

    def test_normalized_output_preserves_publication_incident_separation(self):
        output_path = (
            REPO_ROOT
            / "ML_models"
            / "component02"
            / "outputs"
            / "normalized_evidence_records.json"
        )
        self.assertTrue(output_path.is_file())

        with output_path.open("r", encoding="utf-8") as file:
            document = json.load(file)

        self.assertEqual(document["record_count"], 241)
        for record in document["records"]:
            self.assertIn("publication_date", record)
            self.assertIn("incident_date", record)
            self.assertFalse(record["date_substitution_used"])
            if record["evidence_status"] == "nlp_hazard_mention":
                self.assertFalse(record["verified_incident"])
