"""Clean dataset preparation pipeline for the LIAR benchmark dataset.

Rebuilds processed train/valid/test CSVs directly from raw 14-column TSV files
using ``csv.QUOTE_NONE`` to avoid malformed quoting, validates zero merge
conflict markers and zero nulls in statement/label, and removes duplicate
normalized statements with strict split priority (train -> valid -> test).
"""

from __future__ import annotations

import csv
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parents[2]
RAW_DIR = BACKEND_DIR / "data" / "liar_dataset"
PROCESSED_DIR = BACKEND_DIR / "data" / "processed"

TSV_COLUMNS = [
    "id",
    "original_label",
    "statement",
    "subject",
    "speaker",
    "job_title",
    "state",
    "party",
    "barely_true_counts",
    "false_counts",
    "half_true_counts",
    "mostly_true_counts",
    "pants_on_fire_counts",
    "context",
]

OUTPUT_COLUMNS = [
    "id",
    "statement",
    "original_label",
    "label",
    "label_name",
    "subject",
    "speaker",
    "job_title",
    "state",
    "party",
    "context",
    "barely_true_counts",
    "false_counts",
    "half_true_counts",
    "mostly_true_counts",
    "pants_on_fire_counts",
]

CREDIBLE_LABELS = {"true", "mostly-true", "half-true"}
MISLEADING_LABELS = {"barely-true", "false", "pants-fire"}
VALID_LABELS = CREDIBLE_LABELS | MISLEADING_LABELS

MERGE_MARKER_RE = re.compile(r"^(<{7}\s|>{7}\s|={7}$)", re.MULTILINE)
WHITESPACE_RE = re.compile(r"\s+")

LEGACY_ISSUES_FIXED = [
    "Rebuilt train/valid/test CSVs cleanly from raw 14-column LIAR TSV files using csv.QUOTE_NONE.",
    "Eliminated git merge-conflict marker present in legacy valid.csv.",
    "Removed duplicated rows present in legacy valid.csv (2,572 lines) and test.csv (2,568 lines).",
    "Deduplicated exact normalized statements across splits prioritizing train -> valid -> test to prevent train/test leakage.",
    "Preserved original 6-class labels and metadata columns alongside clean binary labels.",
    "Excluded LIAR speaker credit-history count columns from all ML models to prevent target leakage.",
]


def normalize_statement(text: str) -> str:
    """Return a canonical lowercase single-spaced key for exact deduplication."""
    return WHITESPACE_RE.sub(" ", text.strip().lower())


def has_merge_marker(text: str) -> bool:
    """Return True if a string contains git conflict markers."""
    return bool(MERGE_MARKER_RE.search(text))


def map_binary_label(original_label: str) -> tuple[int, str]:
    """Map a 6-class LIAR label to binary (int, label_name)."""
    key = original_label.strip().lower()
    if key in CREDIBLE_LABELS:
        return 1, "credible"
    if key in MISLEADING_LABELS:
        return 0, "misleading"
    raise ValueError(f"Unknown LIAR label: {original_label!r}")


def _clean_field(value: str) -> str:
    return WHITESPACE_RE.sub(" ", value.replace("\x00", "").strip())


def _safe_int_str(value: str) -> str:
    stripped = value.strip()
    if stripped.isdigit():
        return stripped
    try:
        return str(int(float(stripped)))
    except ValueError:
        return "0"


def load_tsv_split(tsv_path: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Parse a raw LIAR TSV file safely using csv.QUOTE_NONE."""
    if not tsv_path.exists():
        raise FileNotFoundError(f"Raw TSV file not found: {tsv_path}")

    rows: list[dict[str, Any]] = []
    stats = {
        "raw_rows": 0,
        "skipped_bad_cols": 0,
        "merge_markers_found": 0,
        "nulls_or_invalid_dropped": 0,
    }

    with tsv_path.open("r", encoding="utf-8", errors="replace", newline="") as handle:
        reader = csv.reader(handle, delimiter="\t", quoting=csv.QUOTE_NONE)
        for line_parts in reader:
            if not line_parts or (len(line_parts) == 1 and not line_parts[0].strip()):
                continue
            stats["raw_rows"] += 1

            if len(line_parts) != len(TSV_COLUMNS):
                stats["skipped_bad_cols"] += 1
                continue

            record = {col: _clean_field(val) for col, val in zip(TSV_COLUMNS, line_parts)}

            if any(has_merge_marker(val) for val in record.values()):
                stats["merge_markers_found"] += 1
                continue

            original_label = record["original_label"].lower()
            statement = record["statement"]
            if not statement or not original_label or original_label not in VALID_LABELS:
                stats["nulls_or_invalid_dropped"] += 1
                continue

            binary_label, label_name = map_binary_label(original_label)
            record["original_label"] = original_label
            record["label"] = binary_label
            record["label_name"] = label_name

            for count_col in (
                "barely_true_counts",
                "false_counts",
                "half_true_counts",
                "mostly_true_counts",
                "pants_on_fire_counts",
            ):
                record[count_col] = _safe_int_str(record[count_col])

            rows.append(record)

    return rows, stats


def write_csv_split(out_path: Path, rows: list[dict[str, Any]]) -> None:
    """Write cleaned rows to UTF-8 CSV."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=OUTPUT_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow({col: row.get(col, "") for col in OUTPUT_COLUMNS})


def prepare_datasets(
    raw_dir: Path = RAW_DIR,
    processed_dir: Path = PROCESSED_DIR,
) -> dict[str, Any]:
    """Rebuild processed LIAR splits and emit dataset_report.json."""
    processed_dir.mkdir(parents=True, exist_ok=True)

    seen_global: dict[str, str] = {}
    split_order = ("train", "valid", "test")
    split_reports: dict[str, dict[str, Any]] = {}
    final_rows_by_split: dict[str, list[dict[str, Any]]] = {}

    for split in split_order:
        tsv_path = raw_dir / f"{split}.tsv"
        parsed_rows, parse_stats = load_tsv_split(tsv_path)

        seen_in_split: set[str] = set()
        within_dups = 0
        cross_overlap = 0
        clean_rows: list[dict[str, Any]] = []

        for row in parsed_rows:
            norm_key = normalize_statement(row["statement"])
            if norm_key in seen_in_split:
                within_dups += 1
                continue
            if norm_key in seen_global:
                cross_overlap += 1
                continue
            seen_in_split.add(norm_key)
            seen_global[norm_key] = split
            clean_rows.append(row)

        # Post-clean validation checks
        assert all(bool(r["statement"]) for r in clean_rows), f"Null statement in {split}"
        assert all(r["original_label"] in VALID_LABELS for r in clean_rows), f"Invalid label in {split}"
        assert all(
            not has_merge_marker(r["statement"]) for r in clean_rows
        ), f"Merge marker found in {split}"

        out_csv = processed_dir / f"{split}.csv"
        write_csv_split(out_csv, clean_rows)
        final_rows_by_split[split] = clean_rows

        binary_counts = Counter(r["label_name"] for r in clean_rows)
        six_class_counts = Counter(r["original_label"] for r in clean_rows)

        split_reports[split] = {
            "source_file": str(tsv_path.relative_to(BACKEND_DIR)).replace("\\", "/"),
            "output_file": str(out_csv.relative_to(BACKEND_DIR)).replace("\\", "/"),
            "raw_rows": parse_stats["raw_rows"],
            "skipped_bad_cols": parse_stats["skipped_bad_cols"],
            "merge_markers_found": parse_stats["merge_markers_found"],
            "nulls_or_invalid_dropped": parse_stats["nulls_or_invalid_dropped"],
            "within_split_duplicates_removed": within_dups,
            "cross_split_overlap_removed": cross_overlap,
            "final_rows": len(clean_rows),
            "label_distribution_binary": {
                "credible": int(binary_counts.get("credible", 0)),
                "misleading": int(binary_counts.get("misleading", 0)),
            },
            "label_distribution_6class": {
                lbl: int(six_class_counts.get(lbl, 0))
                for lbl in ("true", "mostly-true", "half-true", "barely-true", "false", "pants-fire")
            },
        }

    # Verify zero cross-split overlap after cleaning
    train_keys = {normalize_statement(r["statement"]) for r in final_rows_by_split["train"]}
    valid_keys = {normalize_statement(r["statement"]) for r in final_rows_by_split["valid"]}
    test_keys = {normalize_statement(r["statement"]) for r in final_rows_by_split["test"]}
    remaining_overlap = (
        len(train_keys & valid_keys)
        + len(train_keys & test_keys)
        + len(valid_keys & test_keys)
    )
    assert remaining_overlap == 0, f"Cross-split leakage detected: {remaining_overlap}"

    totals = {
        "raw_rows": sum(s["raw_rows"] for s in split_reports.values()),
        "final_rows": sum(s["final_rows"] for s in split_reports.values()),
        "within_split_duplicates_removed": sum(
            s["within_split_duplicates_removed"] for s in split_reports.values()
        ),
        "cross_split_overlap_removed": sum(
            s["cross_split_overlap_removed"] for s in split_reports.values()
        ),
        "merge_markers_found": sum(s["merge_markers_found"] for s in split_reports.values()),
        "nulls_or_invalid_dropped": sum(
            s["nulls_or_invalid_dropped"] for s in split_reports.values()
        ),
        "skipped_bad_cols": sum(s["skipped_bad_cols"] for s in split_reports.values()),
    }

    report: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": "LIAR Benchmark Dataset (William Yang Wang, ACL 2017)",
        "parsing_mode": "14-column TSV with csv.QUOTE_NONE",
        "deduplication_priority": "train -> valid -> test (exact normalized lowercase whitespace)",
        "label_mapping": {
            "credible (1)": sorted(CREDIBLE_LABELS),
            "misleading (0)": sorted(MISLEADING_LABELS),
        },
        "splits": split_reports,
        "totals": totals,
        "leakage_checks": {
            "cross_split_overlap_after_cleaning": remaining_overlap,
            "merge_markers_after_cleaning": 0,
            "null_statements_or_labels_after_cleaning": 0,
            "target_leakage_note": (
                "LIAR credit-history count columns are retained in CSVs for inspection only "
                "and strictly excluded from all production and benchmark models."
            ),
        },
        "legacy_issues_fixed": LEGACY_ISSUES_FIXED,
    }

    report_path = processed_dir / "dataset_report.json"
    with report_path.open("w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)

    return report


def main() -> None:
    report = prepare_datasets()
    print("=== LIAR Dataset Preparation Complete ===")
    for split, info in report["splits"].items():
        print(
            f"  {split:5s}: raw={info['raw_rows']:5d} -> final={info['final_rows']:5d} "
            f"(bad_cols={info['skipped_bad_cols']}, merge_markers={info['merge_markers_found']}, "
            f"nulls={info['nulls_or_invalid_dropped']}, within_dup={info['within_split_duplicates_removed']}, "
            f"cross_dup={info['cross_split_overlap_removed']})"
        )
    totals = report["totals"]
    print(
        f"  TOTAL: raw={totals['raw_rows']:5d} -> final={totals['final_rows']:5d} "
        f"| remaining_cross_overlap={report['leakage_checks']['cross_split_overlap_after_cleaning']}"
    )
    print(f"Report written to: {PROCESSED_DIR / 'dataset_report.json'}")


if __name__ == "__main__":
    main()
