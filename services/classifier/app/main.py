from __future__ import annotations

import re
from pathlib import Path

import torch
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from torch import nn

LABELS = ["web", "mobile", "design", "analytics", "marketing"]
LABEL_RU = {
    "web": "Веб-разработка",
    "mobile": "Мобильное приложение",
    "design": "Дизайн",
    "analytics": "Аналитика",
    "marketing": "Маркетинг",
}
TOKEN_RE = re.compile(r"[а-яёa-z0-9+#]+", re.I)
WEIGHTS = Path(__file__).resolve().parent.parent / "weights" / "model.pt"


class BowClf(nn.Module):
    def __init__(self, vocab_size: int, dim: int = 64, n_classes: int = 5) -> None:
        super().__init__()
        self.emb = nn.Embedding(vocab_size, dim, padding_idx=0)
        self.fc = nn.Sequential(
            nn.Linear(dim, 64),
            nn.ReLU(),
            nn.Dropout(0.2),
            nn.Linear(64, n_classes),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        mask = (x != 0).float().unsqueeze(-1)
        e = self.emb(x) * mask
        denom = mask.sum(dim=1).clamp(min=1.0)
        pooled = e.sum(dim=1) / denom
        return self.fc(pooled)


def encode(text: str, stoi: dict[str, int], max_len: int = 80) -> torch.Tensor:
    ids = [stoi.get(tok, 1) for tok in TOKEN_RE.findall(text.lower())][:max_len]
    ids += [0] * (max_len - len(ids))
    return torch.tensor([ids], dtype=torch.long)


class ClassifyIn(BaseModel):
    text: str


app = FastAPI(title="TenderPilot Classifier")
BUNDLE = None


@app.on_event("startup")
def load_model() -> None:
    global BUNDLE
    if not WEIGHTS.exists():
        raise RuntimeError(f"weights not found: {WEIGHTS}")
    blob = torch.load(WEIGHTS, map_location="cpu", weights_only=False)
    model = BowClf(len(blob["stoi"]))
    model.load_state_dict(blob["state_dict"])
    model.eval()
    BUNDLE = {"model": model, "stoi": blob["stoi"], "labels": blob["labels"]}


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "ready": BUNDLE is not None}


@app.post("/api/ai/classify")
def classify(payload: ClassifyIn) -> dict:
    if BUNDLE is None:
        raise HTTPException(503, "модель не загружена")
    text = payload.text.strip()
    if len(text) < 10:
        raise HTTPException(400, "слишком короткий текст ТЗ")
    with torch.no_grad():
        logits = BUNDLE["model"](encode(text, BUNDLE["stoi"]))
        probs = torch.softmax(logits, dim=1)[0]
    scores = {
        LABEL_RU[lab]: round(float(probs[i]), 4)
        for i, lab in enumerate(BUNDLE["labels"])
    }
    best_i = int(probs.argmax())
    best = BUNDLE["labels"][best_i]
    return {"label": best, "label_ru": LABEL_RU[best], "scores": scores}
