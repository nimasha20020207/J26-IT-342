"""Generate Phase 3 social-evidence reliability assessments."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from datetime import date
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = ROOT.parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
OUTPUT_DIR = ROOT / "outputs"
NORMALIZED_INPUT = OUTPUT_DIR / "normalized_evidence_records.json"
NLP_INPUT = OUTPUT_DIR / "bertopic_hazards_integrated.csv"
CONFIG_INPUT = REPO_ROOT / "config" / "social_reliability_config.json"
sys.path.insert(0, str(BACKEND_DIR))

from services.component02.social_evidence_reliability import (
    assess_records,
    load_config,
)


def _read_normalized_records(path: Path) -> list[dict]:
    if not path.is_file():
        raise FileNotFoundError(
            f"Missing normalized evidence file {path}; run normalize_evidence_records.py first."
        )
    with path.open("r", encoding="utf-8") as file:
        document = json.load(file)
    records = document.get("records")
    if not isinstance(records, list):
        raise ValueError(f"Normalized evidence file has no records list: {path}")
    return records


def _read_nlp_records(path: Path) -> list[dict]:
    if not path.is_file():
        raise FileNotFoundError(f"Missing NLP confidence file: {path}")
    return pd.read_csv(path, low_memory=False).to_dict(orient="records")


def write_assessments(
    assessments: list[dict],
    *,
    config: dict,
    config_path: Path,
    as_of: date,
    output_dir: Path = OUTPUT_DIR,
) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "social_evidence_reliability.csv"
    json_path = output_dir / "social_evidence_reliability.json"
    config_bytes = config_path.read_bytes()

    flattened = []
    for assessment in assessments:
        row = dict(assessment)
        row["dimension_scores"] = json.dumps(row["dimension_scores"], sort_keys=True)
        row["dimension_statuses"] = json.dumps(row["dimension_statuses"], sort_keys=True)
        row["dimension_explanations"] = json.dumps(
            row["dimension_explanations"], sort_keys=True
        )
        row["missing_required_dimensions"] = json.dumps(
            row["missing_required_dimensions"]
        )
        flattened.append(row)

    if flattened:
        fieldnames = list(flattened[0])
        with csv_path.open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(flattened)
    else:
        csv_path.write_text("", encoding="utf-8")

    with json_path.open("w", encoding="utf-8") as file:
        json.dump(
            {
                "schema_version": "phase3-social-reliability-1.0",
                "assessment_as_of": as_of.isoformat(),
                "configuration_version": config["version"],
                "configuration_sha256": hashlib.sha256(config_bytes).hexdigest(),
                "configuration": config,
                "record_count": len(assessments),
                "assessments": assessments,
                "limitations": [
                    "Reliability scores are evidence quality/relevance, not hazard risk or occurrence probability.",
                    "Zero-shot NLP scores are uncalibrated extraction scores.",
                    "Publication dates are never used as incident dates.",
                    "Corroboration remains uncertain when authorship, source reference, incident timing, or geographic compatibility cannot be established.",
                    "Ecological assessments preserve Phase 1 NOT_SUPPORTED and INSUFFICIENT_EVIDENCE states.",
                ],
            },
            file,
            indent=2,
            ensure_ascii=False,
        )
    return csv_path, json_path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--as-of",
        type=date.fromisoformat,
        default=date.today(),
        help="Assessment date in YYYY-MM-DD (default: current local date).",
    )
    args = parser.parse_args()

    records = _read_normalized_records(NORMALIZED_INPUT)
    nlp_records = _read_nlp_records(NLP_INPUT)
    config = load_config(CONFIG_INPUT)
    assessments = assess_records(records, nlp_records, as_of=args.as_of, config=config)
    csv_path, json_path = write_assessments(
        assessments,
        config=config,
        config_path=CONFIG_INPUT,
        as_of=args.as_of,
    )
    print(f"Assessed {len(assessments)} record/hazard pairs")
    print(csv_path)
    print(json_path)


if __name__ == "__main__":
    main()
