"""Форматирование отчётов для Telegram."""

from decimal import Decimal

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.core.enums import DailyVerdict
from app.models import Recommendation


def format_daily_digest(
    analysis_date: str,
    verdict: DailyVerdict,
    portfolio_review: dict | None,
    recommendation: Recommendation | None = None,
    portfolio_value: float | None = None,
    gate_passed: bool = False,
    asset_symbol: str | None = None,
) -> tuple[str, InlineKeyboardMarkup | None]:
    """
    Ежедневное сообщение:
    - всегда: проверка открытых позиций (если есть)
    - только при OPPORTUNITY: предложение сделки с суммой и ожиданиями
    - без OPPORTUNITY: новых сделок не предлагаем
    """
    lines = [f"📊 ЕЖЕДНЕВНАЯ ПРОВЕРКА — {analysis_date}", "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━", ""]

    if portfolio_review and portfolio_review.get("positions"):
        lines.append("💼 ВАШИ ВЛОЖЕНИЯ (курс обновлён):")
        for p in portfolio_review["positions"]:
            sign = "+" if p["unrealized_pnl_pct"] >= 0 else ""
            emoji = {"hold": "✋", "reduce": "⚠️", "sell": "🔴"}.get(p["action"], "•")
            lines.append(
                f"{emoji} {p['symbol']}: ${p['current_price']:,.2f} ({sign}{p['unrealized_pnl_pct']:.1f}%)\n"
                f"   → {p['action'].upper()}: {p['reason']}"
            )
        lines.append(
            f"\nПортфель: ${portfolio_review['total_value']:,.2f} | "
            f"P&L: ${portfolio_review['unrealized_pnl']:+,.2f}"
        )
        lines.append("")
    elif portfolio_value is not None:
        lines.append(f"💰 Портфель: ${portfolio_value:,.2f} (нет открытых позиций)")
        lines.append("")

    keyboard = None

    if gate_passed and recommendation:
        size_pct = float(recommendation.suggested_size_pct or 5)
        invest = (portfolio_review or {}).get("total_value") or portfolio_value or 0
        invest_usd = invest * size_pct / 100
        base = recommendation.base_case or {}
        bull = recommendation.bull_case or {}
        bear = recommendation.bear_case or {}
        sym = asset_symbol or "?"

        lines.extend([
            "✅ ЕСТЬ ПРЕДЛОЖЕНИЕ",
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
            f"Действие: {recommendation.action.upper()}",
            f"Актив: {sym}",
            f"Сумма: ~${invest_usd:,.2f} ({size_pct:.0f}% портфеля)",
            f"Уверенность: {recommendation.confidence_score}% | Риск: {recommendation.risk_score}%",
            "",
            "Ожидания:",
            f"• Базовый сценарий ({base.get('probability', 50)}%): {base.get('thesis', '—')}",
        ])
        if base.get("price_target"):
            lines.append(f"  Цель: ${base['price_target']:,.0f}")
        if bull.get("price_target"):
            lines.append(f"• Оптимистичный: ${bull['price_target']:,.0f}")
        if bear.get("price_target"):
            lines.append(f"• Пессимистичный: ${bear['price_target']:,.0f}")
        if recommendation.investment_thesis:
            lines.append(f"\n{recommendation.investment_thesis}")
        short_id = str(recommendation.id)[:8]
        lines.extend([
            "",
            f"Подтвердите: /approve {short_id}",
            f"Отклонить: /reject {short_id}",
        ])
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Одобрить", callback_data=f"approve:{recommendation.id}"),
                InlineKeyboardButton(text="❌ Отклонить", callback_data=f"reject:{recommendation.id}"),
            ]
        ])
    else:
        lines.append("⏸ Новых сделок сегодня нет — система воздержалась.")
        if verdict == DailyVerdict.NO_ACTION and recommendation and recommendation.no_action_reason:
            lines.append(f"\nКратко: {recommendation.no_action_reason[:400]}")

    lines.append("\n⚠️ Не финансовый совет. Решение за вами.")
    return "\n".join(lines), keyboard


def format_daily_analysis(
    analysis_date: str,
    verdict: DailyVerdict,
    market_summary: str,
    no_action_reason: str | None = None,
    fear_greed: int | None = None,
    market_mood: str | None = None,
    portfolio_value: Decimal | None = None,
    portfolio_daily_change_pct: Decimal | None = None,
) -> str:
    """Legacy formatter для API / daily analysis record."""
    if verdict == DailyVerdict.NO_ACTION:
        verdict_line = "ВЕРДИКТ: ⏸ НЕТ ПОДХОДЯЩИХ ВОЗМОЖНОСТЕЙ"
    else:
        verdict_line = "ВЕРДИКТ: ✅ ЕСТЬ ВОЗМОЖНОСТЬ"

    lines = [
        f"📊 ЕЖЕДНЕВНЫЙ АНАЛИЗ — {analysis_date}",
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
        "",
        verdict_line,
        "",
        market_summary,
    ]
    if verdict == DailyVerdict.NO_ACTION and no_action_reason:
        lines.extend(["", no_action_reason])
    if portfolio_value is not None:
        lines.append(f"\nПортфель: ${portfolio_value:,.2f}")
    return "\n".join(lines)
