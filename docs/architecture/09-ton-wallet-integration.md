# Telegram Wallet + автоторговля — архитектура

> **Важно:** Обычный Telegram Bot API **не может** напрямую тратить деньги из @wallet пользователя.  
> Для автопокупки/продажи нужен отдельный слой исполнения на TON (или биржа).

---

## 1. Что вы хотите vs что возможно

| Желание | Реальность |
|---------|------------|
| Закинуть деньги в Telegram Wallet | ✅ Пользователь пополняет @wallet или TON-кошелёк |
| Бот сам покупает/продаёт без кликов | ⚠️ Только через **Agentic Wallet** или **API биржи** с лимитами |
| BTC/ETH/AAPL как сейчас в системе | ⚠️ В @wallet в основном **TON + jettons**; акции — через другие API |
| Полная автономность | ⚠️ Требует жёстких лимитов, kill-switch, audit log |

---

## 2. Три рабочих сценария

### Сценарий A — TON Agentic Wallet (рекомендуется для Telegram)

Стандарт **TON Agentic Wallets** (2026): у агента **отдельный кошелёк**, который пользователь пополняет из основного @wallet. Агент тратит **в рамках лимитов** без подтверждения каждой сделки.

```
Пользователь (@wallet)
    │ пополнение + лимиты
    ▼
Agent Wallet (отдельный адрес TON)
    │ swap на Ston.fi / DeDust
    ▼
Jettons (TON, USDT, NOT, …)
```

**Плюсы:** нативно для Telegram, лимиты, можно отозвать доступ  
**Минусы:** только TON-экосистема (не Binance BTC напрямую)

### Сценарий B — TON Connect + Mini App (полуавтомат)

Пользователь подключает Tonkeeper / TON Space через Mini App. Каждая сделка — **подпись в кошельке** (или auto только ниже порога).

**Плюсы:** self-custody, проще юридически  
**Минусы:** не «полный автopilot» без Agentic Wallet

### Сценарий C — Биржа по API (Binance/OKX/Bybit)

Пользователь создаёт API-ключ (trade only, без withdraw). Бот торгует BTC/ETH/USDT.

**Плюсы:** привычные активы, ликвидность  
**Минусы:** не Telegram Wallet; ключи хранить зашифрованно; риск при утечке

---

## 3. Целевая архитектура для нашей платформы

```mermaid
flowchart TB
    subgraph DECISION["Уже есть"]
        AGENTS[Агенты + Risk Manager]
        REC[recommendations]
    end

    subgraph NEW["Новый слой Execution"]
        EXEC[Execution Agent]
        ROUTER{Маршрут}
        TON[TON Executor<br/>Ston.fi / DeDust]
        CEX[CEX Executor<br/>optional]
    end

    subgraph WALLETS["Кошельки"]
        AW[Agentic Wallet TON]
        TW[Telegram @wallet пользователя]
    end

    AGENTS --> REC
    REC -->|approved + auto_trade| EXEC
    EXEC --> ROUTER
    ROUTER --> TON
    ROUTER --> CEX
    TW -->|fund limits| AW
    TON --> AW
```

### Execution Agent (новый обязательный модуль)

**Не заменяет Risk Manager** — исполняет только уже одобренные (или auto в лимите) решения:

1. Проверить `TON_MAX_DAILY_SPEND_TON`
2. Проверить баланс agent wallet
3. Swap jetton A → jetton B на DEX
4. Записать on-chain tx hash в `transactions`
5. Обновить `positions`
6. При ошибке — stop + Telegram alert

---

## 4. Новые таблицы БД

```sql
-- Кошелёк агента на пользователя
wallet_connections (
  user_id,
  wallet_type,          -- 'ton_agentic' | 'ton_connect' | 'cex'
  address,              -- TON address или exchange account
  encrypted_credentials, -- только для CEX, AES-256-GCM
  daily_spend_limit,
  max_position_ton,
  is_auto_trade_enabled,
  revoked_at
)

-- On-chain / exchange исполнение
execution_logs (
  recommendation_id,
  tx_hash,
  dex,                  -- stonfi | dedust
  amount_in, amount_out,
  status,               -- pending | confirmed | failed
  gas_fee,
  executed_at
)
```

---

## 5. Telegram UX (как это выглядит для вас)

```
/wallet          — баланс agent wallet + лимиты
/wallet fund     — инструкция пополнить из @wallet
/wallet limits 10 — макс 10 TON в день на автоторговлю
/autotrade on    — включить автопокупку (после Risk Manager)
/autotrade off   — только рекомендации, без сделок
/killswitch      — мгновенно остановить все авто-сделки
```

**Режимы:**

| Режим | Поведение |
|-------|-----------|
| `manual` | Как сейчас: /approve → бумажная или on-chain сделка |
| `auto_limited` | Risk OK + сумма < лимита → swap без клика |
| `hitl` | Каждая on-chain сделка → кнопка в Telegram |

---

## 6. Безопасность (обязательно)

- **Никогда** не хранить seed-фразу пользователя в открытом виде
- Agentic Wallet: только delegation + лимиты, право отзыва
- CEX API: только trade, **без withdraw**, IP whitelist
- Kill-switch в Redis (`autotrade:disabled`)
- Лог каждой on-chain транзакции
- Hard cap: `TON_MAX_DAILY_SPEND_TON` + `MAX_POSITION_PCT`

---

## 7. Ограничения текущей системы

Сейчас платформа = **бумажный портфель** + CoinGecko цены.  
Для реальных денег в Telegram нужно добавить (~2–3 недели):

| Этап | Задача |
|------|--------|
| 1 | TON SDK (pytoniq / tonsdk), подключение testnet |
| 2 | Ston.fi / DeDust swap API |
| 3 | Agentic Wallet или TON Connect Mini App |
| 4 | Execution Agent + `execution_logs` |
| 5 | Telegram `/wallet`, `/autotrade`, kill-switch |
| 6 | Mainnet + аудит лимитов |

---

## 8. Рекомендация

Для вашей цели («закинуть в Telegram Wallet и пусть сам торгует»):

1. **Старт:** TON testnet + Agentic Wallet + `auto_limited` с лимитом 1–2 TON/день  
2. **Не смешивать** сразу акции и prediction markets — только TON/jettons  
3. **Оставить** Risk Manager + NO_ACTION — на реальные деньги это ещё важнее  
4. **Первые недели:** режим `hitl` (подтверждение каждой сделки), потом auto при доверии

---

## 9. Альтернатива «быстрый старт»

Если нужны **BTC/ETH**, а не TON:

- Подключить **Bybit/OKX API** (не @wallet)
- Telegram только для команд и отчётов
- Деньги на бирже, не в @wallet

---

*Следующий шаг разработки: выбрать A (TON Agentic) / B (TON Connect) / C (CEX) — после выбора начнём Implementation Phase TON.*
