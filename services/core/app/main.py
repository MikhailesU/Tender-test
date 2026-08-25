from __future__ import annotations

import os
import secrets
import hashlib
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Generator, Optional

import psycopg
from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from psycopg.rows import dict_row
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://tenderpilot:tenderpilot_secret@postgres:5432/tenderpilot",
)

ALLOWED_TRANSITIONS = {
    "draft": {"active"},
    "active": {"won", "lost"},
    "won": {"active", "lost"},
    "lost": {"active", "won"},
}

app = FastAPI(title="TenderPilot Core", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def jsonable(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: jsonable(v) for k, v in value.items()}
    if isinstance(value, list):
        return [jsonable(v) for v in value]
    return value


@contextmanager
def db() -> Generator[psycopg.Connection, None, None]:
    conn = psycopg.connect(DATABASE_URL, row_factory=dict_row)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def require_user(
    x_user_id: Optional[str] = Header(default=None),
    x_company_id: Optional[str] = Header(default=None),
    x_user_role: Optional[str] = Header(default=None),
) -> dict:
    if not x_user_id or not x_company_id:
        raise HTTPException(401, "нет заголовков пользователя")
    try:
        return {"user_id": int(x_user_id), "company_id": int(x_company_id), "role": x_user_role or "manager"}
    except ValueError as exc:
        raise HTTPException(401, "некорректные заголовки") from exc


class TenderIn(BaseModel):
    number: str
    title: str
    description: Optional[str] = None
    customer_company_id: int
    deadline_at: Optional[datetime] = None


class TenderPatch(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    deadline_at: Optional[datetime] = None
    winner_contractor_id: Optional[int] = None


class StatusIn(BaseModel):
    status: str
    reason: str = Field(min_length=3)


class LotIn(BaseModel):
    name: str
    nmck: float = Field(ge=0)
    currency: str = "RUB"


class BidIn(BaseModel):
    company_id: int
    amount: float = Field(ge=0)


class CompanyIn(BaseModel):
    inn: str
    name: str
    email: Optional[str] = None
    phone: Optional[str] = None


class ContractorIn(BaseModel):
    name: str
    inn: Optional[str] = None
    company_id: Optional[int] = None


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/v1/dashboard")
def dashboard(
    x_user_id: Optional[str] = Header(default=None),
    x_company_id: Optional[str] = Header(default=None),
    x_user_role: Optional[str] = Header(default=None),
) -> dict:
    require_user(x_user_id, x_company_id, x_user_role)
    with db() as conn:
        counts = conn.execute(
            """
            SELECT
              COUNT(*) FILTER (WHERE status = 'draft') AS draft,
              COUNT(*) FILTER (WHERE status = 'active') AS active,
              COUNT(*) FILTER (WHERE status = 'won') AS won,
              COUNT(*) FILTER (WHERE status = 'lost') AS lost,
              COUNT(*) AS total
            FROM tenders
            """
        ).fetchone()
        history = conn.execute(
            """
            SELECT h.id, h.tender_id, t.number, t.title, h.old_status, h.new_status,
                   h.reason, h.created_at, u.full_name AS actor
            FROM tender_status_history h
            JOIN tenders t ON t.id = h.tender_id
            LEFT JOIN users u ON u.id = h.user_id
            ORDER BY h.created_at DESC
            LIMIT 12
            """
        ).fetchall()
        top = _top_companies(conn)
        competition = _lot_competition(conn)
    return {
        "counts": jsonable(counts),
        "recent_history": jsonable(history),
        "top_companies": jsonable(top),
        "lot_competition": jsonable(competition),
    }


def _top_companies(conn: psycopg.Connection) -> list:
    return conn.execute(
        """
        SELECT c.id, c.name, c.inn,
               COUNT(DISTINCT t.id) AS won_tenders,
               COALESCE(SUM(l.nmck), 0) AS won_amount
        FROM tenders t
        JOIN contractors ct ON ct.id = t.winner_contractor_id
        JOIN companies c ON c.id = ct.company_id
        JOIN lots l ON l.tender_id = t.id
        WHERE t.status = 'won'
          AND COALESCE(t.updated_at, t.published_at, t.created_at) >= now() - interval '30 days'
        GROUP BY c.id, c.name, c.inn
        ORDER BY won_amount DESC, won_tenders DESC
        LIMIT 3
        """
    ).fetchall()


def _lot_competition(conn: psycopg.Connection) -> list:
    return conn.execute(
        """
        SELECT l.id AS lot_id, t.number AS tender_number, l.name AS lot_name, l.nmck,
               COUNT(b.id) AS bids_count, MIN(b.amount) AS min_bid,
               CASE WHEN l.nmck > 0 THEN ROUND(MIN(b.amount) / l.nmck, 4) ELSE NULL END AS min_bid_to_nmck
        FROM lots l
        JOIN tenders t ON t.id = l.tender_id
        LEFT JOIN bids b ON b.lot_id = l.id
        WHERE COALESCE(t.published_at, t.created_at) >= now() - interval '30 days'
        GROUP BY l.id, t.number, l.name, l.nmck
        HAVING COUNT(b.id) > 0
        ORDER BY bids_count DESC, min_bid_to_nmck ASC
        LIMIT 10
        """
    ).fetchall()


@app.get("/api/v1/analytics/top-companies")
def analytics_top(
    x_user_id: Optional[str] = Header(default=None),
    x_company_id: Optional[str] = Header(default=None),
    x_user_role: Optional[str] = Header(default=None),
) -> dict:
    require_user(x_user_id, x_company_id, x_user_role)
    with db() as conn:
        return {"items": jsonable(_top_companies(conn))}


@app.get("/api/v1/analytics/lot-competition")
def analytics_competition(
    x_user_id: Optional[str] = Header(default=None),
    x_company_id: Optional[str] = Header(default=None),
    x_user_role: Optional[str] = Header(default=None),
) -> dict:
    require_user(x_user_id, x_company_id, x_user_role)
    with db() as conn:
        return {"items": jsonable(_lot_competition(conn))}


@app.get("/api/v1/companies")
def list_companies(
    x_user_id: Optional[str] = Header(default=None),
    x_company_id: Optional[str] = Header(default=None),
    x_user_role: Optional[str] = Header(default=None),
) -> dict:
    require_user(x_user_id, x_company_id, x_user_role)
    with db() as conn:
        rows = conn.execute("SELECT * FROM companies ORDER BY id").fetchall()
    return {"items": jsonable(rows)}


@app.post("/api/v1/companies", status_code=201)
def create_company(
    payload: CompanyIn,
    x_user_id: Optional[str] = Header(default=None),
    x_company_id: Optional[str] = Header(default=None),
    x_user_role: Optional[str] = Header(default=None),
) -> dict:
    require_user(x_user_id, x_company_id, x_user_role)
    with db() as conn:
        row = conn.execute(
            """
            INSERT INTO companies (inn, name, email, phone)
            VALUES (%s, %s, %s, %s)
            RETURNING *
            """,
            (payload.inn, payload.name, payload.email, payload.phone),
        ).fetchone()
    return jsonable(row)


@app.get("/api/v1/contractors")
def list_contractors(
    x_user_id: Optional[str] = Header(default=None),
    x_company_id: Optional[str] = Header(default=None),
    x_user_role: Optional[str] = Header(default=None),
) -> dict:
    require_user(x_user_id, x_company_id, x_user_role)
    with db() as conn:
        rows = conn.execute(
            """
            SELECT ct.*, c.name AS company_name
            FROM contractors ct
            LEFT JOIN companies c ON c.id = ct.company_id
            ORDER BY ct.id
            """
        ).fetchall()
    return {"items": jsonable(rows)}


@app.post("/api/v1/contractors", status_code=201)
def create_contractor(
    payload: ContractorIn,
    x_user_id: Optional[str] = Header(default=None),
    x_company_id: Optional[str] = Header(default=None),
    x_user_role: Optional[str] = Header(default=None),
) -> dict:
    require_user(x_user_id, x_company_id, x_user_role)
    with db() as conn:
        row = conn.execute(
            "INSERT INTO contractors (name, inn, company_id) VALUES (%s, %s, %s) RETURNING *",
            (payload.name, payload.inn, payload.company_id),
        ).fetchone()
    return jsonable(row)


@app.get("/api/v1/tenders")
def list_tenders(
    status: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
    x_user_id: Optional[str] = Header(default=None),
    x_company_id: Optional[str] = Header(default=None),
    x_user_role: Optional[str] = Header(default=None),
) -> dict:
    require_user(x_user_id, x_company_id, x_user_role)
    sql = """
        SELECT t.*, c.name AS customer_name, ct.name AS winner_name,
               (SELECT COALESCE(SUM(nmck),0) FROM lots WHERE tender_id = t.id) AS nmck_sum
        FROM tenders t
        JOIN companies c ON c.id = t.customer_company_id
        LEFT JOIN contractors ct ON ct.id = t.winner_contractor_id
        WHERE 1=1
    """
    params: list[Any] = []
    if status:
        sql += " AND t.status = %s"
        params.append(status)
    if q:
        sql += " AND (t.title ILIKE %s OR t.number ILIKE %s)"
        params.extend([f"%{q}%", f"%{q}%"])
    sql += " ORDER BY t.created_at DESC"
    with db() as conn:
        rows = conn.execute(sql, params).fetchall()
    return {"items": jsonable(rows)}


@app.post("/api/v1/tenders", status_code=201)
def create_tender(
    payload: TenderIn,
    x_user_id: Optional[str] = Header(default=None),
    x_company_id: Optional[str] = Header(default=None),
    x_user_role: Optional[str] = Header(default=None),
) -> dict:
    auth = require_user(x_user_id, x_company_id, x_user_role)
    with db() as conn:
        row = conn.execute(
            """
            INSERT INTO tenders (number, title, description, customer_company_id, status, deadline_at)
            VALUES (%s, %s, %s, %s, 'draft', %s)
            RETURNING *
            """,
            (payload.number, payload.title, payload.description, payload.customer_company_id, payload.deadline_at),
        ).fetchone()
        conn.execute(
            """
            INSERT INTO tender_status_history (tender_id, user_id, old_status, new_status, reason)
            VALUES (%s, %s, NULL, 'draft', 'Создан черновик')
            """,
            (row["id"], auth["user_id"]),
        )
    return jsonable(row)


@app.get("/api/v1/tenders/{tender_id}")
def get_tender(
    tender_id: int,
    x_user_id: Optional[str] = Header(default=None),
    x_company_id: Optional[str] = Header(default=None),
    x_user_role: Optional[str] = Header(default=None),
) -> dict:
    require_user(x_user_id, x_company_id, x_user_role)
    with db() as conn:
        tender = conn.execute(
            """
            SELECT t.*, c.name AS customer_name, ct.name AS winner_name
            FROM tenders t
            JOIN companies c ON c.id = t.customer_company_id
            LEFT JOIN contractors ct ON ct.id = t.winner_contractor_id
            WHERE t.id = %s
            """,
            (tender_id,),
        ).fetchone()
        if not tender:
            raise HTTPException(404, "тендер не найден")
        lots = conn.execute("SELECT * FROM lots WHERE tender_id = %s ORDER BY id", (tender_id,)).fetchall()
        lot_ids = [l["id"] for l in lots]
        bids = []
        if lot_ids:
            bids = conn.execute(
                """
                SELECT b.*, c.name AS company_name
                FROM bids b JOIN companies c ON c.id = b.company_id
                WHERE b.lot_id = ANY(%s)
                ORDER BY b.placed_at
                """,
                (lot_ids,),
            ).fetchall()
        history = conn.execute(
            """
            SELECT h.*, u.full_name AS actor, u.email AS actor_email
            FROM tender_status_history h
            LEFT JOIN users u ON u.id = h.user_id
            WHERE h.tender_id = %s
            ORDER BY h.created_at
            """,
            (tender_id,),
        ).fetchall()
    return {
        "tender": jsonable(tender),
        "lots": jsonable(lots),
        "bids": jsonable(bids),
        "history": jsonable(history),
    }


@app.patch("/api/v1/tenders/{tender_id}")
def patch_tender(
    tender_id: int,
    payload: TenderPatch,
    x_user_id: Optional[str] = Header(default=None),
    x_company_id: Optional[str] = Header(default=None),
    x_user_role: Optional[str] = Header(default=None),
) -> dict:
    require_user(x_user_id, x_company_id, x_user_role)
    fields = payload.model_dump(exclude_unset=True)
    if not fields:
        raise HTTPException(400, "нечего обновлять")
    sets = []
    params: list[Any] = []
    for key, val in fields.items():
        sets.append(f"{key} = %s")
        params.append(val)
    sets.append("updated_at = now()")
    params.append(tender_id)
    with db() as conn:
        row = conn.execute(
            f"UPDATE tenders SET {', '.join(sets)} WHERE id = %s RETURNING *",
            params,
        ).fetchone()
        if not row:
            raise HTTPException(404, "тендер не найден")
    return jsonable(row)


@app.patch("/api/v1/tenders/{tender_id}/status")
def change_status(
    tender_id: int,
    payload: StatusIn,
    x_user_id: Optional[str] = Header(default=None),
    x_company_id: Optional[str] = Header(default=None),
    x_user_role: Optional[str] = Header(default=None),
) -> dict:
    auth = require_user(x_user_id, x_company_id, x_user_role)
    new_status = payload.status
    if new_status not in ALLOWED_TRANSITIONS:
        raise HTTPException(400, "неизвестный статус")
    with db() as conn:
        tender = conn.execute("SELECT * FROM tenders WHERE id = %s", (tender_id,)).fetchone()
        if not tender:
            raise HTTPException(404, "тендер не найден")
        old = tender["status"]
        if new_status == old:
            raise HTTPException(400, "статус уже установлен")
        allowed = ALLOWED_TRANSITIONS.get(old, set())
        if new_status not in allowed:
            raise HTTPException(400, f"нельзя перейти из {old} в {new_status}")
        if old in {"won", "lost"} and len(payload.reason.strip()) < 3:
            raise HTTPException(400, "для смены финального статуса нужна причина")
        if new_status == "won" and not tender["winner_contractor_id"]:
            raise HTTPException(400, "сначала укажите победителя-исполнителя")
        if new_status == "active" and tender["published_at"] is None:
            conn.execute("UPDATE tenders SET published_at = now() WHERE id = %s", (tender_id,))
        row = conn.execute(
            """
            UPDATE tenders SET status = %s, updated_at = now()
            WHERE id = %s RETURNING *
            """,
            (new_status, tender_id),
        ).fetchone()
        conn.execute(
            """
            INSERT INTO tender_status_history (tender_id, user_id, old_status, new_status, reason)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (tender_id, auth["user_id"], old, new_status, payload.reason.strip()),
        )
    return jsonable(row)


@app.post("/api/v1/tenders/{tender_id}/lots", status_code=201)
def add_lot(
    tender_id: int,
    payload: LotIn,
    x_user_id: Optional[str] = Header(default=None),
    x_company_id: Optional[str] = Header(default=None),
    x_user_role: Optional[str] = Header(default=None),
) -> dict:
    require_user(x_user_id, x_company_id, x_user_role)
    with db() as conn:
        exists = conn.execute("SELECT id FROM tenders WHERE id = %s", (tender_id,)).fetchone()
        if not exists:
            raise HTTPException(404, "тендер не найден")
        row = conn.execute(
            "INSERT INTO lots (tender_id, name, nmck, currency) VALUES (%s, %s, %s, %s) RETURNING *",
            (tender_id, payload.name, payload.nmck, payload.currency),
        ).fetchone()
    return jsonable(row)


@app.post("/api/v1/lots/{lot_id}/bids", status_code=201)
def add_bid(
    lot_id: int,
    payload: BidIn,
    x_user_id: Optional[str] = Header(default=None),
    x_company_id: Optional[str] = Header(default=None),
    x_user_role: Optional[str] = Header(default=None),
) -> dict:
    require_user(x_user_id, x_company_id, x_user_role)
    with db() as conn:
        lot = conn.execute("SELECT * FROM lots WHERE id = %s", (lot_id,)).fetchone()
        if not lot:
            raise HTTPException(404, "лот не найден")
        try:
            row = conn.execute(
                """
                INSERT INTO bids (lot_id, company_id, amount)
                VALUES (%s, %s, %s)
                RETURNING *
                """,
                (lot_id, payload.company_id, payload.amount),
            ).fetchone()
        except psycopg.IntegrityError as exc:
            raise HTTPException(409, "ставка этой компании уже есть") from exc
    return jsonable(row)


@app.get("/api/v1/settings/me")
def settings_me(
    x_user_id: Optional[str] = Header(default=None),
    x_company_id: Optional[str] = Header(default=None),
    x_user_role: Optional[str] = Header(default=None),
) -> dict:
    auth = require_user(x_user_id, x_company_id, x_user_role)
    with db() as conn:
        user = conn.execute(
            """
            SELECT u.id, u.email, u.full_name, u.role, c.id AS company_id, c.name AS company_name, c.inn
            FROM users u JOIN companies c ON c.id = u.company_id
            WHERE u.id = %s
            """,
            (auth["user_id"],),
        ).fetchone()
        key = conn.execute(
            """
            SELECT id, key_prefix, created_at, revoked_at
            FROM api_keys
            WHERE company_id = %s AND revoked_at IS NULL
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (auth["company_id"],),
        ).fetchone()
    return {"user": jsonable(user), "api_key": jsonable(key), "rate_limit": {"limit": 5, "window_sec": 60}}


@app.post("/api/v1/settings/api-key/rotate")
def rotate_key(
    x_user_id: Optional[str] = Header(default=None),
    x_company_id: Optional[str] = Header(default=None),
    x_user_role: Optional[str] = Header(default=None),
) -> dict:
    auth = require_user(x_user_id, x_company_id, x_user_role)
    raw = "tp_" + secrets.token_urlsafe(24)
    prefix = raw[:16]
    digest = hashlib.sha256(raw.encode()).hexdigest()
    with db() as conn:
        conn.execute(
            "UPDATE api_keys SET revoked_at = now() WHERE company_id = %s AND revoked_at IS NULL",
            (auth["company_id"],),
        )
        row = conn.execute(
            """
            INSERT INTO api_keys (company_id, key_prefix, key_hash)
            VALUES (%s, %s, %s)
            RETURNING id, key_prefix, created_at
            """,
            (auth["company_id"], prefix, digest),
        ).fetchone()
    return {"api_key": raw, "meta": jsonable(row), "warning": "Ключ показывается один раз. Сохраните его."}


@app.get("/api/v1/settings/demo-key")
def demo_key_hint(
    x_user_id: Optional[str] = Header(default=None),
    x_company_id: Optional[str] = Header(default=None),
    x_user_role: Optional[str] = Header(default=None),
) -> dict:
    """Seed-ключ демо-компании, чтобы UI мог подставить его без ротации."""
    auth = require_user(x_user_id, x_company_id, x_user_role)
    if auth["company_id"] != 1:
        return {"demo_key": None}
    return {"demo_key": "tp_live_demo_key_change_me"}
