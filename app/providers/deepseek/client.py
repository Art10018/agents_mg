"""DeepSeek API client for summarization and classification."""

import json
from uuid import UUID

from app.config import settings
from app.providers.base import BaseProvider


class DeepSeekClient(BaseProvider):
    provider_name = "deepseek"

    def __init__(self):
        super().__init__(api_key=settings.deepseek_api_key)
        self.base_url = settings.deepseek_base_url.rstrip("/")

    async def chat(
        self,
        system: str,
        user: str,
        run_id: UUID | None = None,
        json_mode: bool = False,
    ) -> str:
        if not self.api_key:
            return "{}"

        body: dict = {
            "model": "deepseek-chat",
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0.2,
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}

        response = await self._request(
            "POST",
            f"{self.base_url}/v1/chat/completions",
            run_id=run_id,
            headers={"Authorization": f"Bearer {self.api_key}"},
            json=body,
        )
        data = response.json()
        return data["choices"][0]["message"]["content"]

    async def filter_research(
        self,
        raw_results: list[dict],
        watchlist: list[str] | None = None,
        run_id: UUID | None = None,
    ) -> dict:
        if not raw_results:
            return {
                "summary": "Нет свежих данных.",
                "entities": [],
                "evidence_quality_score": 0,
                "confirming_sources_count": 0,
                "articles": [],
            }

        universe_hint = ", ".join(watchlist[:80]) if watchlist else "BTC, ETH"
        system = (
            "Ты фильтруешь финансовые новости по широкому списку активов Telegram Wallet "
            f"(крипто + tokenized stocks): {universe_hint}. "
            "Ищи сигналы и по крупным монетам, и по мелким altcoin/memecoin — они тоже могут дать движение. "
            "Верни JSON: "
            '{"summary": "...", "entities": ["BTC","NOT"], "evidence_quality_score": 0-100, '
            '"confirming_sources_count": N, "articles": [{"title","url","relevance"}], '
            '"notable_movers": [{"symbol","reason","risk_level":"low|medium|high"}]}'
        )
        user = json.dumps(raw_results[:20], ensure_ascii=False)
        try:
            text = await self.chat(system, user, run_id=run_id, json_mode=True)
            return json.loads(text)
        except (json.JSONDecodeError, KeyError):
            return {
                "summary": raw_results[0].get("content", "")[:500] if raw_results else "",
                "entities": [],
                "evidence_quality_score": 30,
                "confirming_sources_count": len(raw_results),
                "articles": raw_results[:5],
            }

    async def process_internet_blob(
        self,
        wallet_snapshot: dict,
        tavily_raw: list[dict],
        quant: dict,
        sentiment: dict,
        run_id: UUID | None = None,
    ) -> dict:
        """
        Весь слой интернета + кошелёк → DeepSeek: проверка, сортировка, структура.
        Claude получает ТОЛЬКО этот результат.
        """
        blob = {
            "wallet": {
                "total_usd": wallet_snapshot.get("total_value_usd"),
                "spendable_ton": wallet_snapshot.get("spendable_ton"),
                "spendable_usd": wallet_snapshot.get("spendable_usd"),
                "holdings": wallet_snapshot.get("holdings", []),
                "buyable_on_stonfi": [b["symbol"] for b in wallet_snapshot.get("buyable_on_stonfi", [])],
            },
            "internet_raw_count": len(tavily_raw),
            "internet_samples": tavily_raw[:25],
            "quant": quant,
            "sentiment": sentiment,
        }

        system = (
            "Ты препроцессор финансовых данных. На входе: баланс кошелька TON, новости из интернета, "
            "quant и sentiment. Задача: отфильтровать шум, выявить противоречия, отсортировать по важности. "
            "НЕ принимай решение buy/sell — только подготовь факты для Claude. "
            "Верни JSON: {"
            '"verified_summary": "...", '
            '"key_facts": ["..."], '
            '"risks": ["..."], '
            '"relevant_assets": ["TON","NOT"], '
            '"affordable_buys": [{"symbol","reason","estimated_usd"}], '
            '"evidence_quality_score": 0-100, '
            '"confirming_sources_count": N, '
            '"contradictions": ["..."], '
            '"macro_stock_signals": [{"symbol","signal","impact_on_crypto"}], '
            '"quant_sentiment_agreement": true/false'
            "}"
        )
        user = json.dumps(blob, ensure_ascii=False, default=str)
        try:
            text = await self.chat(system, user[:120000], run_id=run_id, json_mode=True)
            result = json.loads(text)
            result["articles"] = tavily_raw[:8]
            return result
        except (json.JSONDecodeError, KeyError):
            return {
                "verified_summary": "DeepSeek недоступен — используем сырые данные с осторожностью.",
                "key_facts": [],
                "risks": ["Низкое качество препроцессинга"],
                "evidence_quality_score": 20,
                "confirming_sources_count": len(tavily_raw),
                "quant_sentiment_agreement": False,
                "articles": tavily_raw[:5],
            }

    async def classify_sentiment(self, texts: list[str], run_id: UUID | None = None) -> dict:
        system = (
            'Верни JSON: {"bullish": 0-1, "bearish": 0-1, "fear": 0-1, '
            '"greed": 0-1, "excitement": 0-1, "overall": "bullish|bearish|neutral"}'
        )
        user = "\n".join(texts[:10])
        try:
            text = await self.chat(system, user, run_id=run_id, json_mode=True)
            return json.loads(text)
        except (json.JSONDecodeError, KeyError):
            return {
                "bullish": 0.5,
                "bearish": 0.5,
                "fear": 0.5,
                "greed": 0.5,
                "excitement": 0.5,
                "overall": "neutral",
            }

    async def embed_text(self, text: str, run_id: UUID | None = None) -> list[float]:
        """Simple hash-based pseudo-embedding fallback when API unavailable."""
        if not self.api_key:
            return _fallback_embedding(text)

        try:
            response = await self._request(
                "POST",
                f"{self.base_url}/v1/embeddings",
                run_id=run_id,
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={"model": "deepseek-chat", "input": text[:8000]},
            )
            data = response.json()
            return data["data"][0]["embedding"]
        except Exception:
            return _fallback_embedding(text)


def _fallback_embedding(text: str, dim: int = 384) -> list[float]:
    import hashlib

    h = hashlib.sha256(text.encode()).digest()
    return [((h[i % len(h)] / 255.0) * 2 - 1) for i in range(dim)]
