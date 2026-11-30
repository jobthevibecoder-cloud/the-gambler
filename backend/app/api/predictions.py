# Predictions API routes
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime
from app.storage.database import get_db
from app.storage.models import (
    PredictionSnapshot, FeatureSnapshot, SignalDecision,
    Fixture, OddsSnapshot
)
from app.services.prediction import create_prediction_service
from pydantic import BaseModel


router = APIRouter()


class PredictionResponse(BaseModel):
    prediction_id: str
    fixture_id: str
    model_version: str
    minute: int
    score_home: int
    score_away: int
    model_home_win: float
    model_draw: float
    model_away_win: float
    market_home_fair: Optional[float]
    market_draw_fair: Optional[float]
    market_away_fair: Optional[float]
    home_gap: Optional[float]
    draw_gap: Optional[float]
    away_gap: Optional[float]
    best_bookmaker: Optional[str]
    best_odds_home: Optional[float]
    best_odds_draw: Optional[float]
    best_odds_away: Optional[float]
    odds_timestamp: Optional[datetime]
    signal_status: str
    signal_reasons: List[str]
    model_uncertainty: Optional[float]
    player_data_coverage: float
    team_data_coverage: float
    created_at: datetime

    class Config:
        from_attributes = True


class SignalDecisionResponse(BaseModel):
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

    class Config:
        from_attributes = True


class MatchCardResponse(BaseModel):
    """Combined response for dashboard match cards."""
    fixture_id: str
    competition_name: str
    home_team_name: str
    away_team_name: str
    status: str
    match_minute: Optional[int]
    score_home: Optional[int]
    score_away: Optional[int]
    model_home_win: Optional[float]
    model_draw: Optional[float]
    model_away_win: Optional[float]
    market_home_fair: Optional[float]
    market_draw_fair: Optional[float]
    market_away_fair: Optional[float]
    best_bookmaker: Optional[str]
    best_odds_home: Optional[float]
    best_odds_draw: Optional[float]
    best_odds_away: Optional[float]
    odds_timestamp: Optional[datetime]
    signal_status: str
    signal_reasons: List[str]
    largest_gap: float
    model_uncertainty: Optional[float]
    player_data_coverage: float
    team_data_coverage: float
    feed_age_seconds: Optional[int]


@router.get("/predictions", response_model=List[PredictionResponse])
async def get_predictions(
    fixture_id: Optional[str] = Query(None),
    signal_status: Optional[str] = Query(None),
    minute_min: Optional[int] = Query(None, ge=0),
    limit: int = Query(50, le=100),
    db: Session = Depends(get_db),
):
    """Get predictions with optional filters."""
    query = db.query(PredictionSnapshot).join(Fixture)
    
    if fixture_id:
        query = query.filter(PredictionSnapshot.fixture_id == fixture_id)
    if signal_status:
        query = query.filter(PredictionSnapshot.signal_status == signal_status)
    if minute_min is not None:
        query = query.filter(PredictionSnapshot.minute >= minute_min)
    
    query = query.order_by(PredictionSnapshot.created_at.desc()).limit(limit)
    
    predictions = query.all()
    
    return [
        PredictionResponse(
            prediction_id=p.prediction_id,
            fixture_id=p.fixture_id,
            model_version=p.model_version,
            minute=p.minute,
            score_home=p.score_home,
            score_away=p.score_away,
            model_home_win=p.model_home_win,
            model_draw=p.model_draw,
            model_away_win=p.model_away_win,
            market_home_fair=p.market_home_fair,
            market_draw_fair=p.market_draw_fair,
            market_away_fair=p.market_away_fair,
            home_gap=p.home_gap,
            draw_gap=p.draw_gap,
            away_gap=p.away_gap,
            best_bookmaker=p.best_bookmaker,
            best_odds_home=p.best_odds_home,
            best_odds_draw=p.best_odds_draw,
            best_odds_away=p.best_odds_away,
            odds_timestamp=p.odds_timestamp,
            signal_status=p.signal_status,
            signal_reasons=eval(p.signal_reasons) if p.signal_reasons else [],
            model_uncertainty=p.model_uncertainty,
            player_data_coverage=p.player_data_coverage,
            team_data_coverage=p.team_data_coverage,
            created_at=p.created_at,
        )
        for p in predictions
    ]


@router.get("/predictions/live", response_model=List[MatchCardResponse])
async def get_live_predictions(
    minute_min: int = Query(0, ge=0),
    minute_max: int = Query(120, le=120),
    signal_filter: Optional[str] = Query(None),
    limit: int = Query(20, le=50),
    db: Session = Depends(get_db),
):
    """Get live predictions formatted for dashboard match cards."""
    # Get latest prediction per live fixture
    subquery = db.query(
        PredictionSnapshot.fixture_id,
        PredictionSnapshot.prediction_id,
    ).join(Fixture).filter(
        Fixture.status.in_(["live", "halftime"]),
        Fixture.match_minute >= minute_min,
        Fixture.match_minute <= minute_max,
    ).distinct(PredictionSnapshot.fixture_id).subquery()
    
    predictions = db.query(PredictionSnapshot).join(
        subquery, 
        PredictionSnapshot.prediction_id == subquery.c.prediction_id
    ).join(Fixture).all()
    
    results = []
    for p in predictions:
        fixture = p.fixture
        
        # Calculate largest gap
        gaps = [g for g in [p.home_gap, p.draw_gap, p.away_gap] if g is not None]
        largest_gap = max(gaps, key=abs) if gaps else 0.0
        
        # Calculate feed age
        feed_age = None
        if p.odds_timestamp:
            feed_age = int((datetime.utcnow() - p.odds_timestamp).total_seconds())
        
        if signal_filter and p.signal_status != signal_filter:
            continue
        
        results.append(MatchCardResponse(
            fixture_id=p.fixture_id,
            competition_name=fixture.competition.name if fixture.competition else "Unknown",
            home_team_name=fixture.home_team.name if fixture.home_team else "Unknown",
            away_team_name=fixture.away_team.name if fixture.away_team else "Unknown",
            status=fixture.status.value,
            match_minute=fixture.match_minute,
            score_home=fixture.score_home,
            score_away=fixture.score_away,
            model_home_win=p.model_home_win,
            model_draw=p.model_draw,
            model_away_win=p.model_away_win,
            market_home_fair=p.market_home_fair,
            market_draw_fair=p.market_draw_fair,
            market_away_fair=p.market_away_fair,
            best_bookmaker=p.best_bookmaker,
            best_odds_home=p.best_odds_home,
            best_odds_draw=p.best_odds_draw,
            best_odds_away=p.best_odds_away,
            odds_timestamp=p.odds_timestamp,
            signal_status=p.signal_status,
            signal_reasons=eval(p.signal_reasons) if p.signal_reasons else [],
            largest_gap=largest_gap,
            model_uncertainty=p.model_uncertainty,
            player_data_coverage=p.player_data_coverage,
            team_data_coverage=p.team_data_coverage,
            feed_age_seconds=feed_age,
        ))
    
    # Sort by data quality and gap
    results.sort(key=lambda x: (x.team_data_coverage, abs(x.largest_gap)), reverse=True)
    
    return results[:limit]


@router.get("/predictions/{prediction_id}", response_model=PredictionResponse)
async def get_prediction(prediction_id: str, db: Session = Depends(get_db)):
    """Get prediction by ID."""
    prediction = db.query(PredictionSnapshot).filter(
        PredictionSnapshot.prediction_id == prediction_id
    ).first()
    
    if not prediction:
        return {"error": "Prediction not found"}, 404
    
    return PredictionResponse.model_validate(prediction)


@router.get("/signals", response_model=List[SignalDecisionResponse])
async def get_signals(
    fixture_id: Optional[str] = Query(None),
    signal_status: Optional[str] = Query(None),
    limit: int = Query(50, le=100),
    db: Session = Depends(get_db),
):
    """Get signal decisions."""
    query = db.query(SignalDecision)
    
    if fixture_id:
        query = query.filter(SignalDecision.fixture_id == fixture_id)
    if signal_status:
        query = query.filter(SignalDecision.signal_status == signal_status)
    
    query = query.order_by(SignalDecision.created_at.desc()).limit(limit)
    
    signals = query.all()
    
    return [
        SignalDecisionResponse(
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
        )
        for s in signals
    ]


@router.post("/predictions/generate")
async def generate_predictions(db: Session = Depends(get_db)):
    """Trigger prediction generation for all live fixtures."""
    service = create_prediction_service()
    predictions = service.generate_predictions_for_live_fixtures()
    
    return {
        "generated": len(predictions),
        "predictions": [p.prediction_id for p in predictions],
    }