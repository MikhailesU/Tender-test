# TenderPilot

Единая платформа мониторинга закупок: карточки тендеров и ставки, ИИ-выжимка PDF, классификация ТЗ, RAG по регламентам, парсер демо-витрины и API-шлюз с лимитом 5 запросов в минуту.

Вход в UI: nginx отдаёт Vue SPA и проксирует `/api` в Go-шлюз. Шлюз проверяет JWT (и API-ключ на `/api/ai/*`), затем маршрутизирует в Python-сервисы.

## Быстрый старт (Jetson, ARM64)

Целевой хост: `root@192.168.88.30`. Ollama должна работать **на хосте** (`:11434`), в Docker её не поднимаем.

```bash
cp .env.example .env
# модель qwen2.5:1.5b уже есть на хосте; иначе: ollama pull qwen2.5:1.5b
docker compose up -d --build
```

Откройте `http://192.168.88.30`

Демо-вход:

- email: `admin@tenderpilot.local`
- пароль: `TenderPilot!2026`
- API-ключ демо-компании (подставляется сам): `tp_live_demo_key_change_me`

## Сервисы

| Контейнер | Назначение |
|---|---|
| `tp_web` | Vue + nginx, порт 80 |
| `tp_gateway` | Go: JWT, API-ключ, Redis 5/мин, 429 |
| `tp_core` | FastAPI: тендеры, лоты, ставки, история статусов, аналитика |
| `tp_summarizer` | PDF → Ollama JSON |
| `tp_classifier` | PyTorch, 5 категорий ТЗ |
| `tp_rag` | FAISS + ответ Ollama |
| `tp_scraper` | Playwright по demo-portal |
| `tp_demo_portal` | Статическая витрина закупок |
| `tp_postgres` / `tp_redis` | данные и лимиты |

## SQL-аналитика

Готовые запросы:

- `db/queries/top_companies_month.sql` — топ-3 компании по сумме выигранных тендеров за 30 дней
- `db/queries/lot_competition.sql` — конкурентность лотов (число ставок и мин. ставка / НМЦК)

## Остановка Smetchik на том же хосте

Порт 80 занят стеком Smetchik. Перед первым запуском:

```bash
cd /root/Smetchik && docker compose stop
```

Тома Smetchik **не удалять**. Откат: остановить TenderPilot и `docker compose start` в `/root/Smetchik`.
