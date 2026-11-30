# Replay API routes
from fastapi import APIRouter, Query
from typing import List, Optional
from app.replay.engine import create_demo_replay, ReplayEngine, ReplayMatch
from app.normalization.schemas import Fixture, Team, Player, Lineup, FixtureEvent, TeamStatSnapshot, PlayerStatSnapshot, OddsSnapshot
import asyncio


router = APIRouter()

# Global replay engine instance
_replay_engine: Optional[ReplayEngine] = None


def get_replay_engine() -> ReplayEngine:
    global _replay_engine
    if _replay_engine is None:
        _replay_engine = create_demo_replay()
    return _replay_engine


@router.get("/replay/fixtures", response_model=List[dict])
async def get_replay_fixtures():
    """Get all replay fixtures."""
    engine = get_replay_engine()
    fixtures = engine.generate_replay_fixtures()
    return [f.model_dump() for f in fixtures]


@router.get("/replay/teams", response_model=List[dict])
async def get_replay_teams():
    """Get all replay teams."""
    engine = get_replay_engine()
    teams = engine.generate_replay_teams()
    return [t.model_dump() for t in teams]


@router.get("/replay/players", response_model=List[dict])
async def get_replay_players(fixture_id: Optional[str] = None):
    """Get replay players, optionally filtered by fixture."""
    engine = get_replay_engine()
    players = engine.generate_replay_players()
    if fixture_id:
        # Filter players by teams in this fixture
        match = next((m for m in engine.matches if m.fixture_id == fixture_id), None)
        if match:
            team_ids = [match.home_team_id, match.away_team_id]
            players = [p for p in players if p.team_id in team_ids]
    return [p.model_dump() for p in players]


@router.get("/replay/lineups", response_model=List[dict])
async def get_replay_lineups(fixture_id: str):
    """Get lineups for a replay fixture."""
    engine = get_replay_engine()
    lineups = engine.generate_replay_lineups()
    return [l.model_dump() for l in lineups if l.fixture_id == fixture_id]


@router.get("/replay/state/{fixture_id}")
async def get_replay_state(fixture_id: str):
    """Get current state of a replay fixture."""
    engine = get_replay_engine()
    minute = engine.current_minute.get(fixture_id, 0)
    status = engine.get_fixture_status(fixture_id)
    score_home, score_away = engine.get_score(fixture_id)
    
    return {
        "fixture_id": fixture_id,
        "minute": minute,
        "status": status.value,
        "score_home": score_home,
        "score_away": score_away,
    }


@router.post("/replay/tick/{fixture_id}")
async def tick_replay(fixture_id: str):
    """Advance replay by one minute and return new data."""
    engine = get_replay_engine()
    new_minute = engine.tick(fixture_id)
    
    if new_minute is None:
        return {"error": "Match finished or not found"}
    
    events = engine.emit_events(fixture_id, new_minute)
    team_stats = engine.emit_team_stats(fixture_id, new_minute)
    player_stats = engine.emit_player_stats(fixture_id, new_minute)
    odds = engine.emit_odds(fixture_id, new_minute)
    status = engine.get_fixture_status(fixture_id)
    score_home, score_away = engine.get_score(fixture_id)
    
    return {
        "fixture_id": fixture_id,
        "minute": new_minute,
        "status": status.value,
        "score_home": score_home,
        "score_away": score_away,
        "events": [e.model_dump() for e in events],
        "team_stats": [s.model_dump() for s in team_stats],
        "player_stats": [s.model_dump() for s in player_stats],
        "odds": [o.model_dump() for o in odds],
    }


@router.post("/replay/reset/{fixture_id}")
async def reset_replay(fixture_id: str):
    """Reset a replay fixture to minute 0."""
    engine = get_replay_engine()
    if fixture_id in engine.current_minute:
        engine.current_minute[fixture_id] = 0
        engine.match_states[fixture_id] = {
            'score_home': 0,
            'score_away': 0,
            'home_red_cards': 0,
            'away_red_cards': 0,
            'home_yellow_cards': 0,
            'away_yellow_cards': 0,
            'home_shots': 0,
            'away_shots': 0,
            'home_shots_on_target': 0,
            'away_shots_on_target': 0,
            'home_corners': 0,
            'away_corners': 0,
            'home_possession': 50,
            'away_possession': 50,
            'events_emitted': [],
            'stats_emitted': [],
        }
        engine.event_counters[fixture_id] = 0
        engine.odds_counters[fixture_id] = 0
        return {"reset": True, "fixture_id": fixture_id}
    return {"error": "Fixture not found"}


@router.get("/replay/stream/{fixture_id}")
async def stream_replay(fixture_id: str, speed: float = Query(10.0, ge=0.1, le=60.0)):
    """Stream replay data for a fixture (SSE-like)."""
    engine = get_replay_engine()
    match = next((m for m in engine.matches if m.fixture_id == fixture_id), None)
    
    if not match:
        return {"error": "Fixture not found"}
    
    # Reset to start
    engine.current_minute[fixture_id] = 0
    engine.match_states[fixture_id] = {
        'score_home': 0,
        'score_away': 0,
        'home_red_cards': 0,
        'away_red_cards': 0,
        'home_yellow_cards': 0,
        'away_yellow_cards': 0,
        'home_shots': 0,
        'away_shots': 0,
        'home_shots_on_target': 0,
        'away_shots_on_target': 0,
        'home_corners': 0,
        'away_corners': 0,
        'home_possession': 50,
        'away_possession': 50,
        'events_emitted': [],
        'stats_emitted': [],
    }
    engine.event_counters[fixture_id] = 0
    engine.odds_counters[fixture_id] = 0
    
    # Run replay and collect all data
    all_data = []
    for minute in range(1, match.duration_minutes + 1):
        engine.tick(fixture_id)
        events = engine.emit_events(fixture_id, minute)
        team_stats = engine.emit_team_stats(fixture_id, minute)
        player_stats = engine.emit_player_stats(fixture_id, minute)
        odds = engine.emit_odds(fixture_id, minute)
        status = engine.get_fixture_status(fixture_id)
        score_home, score_away = engine.get_score(fixture_id)
        
        all_data.append({
            "minute": minute,
            "status": status.value,
            "score_home": score_home,
            "score_away": score_away,
            "events": [e.model_dump() for e in events],
            "team_stats": [s.model_dump() for s in team_stats],
            "player_stats": [s.model_dump() for s in player_stats],
            "odds": [o.model_dump() for o in odds],
        })
        
        # Small delay to simulate real-time
        await asyncio.sleep(1.0 / speed)
    
    return {
        "fixture_id": fixture_id,
        "duration_minutes": match.duration_minutes,
        "data": all_data,
    }