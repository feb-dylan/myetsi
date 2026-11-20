"""Text embedder interface + the local multilingual-e5-small implementation.

Runs on the CPU in this process: no API quota, and neither textbook text nor student
questions leave the server. e5 requires the "query: " / "passage: " prefixes.
"""

import threading
from abc import ABC, abstractmethod
from pathlib import Path

import numpy as np
import torch

REQUIRED_FILES = ("model.safetensors", "tokenizer.json")


class EmbeddingModelNotFoundError(FileNotFoundError):
    pass


class TextEmbedder(ABC):
    name: str = "unknown"
    dim: int = 0

    @abstractmethod
    def embed_passages(self, texts: list[str]) -> np.ndarray:
        """(n, dim) float32, L2-normalized."""

    @abstractmethod
    def embed_query(self, text: str) -> np.ndarray:
        """(dim,) float32, L2-normalized."""


class E5Embedder(TextEmbedder):
    dim = 384
    batch_size = 16
    max_tokens = 512

    def __init__(self, model_dir: Path, *, num_threads: int | None = None):
        missing = [f for f in REQUIRED_FILES if not (model_dir / f).is_file()]
        if missing:
            raise EmbeddingModelNotFoundError(
                f"Embedding model files missing in {model_dir}: {', '.join(missing)}. "
                "Run `python -m scripts.download_models` in backend/."
            )
        from tokenizers import Tokenizer

        from app.services.rag.e5_model import load_encoder

        if num_threads:
            torch.set_num_threads(num_threads)
        self.name = f"intfloat/{model_dir.name.removeprefix('intfloat-')}"
        self._tokenizer = Tokenizer.from_file(str(model_dir / "tokenizer.json"))
        self._tokenizer.enable_truncation(self.max_tokens)
        self._tokenizer.enable_padding(pad_id=1, pad_token="<pad>")
        self._model = load_encoder(model_dir / "model.safetensors")
        self._lock = threading.Lock()

    def _embed(self, texts: list[str]) -> np.ndarray:
        from app.services.rag.e5_model import mean_pool

        out: list[np.ndarray] = []
        for start in range(0, len(texts), self.batch_size):
            encodings = self._tokenizer.encode_batch(texts[start : start + self.batch_size])
            ids = torch.tensor([e.ids for e in encodings])
            mask = torch.tensor([e.attention_mask for e in encodings])
            with self._lock:
                vectors = mean_pool(self._model(ids, mask), mask)
            out.append(torch.nn.functional.normalize(vectors, dim=-1).numpy())
        if not out:
            return np.zeros((0, self.dim), dtype=np.float32)
        return np.concatenate(out).astype(np.float32)

    def embed_passages(self, texts: list[str]) -> np.ndarray:
        return self._embed([f"passage: {t}" for t in texts])

    def embed_query(self, text: str) -> np.ndarray:
        return self._embed([f"query: {text}"])[0]


def build_embedder(engine: str, model_dir: Path) -> TextEmbedder | None:
    if engine == "none":
        return None
    if engine == "e5":
        return E5Embedder(model_dir)
    raise ValueError(f"Unknown embedding engine: {engine!r}")
