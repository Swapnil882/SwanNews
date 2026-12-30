"""Thread-safe singleton predictor for calibrated text-only credibility scoring."""

from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import VotingClassifier
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import FeatureUnion, Pipeline

BACKEND_DIR = Path(__file__).resolve().parents[2]
ARTIFACTS_DIR = BACKEND_DIR / "artifacts"
MODEL_PATH = ARTIFACTS_DIR / "best_model.joblib"
METRICS_PATH = ARTIFACTS_DIR / "metrics.json"

TOKEN_RE = re.compile(r"[a-zA-Z]{2,}")

_LOCK = threading.Lock()
_LOADED = False
_PIPELINE: Pipeline | None = None
_MODEL_NAME: str = "unavailable"
_METRICS_CACHE: dict[str, Any] = {}
_COEF_VECTOR: np.ndarray | None = None
_WORD_FEATURE_NAMES: np.ndarray | None = None
_WORD_FEATURE_COUNT: int = 0


def _extract_linear_coef(estimator: Any) -> np.ndarray | None:
    """Extract a 1D binary class-1 coefficient vector from common sklearn classifiers."""
    if isinstance(estimator, VotingClassifier):
        vectors: list[np.ndarray] = []
        weights = estimator.weights if estimator.weights is not None else [1.0] * len(estimator.estimators_)
        total_w = 0.0
        for sub_est, w in zip(estimator.estimators_, weights):
            vec = _extract_linear_coef(sub_est)
            if vec is not None:
                # Normalize scale across heterogeneous classifiers before blending
                norm = float(np.linalg.norm(vec))
                if norm > 0:
                    vectors.append((vec / norm) * float(w))
                    total_w += float(w)
        if vectors and total_w > 0:
            return np.sum(vectors, axis=0) / total_w
        return None

    if isinstance(estimator, CalibratedClassifierCV):
        fold_vecs: list[np.ndarray] = []
        for cal_clf in getattr(estimator, "calibrated_classifiers_", []):
            base = getattr(cal_clf, "estimator", None) or getattr(cal_clf, "base_estimator", None)
            if base is not None:
                vec = _extract_linear_coef(base)
                if vec is not None:
                    fold_vecs.append(vec)
        if fold_vecs:
            return np.mean(fold_vecs, axis=0)
        return None

    if isinstance(estimator, MultinomialNB):
        log_prob = getattr(estimator, "feature_log_prob_", None)
        if log_prob is not None and log_prob.shape[0] >= 2:
            return np.asarray(log_prob[1] - log_prob[0], dtype=float)
        return None

    coef = getattr(estimator, "coef_", None)
    if coef is not None:
        arr = np.asarray(coef, dtype=float)
        if arr.ndim == 2 and arr.shape[0] == 1:
            return arr[0]
        if arr.ndim == 1:
            return arr
    return None


def _load_unlocked() -> None:
    """Load model artifact and metadata into module cache. Caller must hold _LOCK."""
    global _LOADED, _PIPELINE, _MODEL_NAME, _METRICS_CACHE
    global _COEF_VECTOR, _WORD_FEATURE_NAMES, _WORD_FEATURE_COUNT

    if _LOADED:
        return

    if METRICS_PATH.exists():
        try:
            with METRICS_PATH.open("r", encoding="utf-8") as handle:
                _METRICS_CACHE = json.load(handle)
        except Exception:
            _METRICS_CACHE = {}

    if MODEL_PATH.exists():
        bundle = joblib.load(MODEL_PATH)
        if isinstance(bundle, dict) and "pipeline" in bundle:
            _PIPELINE = bundle["pipeline"]
            _MODEL_NAME = str(bundle.get("model_name", _METRICS_CACHE.get("active_model", "best_model")))
        else:
            _PIPELINE = bundle
            _MODEL_NAME = str(_METRICS_CACHE.get("active_model", type(bundle).__name__))

        if isinstance(_PIPELINE, Pipeline) and "features" in _PIPELINE.named_steps and "clf" in _PIPELINE.named_steps:
            _COEF_VECTOR = _extract_linear_coef(_PIPELINE.named_steps["clf"])
            features = _PIPELINE.named_steps["features"]
            if isinstance(features, FeatureUnion):
                for name, trans in features.transformer_list:
                    if name == "word" and hasattr(trans, "get_feature_names_out"):
                        _WORD_FEATURE_NAMES = np.asarray(trans.get_feature_names_out())
                        _WORD_FEATURE_COUNT = len(_WORD_FEATURE_NAMES)
                        break

    _LOADED = True


def _ensure_loaded() -> None:
    if not _LOADED:
        with _LOCK:
            _load_unlocked()


def is_model_loaded() -> bool:
    """Return True if the production ML model artifact is loaded and ready."""
    _ensure_loaded()
    return _PIPELINE is not None


def _score_to_confidence(score: float) -> str:
    margin = abs(score - 0.5)
    if margin >= 0.20:
        return "high"
    if margin >= 0.10:
        return "medium"
    return "low"


def _compute_term_attributions(text: str, top_k: int = 6) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Compute top positive (credible) and negative (misleading) word n-gram contributions."""
    if (
        _PIPELINE is None
        or _COEF_VECTOR is None
        or _WORD_FEATURE_NAMES is None
        or _WORD_FEATURE_COUNT == 0
    ):
        return [], []

    try:
        features = _PIPELINE.named_steps["features"]
        vec = features.transform([text])
        if vec.nnz == 0:
            return [], []

        indices = vec.indices
        data = vec.data
        word_mask = indices < _WORD_FEATURE_COUNT
        if not np.any(word_mask):
            return [], []

        w_idx = indices[word_mask]
        w_val = data[word_mask]
        contributions = w_val * _COEF_VECTOR[w_idx]

        # Rank positive and negative word contributions separately
        pos_items: list[tuple[str, float]] = []
        neg_items: list[tuple[str, float]] = []
        for feat_i, contrib in zip(w_idx, contributions):
            term = str(_WORD_FEATURE_NAMES[feat_i])
            if len(term) < 2:
                continue
            val = float(contrib)
            if val > 1e-6:
                pos_items.append((term, val))
            elif val < -1e-6:
                neg_items.append((term, val))

        pos_items.sort(key=lambda pair: pair[1], reverse=True)
        neg_items.sort(key=lambda pair: pair[1])  # most negative first

        top_pos = [{"term": t, "weight": round(w, 4)} for t, w in pos_items[:top_k]]
        top_neg = [{"term": t, "weight": round(w, 4)} for t, w in neg_items[:top_k]]
        return top_pos, top_neg
    except Exception:
        return [], []


def predict_text(text: str, top_k_terms: int = 6) -> dict[str, Any]:
    """Score a news headline, claim, or article body using the calibrated text-only ML model.

    Always returns a clean JSON-serializable dict, including on empty or very short inputs.
    """
    _ensure_loaded()
    cleaned = (text or "").strip()

    if _PIPELINE is None:
        return {
            "label": "misleading",
            "credibility_score": 0.5,
            "confidence": "low",
            "model_name": "unavailable",
            "top_positive_terms": [],
            "top_negative_terms": [],
        }

    # Gracefully handle empty or near-empty inputs with a neutral low-confidence score
    if len(cleaned) < 3 or not TOKEN_RE.search(cleaned):
        return {
            "label": "misleading",
            "credibility_score": 0.5,
            "confidence": "low",
            "model_name": _MODEL_NAME,
            "top_positive_terms": [],
            "top_negative_terms": [],
        }

    # Truncate extremely long bodies so inference stays fast and responsive
    inference_text = cleaned[:12000]
    proba = _PIPELINE.predict_proba([inference_text])[0]
    score = float(np.clip(proba[1], 0.0, 1.0))
    label = "credible" if score >= 0.5 else "misleading"
    confidence = _score_to_confidence(score)
    top_pos, top_neg = _compute_term_attributions(inference_text, top_k=top_k_terms)

    return {
        "label": label,
        "credibility_score": round(score, 4),
        "confidence": confidence,
        "model_name": _MODEL_NAME,
        "top_positive_terms": top_pos,
        "top_negative_terms": top_neg,
    }


def get_model_metadata() -> dict[str, Any]:
    """Return full model metrics, model card, dataset report, and load status."""
    _ensure_loaded()
    if _METRICS_CACHE:
        payload = dict(_METRICS_CACHE)
        payload["loaded"] = _PIPELINE is not None
        return payload

    return {
        "loaded": _PIPELINE is not None,
        "active_model": _MODEL_NAME,
        "model_card": {},
        "dataset_report": {},
        "benchmarks": [],
        "metadata_benchmark": None,
        "notes": ["Model metadata file (backend/artifacts/metrics.json) not found. Run python -m app.ml.train."],
    }
