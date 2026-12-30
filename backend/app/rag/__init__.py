"""Hybrid Retrieval-Augmented Generation (RAG) evidence engine."""

from .chunker import chunk_text, split_sentences
from .embeddings import (
    BaseDenseEmbedder,
    GeminiEmbeddingProvider,
    OpenAIEmbeddingProvider,
    TfidfBM25Embedder,
    get_embedding_provider,
)
from .retriever import (
    get_evidence_store,
    index_articles,
    index_liar_corpus,
    retrieve,
)
from .store import HybridEvidenceStore

__all__ = [
    "chunk_text",
    "split_sentences",
    "BaseDenseEmbedder",
    "GeminiEmbeddingProvider",
    "OpenAIEmbeddingProvider",
    "TfidfBM25Embedder",
    "get_embedding_provider",
    "HybridEvidenceStore",
    "get_evidence_store",
    "index_liar_corpus",
    "index_articles",
    "retrieve",
]
