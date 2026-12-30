from __future__ import annotations

import csv
import re
from pathlib import Path

import pytest

PROCESSED_DIR = Path(__file__).resolve().parents[1] / "data" / "processed"
VALID_6CLASS = {"true", "mostly-true", "half-true", "barely-true", "false", "pants-fire"}
VALID_BINARY = {"0", "1"}
MERGE_MARKER_RE = re.compile(r"^(<{7}|={7}|>{7})(\s|$)", re.MULTILINE)


def _normalize_stmt(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def _read_split(name: str) -> list[dict[str, str]]:
    path = PROCESSED_DIR / f"{name}.csv"
    assert path.exists(), f"Missing processed split: {path}"
    raw_text = path.read_text(encoding="utf-8")
    assert not MERGE_MARKER_RE.search(raw_text), f"Git merge conflict marker found in {path}"
    with path.open("r", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


@pytest.mark.parametrize("split_name", ["train", "valid", "test"])
def test_split_integrity_and_labels(split_name: str) -> None:
    rows = _read_split(split_name)
    assert len(rows) > 500

    for idx, row in enumerate(rows):
        stmt = (row.get("statement") or "").strip()
        assert stmt, f"Empty statement at {split_name} row {idx}"
        orig = (row.get("original_label") or "").strip()
        assert orig in VALID_6CLASS, f"Invalid 6-class label {orig!r} at {split_name} row {idx}"
        binary = (row.get("label") or "").strip()
        assert binary in VALID_BINARY, f"Invalid binary label {binary!r} at {split_name} row {idx}"

        expected_binary = "1" if orig in {"true", "mostly-true", "half-true"} else "0"
        assert binary == expected_binary, (
            f"Label mismatch at {split_name} row {idx}: {orig} -> {binary}"
        )


def test_zero_cross_split_overlap() -> None:
    train_stmts = {_normalize_stmt(r["statement"]) for r in _read_split("train")}
    valid_stmts = {_normalize_stmt(r["statement"]) for r in _read_split("valid")}
    test_stmts = {_normalize_stmt(r["statement"]) for r in _read_split("test")}

    assert train_stmts.isdisjoint(valid_stmts), "Overlap detected between train and valid splits"
    assert train_stmts.isdisjoint(test_stmts), "Overlap detected between train and test splits"
    assert valid_stmts.isdisjoint(test_stmts), "Overlap detected between valid and test splits"


def test_dataset_report_exists() -> None:
    report_path = PROCESSED_DIR / "dataset_report.json"
    assert report_path.exists()
    content = report_path.read_text(encoding="utf-8")
    assert "leakage_checks" in content
    assert "splits" in content
