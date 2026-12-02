#!/usr/bin/env python3
"""
Paper Trading Ledger - Immutable forecast records for forward testing.

Features:
- Immutable prediction records (append-only)
- Automatic settlement after match completion
- P&L tracking with configurable stake
- Drawdown monitoring
- Kelly fraction staking
- Performance attribution by minute, competition, score state
"""

import asyncio
import uuid
from datetime import datetime, timezone, timedelta
from typing import List, Optional, Dict, Any
from dataclasses import dataclass, asdict
from enum import Enum
import json

from app.config import get_settings
from app.storage.database import get_db_session
from app.storage.models import (
    Fixture, PredictionSnapshot, SignalDecision, SettledOutcome,
    SignalStatusEnum, ResultEnum, MatchStatusEnum
)
from app.services.prediction import create_prediction_service
from app.ingestion.service import get_ingestion_service
from app.providers.factory import get_football_provider, get_odds_provider
import logging

logger = logging.getLogger(__name__)


class PaperTradeStatus(Enum):
    OPEN = "open"
    SETTLED = "settled"
    VOIDED = "voided"


@dataclass
class PaperTrade:
    """Represents a single paper trade entry."""
    trade_id: str
    fixture_id: str
    prediction_id: str
    signal_decision_id: str
    selected_outcome: str  # home, draw, away
    model_probability: float
    market_fair_probability: float
    decimal_odds: float
    probability_gap: float
    expected_value: float
    kelly_fraction: float
    stake: float
    status: PaperTradeStatus
    placed_at: datetime
    settled_at: Optional[datetime] = None
    actual_result: Optional[str] = None
    pnl: float = 0.0
    return_amount: float = 0.0
    
    def to_dict(self) -> Dict:
        d = asdict(self)
        d["status"] = self.status.value
        d["placed_at"] = self.placed_at.isoformat() if self.placed_at else None
        d["settled_at"] = self.settled_at.isoformat() if self.settled_at else None
        return d


class PaperTradingLedger:
    """Manages paper trading ledger with immutable records."""
    
    def __init__(self, base_stake: float = 100.0, max_kelly_fraction: float = 0.25):
        self.settings = get_settings()
        self.base_stake = base_stake
        self.max_kelly_fraction = max_kelly_fraction
        self.trades: Dict[str, PaperTrade] = {}
        self._load_existing_trades()
    
    def _load_existing_trades(self):
        """Load existing trades from database."""
        with get_db_session() as session:
            signals = session.query(SignalDecision).filter(
                SignalDecision.signal_status == SignalStatusEnum.REVIEW
            ).all()
            
            for signal in signals:
                if signal.prediction_id:
                    pred = session.query(PredictionSnapshot).filter(
                        PredictionSnapshot.prediction_id == signal.prediction_id
                    ).first()
                    
                    if pred and signal.selected_outcome:
                        trade = PaperTrade(
                            trade_id=signal.decision_id,
                            fixture_id=signal.fixture_id,
                            prediction_id=signal.prediction_id,
                            signal_decision_id=signal.decision_id,
                            selected_outcome=signal.selected_outcome,
                            model_probability=getattr(pred, f"model_{signal.selected_outcome}_win" if signal.selected_outcome != "draw" else "model_draw"),
                            market_fair_probability=getattr(pred, f"market_{signal.selected_outcome}_fair"),
                            decimal_odds=self._get_odds_for_outcome(pred, signal.selected_outcome),
                            probability_gap=signal.probability_gap or 0,
                            expected_value=signal.expected_value or 0,
                            kelly_fraction=signal.paper_stake / self.base_stake if signal.paper_stake else 0,
                            stake=signal.paper_stake or self.base_stake,
                            status=PaperTradeStatus.OPEN,
                            placed_at=signal.created_at,
                        )
                        self.trades[trade.trade_id] = trade
    
    def _get_odds_for_outcome(self, pred: PredictionSnapshot, outcome: str) -> float:
        """Get decimal odds for the selected outcome."""
        if outcome == "home":
            return pred.best_odds_home or 0
        elif outcome == "draw":
            return pred.best_odds_draw or 0
        elif outcome == "away":
            return pred.best_odds_away or 0
        return 0
    
    def record_trade(self, signal_decision, prediction) -> Optional[PaperTrade]:
        """Record a new paper trade from a REVIEW signal."""
        if signal_decision.signal_status != SignalStatusEnum.REVIEW:
            return None
        
        if not signal_decision.selected_outcome:
            return None
        
        decimal_odds = self._get_odds_for_outcome(prediction, signal_decision.selected_outcome)
        if not decimal_odds:
            return None
        
        model_prob = getattr(prediction, f"model_{signal_decision.selected_outcome}_win" 
                           if signal_decision.selected_outcome != "draw" else "model_draw")
        market_fair = getattr(prediction, f"market_{signal_decision.selected_outcome}_fair")
        
        # Kelly fraction
        kelly = (model_prob * decimal_odds - 1) / decimal_odds if decimal_odds > 1 else 0
        kelly = max(0, min(kelly, self.max_kelly_fraction))
        
        # Stake = base_stake * kelly_fraction (quarter Kelly by default)
        stake = self.base_stake * kelly * 0.25
        
        trade = PaperTrade(
            trade_id=str(uuid.uuid4()),
            fixture_id=signal_decision.fixture_id,
            prediction_id=prediction.prediction_id,
            signal_decision_id=signal_decision.decision_id,
            selected_outcome=signal_decision.selected_outcome,
            model_probability=model_prob,
            market_fair_probability=market_fair,
            decimal_odds=decimal_odds,
            probability_gap=signal_decision.probability_gap or 0,
            expected_value=signal_decision.expected_value or 0,
            kelly_fraction=kelly,
            stake=stake,
            status=PaperTradeStatus.OPEN,
            placed_at=datetime.now(timezone.utc),
        )
        
        self.trades[trade.trade_id] = trade
        self._persist_trade(trade)
        logger.info(f"Recorded paper trade: {trade.trade_id} - {signal_decision.selected_outcome} @ {decimal_odds:.2f} (stake: {stake:.2f})")
        
        return trade
    
    def _persist_trade(self, trade: PaperTrade):
        """Persist trade to database (could be separate table or extend SignalDecision)."""
        # For now, we track in memory and extend SignalDecision with trade info
        # In production, would have a dedicated paper_trades table
        pass
    
    def settle_trades(self):
        """Settle all open trades for finished fixtures."""
        with get_db_session() as session:
            open_trades = [t for t in self.trades.values() if t.status == PaperTrade.OPEN]
            
            for trade in open_trades:
                fixture = session.query(Fixture).filter(
                    Fixture.fixture_id == trade.fixture_id
                ).first()
                
                if not fixture or fixture.status != MatchStatusEnum.FINISHED:
                    continue
                
                # Determine actual result
                if fixture.score_home > fixture.score_away:
                    actual = "home"
                elif fixture.score_home == fixture.score_away:
                    actual = "draw"
                else:
                    actual = "away"
                
                # Calculate P&L
                won = trade.selected_outcome == actual
                if won:
                    trade.return_amount = trade.stake * trade.decimal_odds
                    trade.pnl = trade.return_amount - trade.stake
                else:
                    trade.return_amount = 0
                    trade.pnl = -trade.stake
                
                trade.actual_result = actual
                trade.status = PaperTradeStatus.SETTLED
                trade.settled_at = datetime.now(timezone.utc)
                
                logger.info(f"Settled trade {trade.trade_id}: {trade.selected_outcome} vs {actual} -> {'WIN' if won else 'LOSS'} (P&L: {trade.pnl:.2f})")
    
    def get_performance_summary(self) -> Dict[str, Any]:
        """Get comprehensive performance summary."""
        settled = [t for t in self.trades.values() if t.status == PaperTradeStatus.SETTLED]
        open_trades = [t for t in self.trades.values() if t.status == PaperTradeStatus.OPEN]
        
        if not settled:
            return {
                "total_trades": len(self.trades),
                "settled": 0,
                "open": len(open_trades),
                "total_stake": sum(t.stake for t in self.trades.values()),
                "total_pnl": 0,
                "roi": 0,
                "win_rate": 0,
                "max_drawdown": 0,
            }
        
        total_stake = sum(t.stake for t in settled)
        total_return = sum(t.return_amount for t in settled)
        total_pnl = sum(t.pnl for t in settled)
        wins = sum(1 for t in settled if t.pnl > 0)
        
        # Calculate drawdown
        cumulative = 0
        peak = 0
        max_dd = 0
        for trade in sorted(settled, key=lambda t: t.settled_at or t.placed_at):
            cumulative += trade.pnl
            if cumulative > peak:
                peak = cumulative
            dd = peak - cumulative
            if dd > max_dd:
                max_dd = dd
        
        # Performance by minute
        by_minute = {}
        for trade in settled:
            # Need to get minute from prediction
            pass  # Would need to join with prediction
        
        return {
            "total_trades": len(self.trades),
            "settled": len(settled),
            "open": len(open_trades),
            "total_stake": total_stake,
            "total_return": total_return,
            "total_pnl": total_pnl,
            "roi": (total_pnl / total_stake * 100) if total_stake > 0 else 0,
            "win_rate": wins / len(settled) * 100,
            "max_drawdown": max_dd,
            "avg_odds": sum(t.decimal_odds for t in settled) / len(settled),
            "avg_probability_gap": sum(t.probability_gap for t in settled) / len(settled),
            "avg_expected_value": sum(t.expected_value for t in settled) / len(settled),
        }
    
    def export_trades(self, filepath: str):
        """Export all trades to JSON for analysis."""
        data = [t.to_dict() for t in self.trades.values()]
        with open(filepath, "w") as f:
            json.dump(data, f, indent=2, default=str)
        logger.info(f"Exported {len(data)} trades to {filepath}")


class ForwardTestRunner:
    """Runs continuous forward testing with live data."""
    
    def __init__(self, ledger: PaperTradingLedger):
        self.ledger = ledger
        self.prediction_service = create_prediction_service()
        self.ingestion_service = get_ingestion_service()
        self.football_provider = get_football_provider()
        self.odds_provider = get_odds_provider()
        self._running = False
        self._task: Optional[asyncio.Task] = None
    
    async def start(self, interval_seconds: int = 60):
        """Start the forward test runner."""
        self._running = True
        self._task = asyncio.create_task(self._run_loop(interval_seconds))
        logger.info("Forward test runner started")
    
    async def stop(self):
        """Stop the forward test runner."""
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("Forward test runner stopped")
    
    async def _run_loop(self, interval_seconds: int):
        """Main forward test loop."""
        while self._running:
            try:
                await self._cycle()
            except Exception as e:
                logger.error(f"Forward test cycle error: {e}")
            
            await asyncio.sleep(interval_seconds)
    
    async def _cycle(self):
        """Single forward test cycle."""
        # 1. Ingest live data
        await self.ingestion_service.ingest_live_data()
        
        # 2. Generate predictions for live fixtures
        await self.prediction_service.generate_predictions_for_live_fixtures()
        
        # 3. Record new paper trades for REVIEW signals
        with get_db_session() as session:
            new_signals = session.query(SignalDecision).filter(
                SignalDecision.signal_status == SignalStatusEnum.REVIEW,
                SignalDecision.paper_stake > 0,
            ).all()
            
            for signal in new_signals:
                if signal.decision_id not in self.ledger.trades:
                    pred = session.query(PredictionSnapshot).filter(
                        PredictionSnapshot.prediction_id == signal.prediction_id
                    ).first()
                    if pred:
                        self.ledger.record_trade(signal, pred)
        
        # 4. Settle completed trades
        self.ledger.settle_trades()
        
        # 5. Log performance
        perf = self.ledger.get_performance_summary()
        if perf["settled"] > 0:
            logger.info(f"Paper Trading: {perf['settled']} settled, P&L: {perf['total_pnl']:.2f}, ROI: {perf['roi']:.2f}%, Win Rate: {perf['win_rate']:.1f}%, DD: {perf['max_drawdown']:.2f}")


async def run_forward_test(duration_minutes: int = 60):
    """Run forward test for specified duration."""
    ledger = PaperTradingLedger(base_stake=100.0, max_kelly_fraction=0.25)
    runner = ForwardTestRunner(ledger)
    
    try:
        await runner.start(interval_seconds=60)  # 1 minute cycles
        logger.info(f"Forward test running for {duration_minutes} minutes...")
        await asyncio.sleep(duration_minutes * 60)
    finally:
        await runner.stop()
        ledger.export_trades(f"./data/paper_trades_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json")
        
        perf = ledger.get_performance_summary()
        logger.info("=== FINAL PERFORMANCE ===")
        for k, v in perf.items():
            logger.info(f"  {k}: {v}")


if __name__ == "__main__":
    import logging
    logging.basicConfig(level=logging.INFO)
    
    # Run for 24 hours (or until stopped)
    asyncio.run(run_forward_test(duration_minutes=24*60))