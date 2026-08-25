from __future__ import annotations

import io
import json
import os
import re
from typing import Any

import httpx
from fastapi import FastAPI, File, HTTPException, UploadFile
from pypdf import PdfReader

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://host.docker.internal:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:1.5b")

PROMPT = """Ты аналитик тендерной документации. По тексту извещения/контракта верни СТРОГО JSON:
{{
  "contract_amount": number | null,
  "currency": "RUB" | "USD" | "EUR" | null,
  "deadlines": "краткое описание сроков",
  "requirements": ["требование 1", "..."],
  "penalties": ["штраф 1", "..."],
  "raw_summary": "3-5 предложений выжимки"
}}
Не выдумывай цифры, которых нет в тексте. Если данных нет — null или пустой массив.
Текст:
\"\"\"{text}\"\"\"
"""

app = FastAPI(title="TenderPilot Summarizer")


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "model": OLLAMA_MODEL}


def extract_pdf(data: bytes) -> str:
    reader = PdfReader(io.BytesIO(data))
    parts = []
    for page in reader.pages:
        parts.append(page.extract_text() or "")
    text = "\n".join(parts).strip()
    return re.sub(r"[ \t]+", " ", text)


def parse_json_loose(raw: str) -> dict[str, Any]:
    raw = raw.strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", raw, re.S)
        if match:
            return json.loads(match.group(0))
        raise


@app.post("/api/ai/summarize")
async def summarize(file: UploadFile = File(...)) -> dict:
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(400, "нужен PDF-файл")
    data = await file.read()
    if len(data) > 20 * 1024 * 1024:
        raise HTTPException(413, "файл слишком большой")
    try:
        text = extract_pdf(data)
    except Exception as exc:
        raise HTTPException(400, f"не удалось прочитать PDF: {exc}") from exc
    if len(text) < 40:
        raise HTTPException(422, "в PDF почти нет текста (возможно скан без OCR)")
    clipped = text[:12000]
    payload = {
        "model": OLLAMA_MODEL,
        "stream": False,
        "format": "json",
        "messages": [
            {"role": "user", "content": PROMPT.format(text=clipped)},
        ],
        "options": {"temperature": 0.1},
    }
    last_error = None
    body = {}
    for attempt in range(2):
        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                resp = await client.post(f"{OLLAMA_URL}/api/chat", json=payload)
                resp.raise_for_status()
                body = resp.json()
                last_error = None
                break
        except httpx.HTTPError as exc:
            last_error = exc
            if attempt == 0:
                continue
    if last_error:
        raise HTTPException(502, f"Ollama недоступна: {last_error}") from last_error
    content = (body.get("message") or {}).get("content") or ""
    try:
        parsed = parse_json_loose(content)
    except Exception as exc:
        raise HTTPException(502, f"модель вернула не-JSON: {content[:400]}") from exc
    return {
        "filename": file.filename,
        "chars": len(text),
        "contract_amount": parsed.get("contract_amount"),
        "currency": parsed.get("currency") or "RUB",
        "deadlines": parsed.get("deadlines") or "",
        "requirements": parsed.get("requirements") or [],
        "penalties": parsed.get("penalties") or [],
        "raw_summary": parsed.get("raw_summary") or "",
    }
