"""Fake News Detection ML pipeline package."""

from .predictor import get_model_metadata, is_model_loaded, predict_text

__all__ = ["predict_text", "get_model_metadata", "is_model_loaded"]
