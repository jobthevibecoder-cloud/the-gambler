# Paper trading ledger API routes
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime
import uuid
from app.storage.database import get_db
from app.storage.models import SettledOutcome, SignalDecision, Fixture, PredictionSnapshot
from pydantic import BaseModel
from sqlalchemy import func


router = APIRouter()


class LedgerEntryResponse(BaseModel):
    outcome_id: str
    fixture_id: str
    prediction_id: str
    signal_decision_id: Optional[str]
    final_score_home: int
    final_score_away: int
    result: str
    model_predicted: str
    signal_status: str
    paper_stake: float
    paper_return: float
    paper_pnl: float
    settled_at: datetime
    fixture_info: dict

    class Config:
        from_attributes = True


class LedgerSummaryResponse(BaseModel):
    total_forecasts: int
    settled: int
    open: int
    void: int
    total_stake: float
    total_return: float
    total_pnl: float
    roi: float
    hit_rate: float
    avg_odds_freshness: Optional[float]
    avg_data_coverage: float


@router.get("/ledger", response_model=List[LedgerEntryResponse])
async def get_ledger(
    fixture_id: Optional[str] = Query(None),
    result: Optional[str] = Query(None),
    signal_status: Optional[str] = Query(None),
    limit: int = Query(100, le=500),
    db: Session = Depends(get_db),
):
    """Get paper trading ledger entries."""
    query = db.query(SettledOutcome).join(Fixture)
    
    if fixture_id:
        query = query.filter(SettledOutcome.fixture_id == fixture_id)
    if result:
        query = query.filter(SettledOutcome.result == result)
    if signal_status:
        query = query.filter(SettledOutcome.signal_status == signal_status)
    
    query = query.order_by(SettledOutcome.settled_at.desc()).limit(limit)
    
    outcomes = query.all()
    
    return [
        LedgerEntryResponse(
            outcome_id=o.outcome_id,
            fixture_id=o.fixture_id,
            prediction_id=o.prediction_id,
            signal_decision_id=o.signal_decision_id,
            final_score_home=o.final_score_home,
            final_score_away=o.final_score_away,
            result=o.result.value,
            model_predicted=o.model_predicted.value,
            signal_status=o.signal_status.value,
            paper_stake=o.paper_stake,
            paper_return=o.paper_return,
            paper_pnl=o.paper_pnl,
            settled_at=o.settled_at,
            fixture_info={
                "home_team": o.fixture.home_team.name if o.fixture.home_team else "Unknown",
                "away_team": o.fixture.away_team.name if o.fixture.away_team else "Unknown",
                "competition": o.fixture.competition.name if o.fixture.competition else "Unknown",
            }
        )
        for o in outcomes
    ]


@router.get("/ledger/summary", response_model=LedgerSummaryResponse)
async def get_ledger_summary(db: Session = Depends(get_db)):
    """Get paper trading ledger summary statistics."""
    # Total forecasts (signals with REVIEW or WATCH)
    total_signals = db.query(SignalDecision).filter(
        SignalDecision.signal_status.in_(["REVIEW", "WATCH"])
    ).count()
    
    # Settled outcomes
    settled = db.query(SettledOutcome).all()
    
    if not settled:
        return LedgerSummaryResponse(
            total_forecasts=total_signals,
            settled=0,
            open=total_signals,
            void=0,
            total_stake=0.0,
            total_return=0.0,
            total_pnl=0.0,
            roi=0.0,
            hit_rate=0.0,
            avg_odds_freshness=None,
            avg_data_coverage=0.0,
        )
    
    total_stake = sum(o.paper_stake for o in settled)
    total_return = sum(o.paper_return for o in settled)
    total_pnl = sum(o.paper_pnl for o in settled)
    
    wins = sum(1 for o in settled if o.paper_pnl > 0)
    hit_rate = wins / len(settled) if settled else 0.0
    
    roi = (total_pnl / total_stake) if total_stake > 0 else 0.0
    
    return LedgerSummaryResponse(
        total_forecasts=total_signals,
        settled=len(settled),
        open=max(0, total_signals - len(settled)),
        void=0,
        total_stake=total_stake,
        total_return=total_return,
        total_pnl=total_pnl,
        roi=roi,
        hit_rate=hit_rate,
        avg_odds_freshness=None,  # Would need to join predictions
        avg_data_coverage=0.0,    # Would need to join predictions
    )


@router.get("/ledger/by-minute-band")
async def get_ledger_by_minute_band(db: Session = Depends(get_db)):
    """Get P&L breakdown by minute band."""
    outcomes = db.query(SettledOutcome).join(PredictionSnapshot).all()
    
    bands = {
        "0-29": {"stake": 0, "return": 0, "pnl": 0, "count": 0, "wins": 0},
        "30-44": {"stake": 0, "return": 0, "pnl": 0, "count": 0, "wins": 0},
        "45-59": {"stake": 0, "return": 0, "pnl": 0, "count": 0, "wins": 0},
        "60-74": {"stake": 0, "return": 0, "pnl": 0, "count": 0, "wins": 0},
        "75-89": {"stake": 0, "return": 0, "pnl": 0, "count": 0, "wins": 0},
        "90+": {"stake": 0, "return": 0, "pnl": 0, "count": 0, "wins": 0},
    }
    
    for o in outcomes:
        pred = o.prediction
        if not pred:
            continue
        
        minute = pred.minute
        if minute < 30:
            band = "0-29"
        elif minute < 45:
            band = "30-44"
        elif minute < 60:
            band = "45-59"
        elif minute < 75:
            band = "60-74"
        elif minute < 90:
            band = "75-89"
        else:
            band = "90+"
        
        bands[band]["stake"] += o.paper_stake
        bands[band]["return"] += o.paper_return
        bands[band]["pnl"] += o.paper_pnl
        bands[band]["count"] += 1
        if o.paper_pnl > 0:
            bands[band]["wins"] += 1
    
    # Calculate ROI and hit rate per band
    for band in bands.values():
        band["roi"] = band["pnl"] / band["stake"] if band["stake"] > 0 else 0
        band["hit_rate"] = band["wins"] / band["count"] if band["count"] > 0 else 0
    
    return bands


@router.get("/ledger/by-score-state")
async def get_ledger_by_score_state(db: Session = Depends(get_db)):
    """Get P&L breakdown by score state at prediction time."""
    outcomes = db.query(SettledOutcome).join(PredictionSnapshot).all()
    
    states = {
        "level": {"stake": 0, "return": 0, "pnl": 0, "count": 0, "wins": 0},
        "home_lead_1": {"stake": 0, "return": 0, "pnl": 0, "count": 0, "wins": 0},
        "away_lead_1": {"stake": 0, "return": 0, "pnl": 0, "count": 0, "wins": 0},
        "home_lead_2+": {"stake": 0, "return": 0, "pnl": 0, "count": 0, "wins": 0},
        "away_lead_2+": {"stake": 0, "return": 0, "pnl": 0, "count": 0, "wins": 0},
    }
    
    for o in outcomes:
        pred = o.prediction
        if not pred:
            continue
        
        diff = pred.score_home - pred.score_away
        if diff == 0:
            state = "level"
        elif diff == 1:
            state = "home_lead_1"
        elif diff == -1:
            state = "away_lead_1"
        elif diff >= 2:
            state = "home_lead_2+"
        else:
            state = "away_lead_2+"
        
        states[state]["stake"] += o.paper_stake
        states[state]["return"] += o.paper_return
        states[state]["pnl"] += o.paper_pnl
        states[state]["count"] += 1
        if o.paper_pnl > 0:
            states[state]["wins"] += 1
    
    for state in states.values():
        state["roi"] = state["pnl"] / state["stake"] if state["stake"] > 0 else 0
        state["hit_rate"] = state["wins"] / state["count"] if state["count"] > 0 else 0
    
    return states


@router.post("/ledger/settle/{fixture_id}")
async def settle_fixture(fixture_id: str, final_home: int, final_away: int, db: Session = Depends(get_db)):
    """Manually settle a fixture (for testing)."""
    # Find open predictions for this fixture
    predictions = db.query(PredictionSnapshot).filter(
        PredictionSnapshot.fixture_id == fixture_id
    ).all()
    
    settled_count = 0
    for pred in predictions:
        # Check if already settled
        existing = db.query(SettledOutcome).filter(
            SettledOutcome.prediction_id == pred.prediction_id
        ).first()
        if existing:
            continue
        
        # Determine result
        if final_home > final_away:
            result = "home"
        elif final_home < final_away:
            result = "away"
        else:
            result = "draw"
        
        # Determine model prediction
        probs = {"home": pred.model_home_win, "draw": pred.model_draw, "away": pred.model_away_win}
        model_predicted = max(probs, key=probs.get)
        
        # Find signal decision
        signal = db.query(SignalDecision).filter(
            SignalDecision.prediction_id == pred.prediction_id
        ).first()
        
        # Calculate return
        paper_return = 0.0
        if signal and signal.selected_outcome and signal.selected_outcome.value == result:
            # Won - return stake * odds
            odds_attr = f"best_odds_{signal.selected_outcome.value}"
            odds = getattr(pred, odds_attr, 0)
            paper_return = signal.paper_stake * odds
        elif signal and signal.selected_outcome:
            # Lost
            paper_return = 0.0
        else:
            # No signal - void
            paper_return = signal.paper_stake if signal else 1.0
        
        paper_pnl = paper_return - (signal.paper_stake if signal else 1.0)
        
        outcome = SettledOutcome(
            outcome_id=str(uuid.uuid4()),
            fixture_id=fixture_id,
            prediction_id=pred.prediction_id,
            signal_decision_id=signal.decision_id if signal else None,
            final_score_home=final_home,
            final_score_away=final_away,
            result=result,
            model_predicted=model_predicted,
            signal_status=signal.signal_status if signal else "NO_SIGNAL",
            paper_stake=signal.paper_stake if signal else 1.0,
            paper_return=paper_return,
            paper_pnl=paper_pnl,
        )
        db.add(outcome)
        settled_count += 1
    
    db.commit()
    
    return {"settled": settled_count}


