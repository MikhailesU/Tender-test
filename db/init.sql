-- TenderPilot schema: companies, tenders, lots, bids, contractors, auth, history.

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TYPE user_role AS ENUM ('admin', 'manager');
CREATE TYPE tender_status AS ENUM ('draft', 'active', 'won', 'lost');

CREATE TABLE companies (
    id              BIGSERIAL PRIMARY KEY,
    inn             VARCHAR(12) NOT NULL UNIQUE,
    name            TEXT NOT NULL,
    email           TEXT,
    phone           TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE users (
    id              BIGSERIAL PRIMARY KEY,
    company_id      BIGINT NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    email           TEXT NOT NULL UNIQUE,
    password_hash   TEXT NOT NULL,
    full_name       TEXT NOT NULL,
    role            user_role NOT NULL DEFAULT 'manager',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE api_keys (
    id              BIGSERIAL PRIMARY KEY,
    company_id      BIGINT NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    key_prefix      VARCHAR(16) NOT NULL,
    key_hash        CHAR(64) NOT NULL,
    revoked_at      TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX uq_api_keys_active_company
    ON api_keys (company_id)
    WHERE revoked_at IS NULL;

CREATE TABLE contractors (
    id              BIGSERIAL PRIMARY KEY,
    company_id      BIGINT REFERENCES companies(id) ON DELETE SET NULL,
    name            TEXT NOT NULL,
    inn             VARCHAR(12),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE tenders (
    id                      BIGSERIAL PRIMARY KEY,
    number                  VARCHAR(32) NOT NULL UNIQUE,
    title                   TEXT NOT NULL,
    description             TEXT,
    customer_company_id     BIGINT NOT NULL REFERENCES companies(id),
    winner_contractor_id    BIGINT REFERENCES contractors(id),
    status                  tender_status NOT NULL DEFAULT 'draft',
    published_at            TIMESTAMPTZ,
    deadline_at             TIMESTAMPTZ,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE lots (
    id              BIGSERIAL PRIMARY KEY,
    tender_id       BIGINT NOT NULL REFERENCES tenders(id) ON DELETE CASCADE,
    name            TEXT NOT NULL,
    nmck            NUMERIC(18, 2) NOT NULL CHECK (nmck >= 0),
    currency        CHAR(3) NOT NULL DEFAULT 'RUB',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE bids (
    id              BIGSERIAL PRIMARY KEY,
    lot_id          BIGINT NOT NULL REFERENCES lots(id) ON DELETE CASCADE,
    company_id      BIGINT NOT NULL REFERENCES companies(id),
    amount          NUMERIC(18, 2) NOT NULL CHECK (amount >= 0),
    placed_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (lot_id, company_id)
);

CREATE TABLE tender_status_history (
    id              BIGSERIAL PRIMARY KEY,
    tender_id       BIGINT NOT NULL REFERENCES tenders(id) ON DELETE CASCADE,
    user_id         BIGINT REFERENCES users(id) ON DELETE SET NULL,
    old_status      tender_status,
    new_status      tender_status NOT NULL,
    reason          TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE documents (
    id              BIGSERIAL PRIMARY KEY,
    company_id      BIGINT NOT NULL REFERENCES companies(id),
    filename        TEXT NOT NULL,
    content_type    TEXT,
    size_bytes      INTEGER,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE knowledge_documents (
    id              BIGSERIAL PRIMARY KEY,
    company_id      BIGINT NOT NULL REFERENCES companies(id),
    title           TEXT NOT NULL,
    filename        TEXT NOT NULL,
    chunk_count     INTEGER NOT NULL DEFAULT 0,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE scrape_jobs (
    id              BIGSERIAL PRIMARY KEY,
    status          TEXT NOT NULL DEFAULT 'queued',
    started_at      TIMESTAMPTZ,
    finished_at     TIMESTAMPTZ,
    items_found     INTEGER NOT NULL DEFAULT 0,
    error           TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE scraped_items (
    id              BIGSERIAL PRIMARY KEY,
    job_id          BIGINT NOT NULL REFERENCES scrape_jobs(id) ON DELETE CASCADE,
    external_id     TEXT NOT NULL,
    title           TEXT NOT NULL,
    customer        TEXT,
    amount          NUMERIC(18, 2),
    deadline        DATE,
    source_url      TEXT NOT NULL,
    metadata        JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE attachments (
    id              BIGSERIAL PRIMARY KEY,
    scraped_item_id BIGINT NOT NULL REFERENCES scraped_items(id) ON DELETE CASCADE,
    filename        TEXT NOT NULL,
    storage_path    TEXT NOT NULL,
    size_bytes      INTEGER,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_tenders_status_published ON tenders (status, published_at);
CREATE INDEX idx_tenders_customer ON tenders (customer_company_id);
CREATE INDEX idx_tenders_winner ON tenders (winner_contractor_id);
CREATE INDEX idx_lots_tender ON lots (tender_id);
CREATE INDEX idx_bids_lot_company ON bids (lot_id, company_id);
CREATE INDEX idx_bids_company ON bids (company_id);
CREATE INDEX idx_history_tender_created ON tender_status_history (tender_id, created_at DESC);
CREATE INDEX idx_api_keys_hash ON api_keys (key_hash);
CREATE INDEX idx_scraped_job ON scraped_items (job_id);
CREATE INDEX idx_attachments_item ON attachments (scraped_item_id);

-- Seed companies
INSERT INTO companies (id, inn, name, email, phone) VALUES
    (1, '7701234567', 'ООО Цифровые системы', 'admin@tenderpilot.local', '+7 495 000-00-01'),
    (2, '7702345678', 'АО ВебМастер', 'bids@webmaster.ru', '+7 495 000-00-02'),
    (3, '7703456789', 'ООО Мобильные решения', 'hello@mobisol.ru', '+7 495 000-00-03'),
    (4, '7704567890', 'ИП ДизайнПро', 'studio@designpro.ru', '+7 495 000-00-04'),
    (5, '7705678901', 'ООО ДатаАналитика', 'team@dataanalitika.ru', '+7 495 000-00-05'),
    (6, '7706789012', 'ООО МаркетЛаб', 'go@marketlab.ru', '+7 495 000-00-06');

SELECT setval('companies_id_seq', 6);

INSERT INTO users (id, company_id, email, password_hash, full_name, role) VALUES
    (1, 1, 'admin@tenderpilot.local',
     '$2b$12$StvDwpQYHs03dP9vFGVQWey4WapyDkoIzb7USlKTLiDkEtqEFEgXe',
     'Администратор платформы', 'admin');

SELECT setval('users_id_seq', 1);

INSERT INTO api_keys (company_id, key_prefix, key_hash) VALUES
    (1, 'tp_live_demo_k', 'a7e563b8fe411860af5c631a132fb4662c35cd76a4314c4b67fc6a5865ec6aa0');

INSERT INTO contractors (id, company_id, name, inn) VALUES
    (1, 2, 'АО ВебМастер', '7702345678'),
    (2, 3, 'ООО Мобильные решения', '7703456789'),
    (3, 4, 'ИП ДизайнПро', '7704567890'),
    (4, 5, 'ООО ДатаАналитика', '7705678901'),
    (5, 6, 'ООО МаркетЛаб', '7706789012');

SELECT setval('contractors_id_seq', 5);

-- Tenders: mix of statuses; won tenders dated within last 30 days (relative to 2026-08-25)
INSERT INTO tenders (id, number, title, description, customer_company_id, winner_contractor_id, status, published_at, deadline_at) VALUES
    (1, 'T-2026-001', 'Разработка корпоративного портала', 'Веб-портал для внутреннего документооборота', 1, 1, 'won',
        now() - interval '12 days', now() - interval '2 days'),
    (2, 'T-2026-002', 'Мобильное приложение для закупок', 'iOS/Android клиент мониторинга лотов', 1, 2, 'won',
        now() - interval '20 days', now() - interval '5 days'),
    (3, 'T-2026-003', 'Редизайн сайта госзакупок', 'UI-kit и адаптивная вёрстка', 1, 3, 'won',
        now() - interval '8 days', now() + interval '5 days'),
    (4, 'T-2026-004', 'Аналитика рынка поставщиков', 'Дашборды и отчёты по ставкам', 1, NULL, 'active',
        now() - interval '4 days', now() + interval '10 days'),
    (5, 'T-2026-005', 'Контент-маркетинг тендерной витрины', 'Посевы и лендинги', 1, NULL, 'active',
        now() - interval '3 days', now() + interval '14 days'),
    (6, 'T-2026-006', 'Доработка CRM интеграций', 'Черновик ТЗ на доработку', 1, NULL, 'draft',
        NULL, now() + interval '30 days'),
    (7, 'T-2026-007', 'Аудит информационной безопасности', 'Проигранный тендер прошлого цикла', 1, NULL, 'lost',
        now() - interval '40 days', now() - interval '25 days');

SELECT setval('tenders_id_seq', 7);

INSERT INTO lots (id, tender_id, name, nmck, currency) VALUES
    (1, 1, 'Портал (основной лот)', 4800000.00, 'RUB'),
    (2, 1, 'Модуль ЭДО', 1200000.00, 'RUB'),
    (3, 2, 'Мобильный клиент', 3600000.00, 'RUB'),
    (4, 3, 'Дизайн-система', 900000.00, 'RUB'),
    (5, 4, 'Аналитический контур', 2100000.00, 'RUB'),
    (6, 5, 'Маркетинговый пакет', 750000.00, 'RUB'),
    (7, 6, 'Интеграции', 1500000.00, 'RUB'),
    (8, 7, 'Аудит ИБ', 2500000.00, 'RUB');

SELECT setval('lots_id_seq', 8);

INSERT INTO bids (lot_id, company_id, amount, placed_at) VALUES
    (1, 2, 4500000.00, now() - interval '10 days'),
    (1, 3, 4650000.00, now() - interval '9 days'),
    (2, 2, 1100000.00, now() - interval '10 days'),
    (3, 3, 3400000.00, now() - interval '18 days'),
    (3, 2, 3550000.00, now() - interval '17 days'),
    (4, 4, 820000.00,  now() - interval '7 days'),
    (4, 2, 880000.00,  now() - interval '6 days'),
    (5, 5, 1950000.00, now() - interval '2 days'),
    (5, 2, 2050000.00, now() - interval '1 days'),
    (5, 6, 1990000.00, now() - interval '1 days'),
    (6, 6, 690000.00,  now() - interval '2 days'),
    (8, 5, 2400000.00, now() - interval '30 days');

INSERT INTO tender_status_history (tender_id, user_id, old_status, new_status, reason, created_at) VALUES
    (1, 1, NULL, 'draft', 'Создан черновик', now() - interval '20 days'),
    (1, 1, 'draft', 'active', 'Опубликован на площадке', now() - interval '12 days'),
    (1, 1, 'active', 'won', 'Победитель — АО ВебМастер, лучшая цена', now() - interval '2 days'),
    (2, 1, NULL, 'draft', 'Создан черновик', now() - interval '25 days'),
    (2, 1, 'draft', 'active', 'Старт приёма заявок', now() - interval '20 days'),
    (2, 1, 'active', 'won', 'Победитель — Мобильные решения', now() - interval '5 days'),
    (3, 1, 'draft', 'active', 'Публикация', now() - interval '8 days'),
    (3, 1, 'active', 'won', 'ДизайнПро предложил лучший макет', now() - interval '1 days'),
    (4, 1, 'draft', 'active', 'Открыт приём ставок', now() - interval '4 days'),
    (7, 1, 'active', 'lost', 'Не набрали кворум ставок', now() - interval '25 days');
