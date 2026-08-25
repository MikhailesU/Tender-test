"""Train a tiny bag-of-words linear classifier on the synthetic TZ dataset."""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

import torch
from torch import nn
from torch.utils.data import DataLoader, Dataset

LABELS = ["web", "mobile", "design", "analytics", "marketing"]
LABEL2ID = {k: i for i, k in enumerate(LABELS)}
TOKEN_RE = re.compile(r"[а-яёa-z0-9+#]+", re.I)


def tokenize(text: str) -> list[str]:
    return TOKEN_RE.findall(text.lower())


class Vocab:
    def __init__(self, min_freq: int = 2) -> None:
        self.min_freq = min_freq
        self.stoi = {"<pad>": 0, "<unk>": 1}

    def build(self, texts: list[str]) -> None:
        cnt: Counter[str] = Counter()
        for t in texts:
            cnt.update(tokenize(t))
        for tok, n in cnt.most_common():
            if n >= self.min_freq and tok not in self.stoi:
                self.stoi[tok] = len(self.stoi)

    def encode(self, text: str, max_len: int = 80) -> list[int]:
        ids = [self.stoi.get(tok, 1) for tok in tokenize(text)][:max_len]
        if len(ids) < max_len:
            ids += [0] * (max_len - len(ids))
        return ids


class TzDataset(Dataset):
    def __init__(self, rows: list[dict], vocab: Vocab) -> None:
        self.rows = rows
        self.vocab = vocab

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, idx: int):
        row = self.rows[idx]
        x = torch.tensor(self.vocab.encode(row["text"]), dtype=torch.long)
        y = torch.tensor(LABEL2ID[row["label"]], dtype=torch.long)
        return x, y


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


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    data = json.loads((root / "data" / "dataset.json").read_text(encoding="utf-8"))
    vocab = Vocab()
    vocab.build([r["text"] for r in data])
    n = len(data)
    train, val = data[: int(n * 0.85)], data[int(n * 0.85) :]
    model = BowClf(len(vocab.stoi))
    opt = torch.optim.Adam(model.parameters(), lr=1e-3)
    loss_fn = nn.CrossEntropyLoss()
    loader = DataLoader(TzDataset(train, vocab), batch_size=32, shuffle=True)
    for epoch in range(8):
        model.train()
        total = 0.0
        for x, y in loader:
            opt.zero_grad()
            logits = model(x)
            loss = loss_fn(logits, y)
            loss.backward()
            opt.step()
            total += float(loss) * len(x)
        print(f"epoch {epoch+1} loss={total/len(train):.4f}")
    model.eval()
    correct = 0
    with torch.no_grad():
        for x, y in DataLoader(TzDataset(val, vocab), batch_size=64):
            pred = model(x).argmax(dim=1)
            correct += int((pred == y).sum())
    acc = correct / max(len(val), 1)
    print(f"val_acc={acc:.3f}")
    out = root / "weights" / "model.pt"
    out.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"state_dict": model.state_dict(), "stoi": vocab.stoi, "labels": LABELS}, out)
    print(f"saved {out}")


if __name__ == "__main__":
    main()
