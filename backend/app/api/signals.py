# Signals API routes
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime
from app.storage.database import get_db
from app.storage.models import SignalDecision, Fixture
from pydantic import BaseModel


router = APIRouter()


class SignalResponse(BaseModel):
    decision_id: str
    prediction_id: str
    fixture_id: str
    signal_status: str
    selected_outcome: Optional[str]
    probability_gap: Optional[float]
    expected_value: Optional[float]
    reasons: List[str]
    paper_stake: float
    hypothetical_return: Optional[float]
    created_at: datetime
    fixture_info: dict

    class Config:
        from_attributes = True


@router.get("/signals", response_model=List[SignalResponse])
async def get_signals(
    fixture_id: Optional[str] = Query(None),
    signal_status: Optional[str] = Query(None),
    selected_outcome: Optional[str] = Query(None),
    limit: int = Query(50, le=100),
    db: Session = Depends(get_db),
):
    """Get signal decisions with fixture info."""
    query = db.query(SignalDecision).join(Fixture)
    
    if fixture_id:
        query = query.filter(SignalDecision.fixture_id == fixture_id)
    if signal_status:
        query = query.filter(SignalDecision.signal_status == signal_status)
    if selected_outcome:
        query = query.filter(SignalDecision.selected_outcome == selected_outcome)
    
    query = query.order_by(SignalDecision.created_at.desc()).limit(limit)
    
    signals = query.all()
    
    return [
        SignalResponse(
            decision_id=s.decision_id,
            prediction_id=s.prediction_id,
            fixture_id=s.fixture_id,
            signal_status=s.signal_status.value,
            selected_outcome=s.selected_outcome.value if s.selected_outcome else None,
            probability_gap=s.probability_gap,
            expected_value=s.expected_value,
            reasons=eval(s.reasons) if s.reasons else [],
            paper_stake=s.paper_stake,
            hypothetical_return=s.hypothetical_return,
            created_at=s.created_at,
            fixture_info={
                "home_team": s.fixture.home_team.name if s.fixture.home_team else "Unknown",
                "away_team": s.fixture.away_team.name if s.fixture.away_team else "Unknown",
                "competition": s.fixture.competition.name if s.fixture.competition else "Unknown",
                "minute": s.fixture.match_minute,
                "score": f"{s.fixture.score_home or 0}-{s.fixture.score_away or 0}",
            }
        )
        for s in signals
    ]


@router.get("/signals/review", response_model=List[SignalResponse])
async def get_review_signals(
    limit: int = Query(20, le=50),
    db: Session = Depends(get_db),
):
    """Get signals with REVIEW status (actionable)."""
    signals = db.query(SignalDecision).join(Fixture).filter(
        SignalDecision.signal_status == "REVIEW"
    ).order_by(SignalDecision.created_at.desc()).limit(limit).all()
    
    return [
        SignalResponse(
            decision_id=s.decision_id,
            prediction_id=s.prediction_id,
            fixture_id=s.fixture_id,
            signal_status=s.signal_status.value,
            selected_outcome=s.selected_outcome.value if s.selected_outcome else None,
            probability_gap=s.probability_gap,
            expected_value=s.expected_value,
            reasons=eval(s.reasons) if s.reasons else [],
            paper_stake=s.paper_stake,
            hypothetical_return=s.hypothetical_return,
            created_at=s.created_at,
            fixture_info={
                "home_team": s.fixture.home_team.name if s.fixture.home_team else "Unknown",
                "away_team": s.fixture.away_team.name if s.fixture.away_team else "Unknown",
                "competition": s.fixture.competition.name if s.fixture.competition else "Unknown",
                "minute": s.fixture.match_minute,
                "score": f"{s.fixture.score_home or 0}-{s.fixture.score_away or 0}",
            }
        )
        for s in signals
    ]