from __future__ import annotations

import hashlib
import json
import math
import os
import re
from pathlib import Path
from typing import Any

import numpy as np

DIM = 256

try:
    import faiss  # type: ignore

    HAS_FAISS = True
except Exception:  # pragma: no cover
    faiss = None
    HAS_FAISS = False


def tokenize(text: str) -> list[str]:
    return re.findall(r"[а-яёa-z0-9]+", text.lower())


def embed_text(text: str, dim: int = DIM) -> np.ndarray:
    vec = np.zeros(dim, dtype=np.float32)
    toks = tokenize(text)
    if not toks:
        return vec
    for i, tok in enumerate(toks):
        digest = hashlib.blake2b(tok.encode(), digest_size=8).digest()
        idx = int.from_bytes(digest, "little") % dim
        sign = 1.0 if digest[-1] % 2 == 0 else -1.0
        vec[idx] += sign * (1.0 + 0.1 * math.log1p(i + 1))
        if i + 1 < len(toks):
            bigram = f"{tok}_{toks[i+1]}"
            d2 = hashlib.blake2b(bigram.encode(), digest_size=8).digest()
            idx2 = int.from_bytes(d2, "little") % dim
            vec[idx2] += 0.5
    n = np.linalg.norm(vec)
    if n > 0:
        vec /= n
    return vec


class VectorStore:
    def __init__(self, directory: Path, dim: int = DIM) -> None:
        self.directory = directory
        self.dim = dim
        self.directory.mkdir(parents=True, exist_ok=True)
        self.meta_path = self.directory / "meta.json"
        self.index_path = self.directory / "index.faiss"
        self.numpy_path = self.directory / "index.npy"
        self.meta: list[dict[str, Any]] = []
        self.vectors: np.ndarray | None = None
        self.index = None
        self._load()

    def _load(self) -> None:
        if self.meta_path.exists():
            self.meta = json.loads(self.meta_path.read_text(encoding="utf-8"))
        if HAS_FAISS and self.index_path.exists():
            self.index = faiss.read_index(str(self.index_path))
        elif self.numpy_path.exists():
            self.vectors = np.load(self.numpy_path)

    def _rebuild_faiss(self) -> None:
        if not HAS_FAISS or self.vectors is None or len(self.vectors) == 0:
            return
        index = faiss.IndexFlatIP(self.dim)
        index.add(self.vectors.astype(np.float32))
        self.index = index

    def persist(self) -> None:
        self.meta_path.write_text(json.dumps(self.meta, ensure_ascii=False), encoding="utf-8")
        if self.vectors is not None:
            np.save(self.numpy_path, self.vectors)
        if HAS_FAISS and self.vectors is not None and len(self.vectors) > 0:
            self._rebuild_faiss()
            faiss.write_index(self.index, str(self.index_path))

    def add(self, vectors: np.ndarray, metas: list[dict[str, Any]]) -> None:
        if self.vectors is None or len(self.meta) == 0:
            self.vectors = vectors.astype(np.float32)
        else:
            self.vectors = np.vstack([self.vectors, vectors.astype(np.float32)])
        self.meta.extend(metas)
        self.persist()

    def search(self, query: np.ndarray, k: int = 4) -> list[tuple[float, dict[str, Any]]]:
        if not self.meta:
            return []
        q = query.reshape(1, -1).astype(np.float32)
        k = min(k, len(self.meta))
        if HAS_FAISS and self.index is not None:
            scores, ids = self.index.search(q, k)
            out = []
            for score, idx in zip(scores[0], ids[0]):
                if idx < 0:
                    continue
                out.append((float(score), self.meta[int(idx)]))
            return out
        assert self.vectors is not None
        sims = self.vectors @ q.T
        order = np.argsort(-sims[:, 0])[:k]
        return [(float(sims[i, 0]), self.meta[int(i)]) for i in order]
