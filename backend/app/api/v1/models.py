from __future__ import annotations

import logging

from fastapi import APIRouter

from app.ml.predictor import get_model_metadata
from app.schemas import ModelsResponse

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/models", tags=["models"])


@router.get("", response_model=ModelsResponse)
def get_models_info() -> ModelsResponse:
    """Return active ML model card, dataset report, benchmarks, and metadata comparison."""
    try:
        meta = get_model_metadata()
    except Exception as exc:
        logger.warning("Failed loading model metadata: %s", exc)
        meta = {}

    if not meta:
        return ModelsResponse(
            active_model="unavailable",
            model_card={},
            dataset_report={},
            benchmarks=[],
            metadata_benchmark=None,
            notes=["Model artifact or metrics.json is not yet available."],
        )

    return ModelsResponse(
        active_model=str(meta.get("active_model") or "unavailable"),
        model_card=meta.get("model_card") if isinstance(meta.get("model_card"), dict) else {},
        dataset_report=(
            meta.get("dataset_report") if isinstance(meta.get("dataset_report"), dict) else {}
        ),
        benchmarks=meta.get("benchmarks") if isinstance(meta.get("benchmarks"), list) else [],
        metadata_benchmark=(
            meta.get("metadata_benchmark")
            if isinstance(meta.get("metadata_benchmark"), dict)
            else None
        ),
        notes=meta.get("notes"),
    )
