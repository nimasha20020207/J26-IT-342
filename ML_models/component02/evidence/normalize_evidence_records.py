"""
Phase 2 evidence and temporal normalization.

This script creates normalized evidence outputs without modifying source workbooks
or changing NLP, reliability, fusion, or model inference behavior.
"""

from __future__ import annotations

import json
import math
import re
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = ROOT.parent.parent
DATA_DIR = ROOT / "data"
OUTPUT_DIR = ROOT / "outputs"
BACKEND_DIR = REPO_ROOT / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from services.component02.evidence_temporal import parse_publication_date
from services.component02.hazard_taxonomy import HAZARD_TAXONOMY


SOURCE_FILE_RECORDS = [
    ("social_media_posts", DATA_DIR / "facebook.xlsx", "facebook"),
    ("hiking_reviews", DATA_DIR / "tripadvisor.xlsx", "tripadvisor"),
    ("hiking_reviews", DATA_DIR / "hikingsources.xlsx", "hiking_sources"),
    ("news_articles", DATA_DIR / "news.xlsx", "news"),
]

HAZARD_LABEL_TO_ID = {
    entry.name.casefold(): entry.hazard_id
    for entry in HAZARD_TAXONOMY.all()
}
HAZARD_LABEL_TO_ID.update(
    {
        "heavy rain": "HZ-WTH-001",
        "strong wind": "HZ-WTH-002",
        "dense fog": "HZ-WTH-003",
        "thunderstorm": "HZ-WTH-004",
        "extreme heat": "HZ-WTH-005",
        "slippery trail": "HZ-TEN-001",
        "landslide": "HZ-TEN-002",
        "landslides": "HZ-TEN-002",
        "rockfall": "HZ-TEN-003",
        "flash flood": "HZ-TEN-004",
        "unstable ground": "HZ-TEN-005",
        "trail erosion": "HZ-TEN-006",
        "river crossing": "HZ-TEN-007",
        "leech activity": "HZ-ECO-001",
        "high leech activity": "HZ-ECO-001",
        "wildlife encounter": "HZ-ECO-002",
        "leopard sighting": "HZ-ECO-003",
        "leopard sightings": "HZ-ECO-003",
        "sloth bear encounter": "HZ-ECO-004",
        "wild boar encounter": "HZ-ECO-005",
        "elephant encounter": "HZ-ECO-006",
        "monkey sighting": "HZ-ECO-007",
        "monkey sightings": "HZ-ECO-007",
        "snake encounter": "HZ-ECO-008",
        "wasp activity": "HZ-ECO-009",
        "bugs or wasps activity": "HZ-ECO-009",
        "tick or mosquito activity": "HZ-ECO-010",
        "toxic plant": "HZ-ECO-011",
        "trail obstruction": "HZ-OPS-001",
        "trail obstructions": "HZ-OPS-001",
        "fallen tree": "HZ-OPS-002",
        "damaged infrastructure": "HZ-OPS-003",
        "maintenance hazard": "HZ-OPS-004",
    }
)


def parse_hazard_mentions(value: object) -> list[str]:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return []
    if not isinstance(value, str):
        value = str(value)

    labels = re.split(r"[;|]", value)
    mentions: list[str] = []
    for label in labels:
        key = label.strip().casefold()
        hazard_id = HAZARD_LABEL_TO_ID.get(key)
        if hazard_id and hazard_id not in mentions:
            mentions.append(hazard_id)
    return mentions


def normalize_source_records() -> list[dict]:
    normalized: list[dict] = []
    bertopic_path = OUTPUT_DIR / "bertopic_hazards_integrated.csv"
    nlp_by_key: dict[tuple[str, str], list[str]] = {}

    if bertopic_path.is_file():
        nlp_df = pd.read_csv(bertopic_path, low_memory=False)
        for _, row in nlp_df.iterrows():
            source = str(row.get("source", "")).casefold()
            record_id = str(row.get("record_id", "")).strip()
            labels = row.get("hazard_labels")
            hazard_ids = parse_hazard_mentions(labels)
            if record_id:
                nlp_by_key[(source, record_id)] = hazard_ids

    for source_type, file_path, source_identifier in SOURCE_FILE_RECORDS:
        if not file_path.is_file():
            raise FileNotFoundError(f"Required source workbook not found: {file_path}")

        frame = pd.read_excel(file_path)
        for index, row in frame.iterrows():
            record_id = str(row.get("record_id", f"{source_identifier}_{index + 1}")).strip()
            publication = parse_publication_date(row.get("date"))
            publication_dict = publication.model_dump(mode="json")
            content = str(row.get("content", "")).strip()
            location = str(row.get("location", "")).strip() or None
            mentions = nlp_by_key.get((source_identifier, record_id), [])

            normalized.append(
                {
                    "record_id": f"{source_identifier}:{record_id}",
                    "source_type": source_type,
                    "source_identifier": source_identifier,
                    "source_file": file_path.name,
                    "publication_date": publication_dict.get("date"),
                    "publication_precision": publication_dict["precision"],
                    "publication_source_timestamp_present": publication_dict[
                        "source_timestamp_present"
                    ],
                    "incident_date": None,
                    "incident_start_date": None,
                    "incident_end_date": None,
                    "incident_precision": "unknown",
                    "incident_verification_status": "unverified",
                    "hazard_ids": json.dumps(mentions),
                    "hazard_mentions": json.dumps(mentions),
                    "verified_incident": False,
                    "evidence_status": "nlp_hazard_mention"
                    if mentions
                    else "unverified_report",
                    "location_text": location,
                    "trail_name": location,
                    "trail_id": None,
                    "raw_content": content,
                    "date_substitution_used": False,
                }
            )
    return normalized


def normalize_historical_records() -> list[dict]:
    file_path = DATA_DIR / "historical_hazards.xlsx"
    if not file_path.is_file():
        raise FileNotFoundError(f"Required historical workbook not found: {file_path}")

    frame = pd.read_excel(file_path)
    normalized: list[dict] = []
    for _, row in frame.iterrows():
        publication = parse_publication_date(None)
        incident_value = row.get("date")
        publication_dict = publication.model_dump(mode="json")
        incident = parse_publication_date(incident_value)
        incident_dict = incident.model_dump(mode="json")

        label = str(row.get("hazard_type", "")).casefold()
        hazard_id = HAZARD_LABEL_TO_ID.get(label)
        hazard_ids = [hazard_id] if hazard_id else []

        normalized.append(
            {
                "record_id": f"historical_disaster_records:{row.get('event_id', '')}",
                "source_type": "historical_disaster_records",
                "source_identifier": "historical_hazards_workbook",
                "source_file": file_path.name,
                "publication_date": publication_dict.get("date"),
                "publication_precision": publication_dict["precision"],
                "publication_source_timestamp_present": False,
                "incident_date": incident_dict.get("date"),
                "incident_start_date": None,
                "incident_end_date": None,
                "incident_precision": incident_dict["precision"]
                if incident_dict["precision"] != "unknown"
                else "unknown",
                "incident_verification_status": "unverified",
                "hazard_ids": json.dumps(hazard_ids),
                "hazard_mentions": json.dumps([]),
                "verified_incident": False,
                "evidence_status": "unverified_historical",
                "location_text": row.get("trail_name"),
                "trail_name": row.get("trail_name"),
                "trail_id": str(row.get("trail_id", "")).strip() or None,
                "raw_content": None,
                "date_substitution_used": False,
            }
        )
    return normalized


def normalize_all() -> list[dict]:
    records = normalize_source_records()
    records.extend(normalize_historical_records())
    return records


def write_normalized_outputs(records: list[dict]) -> tuple[Path, Path]:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = OUTPUT_DIR / "normalized_evidence_records.csv"
    json_path = OUTPUT_DIR / "normalized_evidence_records.json"

    frame = pd.DataFrame(records)
    frame.to_csv(csv_path, index=False)
    with json_path.open("w", encoding="utf-8") as file:
        json.dump(
            {
                "schema_version": "phase2-1.0",
                "record_count": len(records),
                "records": records,
                "limitations": [
                    "Source publication dates do not establish incident dates.",
                    "NLP labels are hazard mentions, not verified incidents.",
                    "Historical workbook dates are unverified historical data.",
                    "No Google Form user-report dataset was found.",
                ],
            },
            file,
            indent=2,
            ensure_ascii=False,
            default=str,
        )
    return csv_path, json_path


def main() -> None:
    records = normalize_all()
    csv_path, json_path = write_normalized_outputs(records)
    print(f"Normalized {len(records)} evidence records")
    print(csv_path)
    print(json_path)


if __name__ == "__main__":
    main()
