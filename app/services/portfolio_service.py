"""Portfolio service — cash, P&L, deposits, price updates."""

from datetime import datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import PositionStatus, RecommendationStatus, TransactionType
from app.models import Asset, PortfolioSnapshot, Position, Recommendation, Transaction, User
from app.providers.markets.crypto import CryptoMarketClient

CASH_SYMBOL = "USD"


class PortfolioService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.market = CryptoMarketClient()

    async def ensure_cash_asset(self) -> Asset:
        result = await self.session.execute(
            select(Asset).where(Asset.symbol == CASH_SYMBOL, Asset.asset_type == "other")
        )
        asset = result.scalar_one_or_none()
        if asset:
            return asset
        asset = Asset(symbol=CASH_SYMBOL, name="US Dollar Cash", asset_type="other", currency="USD")
        self.session.add(asset)
        await self.session.commit()
        await self.session.refresh(asset)
        return asset

    async def deposit(self, user_id: UUID, amount: Decimal, notes: str | None = None) -> Transaction:
        cash = await self.ensure_cash_asset()
        tx = Transaction(
            id=uuid4(),
            user_id=user_id,
            asset_id=cash.id,
            transaction_type=TransactionType.DEPOSIT.value,
            quantity=amount,
            price=Decimal("1"),
            total_value=amount,
            fees=Decimal("0"),
            notes=notes or "Deposit",
            executed_at=datetime.utcnow(),
        )
        self.session.add(tx)
        await self.session.commit()
        await self.session.refresh(tx)
        return tx

    async def withdraw(self, user_id: UUID, amount: Decimal, notes: str | None = None) -> Transaction:
        cash = await self.cash_balance(user_id)
        if cash < amount:
            raise ValueError(f"Недостаточно средств: доступно ${cash:.2f}")
        cash_asset = await self.ensure_cash_asset()
        tx = Transaction(
            id=uuid4(),
            user_id=user_id,
            asset_id=cash_asset.id,
            transaction_type=TransactionType.WITHDRAWAL.value,
            quantity=amount,
            price=Decimal("1"),
            total_value=amount,
            fees=Decimal("0"),
            notes=notes or "Withdrawal",
            executed_at=datetime.utcnow(),
        )
        self.session.add(tx)
        await self.session.commit()
        await self.session.refresh(tx)
        return tx

    async def cash_balance(self, user_id: UUID) -> Decimal:
        result = await self.session.execute(
            select(Transaction).where(Transaction.user_id == user_id)
        )
        txs = result.scalars().all()
        balance = Decimal("0")
        for tx in txs:
            t = tx.transaction_type
            if t == TransactionType.DEPOSIT.value:
                balance += tx.total_value
            elif t == TransactionType.WITHDRAWAL.value:
                balance -= tx.total_value
            elif t == TransactionType.BUY.value:
                balance -= tx.total_value + tx.fees
            elif t == TransactionType.SELL.value:
                balance += tx.total_value - tx.fees
            elif t == TransactionType.FEE.value:
                balance -= tx.total_value
        return balance

    async def update_prices_for_user(self, user_id: UUID) -> int:
        result = await self.session.execute(
            select(Position).where(
                Position.user_id == user_id,
                Position.status == PositionStatus.OPEN.value,
            )
        )
        positions = result.scalars().all()
        updated = 0

        asset_ids = {p.asset_id for p in positions}
        assets_map: dict[UUID, Asset] = {}
        if asset_ids:
            ar = await self.session.execute(select(Asset).where(Asset.id.in_(asset_ids)))
            assets_map = {a.id: a for a in ar.scalars()}

        cg_ids = []
        pos_by_cg: dict[str, list[Position]] = {}
        for p in positions:
            asset = assets_map.get(p.asset_id)
            if not asset:
                continue
            cg_id = (asset.external_ids or {}).get("coingecko")
            if cg_id:
                cg_ids.append(cg_id)
                pos_by_cg.setdefault(cg_id, []).append(p)

        prices = await self.market.get_prices_batch(list(set(cg_ids)))

        for cg_id, price in prices.items():
            for p in pos_by_cg.get(cg_id, []):
                p.current_price = price
                p.unrealized_pnl = (price - p.avg_entry_price) * p.quantity
                if p.avg_entry_price:
                    p.unrealized_pnl_pct = (price / p.avg_entry_price - 1) * 100
                updated += 1

        if updated:
            await self.session.commit()
        return updated

    async def get_summary(self, user_id: UUID) -> dict:
        await self.update_prices_for_user(user_id)

        result = await self.session.execute(
            select(Position, Asset)
            .join(Asset, Asset.id == Position.asset_id)
            .where(Position.user_id == user_id, Position.status == PositionStatus.OPEN.value)
        )
        rows = result.all()

        cash = await self.cash_balance(user_id)
        total_invested = Decimal("0")
        total_unrealized = Decimal("0")
        positions_data = []

        for pos, asset in rows:
            invested = pos.quantity * pos.avg_entry_price
            total_invested += invested
            total_unrealized += pos.unrealized_pnl or Decimal("0")
            current = pos.current_price or pos.avg_entry_price
            positions_data.append({
                "id": str(pos.id),
                "symbol": asset.symbol,
                "name": asset.name,
                "quantity": float(pos.quantity),
                "avg_entry_price": float(pos.avg_entry_price),
                "current_price": float(current),
                "unrealized_pnl": float(pos.unrealized_pnl or 0),
                "unrealized_pnl_pct": float(pos.unrealized_pnl_pct or 0),
                "stop_loss": float(pos.stop_loss) if pos.stop_loss else None,
                "take_profit": float(pos.take_profit) if pos.take_profit else None,
            })

        positions_value = sum(
            Decimal(str(p["quantity"])) * Decimal(str(p["current_price"])) for p in positions_data
        )
        total_value = cash + positions_value

        return {
            "user_id": str(user_id),
            "total_value": float(total_value),
            "cash_balance": float(cash),
            "total_invested": float(total_invested),
            "unrealized_pnl": float(total_unrealized),
            "open_positions": len(positions_data),
            "positions": positions_data,
        }

    async def get_profit_breakdown(self, user_id: UUID, period: str = "all") -> dict:
        await self.update_prices_for_user(user_id)

        realized = await self._realized_pnl(user_id, period)
        summary = await self.get_summary(user_id)
        unrealized = Decimal(str(summary["unrealized_pnl"]))
        total = realized + unrealized

        deposits = await self._sum_tx(user_id, TransactionType.DEPOSIT.value, period)
        win_rate = await self._win_rate(user_id, period)

        return {
            "user_id": str(user_id),
            "period": period,
            "realized_pnl": float(realized),
            "unrealized_pnl": float(unrealized),
            "total_pnl": float(total),
            "total_deposits": float(deposits),
            "return_on_deposits_pct": float(total / deposits * 100) if deposits else 0.0,
            "win_rate": win_rate,
            "all_time_realized": float(await self._realized_pnl(user_id, "all")),
        }

    async def _realized_pnl(self, user_id: UUID, period: str) -> Decimal:
        q = select(Recommendation).where(
            Recommendation.user_id == user_id,
            Recommendation.realized_pnl.isnot(None),
            Recommendation.status.in_([
                RecommendationStatus.CLOSED_WIN.value,
                RecommendationStatus.CLOSED_LOSS.value,
                RecommendationStatus.CLOSED_NEUTRAL.value,
            ]),
        )
        if period != "all":
            days = {"7d": 7, "30d": 30, "90d": 90}.get(period, 30)
            since = datetime.utcnow() - timedelta(days=days)
            q = q.where(Recommendation.outcome_resolved_at >= since)

        result = await self.session.execute(q)
        recs = result.scalars().all()
        return sum((r.realized_pnl or Decimal("0") for r in recs), start=Decimal("0"))

    async def _sum_tx(self, user_id: UUID, tx_type: str, period: str) -> Decimal:
        q = select(func.coalesce(func.sum(Transaction.total_value), 0)).where(
            Transaction.user_id == user_id,
            Transaction.transaction_type == tx_type,
        )
        if period != "all":
            days = {"7d": 7, "30d": 30, "90d": 90}.get(period, 30)
            since = datetime.utcnow() - timedelta(days=days)
            q = q.where(Transaction.executed_at >= since)
        result = await self.session.execute(q)
        return Decimal(str(result.scalar() or 0))

    async def _win_rate(self, user_id: UUID, period: str) -> float | None:
        q = select(Recommendation).where(
            Recommendation.user_id == user_id,
            Recommendation.status.in_([
                RecommendationStatus.CLOSED_WIN.value,
                RecommendationStatus.CLOSED_LOSS.value,
            ]),
        )
        if period != "all":
            days = {"7d": 7, "30d": 30, "90d": 90}.get(period, 30)
            since = datetime.utcnow() - timedelta(days=days)
            q = q.where(Recommendation.outcome_resolved_at >= since)
        result = await self.session.execute(q)
        recs = result.scalars().all()
        if not recs:
            return None
        wins = sum(1 for r in recs if r.status == RecommendationStatus.CLOSED_WIN.value)
        return wins / len(recs)

    async def create_snapshot(self, user_id: UUID) -> PortfolioSnapshot:
        summary = await self.get_summary(user_id)
        profit = await self.get_profit_breakdown(user_id, "all")
        snap = PortfolioSnapshot(
            id=uuid4(),
            user_id=user_id,
            total_value=Decimal(str(summary["total_value"])),
            cash_balance=Decimal(str(summary["cash_balance"])),
            unrealized_pnl=Decimal(str(summary["unrealized_pnl"])),
            realized_pnl=Decimal(str(profit["realized_pnl"])),
            total_realized_all_time=Decimal(str(profit["all_time_realized"])),
            win_rate=Decimal(str(profit["win_rate"])) if profit["win_rate"] else None,
            open_positions=summary["open_positions"],
        )
        self.session.add(snap)
        await self.session.commit()
        return snap

    async def execute_buy_from_recommendation(
        self,
        user_id: UUID,
        recommendation: Recommendation,
        quantity: Decimal | None = None,
    ) -> Position:
        if not recommendation.asset_id:
            raise ValueError("Рекомендация без актива")

        asset = await self.session.get(Asset, recommendation.asset_id)
        if not asset:
            raise ValueError("Актив не найден")

        cg_id = (asset.external_ids or {}).get("coingecko")
        price = await self.market.get_price(cg_id) if cg_id else None
        if not price:
            price = recommendation.entry_price or Decimal("0")
        if price <= 0:
            raise ValueError("Не удалось получить цену актива")

        summary = await self.get_summary(user_id)
        total_value = Decimal(str(summary["total_value"]))
        size_pct = recommendation.suggested_size_pct or Decimal("5")
        invest_amount = total_value * size_pct / 100

        if quantity is None:
            quantity = invest_amount / price

        cost = quantity * price
        if quantity <= 0 or cost <= 0:
            raise ValueError("Нулевой размер позиции — пополните счёт (/deposit)")
        cash = await self.cash_balance(user_id)
        if cost > cash:
            raise ValueError(f"Недостаточно кэша: нужно ${cost:.2f}, доступно ${cash:.2f}")

        base_case = recommendation.base_case or {}
        stop_loss = Decimal(str(base_case.get("stop_loss", price * Decimal("0.92"))))
        take_profit = Decimal(str(base_case.get("price_target", price * Decimal("1.15"))))

        position = Position(
            id=uuid4(),
            user_id=user_id,
            asset_id=asset.id,
            recommendation_id=recommendation.id,
            quantity=quantity,
            avg_entry_price=price,
            current_price=price,
            unrealized_pnl=Decimal("0"),
            unrealized_pnl_pct=Decimal("0"),
            stop_loss=stop_loss,
            take_profit=take_profit,
            status=PositionStatus.OPEN.value,
        )
        tx = Transaction(
            id=uuid4(),
            user_id=user_id,
            asset_id=asset.id,
            position_id=position.id,
            recommendation_id=recommendation.id,
            transaction_type=TransactionType.BUY.value,
            quantity=quantity,
            price=price,
            total_value=cost,
            fees=Decimal("0"),
            executed_at=datetime.utcnow(),
        )

        recommendation.status = RecommendationStatus.EXECUTED.value
        recommendation.entry_price = price

        self.session.add(position)
        self.session.add(tx)
        await self.session.commit()
        await self.session.refresh(position)
        return position

    async def execute_sell_from_recommendation(
        self,
        user_id: UUID,
        recommendation: Recommendation,
        fraction: float = 1.0,
    ) -> dict:
        """Продажа или частичное закрытие позиции по одобренной рекомендации."""
        if not recommendation.asset_id:
            raise ValueError("Рекомендация без актива")

        result = await self.session.execute(
            select(Position).where(
                Position.user_id == user_id,
                Position.asset_id == recommendation.asset_id,
                Position.status == PositionStatus.OPEN.value,
            )
        )
        pos = result.scalar_one_or_none()
        if not pos:
            raise ValueError("Нет открытой позиции по этому активу")

        await self.update_prices_for_user(user_id)
        price = pos.current_price or pos.avg_entry_price
        if price <= 0:
            raise ValueError("Не удалось получить цену")

        if recommendation.action == "reduce":
            fraction = min(fraction, 0.5)
        qty = pos.quantity * Decimal(str(fraction))
        if qty <= 0:
            raise ValueError("Нулевой объём продажи")

        pnl = (price - pos.avg_entry_price) * qty
        pnl_pct = (price / pos.avg_entry_price - 1) * 100 if pos.avg_entry_price else 0

        tx = Transaction(
            id=uuid4(),
            user_id=user_id,
            asset_id=pos.asset_id,
            position_id=pos.id,
            recommendation_id=recommendation.id,
            transaction_type=TransactionType.SELL.value,
            quantity=qty,
            price=price,
            total_value=qty * price,
            fees=Decimal("0"),
            notes=recommendation.action,
            executed_at=datetime.utcnow(),
        )

        remaining = pos.quantity - qty
        if remaining <= Decimal("0.0000001"):
            pos.status = PositionStatus.CLOSED.value
            pos.closed_at = datetime.utcnow()
            pos.quantity = Decimal("0")
        else:
            pos.quantity = remaining

        pos.unrealized_pnl = (price - pos.avg_entry_price) * pos.quantity if remaining > 0 else pnl
        if pos.avg_entry_price and remaining > 0:
            pos.unrealized_pnl_pct = (price / pos.avg_entry_price - 1) * 100

        recommendation.status = RecommendationStatus.EXECUTED.value
        recommendation.exit_price = price
        recommendation.realized_pnl = pnl
        recommendation.realized_pnl_pct = pnl_pct
        if remaining <= Decimal("0.0000001"):
            recommendation.outcome_resolved_at = datetime.utcnow()
            recommendation.status = (
                RecommendationStatus.CLOSED_WIN.value
                if pnl > 0
                else RecommendationStatus.CLOSED_LOSS.value
                if pnl < 0
                else RecommendationStatus.CLOSED_NEUTRAL.value
            )

        self.session.add(tx)
        await self.session.commit()

        asset = await self.session.get(Asset, pos.asset_id)
        return {
            "symbol": asset.symbol if asset else "?",
            "quantity": float(qty),
            "exit_price": float(price),
            "pnl": float(pnl),
            "pnl_pct": float(pnl_pct),
            "remaining_qty": float(remaining),
        }

    async def check_stop_loss_take_profit(self, user_id: UUID) -> list[dict]:
        """Закрывает позиции по stop-loss / take-profit."""
        await self.update_prices_for_user(user_id)
        result = await self.session.execute(
            select(Position).where(
                Position.user_id == user_id,
                Position.status == PositionStatus.OPEN.value,
            )
        )
        closed = []
        for pos in result.scalars().all():
            if not pos.current_price:
                continue
            reason = None
            if pos.stop_loss and pos.current_price <= pos.stop_loss:
                reason = "stop_loss"
            elif pos.take_profit and pos.current_price >= pos.take_profit:
                reason = "take_profit"
            if reason:
                info = await self._close_position(pos, reason)
                closed.append(info)
        return closed

    async def _close_position(self, pos: Position, reason: str) -> dict:
        price = pos.current_price or pos.avg_entry_price
        pnl = (price - pos.avg_entry_price) * pos.quantity
        pnl_pct = (price / pos.avg_entry_price - 1) * 100 if pos.avg_entry_price else 0

        tx = Transaction(
            id=uuid4(),
            user_id=pos.user_id,
            asset_id=pos.asset_id,
            position_id=pos.id,
            recommendation_id=pos.recommendation_id,
            transaction_type=TransactionType.SELL.value,
            quantity=pos.quantity,
            price=price,
            total_value=pos.quantity * price,
            fees=Decimal("0"),
            notes=reason,
            executed_at=datetime.utcnow(),
        )

        pos.status = PositionStatus.CLOSED.value
        pos.closed_at = datetime.utcnow()
        pos.unrealized_pnl = pnl
        pos.unrealized_pnl_pct = pnl_pct

        if pos.recommendation_id:
            rec = await self.session.get(Recommendation, pos.recommendation_id)
            if rec:
                rec.exit_price = price
                rec.realized_pnl = pnl
                rec.realized_pnl_pct = pnl_pct
                rec.outcome_resolved_at = datetime.utcnow()
                rec.status = (
                    RecommendationStatus.CLOSED_WIN.value
                    if pnl > 0
                    else RecommendationStatus.CLOSED_LOSS.value
                    if pnl < 0
                    else RecommendationStatus.CLOSED_NEUTRAL.value
                )

        self.session.add(tx)
        await self.session.commit()

        asset = await self.session.get(Asset, pos.asset_id)
        return {
            "symbol": asset.symbol if asset else "?",
            "reason": reason,
            "pnl": float(pnl),
            "pnl_pct": float(pnl_pct),
        }
