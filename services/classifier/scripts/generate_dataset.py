"""Generate a synthetic Russian TZ dataset for 5 procurement categories."""
from __future__ import annotations

import json
import random
from pathlib import Path

LABELS = ["web", "mobile", "design", "analytics", "marketing"]

TEMPLATES = {
    "web": [
        "Требуется разработать {what} на стеке {stack}. Нужны личный кабинет, роли пользователей, интеграция с {integ}, адаптивная вёрстка и SSL.",
        "Техническое задание: {what}. Backend API, PostgreSQL, админка, загрузка файлов, журнал аудита. Срок {days} дней.",
        "Создание корпоративного сайта-витрины с каталогом, формой заявки, SEO-разметкой и интеграцией с {integ}.",
        "Доработка существующего веб-портала: REST API, SPA, CI/CD, авторизация JWT, отчёты в Excel.",
        "Разработка сервиса закупок: список лотов, фильтры, карточка тендера, личный кабинет поставщика.",
    ],
    "mobile": [
        "Нужно нативное мобильное приложение {plat} для {what}. Push-уведомления, офлайн-кэш, авторизация.",
        "ТЗ на кроссплатформенное приложение (Flutter/React Native): каталог, карта, чат поддержки, биометрия.",
        "Мобильный клиент для полевых сотрудников: GPS, фото фикс, синхронизация с сервером, {plat}.",
        "Приложение для участия в торгах с телефона: ставки, статусы лотов, документы, {plat}.",
        "Заказ мобильного приложения {plat}: онбординг, платежи, профиль, deep links, срок {days} дней.",
    ],
    "design": [
        "Требуется UI-kit и дизайн-система для {what}: сетка, типографика, компоненты, тёмная тема, Figma.",
        "Редизайн лендинга и личного кабинета. Прототипы, UI, адаптив, гайдлайн бренда, иконки.",
        "Фирменный стиль: логотип, палитра, презентация, макеты карточек тендеров, брендбук.",
        "UX-исследование и прототипирование сценария подачи заявки. Customer journey, wireframes.",
        "Дизайн мобильных экранов и веб-кабинета в едином стиле. Анимации, иллюстрации, Figma-библиотека.",
    ],
    "analytics": [
        "Построить дашборд KPI закупок: воронка ставок, средний НМЦК, топ поставщиков, SQL-витрины.",
        "Аналитика рынка: выгрузки, когортный анализ, прогноз спроса, Power BI / Metabase.",
        "Настройка хранилища и ETL: витрины, витрина стейджинга, витрина фактов, регламент обновления.",
        "Исследование эффективности каналов и отчёт по конверсии заявок. A/B, статистика, выводы.",
        "Модель скоринга поставщиков: признаки, валидация, отчёт качества данных, срок {days} дней.",
    ],
    "marketing": [
        "Контент-маркетинг: статьи, посевы, email-рассылки, лендинг акции, KPI лидов.",
        "Продвижение бренда на рынке B2B: контекст, таргет, креативы, медиаплан, отчётность.",
        "SMM и посевы в отраслевых каналах, сценарии сторис, прогрев аудитории закупщиков.",
        "Запуск рекламной кампании на {what}: семантика, объявления, ретаргет, CPA.",
        "Маркетинговое исследование ЦА и позиционирование продукта, бренд-платформа, срок {days} дней.",
    ],
}

WHATS = [
    "портал госзакупок",
    "личный кабинет поставщика",
    "витрину лотов",
    "сервис мониторинга тендеров",
    "кабинет заказчика",
    "каталог контрактов",
]
STACKS = ["Vue + FastAPI", "React + Node", "Django", "Laravel", "Next.js"]
INTEGS = ["1С", "СБИС", "Диадок", "ЕИС", "Битрикс24", "Ollama"]
PLATS = ["iOS и Android", "только Android", "только iOS", "PWA и Android"]


def render(label: str, rng: random.Random) -> str:
    tpl = rng.choice(TEMPLATES[label])
    return tpl.format(
        what=rng.choice(WHATS),
        stack=rng.choice(STACKS),
        integ=rng.choice(INTEGS),
        plat=rng.choice(PLATS),
        days=rng.choice([14, 21, 30, 45, 60, 90]),
    )


def extra_noise(text: str, rng: random.Random) -> str:
    extras = [
        " Обязательна NDA.",
        " Опыт не менее 3 лет.",
        " Предоставить портфолио.",
        " Бюджет фиксированный.",
        " Приёмка по этапам.",
        " Нужны еженедельные статусы.",
    ]
    for _ in range(rng.randint(0, 2)):
        text += rng.choice(extras)
    return text


def main() -> None:
    rng = random.Random(42)
    rows = []
    per_class = 400
    for label in LABELS:
        for _ in range(per_class):
            rows.append({"text": extra_noise(render(label, rng), rng), "label": label})
    rng.shuffle(rows)
    out = Path(__file__).resolve().parent.parent / "data" / "dataset.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {len(rows)} rows -> {out}")


if __name__ == "__main__":
    main()
