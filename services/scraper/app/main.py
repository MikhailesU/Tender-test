from __future__ import annotations

import asyncio
import os
import random
from pathlib import Path
from urllib.parse import urljoin

import psycopg
from fastapi import FastAPI, Header, HTTPException
from playwright.async_api import async_playwright
from psycopg.rows import dict_row
from psycopg.types.json import Json

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://tenderpilot:tenderpilot_secret@postgres:5432/tenderpilot",
)
BASE_URL = os.getenv("SCRAPER_BASE_URL", "http://demo-portal:80").rstrip("/")
WORKERS = int(os.getenv("SCRAPER_WORKERS", "3"))
FILES_DIR = Path(os.getenv("FILES_DIR", "/data/scrape_files"))
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux aarch64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36 TenderPilotBot/1.0"
)

app = FastAPI(title="TenderPilot Scraper")
JOB_LOCK = asyncio.Lock()
RUNNING_JOB: int | None = None


def db():
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)


def require_user(x_user_id: str | None) -> None:
    if not x_user_id:
        raise HTTPException(401, "нет заголовков пользователя")


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "base_url": BASE_URL, "workers": WORKERS}


@app.get("/api/v1/scraper/jobs")
def list_jobs(x_user_id: str | None = Header(default=None)) -> dict:
    require_user(x_user_id)
    with db() as conn:
        jobs = conn.execute("SELECT * FROM scrape_jobs ORDER BY id DESC LIMIT 20").fetchall()
        items = conn.execute(
            """
            SELECT i.*, 
                   (SELECT COUNT(*) FROM attachments a WHERE a.scraped_item_id = i.id) AS files
            FROM scraped_items i
            ORDER BY i.id DESC
            LIMIT 50
            """
        ).fetchall()
        for row in jobs + items:
            for key, val in list(row.items()):
                if hasattr(val, "isoformat"):
                    row[key] = val.isoformat()
    return {"jobs": jobs, "items": items, "running_job_id": RUNNING_JOB}


@app.get("/api/v1/scraper/jobs/{job_id}")
def get_job(job_id: int, x_user_id: str | None = Header(default=None)) -> dict:
    require_user(x_user_id)
    with db() as conn:
        job = conn.execute("SELECT * FROM scrape_jobs WHERE id = %s", (job_id,)).fetchone()
        if not job:
            raise HTTPException(404, "задача не найдена")
        items = conn.execute("SELECT * FROM scraped_items WHERE job_id = %s ORDER BY id", (job_id,)).fetchall()
        atts = conn.execute(
            """
            SELECT a.* FROM attachments a
            JOIN scraped_items i ON i.id = a.scraped_item_id
            WHERE i.job_id = %s
            """,
            (job_id,),
        ).fetchall()
        for row in [job, *items, *atts]:
            for key, val in list(row.items()):
                if hasattr(val, "isoformat"):
                    row[key] = val.isoformat()
    return {"job": job, "items": items, "attachments": atts}


@app.post("/api/v1/scraper/run")
async def run_job(x_user_id: str | None = Header(default=None)) -> dict:
    require_user(x_user_id)
    async with JOB_LOCK:
        global RUNNING_JOB
        if RUNNING_JOB is not None:
            raise HTTPException(409, "парсер уже запущен")
        with db() as conn:
            row = conn.execute(
                "INSERT INTO scrape_jobs (status) VALUES ('queued') RETURNING id"
            ).fetchone()
            conn.commit()
            job_id = row["id"]
        RUNNING_JOB = job_id
    asyncio.create_task(_run_scrape(job_id))
    return {"job_id": job_id, "status": "queued"}


async def polite_wait() -> None:
    await asyncio.sleep(random.uniform(0.8, 2.5))


async def _run_scrape(job_id: int) -> None:
    global RUNNING_JOB
    FILES_DIR.mkdir(parents=True, exist_ok=True)
    with db() as conn:
        conn.execute(
            "UPDATE scrape_jobs SET status = 'running', started_at = now() WHERE id = %s",
            (job_id,),
        )
        conn.commit()
    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True, args=["--no-sandbox"])
            listing = await _collect_links(browser)
            sem = asyncio.Semaphore(WORKERS)
            found = 0

            async def worker(link: dict) -> None:
                nonlocal found
                async with sem:
                    await polite_wait()
                    ok = await _scrape_one(browser, job_id, link)
                    if ok:
                        found += 1

            await asyncio.gather(*[worker(link) for link in listing])
            await browser.close()
        with db() as conn:
            conn.execute(
                """
                UPDATE scrape_jobs
                SET status = 'done', finished_at = now(), items_found = %s
                WHERE id = %s
                """,
                (found, job_id),
            )
            conn.commit()
    except Exception as exc:
        with db() as conn:
            conn.execute(
                """
                UPDATE scrape_jobs
                SET status = 'error', finished_at = now(), error = %s
                WHERE id = %s
                """,
                (str(exc), job_id),
            )
            conn.commit()
    finally:
        RUNNING_JOB = None


async def _collect_links(browser) -> list[dict]:
    ctx = await browser.new_context(user_agent=USER_AGENT, locale="ru-RU")
    page = await ctx.new_page()
    await polite_wait()
    await page.goto(f"{BASE_URL}/", wait_until="domcontentloaded")
    cards = await page.eval_on_selector_all(
        "article.tender-card",
        """els => els.map(el => ({
            href: el.querySelector('a')?.getAttribute('href'),
            title: el.querySelector('h2')?.innerText,
            external_id: el.getAttribute('data-id')
        }))""",
    )
    await ctx.close()
    out = []
    for card in cards:
        href = card.get("href")
        if not href:
            continue
        out.append(
            {
                "url": urljoin(BASE_URL + "/", href),
                "title": (card.get("title") or "").strip(),
                "external_id": card.get("external_id") or href,
            }
        )
    return out


async def _scrape_one(browser, job_id: int, link: dict) -> bool:
    ctx = await browser.new_context(user_agent=USER_AGENT, locale="ru-RU")
    page = await ctx.new_page()
    try:
        await page.goto(link["url"], wait_until="domcontentloaded")
        data = await page.evaluate(
            """() => {
              const g = (sel) => document.querySelector(sel)?.innerText?.trim() || null;
              const files = [...document.querySelectorAll('a.attachment')].map(a => ({
                href: a.getAttribute('href'),
                name: a.innerText.trim()
              }));
              return {
                title: g('h1'),
                customer: g('[data-field=customer]'),
                amount: g('[data-field=amount]'),
                deadline: g('[data-field=deadline]'),
                description: g('[data-field=description]'),
                files
              };
            }"""
        )
        amount = None
        if data.get("amount"):
            digits = "".join(ch for ch in data["amount"] if ch.isdigit() or ch in ",.")
            digits = digits.replace(" ", "").replace(",", ".")
            try:
                amount = float(digits)
            except ValueError:
                amount = None
        deadline = data.get("deadline")
        with db() as conn:
            item = conn.execute(
                """
                INSERT INTO scraped_items
                    (job_id, external_id, title, customer, amount, deadline, source_url, metadata)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id
                """,
                (
                    job_id,
                    link["external_id"],
                    data.get("title") or link["title"],
                    data.get("customer"),
                    amount,
                    deadline,
                    link["url"],
                    Json({"description": data.get("description")}),
                ),
            ).fetchone()
            conn.commit()
            item_id = item["id"]
        dest_dir = FILES_DIR / str(job_id) / str(item_id)
        dest_dir.mkdir(parents=True, exist_ok=True)
        for att in data.get("files") or []:
            href = att.get("href")
            if not href:
                continue
            file_url = urljoin(link["url"], href)
            resp = await page.request.get(file_url)
            if not resp.ok:
                continue
            body = await resp.body()
            filename = att.get("name") or Path(href).name or "file.bin"
            filename = filename.replace("/", "_")
            path = dest_dir / filename
            path.write_bytes(body)
            with db() as conn:
                conn.execute(
                    """
                    INSERT INTO attachments (scraped_item_id, filename, storage_path, size_bytes)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (item_id, filename, str(path), len(body)),
                )
                conn.commit()
        return True
    finally:
        await ctx.close()
