# Fixtures API routes
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime
from app.storage.database import get_db
from app.storage.models import Fixture, Team, Competition
from app.normalization.schemas import MatchStatus
from pydantic import BaseModel


router = APIRouter()


class FixtureResponse(BaseModel):
    fixture_id: str
    competition_id: str
    competition_name: str
    season: str
    home_team_id: str
    home_team_name: str
    away_team_id: str
    away_team_name: str
    scheduled_at: datetime
    status: str
    match_minute: Optional[int]
    score_home: Optional[int]
    score_away: Optional[int]
    score_halftime_home: Optional[int]
    score_halftime_away: Optional[int]

    class Config:
        from_attributes = True


class TeamResponse(BaseModel):
    team_id: str
    name: str
    short_name: Optional[str]
    country: Optional[str]
    logo_url: Optional[str]

    class Config:
        from_attributes = True


class CompetitionResponse(BaseModel):
    competition_id: str
    name: str
    country: Optional[str]
    season: str
    logo_url: Optional[str]

    class Config:
        from_attributes = True


@router.get("/fixtures", response_model=List[FixtureResponse])
async def get_fixtures(
    status: Optional[str] = Query(None, description="Filter by status"),
    competition_id: Optional[str] = Query(None),
    minute_min: Optional[int] = Query(None, ge=0),
    minute_max: Optional[int] = Query(None, le=120),
    limit: int = Query(50, le=100),
    db: Session = Depends(get_db),
):
    """Get fixtures with optional filters."""
    query = db.query(Fixture)
    
    if status:
        query = query.filter(Fixture.status == status)
    if competition_id:
        query = query.filter(Fixture.competition_id == competition_id)
    if minute_min is not None:
        query = query.filter(Fixture.match_minute >= minute_min)
    if minute_max is not None:
        query = query.filter(Fixture.match_minute <= minute_max)
    
    query = query.order_by(Fixture.scheduled_at.desc()).limit(limit)
    
    fixtures = query.all()
    
    return [
        FixtureResponse(
            fixture_id=f.fixture_id,
            competition_id=f.competition_id,
            competition_name=f.competition.name if f.competition else "Unknown",
            season=f.season,
            home_team_id=f.home_team_id,
            home_team_name=f.home_team.name if f.home_team else "Unknown",
            away_team_id=f.away_team_id,
            away_team_name=f.away_team.name if f.away_team else "Unknown",
            scheduled_at=f.scheduled_at,
            status=f.status.value,
            match_minute=f.match_minute,
            score_home=f.score_home,
            score_away=f.score_away,
            score_halftime_home=f.score_halftime_home,
            score_halftime_away=f.score_halftime_away,
        )
        for f in fixtures
    ]


@router.get("/fixtures/live", response_model=List[FixtureResponse])
async def get_live_fixtures(
    minute_min: int = Query(0, ge=0),
    minute_max: int = Query(120, le=120),
    limit: int = Query(20, le=50),
    db: Session = Depends(get_db),
):
    """Get currently live fixtures (for dashboard)."""
    query = db.query(Fixture).filter(
        Fixture.status.in_(["live", "halftime"]),
        Fixture.match_minute >= minute_min,
        Fixture.match_minute <= minute_max,
    ).order_by(Fixture.match_minute.desc()).limit(limit)
    
    fixtures = query.all()
    
    return [
        FixtureResponse(
            fixture_id=f.fixture_id,
            competition_id=f.competition_id,
            competition_name=f.competition.name if f.competition else "Unknown",
            season=f.season,
            home_team_id=f.home_team_id,
            home_team_name=f.home_team.name if f.home_team else "Unknown",
            away_team_id=f.away_team_id,
            away_team_name=f.away_team.name if f.away_team else "Unknown",
            scheduled_at=f.scheduled_at,
            status=f.status.value,
            match_minute=f.match_minute,
            score_home=f.score_home,
            score_away=f.score_away,
            score_halftime_home=f.score_halftime_home,
            score_halftime_away=f.score_halftime_away,
        )
        for f in fixtures
    ]


@router.get("/fixtures/{fixture_id}", response_model=FixtureResponse)
async def get_fixture(fixture_id: str, db: Session = Depends(get_db)):
    """Get fixture by ID."""
    fixture = db.query(Fixture).filter(Fixture.fixture_id == fixture_id).first()
    if not fixture:
        return {"error": "Fixture not found"}, 404
    
    return FixtureResponse(
        fixture_id=fixture.fixture_id,
        competition_id=fixture.competition_id,
        competition_name=fixture.competition.name if fixture.competition else "Unknown",
        season=fixture.season,
        home_team_id=fixture.home_team_id,
        home_team_name=fixture.home_team.name if fixture.home_team else "Unknown",
        away_team_id=fixture.away_team_id,
        away_team_name=fixture.away_team.name if fixture.away_team else "Unknown",
        scheduled_at=fixture.scheduled_at,
        status=fixture.status.value,
        match_minute=fixture.match_minute,
        score_home=fixture.score_home,
        score_away=fixture.score_away,
        score_halftime_home=fixture.score_halftime_home,
        score_halftime_away=fixture.score_halftime_away,
    )


@router.get("/teams", response_model=List[TeamResponse])
async def get_teams(
    search: Optional[str] = Query(None),
    limit: int = Query(50, le=100),
    db: Session = Depends(get_db),
):
    """Get teams."""
    query = db.query(Team)
    if search:
        query = query.filter(Team.name.ilike(f"%{search}%"))
    query = query.limit(limit)
    
    teams = query.all()
    return [TeamResponse.model_validate(t) for t in teams]


@router.get("/competitions", response_model=List[CompetitionResponse])
async def get_competitions(db: Session = Depends(get_db)):
    """Get competitions."""
    competitions = db.query(Competition).all()
    return [CompetitionResponse.model_validate(c) for c in competitions]