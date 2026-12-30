"""Pluggable embedding and lexical scoring providers for the RAG engine.

Default mode is zero-install hybrid TF-IDF + BM25 scoring powered by
scikit-learn and numpy. Optional dense embedding providers (Gemini, OpenAI)
use httpx REST calls directly and gracefully fall back to TF-IDF + BM25 if
no API key is configured or a request fails.
"""

from __future__ import annotations

import logging
import math
import os
import re
from abc import ABC, abstractmethod
from collections import Counter
from typing import Any

import httpx
import numpy as np
from scipy import sparse
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer

logger = logging.getLogger(__name__)

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_BM25_STOPWORDS = frozenset(ENGLISH_STOP_WORDS)


def _tokenize(text: str) -> list[str]:
    """Tokenize text into lowercase alphanumeric terms without English stopwords."""
    if not text:
        return []
    tokens = _TOKEN_RE.findall(text.lower())
    filtered = [t for t in tokens if t not in _BM25_STOPWORDS and (len(t) > 1 or t.isdigit())]
    return filtered if filtered else [t for t in tokens if len(t) > 1]


def _l2_normalize_rows(matrix: np.ndarray) -> np.ndarray:
    """L2-normalize a 2D float32 array row-wise."""
    if matrix.size == 0:
        return matrix.astype(np.float32)
    arr = np.asarray(matrix, dtype=np.float32)
    if arr.ndim == 1:
        norm = float(np.linalg.norm(arr))
        return arr / norm if norm > 1e-12 else arr
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    norms = np.where(norms > 1e-12, norms, 1.0)
    return arr / norms


class TfidfBM25Embedder:
    """Zero-install lexical scorer combining TF-IDF cosine and BM25 scores."""

    def __init__(
        self,
        max_features: int = 50000,
        ngram_range: tuple[int, int] = (1, 2),
        k1: float = 1.5,
        b: float = 0.75,
        tfidf_weight: float = 0.55,
        bm25_weight: float = 0.45,
    ) -> None:
        self.max_features = max_features
        self.ngram_range = ngram_range
        self.k1 = k1
        self.b = b
        self.tfidf_weight = tfidf_weight
        self.bm25_weight = bm25_weight

        self.vectorizer: TfidfVectorizer | None = None
        self.matrix: sparse.csr_matrix | None = None

        # BM25 structures
        self.doc_count: int = 0
        self.avg_doc_len: float = 0.0
        self.doc_lengths: np.ndarray = np.empty(0, dtype=np.float32)
        self.idf: dict[str, float] = {}
        self.postings: dict[str, list[tuple[int, int]]] = {}

    @property
    def is_fitted(self) -> bool:
        return self.doc_count > 0 and self.matrix is not None

    def fit(self, texts: list[str]) -> "TfidfBM25Embedder":
        """Fit TF-IDF and BM25 indexes over the given document corpus."""
        n = len(texts)
        if n == 0:
            self.vectorizer = None
            self.matrix = None
            self.doc_count = 0
            self.avg_doc_len = 0.0
            self.doc_lengths = np.empty(0, dtype=np.float32)
            self.idf = {}
            self.postings = {}
            return self

        cleaned = [t if isinstance(t, str) else "" for t in texts]

        # Fit TF-IDF safely even on very small or stopword-only corpora.
        try:
            vec = TfidfVectorizer(
                max_features=self.max_features,
                ngram_range=self.ngram_range,
                sublinear_tf=True,
                strip_accents="unicode",
                stop_words="english",
                min_df=1,
                token_pattern=r"(?u)\b[a-zA-Z0-9][a-zA-Z0-9'-]*\b",
            )
            mat = vec.fit_transform(cleaned)
        except ValueError:
            vec = TfidfVectorizer(
                max_features=self.max_features,
                ngram_range=(1, 1),
                sublinear_tf=True,
                min_df=1,
                token_pattern=r"(?u)\b\w+\b",
            )
            try:
                mat = vec.fit_transform(cleaned)
            except ValueError:
                vec = None
                mat = sparse.csr_matrix((n, 0), dtype=np.float32)

        self.vectorizer = vec
        self.matrix = mat.tocsr().astype(np.float32) if mat is not None else None

        # Fit BM25 inverted index.
        self.doc_count = n
        lengths = np.zeros(n, dtype=np.float32)
        postings: dict[str, list[tuple[int, int]]] = {}
        for idx, text in enumerate(cleaned):
            tokens = _tokenize(text)
            lengths[idx] = float(len(tokens))
            if not tokens:
                continue
            counts = Counter(tokens)
            for term, freq in counts.items():
                postings.setdefault(term, []).append((idx, freq))

        self.doc_lengths = lengths
        mean_len = float(lengths.mean()) if n > 0 else 0.0
        self.avg_doc_len = mean_len if mean_len > 0 else 1.0
        self.postings = postings
        self.idf = {
            term: math.log((n - len(plist) + 0.5) / (len(plist) + 0.5) + 1.0)
            for term, plist in postings.items()
        }
        return self

    def score_tfidf(self, query: str) -> np.ndarray:
        """Compute TF-IDF cosine similarity scores in [0, 1]."""
        if self.doc_count == 0:
            return np.empty(0, dtype=np.float32)
        if self.vectorizer is None or self.matrix is None or self.matrix.shape[1] == 0:
            return np.zeros(self.doc_count, dtype=np.float32)
        q_vec = self.vectorizer.transform([query])
        if q_vec.nnz == 0:
            return np.zeros(self.doc_count, dtype=np.float32)
        sims = (self.matrix @ q_vec.T).toarray().ravel()
        return np.clip(sims.astype(np.float32), 0.0, 1.0)

    def score_bm25(self, query: str) -> np.ndarray:
        """Compute normalized BM25 scores in [0, 1]."""
        if self.doc_count == 0:
            return np.empty(0, dtype=np.float32)
        q_tokens = _tokenize(query)
        if not q_tokens:
            return np.zeros(self.doc_count, dtype=np.float32)

        scores = np.zeros(self.doc_count, dtype=np.float32)
        unique_q = set(q_tokens)
        max_possible_idf = 0.0

        for term in unique_q:
            idf = self.idf.get(term)
            if idf is None:
                continue
            max_possible_idf += idf
            for doc_idx, tf in self.postings[term]:
                dl = float(self.doc_lengths[doc_idx])
                denom = tf + self.k1 * (1.0 - self.b + self.b * (dl / self.avg_doc_len))
                scores[doc_idx] += idf * ((tf * (self.k1 + 1.0)) / max(denom, 1e-6))

        if max_possible_idf <= 1e-9 or float(scores.max()) <= 1e-9:
            return np.zeros(self.doc_count, dtype=np.float32)

        # Normalize using both theoretical ceiling (scaled) and observed max
        # so weak accidental single-word overlaps do not inflate to 1.0.
        obs_max = float(scores.max())
        theory_scale = max_possible_idf * (self.k1 + 1.0) * 0.65
        denom_scale = max(obs_max, theory_scale)
        return np.clip(scores / denom_scale, 0.0, 1.0)

    def score(self, query: str) -> np.ndarray:
        """Compute hybrid TF-IDF + BM25 lexical similarity scores in [0, 1]."""
        if self.doc_count == 0 or not query or not query.strip():
            return np.zeros(self.doc_count, dtype=np.float32)

        tfidf = self.score_tfidf(query)
        bm25 = self.score_bm25(query)
        combined = self.tfidf_weight * tfidf + self.bm25_weight * bm25
        return np.clip(combined, 0.0, 1.0)

    def export_bm25_state(self) -> dict[str, Any]:
        """Serialize BM25 state to a JSON-friendly dictionary."""
        return {
            "doc_count": self.doc_count,
            "avg_doc_len": self.avg_doc_len,
            "doc_lengths": self.doc_lengths.tolist(),
            "idf": self.idf,
            "postings": self.postings,
            "k1": self.k1,
            "b": self.b,
            "tfidf_weight": self.tfidf_weight,
            "bm25_weight": self.bm25_weight,
        }

    def load_bm25_state(self, state: dict[str, Any]) -> None:
        """Restore BM25 state from a serialized dictionary."""
        self.doc_count = int(state.get("doc_count", 0))
        self.avg_doc_len = float(state.get("avg_doc_len", 1.0))
        self.doc_lengths = np.asarray(state.get("doc_lengths", []), dtype=np.float32)
        self.idf = {str(k): float(v) for k, v in state.get("idf", {}).items()}
        self.postings = {
            str(k): [(int(pair[0]), int(pair[1])) for pair in v]
            for k, v in state.get("postings", {}).items()
        }
        self.k1 = float(state.get("k1", self.k1))
        self.b = float(state.get("b", self.b))
        self.tfidf_weight = float(state.get("tfidf_weight", self.tfidf_weight))
        self.bm25_weight = float(state.get("bm25_weight", self.bm25_weight))


class BaseDenseEmbedder(ABC):
    """Abstract dense embedding provider backed by REST API calls."""

    mode: str

    @abstractmethod
    def embed_texts(self, texts: list[str]) -> np.ndarray:
        """Embed a batch of documents, returning L2-normalized float32 rows."""

    def embed_query(self, query: str) -> np.ndarray:
        """Embed a single query string, returning a 1D L2-normalized float32 vector."""
        vectors = self.embed_texts([query])
        return vectors[0]


class GeminiEmbeddingProvider(BaseDenseEmbedder):
    """Google Gemini REST embedding provider using httpx."""

    def __init__(
        self,
        api_key: str,
        model: str = "text-embedding-004",
        timeout: float = 20.0,
        batch_size: int = 64,
    ) -> None:
        self.api_key = api_key.strip()
        self.model = model.strip() or "text-embedding-004"
        self.timeout = timeout
        self.batch_size = max(1, min(batch_size, 100))
        self.mode = f"gemini:{self.model}"

    def _call_batch(self, batch: list[str], task_type: str = "RETRIEVAL_DOCUMENT") -> np.ndarray:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:batchEmbedContents"
        )
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self.api_key,
        }
        payload = {
            "requests": [
                {
                    "model": f"models/{self.model}",
                    "content": {"parts": [{"text": text[:4000]}]},
                    "taskType": task_type,
                }
                for text in batch
            ]
        }
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()

        embeddings = data.get("embeddings")
        if not isinstance(embeddings, list) or len(embeddings) != len(batch):
            raise ValueError("Unexpected Gemini embeddings response shape")

        rows = [item["values"] for item in embeddings]
        return _l2_normalize_rows(np.asarray(rows, dtype=np.float32))

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.empty((0, 0), dtype=np.float32)
        parts: list[np.ndarray] = []
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start : start + self.batch_size]
            parts.append(self._call_batch(batch, task_type="RETRIEVAL_DOCUMENT"))
        return np.vstack(parts)

    def embed_query(self, query: str) -> np.ndarray:
        return self._call_batch([query], task_type="RETRIEVAL_QUERY")[0]


class OpenAIEmbeddingProvider(BaseDenseEmbedder):
    """OpenAI REST embedding provider using httpx."""

    def __init__(
        self,
        api_key: str,
        model: str = "text-embedding-3-small",
        timeout: float = 20.0,
        batch_size: int = 64,
    ) -> None:
        self.api_key = api_key.strip()
        self.model = model.strip() or "text-embedding-3-small"
        self.timeout = timeout
        self.batch_size = max(1, min(batch_size, 256))
        self.mode = f"openai:{self.model}"

    def _call_batch(self, batch: list[str]) -> np.ndarray:
        url = "https://api.openai.com/v1/embeddings"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "input": [text[:8000] for text in batch],
        }
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()

        items = data.get("data")
        if not isinstance(items, list) or len(items) != len(batch):
            raise ValueError("Unexpected OpenAI embeddings response shape")

        items_sorted = sorted(items, key=lambda x: x.get("index", 0))
        rows = [item["embedding"] for item in items_sorted]
        return _l2_normalize_rows(np.asarray(rows, dtype=np.float32))

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.empty((0, 0), dtype=np.float32)
        parts: list[np.ndarray] = []
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start : start + self.batch_size]
            parts.append(self._call_batch(batch))
        return np.vstack(parts)


def _load_settings() -> Any | None:
    try:
        from app.core.config import settings  # type: ignore
        return settings
    except Exception:
        return None


def _resolve_setting(explicit: str | None, attr_name: str, env_name: str, default: str = "") -> str:
    if explicit is not None:
        return explicit
    cfg = _load_settings()
    if cfg is not None:
        val = getattr(cfg, attr_name, None)
        if val is not None:
            return str(val)
    return os.getenv(env_name, default)


def get_embedding_provider(
    provider_name: str | None = None,
    gemini_key: str | None = None,
    openai_key: str | None = None,
    gemini_model: str | None = None,
    openai_model: str | None = None,
) -> BaseDenseEmbedder | None:
    """Return a configured dense embedding provider, or None to use TF-IDF + BM25.

    Gracefully falls back to None (TF-IDF + BM25) when the requested provider's
    API key is missing or the provider name is unknown.
    """
    choice = _resolve_setting(provider_name, "EMBEDDING_PROVIDER", "EMBEDDING_PROVIDER", "tfidf")
    choice = choice.strip().lower()

    if choice in ("", "tfidf", "tfidf_bm25", "bm25", "lexical", "none"):
        return None

    if choice == "gemini":
        key = _resolve_setting(gemini_key, "GEMINI_API_KEY", "GEMINI_API_KEY", "")
        if not key.strip():
            logger.warning("EMBEDDING_PROVIDER=gemini requested, but GEMINI_API_KEY is empty; falling back to TF-IDF+BM25.")
            return None
        model = os.getenv("GEMINI_EMBEDDING_MODEL", gemini_model or "text-embedding-004")
        return GeminiEmbeddingProvider(api_key=key, model=model)

    if choice == "openai":
        key = _resolve_setting(openai_key, "OPENAI_API_KEY", "OPENAI_API_KEY", "")
        if not key.strip():
            logger.warning("EMBEDDING_PROVIDER=openai requested, but OPENAI_API_KEY is empty; falling back to TF-IDF+BM25.")
            return None
        model = os.getenv("OPENAI_EMBEDDING_MODEL", openai_model or "text-embedding-3-small")
        return OpenAIEmbeddingProvider(api_key=key, model=model)

    logger.warning("Unknown EMBEDDING_PROVIDER=%r; falling back to TF-IDF+BM25.", choice)
    return None
