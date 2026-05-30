"""Telegram command handlers."""

import re
from decimal import Decimal, InvalidOperation

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from app.config import settings
from app.db.session import async_session_factory
from app.services.portfolio_service import PortfolioService
from app.services.recommendation_service import RecommendationService
from app.services.user_service import UserService
from app.services.weekly_earnings_service import WeeklyEarningsService

router = Router()


def _is_authorized(user_id: int) -> bool:
    allowed = settings.allowed_telegram_ids
    return not allowed or user_id in allowed


async def _get_user(message: Message):
    async with async_session_factory() as session:
        svc = UserService(session)
        return await svc.get_or_create_by_telegram(message.from_user.id, message.from_user.username)


@router.message(Command("start", "help"))
async def cmd_start(message: Message):
    if not _is_authorized(message.from_user.id):
        await message.answer("⛔ Доступ запрещён.")
        return
    await message.answer(
        "Financial Intelligence Platform\n\n"
        f"⚠️ {settings.disclaimer}\n\n"
        "Команды:\n"
        "/deposit 10000 — пополнить бумажный счёт\n"
        "/portfolio — текущие позиции\n"
        "/profit — P&L за всё время и сейчас\n"
        "/weekly — отчёт о заработке за неделю\n"
        "/recommendations — ожидающие рекомендации\n"
        "/approve ID — одобрить рекомендацию\n"
        "/reject ID — отклонить\n"
        "/status — статус системы"
    )


@router.message(Command("deposit"))
async def cmd_deposit(message: Message):
    if not _is_authorized(message.from_user.id):
        return
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2:
        await message.answer("Использование: /deposit 10000")
        return
    try:
        amount = Decimal(parts[1].replace(",", "").replace("$", ""))
    except InvalidOperation:
        await message.answer("❌ Неверная сумма")
        return

    async with async_session_factory() as session:
        user = await UserService(session).get_or_create_by_telegram(message.from_user.id)
        tx = await PortfolioService(session).deposit(user.id, amount)
        await message.answer(f"✅ Депозит ${amount:,.2f} записан\nID: {tx.id}")


@router.message(Command("portfolio"))
async def cmd_portfolio(message: Message):
    if not _is_authorized(message.from_user.id):
        return
    async with async_session_factory() as session:
        user = await UserService(session).get_or_create_by_telegram(message.from_user.id)
        ps = PortfolioService(session)
        await ps.check_stop_loss_take_profit(user.id)
        data = await ps.get_summary(user.id)

        if data["open_positions"] == 0 and data["cash_balance"] == 0:
            await message.answer("📊 Портфель пуст. Используйте /deposit 10000")
            return

        lines = [
            "📊 ПОРТФЕЛЬ",
            "━━━━━━━━━━━━━━━━━━━━",
            f"Стоимость:     ${data['total_value']:,.2f}",
            f"Кэш:           ${data['cash_balance']:,.2f}",
            f"Вложено:       ${data['total_invested']:,.2f}",
            f"Нереализовано: ${data['unrealized_pnl']:+,.2f}",
            f"Позиций:       {data['open_positions']}",
        ]
        for p in data["positions"]:
            sign = "+" if p["unrealized_pnl"] >= 0 else ""
            lines.append(
                f"\n{p['symbol']}  {p['quantity']:.4f} @ ${p['avg_entry_price']:,.0f}"
                f"\n  → ${p['current_price']:,.0f}  ({sign}{p['unrealized_pnl_pct']:.1f}%)"
            )
        await message.answer("\n".join(lines))


@router.message(Command("profit"))
async def cmd_profit(message: Message):
    if not _is_authorized(message.from_user.id):
        return
    async with async_session_factory() as session:
        user = await UserService(session).get_or_create_by_telegram(message.from_user.id)
        profit = await PortfolioService(session).get_profit_breakdown(user.id, "all")
        win_line = f"Win rate: {profit['win_rate'] * 100:.0f}%" if profit["win_rate"] else "Win rate: n/a"
        await message.answer(
            "💰 ПРИБЫЛЬ И УБЫТКИ\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"Реализовано (за всё время): ${profit['realized_pnl']:+,.2f}\n"
            f"Нереализовано (сейчас в позициях): ${profit['unrealized_pnl']:+,.2f}\n"
            f"Итого P&L:                  ${profit['total_pnl']:+,.2f}\n"
            f"Депозиты:                   ${profit['total_deposits']:,.2f}\n"
            f"Доходность на депозит:      {profit['return_on_deposits_pct']:+.2f}%\n"
            f"{win_line}"
        )


@router.message(Command("weekly"))
async def cmd_weekly(message: Message):
    if not _is_authorized(message.from_user.id):
        return
    async with async_session_factory() as session:
        user = await UserService(session).get_or_create_by_telegram(message.from_user.id)
        svc = WeeklyEarningsService(session)
        report = await svc.get_latest_report(user.id)
        if report:
            await message.answer(report["report_text"])
        else:
            report_obj = await svc.generate_weekly_report(user.id)
            await message.answer(report_obj.report_text)


@router.message(Command("recommendations"))
async def cmd_recommendations(message: Message):
    if not _is_authorized(message.from_user.id):
        return
    async with async_session_factory() as session:
        user = await UserService(session).get_or_create_by_telegram(message.from_user.id)
        recs = await RecommendationService(session).list_pending(user.id)
        if not recs:
            await message.answer("📋 Нет ожидающих рекомендаций.\nСистема, скорее всего, воздержалась — это нормально.")
            return
        for rec in recs[:5]:
            summary = await PortfolioService(session).get_summary(user.id)
            invest = summary["total_value"] * float(rec.suggested_size_pct or 5) / 100
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [
                    InlineKeyboardButton(text="✅ Одобрить", callback_data=f"approve:{rec.id}"),
                    InlineKeyboardButton(text="❌ Отклонить", callback_data=f"reject:{rec.id}"),
                ]
            ])
            short_id = str(rec.id)[:8]
            base = rec.base_case or {}
            target = base.get("price_target")
            target_line = f"\nЦель: ${target:,.0f}" if target else ""
            await message.answer(
                f"📋 {rec.action.upper()} | conf={rec.confidence_score} risk={rec.risk_score}\n"
                f"Сумма: ~${invest:,.2f} ({float(rec.suggested_size_pct or 5):.0f}%)\n"
                f"ID: {short_id}{target_line}\n"
                f"{rec.investment_thesis or rec.reasoning_summary or '—'}\n\n"
                f"/approve {short_id}",
                reply_markup=kb,
            )


@router.message(Command("approve"))
async def cmd_approve(message: Message):
    if not _is_authorized(message.from_user.id):
        return
    rec_id = _extract_id(message.text)
    if not rec_id:
        await message.answer("Использование: /approve ID")
        return
    await _do_approve(message, rec_id)


@router.message(Command("reject"))
async def cmd_reject(message: Message):
    if not _is_authorized(message.from_user.id):
        return
    rec_id = _extract_id(message.text)
    if not rec_id:
        await message.answer("Использование: /reject ID")
        return
    async with async_session_factory() as session:
        user = await UserService(session).get_or_create_by_telegram(message.from_user.id)
        try:
            full_id = await _resolve_rec_id(session, rec_id)
            await RecommendationService(session).reject(full_id, user.id)
            await message.answer(f"❌ Рекомендация {rec_id} отклонена")
        except ValueError as e:
            await message.answer(f"❌ {e}")


@router.callback_query(F.data.startswith("approve:"))
async def cb_approve(query: CallbackQuery):
    rec_id = query.data.split(":")[1]
    await _do_approve(query.message, rec_id, query=query)


@router.callback_query(F.data.startswith("reject:"))
async def cb_reject(query: CallbackQuery):
    async with async_session_factory() as session:
        user = await UserService(session).get_or_create_by_telegram(query.from_user.id)
        rec_id = query.data.split(":")[1]
        try:
            full_id = await _resolve_rec_id(session, rec_id)
            await RecommendationService(session).reject(full_id, user.id)
            await query.answer("Отклонено")
            await query.message.edit_reply_markup(reply_markup=None)
        except ValueError as e:
            await query.answer(str(e), show_alert=True)


async def _do_approve(message: Message, rec_id: str, query: CallbackQuery | None = None):
    async with async_session_factory() as session:
        user = await UserService(session).get_or_create_by_telegram(message.from_user.id)
        try:
            full_id = await _resolve_rec_id(session, rec_id)
            result = await RecommendationService(session).approve(full_id, user.id)
            if result.get("action") in ("sell", "reduce"):
                lines = [
                    f"✅ {result['action'].upper()} выполнено",
                    "",
                    f"{result['symbol']}  qty={result['quantity']:.4f}",
                    f"Цена: ${result['entry_price']:,.2f}",
                    f"P&L: ${result.get('pnl', 0):+,.2f}",
                ]
            else:
                lines = [
                    "✅ ПОКУПКА ЗАПИСАНА В БАНК",
                    "",
                    f"{result['symbol']}  qty={result['quantity']:.4f}",
                    f"Вход: ${result['entry_price']:,.2f}",
                ]
                if result.get("stop_loss"):
                    lines.append(f"Stop-loss: ${result['stop_loss']:,.2f}")
            text = "\n".join(lines)
            if query:
                await query.answer("Одобрено!")
                await message.edit_reply_markup(reply_markup=None)
            await message.answer(text)
        except ValueError as e:
            if query:
                await query.answer(str(e), show_alert=True)
            else:
                await message.answer(f"❌ {e}")


def _extract_id(text: str) -> str | None:
    parts = text.split(maxsplit=1)
    return parts[1].strip() if len(parts) > 1 else None


async def _resolve_rec_id(session, partial: str):
    from sqlalchemy import select
    from app.models import Recommendation

    if len(partial) >= 32:
        from uuid import UUID
        return UUID(partial)
    result = await session.execute(select(Recommendation))
    for rec in result.scalars():
        if str(rec.id).startswith(partial):
            return rec.id
    raise ValueError("Рекомендация не найдена")


@router.message(Command("status"))
async def cmd_status(message: Message):
    if not _is_authorized(message.from_user.id):
        return
    await message.answer(
        "🟢 Система запущена\n\n"
        "Режим: консервативный\n"
        f"Анализ рынка: 1 раз в день ({settings.daily_analysis_hour:02d}:{settings.daily_analysis_minute:02d} UTC)\n"
        "Отчёт о заработке: воскресенье 10:00 UTC\n"
        "По умолчанию: NO_ACTION (без сигнала — без предложений)\n"
        f"Confidence ≥{settings.min_confidence_threshold} | Risk ≤{settings.max_risk_score}\n"
        f"Evidence quality ≥{settings.min_evidence_quality}"
    )
