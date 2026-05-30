# Financial Intelligence Platform — реализация завершена (v0.1)

> ⚠️ Не гарантирует прибыль. Консервативный режим по умолчанию.

## Быстрый старт

```bash
cp .env.example .env
# Заполните ключи: TAVILY, DEEPSEEK, ANTHROPIC, TELEGRAM_BOT_TOKEN, TELEGRAM_ALLOWED_USER_IDS

docker compose up -d --build
docker compose exec api alembic upgrade head
```

## Что реализовано

### Агенты
- Research (Tavily + DeepSeek)
- Sentiment (DeepSeek)
- Quant (CoinGecko)
- Reputation (скоринг источников)
- Strategy (Claude)
- Risk Manager (veto + пороги)
- Learning (post-analysis → lessons + Qdrant)

### Портфель и деньги
- `/deposit 10000` — пополнение
- Реальные цены через CoinGecko
- `unrealized_pnl` — доход по открытым позициям
- `realized_pnl` — заработок по закрытым сделкам
- Stop-loss / take-profit автозакрытие
- Ежедневные снимки `portfolio_snapshots`

### Telegram
- `/portfolio`, `/profit`, `/weekly`, `/recommendations`
- `/approve ID`, `/reject ID` + inline-кнопки
- Ежедневный анализ 08:00 UTC
- Еженедельный отчёт о заработке — воскресенье 10:00 UTC

### API
- `GET /api/v1/portfolio?user_id=`
- `GET /api/v1/portfolio/profit?user_id=`
- `POST /api/v1/portfolio/deposit`
- `GET /api/v1/reports/weekly?user_id=`
- `POST /api/v1/recommendations/trigger`

### Инфраструктура
- PostgreSQL + Redis + Qdrant
- Alembic миграции 001 + 002
- LangGraph wrapper (`research_cycle_graph.py`)
- APScheduler: цикл 15 мин, daily, weekly, snapshots, learning

## Первые шаги пользователя

1. `/start` — регистрация
2. `/deposit 10000` — положить капитал (бумажный счёт)
3. Дождаться ежедневного анализа или `POST /recommendations/trigger`
4. Если есть рекомендация — `/approve ID`
5. `/profit` — доход за всё время + нереализованный
6. `/weekly` — отчёт за неделю

## Консервативные пороги (.env)

```
MIN_CONFIDENCE_THRESHOLD=65
MAX_RISK_SCORE=55
MIN_EVIDENCE_QUALITY=70
MIN_RISK_REWARD_RATIO=1.5
```

Без API-ключей система **всегда воздерживается** (NO_ACTION) — это безопасное поведение.
