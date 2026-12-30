from __future__ import annotations

import json
from pathlib import Path

from app.ml.predictor import get_model_metadata, is_model_loaded, predict_text
from app.schemas import MLResult, ModelsResponse

ARTIFACTS_DIR = Path(__file__).resolve().parents[1] / "artifacts"


def test_model_artifacts_exist_and_load() -> None:
    assert (ARTIFACTS_DIR / "best_model.joblib").exists()
    assert (ARTIFACTS_DIR / "metrics.json").exists()
    assert is_model_loaded() is True

    metrics = json.loads((ARTIFACTS_DIR / "metrics.json").read_text(encoding="utf-8"))
    assert "active_model" in metrics
    assert "benchmarks" in metrics and len(metrics["benchmarks"]) >= 5
    parsed = ModelsResponse.model_validate(get_model_metadata())
    assert parsed.active_model == metrics["active_model"]


def test_predict_text_schema_and_bounds() -> None:
    sample = (
        "According to the official congressional budget office report released today, "
        "federal healthcare spending rose by 4.2 percent compared to the previous fiscal year."
    )
    res = predict_text(sample)
    validated = MLResult.model_validate(res)
    assert validated.label in {"credible", "misleading"}
    assert 0.0 <= validated.credibility_score <= 1.0
    assert validated.confidence in {"high", "medium", "low"}
    assert validated.model_name != "unavailable"
    assert isinstance(validated.top_positive_terms, list)
    assert isinstance(validated.top_negative_terms, list)
    # Explainability terms should be non-empty for normal political/news text.
    assert len(validated.top_positive_terms) + len(validated.top_negative_terms) > 0


def test_predict_text_empty_and_short_inputs() -> None:
    for bad_input in ["", "   ", "a", "??!!"]:
        res = predict_text(bad_input)
        validated = MLResult.model_validate(res)
        assert validated.credibility_score == 0.5
        assert validated.confidence == "low"
        assert validated.top_positive_terms == []
        assert validated.top_negative_terms == []
