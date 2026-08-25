from __future__ import annotations

import os
import re
from pathlib import Path

import httpx
import numpy as np
import psycopg
from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from pydantic import BaseModel
from psycopg.rows import dict_row

from .store import VectorStore, embed_text

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://tenderpilot:tenderpilot_secret@postgres:5432/tenderpilot",
)
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://host.docker.internal:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:1.5b")
FAISS_DIR = Path(os.getenv("FAISS_DIR", "/data/faiss"))

app = FastAPI(title="TenderPilot RAG")
STORE = VectorStore(FAISS_DIR)
SAMPLE = Path(__file__).resolve().parent.parent / "sample_reglament.txt"


def seed_sample() -> None:
    if STORE.meta:
        return
    if not SAMPLE.exists():
        return
    text = SAMPLE.read_text(encoding="utf-8")
    chunks = chunk_text(text)
    if not chunks:
        return
    vectors = np.vstack([embed_text(c) for c in chunks])
    try:
        with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
            row = conn.execute(
                """
                INSERT INTO knowledge_documents (company_id, title, filename, chunk_count)
                VALUES (1, %s, %s, %s)
                RETURNING id
                """,
                ("Регламент TenderPilot", "sample_reglament.txt", len(chunks)),
            ).fetchone()
            conn.commit()
            doc_id = row["id"]
    except Exception:
        doc_id = 0
    STORE.add(
        vectors,
        [{"doc_id": doc_id, "title": "Регламент TenderPilot", "chunk_index": i, "text": c} for i, c in enumerate(chunks)],
    )


@app.on_event("startup")
def on_start() -> None:
    seed_sample()


def _degenerate(text: str) -> bool:
    text = (text or "").strip()
    if len(text) < 20:
        return True
    if re.search(r"(.)\1{8,}", text):
        return True
    letters = sum(ch.isalpha() for ch in text)
    return letters < 20


def chunk_text(text: str, size: int = 500, overlap: int = 80) -> list[str]:
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []
    chunks = []
    i = 0
    while i < len(text):
        chunks.append(text[i : i + size])
        i += size - overlap
    return [c for c in chunks if len(c) > 40]


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "chunks": len(STORE.meta), "faiss": STORE.index is not None}


@app.get("/api/ai/rag/documents")
def list_docs() -> dict:
    with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
        rows = conn.execute(
            "SELECT id, title, filename, chunk_count, created_at FROM knowledge_documents ORDER BY id DESC"
        ).fetchall()
        for row in rows:
            row["created_at"] = row["created_at"].isoformat()
    return {"items": rows}


@app.post("/api/ai/rag/documents")
async def upload_doc(
    file: UploadFile = File(...),
    title: str = Form(default=""),
    x_company_id: str | None = Header(default=None),
) -> dict:
    raw = (await file.read()).decode("utf-8", errors="ignore")
    chunks = chunk_text(raw)
    if not chunks:
        raise HTTPException(400, "не удалось выделить фрагменты текста")
    vectors = np.vstack([embed_text(c) for c in chunks])
    doc_title = title.strip() or (file.filename or "document")
    company_id = int(x_company_id or "1")
    with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
        row = conn.execute(
            """
            INSERT INTO knowledge_documents (company_id, title, filename, chunk_count)
            VALUES (%s, %s, %s, %s)
            RETURNING id
            """,
            (company_id, doc_title, file.filename, len(chunks)),
        ).fetchone()
        conn.commit()
        doc_id = row["id"]
    metas = [
        {"doc_id": doc_id, "title": doc_title, "chunk_index": i, "text": chunk}
        for i, chunk in enumerate(chunks)
    ]
    STORE.add(vectors, metas)
    return {"id": doc_id, "title": doc_title, "chunk_count": len(chunks)}


class QueryIn(BaseModel):
    question: str
    k: int = 4


@app.post("/api/ai/rag/query")
async def query(payload: QueryIn) -> dict:
    question = payload.question.strip()
    if len(question) < 4:
        raise HTTPException(400, "слишком короткий вопрос")
    hits = STORE.search(embed_text(question), k=payload.k)
    if not hits:
        raise HTTPException(404, "база знаний пуста — загрузите регламент")
    context = "\n\n".join(f"[{i+1}] {h[1]['text']}" for i, h in enumerate(hits))
    prompt = (
        "Ответь на вопрос сотрудника строго по фрагментам регламента. "
        "Если ответа нет во фрагментах — так и скажи. Цитируй номер фрагмента.\n\n"
        f"Фрагменты:\n{context}\n\nВопрос: {question}\nОтвет:"
    )
    try:
        async with httpx.AsyncClient(timeout=90.0) as client:
            resp = await client.post(
                f"{OLLAMA_URL}/api/chat",
                json={
                    "model": OLLAMA_MODEL,
                    "stream": False,
                    "messages": [{"role": "user", "content": prompt}],
                    "options": {"temperature": 0.1, "num_predict": 280},
                },
            )
            resp.raise_for_status()
            answer = (resp.json().get("message") or {}).get("content") or ""
    except httpx.HTTPError as exc:
        raise HTTPException(502, f"Ollama недоступна: {exc}") from exc
    if _degenerate(answer):
        answer = (
            "Модель дала неустойчивый ответ, поэтому ниже — релевантные фрагменты регламента:\n\n"
            + "\n\n".join(h[1]["text"] for h in hits[:3])
        )
    best = hits[0][1]
    return {
        "answer": answer.strip(),
        "source_excerpt": best.get("text"),
        "source_title": best.get("title"),
        "hits": [
            {"score": round(score, 4), "title": m["title"], "excerpt": m["text"][:400]}
            for score, m in hits
        ],
    }
