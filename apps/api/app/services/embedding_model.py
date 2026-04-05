from __future__ import annotations

import math
import re
from hashlib import md5
from typing import Protocol

from app.settings import Settings


class EmbeddingModel(Protocol):
    backend: str
    model_name: str

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class HashEmbeddingModel:
    """Deterministic local embedding fallback for tests and offline development."""

    backend = "hash"
    model_name = "hash-embedding-v1"

    def __init__(self, dimension: int = 192) -> None:
        self.dimension = dimension

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_text(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed_text(text)

    def _embed_text(self, text: str) -> list[float]:
        tokens = _tokenize(text)
        vector = [0.0] * self.dimension
        if not tokens:
            return vector

        for token in tokens:
            digest = md5(token.encode("utf-8")).hexdigest()
            index = int(digest[:8], 16) % self.dimension
            sign = 1.0 if int(digest[8:10], 16) % 2 == 0 else -1.0
            vector[index] += sign

        return _normalize(vector)


class OpenAIEmbeddingModel:
    backend = "openai"

    def __init__(self, settings: Settings) -> None:
        try:
            from openai import OpenAI
        except ImportError as error:
            raise RuntimeError("OpenAI SDK is not installed. Run `pip install -e .` in apps/api first.") from error

        if not settings.openai_embedding_api_key or not settings.openai_embedding_model:
            raise RuntimeError("Embedding model is not configured.")

        self.client = OpenAI(
            api_key=settings.openai_embedding_api_key,
            base_url=settings.openai_embedding_base_url,
            timeout=settings.openai_timeout_seconds,
        )
        self.model_name = settings.openai_embedding_model
        self._fallback = HashEmbeddingModel()

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []

        try:
            response = self.client.embeddings.create(model=self.model_name, input=texts)
            return [list(item.embedding) for item in response.data]
        except Exception:
            return self._fallback.embed_documents(texts)

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]


def build_embedding_model(settings: Settings) -> EmbeddingModel:
    if settings.openai_embedding_api_key and settings.openai_embedding_model:
        return OpenAIEmbeddingModel(settings)
    return HashEmbeddingModel()


def cosine_similarity(left: list[float], right: list[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    dot_product = sum(left_item * right_item for left_item, right_item in zip(left, right, strict=False))
    return dot_product / (left_norm * right_norm)


def _normalize(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(value * value for value in vector))
    if norm == 0:
        return vector
    return [value / norm for value in vector]


def _tokenize(text: str) -> list[str]:
    lowered = text.lower()
    chunks = re.findall(r"[\u4e00-\u9fff]+|[a-z0-9_]+", lowered)
    tokens: list[str] = []
    for chunk in chunks:
        if re.fullmatch(r"[\u4e00-\u9fff]+", chunk):
            tokens.extend(list(chunk))
            if len(chunk) > 1:
                tokens.extend(chunk[index : index + 2] for index in range(len(chunk) - 1))
        else:
            tokens.append(chunk)
    return tokens
