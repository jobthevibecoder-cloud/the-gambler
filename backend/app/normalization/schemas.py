# Canonical data schemas for normalization
from pydantic import BaseModel, Field, field_validator
from typing import Optional, List, Literal
from datetime import datetime
from enum import Enum


class MatchStatus(str, Enum):
    NOT_STARTED = "not_started"
    LIVE = "live"
    HALFTIME = "halftime"
    FINISHED = "finished"
    POSTPONED = "postponed"
    CANCELLED = "cancelled"
    SUSPENDED = "suspended"


class Fixture(BaseModel):
    fixture_id: str
    provider_fixture_id: str
    provider: str
    competition_id: str
    provider_competition_id: str
    competition_name: str
    season: str
    home_team_id: str
    home_team_name: str
    away_team_id: str
    away_team_name: str
    venue: Optional[str] = None
    referee: Optional[str] = None
    scheduled_at: datetime
    status: MatchStatus
    match_minute: Optional[int] = None
    score_home: Optional[int] = None
    score_away: Optional[int] = None
    score_halftime_home: Optional[int] = None
    score_halftime_away: Optional[int] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class Team(BaseModel):
    team_id: str
    provider_team_id: str
    provider: str
    name: str
    short_name: Optional[str] = None
    country: Optional[str] = None
    founded: Optional[int] = None
    venue: Optional[str] = None
    logo_url: Optional[str] = None


class Player(BaseModel):
    player_id: str
    provider_player_id: str
    provider: str
    team_id: str
    name: str
    firstname: Optional[str] = None
    lastname: Optional[str] = None
    age: Optional[int] = None
    nationality: Optional[str] = None
    height: Optional[int] = None
    weight: Optional[int] = None
    position: Optional[str] = None
    photo_url: Optional[str] = None


class LineupPlayer(BaseModel):
    player_id: str
    team_id: str
    position: str
    grid_position: Optional[str] = None
    number: Optional[int] = None
    is_starter: bool
    is_captain: bool = False


class Lineup(BaseModel):
    lineup_id: str
    fixture_id: str
    team_id: str
    formation: Optional[str] = None
    players: List[LineupPlayer]
    coach_id: Optional[str] = None
    coach_name: Optional[str] = None
    fetched_at: datetime = Field(default_factory=datetime.utcnow)


class FixtureEventType(str, Enum):
    GOAL = "goal"
    PENALTY_GOAL = "penalty_goal"
    OWN_GOAL = "own_goal"
    PENALTY_MISSED = "penalty_missed"
    YELLOW_CARD = "yellow_card"
    RED_CARD = "red_card"
    SUBSTITUTION = "substitution"
    VAR = "var"
    INJURY = "injury"


class FixtureEvent(BaseModel):
    event_id: str
    fixture_id: str
    provider_event_id: str
    provider: str
    minute: int
    extra_minute: Optional[int] = None
    event_type: FixtureEventType
    team_id: str
    player_id: Optional[str] = None
    assist_player_id: Optional[str] = None
    detail: Optional[str] = None
    comments: Optional[str] = None
    provider_timestamp: datetime
    ingested_at: datetime = Field(default_factory=datetime.utcnow)


class TeamStatSnapshot(BaseModel):
    fixture_id: str
    team_id: str
    provider: str
    minute: int
    shots_total: Optional[int] = None
    shots_on_target: Optional[int] = None
    shots_off_target: Optional[int] = None
    shots_inside_box: Optional[int] = None
    shots_outside_box: Optional[int] = None
    corners: Optional[int] = None
    possession: Optional[int] = None
    attacks: Optional[int] = None
    dangerous_attacks: Optional[int] = None
    passes_total: Optional[int] = None
    passes_accurate: Optional[int] = None
    pass_accuracy: Optional[float] = None
    expected_goals: Optional[float] = None
    offsides: Optional[int] = None
    fouls: Optional[int] = None
    yellow_cards: Optional[int] = None
    red_cards: Optional[int] = None
    goalkeeper_saves: Optional[int] = None
    provider_timestamp: datetime
    ingested_at: datetime = Field(default_factory=datetime.utcnow)


class PlayerStatSnapshot(BaseModel):
    fixture_id: str
    player_id: str
    team_id: str
    provider: str
    minute: int
    minutes_played: Optional[int] = None
    shots_total: Optional[int] = None
    shots_on_target: Optional[int] = None
    goals: Optional[int] = None
    assists: Optional[int] = None
    passes_total: Optional[int] = None
    passes_accurate: Optional[int] = None
    key_passes: Optional[int] = None
    crosses_total: Optional[int] = None
    crosses_accurate: Optional[int] = None
    dribbles_attempted: Optional[int] = None
    dribbles_successful: Optional[int] = None
    duels_total: Optional[int] = None
    duels_won: Optional[int] = None
    interceptions: Optional[int] = None
    tackles: Optional[int] = None
    clearances: Optional[int] = None
    blocks: Optional[int] = None
    fouls_committed: Optional[int] = None
    fouls_drawn: Optional[int] = None
    offsides: Optional[int] = None
    yellow_cards: Optional[int] = None
    red_cards: Optional[int] = None
    expected_goals: Optional[float] = None
    expected_assists: Optional[float] = None
    provider_timestamp: datetime
    ingested_at: datetime = Field(default_factory=datetime.utcnow)


class OddsSnapshot(BaseModel):
    odds_id: str
    fixture_id: str
    provider: str
    bookmaker_id: str
    bookmaker_name: str
    market_id: str
    market_name: str = "1X2"
    home_odds: float
    draw_odds: float
    away_odds: float
    home_fair: Optional[float] = None
    draw_fair: Optional[float] = None
    away_fair: Optional[float] = None
    is_suspended: bool = False
    provider_timestamp: datetime
    ingested_at: datetime = Field(default_factory=datetime.utcnow)

    @field_validator("home_fair", "draw_fair", "away_fair", mode="before")
    @classmethod
    def calculate_fair_odds(cls, v, info):
        if v is not None:
            return v
        # Auto-calculate if not provided
        data = info.data
        if all(k in data for k in ("home_odds", "draw_odds", "away_odds")):
            h, d, a = data["home_odds"], data["draw_odds"], data["away_odds"]
            qh, qd, qa = 1/h, 1/d, 1/a
            total = qh + qd + qa
            if info.field_name == "home_fair":
                return qh / total
            elif info.field_name == "draw_fair":
                return qd / total
            elif info.field_name == "away_fair":
                return qa / total
        return None


class FeatureSnapshot(BaseModel):
    snapshot_id: str
    fixture_id: str
    model_version: str
    minute: int
    score_home: int
    score_away: int
    score_diff: int
    home_red_cards: int
    away_red_cards: int
    home_yellow_cards: int
    away_yellow_cards: int
    time_remaining: int
    home_team_strength: Optional[float] = None
    away_team_strength: Optional[float] = None
    home_advantage: Optional[float] = None
    home_form: Optional[float] = None
    away_form: Optional[float] = None
    home_xg_season: Optional[float] = None
    away_xg_season: Optional[float] = None
    home_xga_season: Optional[float] = None
    away_xga_season: Optional[float] = None
    home_shots_5m: Optional[int] = None
    home_shots_10m: Optional[int] = None
    home_shots_15m: Optional[int] = None
    away_shots_5m: Optional[int] = None
    away_shots_10m: Optional[int] = None
    away_shots_15m: Optional[int] = None
    home_shots_on_target_5m: Optional[int] = None
    away_shots_on_target_5m: Optional[int] = None
    home_possession_5m: Optional[float] = None
    away_possession_5m: Optional[float] = None
    home_xg_5m: Optional[float] = None
    away_xg_5m: Optional[float] = None
    home_corners_10m: Optional[int] = None
    away_corners_10m: Optional[int] = None
    home_player_impact: Optional[float] = None
    away_player_impact: Optional[float] = None
    player_data_coverage: float = 0.0
    team_data_coverage: float = 0.0
    created_at: datetime = Field(default_factory=datetime.utcnow)


class PredictionSnapshot(BaseModel):
    prediction_id: str
    fixture_id: str
    model_version: str
    feature_snapshot_id: str
    minute: int
    score_home: int
    score_away: int
    model_home_win: float
    model_draw: float
    model_away_win: float
    market_home_fair: Optional[float] = None
    market_draw_fair: Optional[float] = None
    market_away_fair: Optional[float] = None
    home_gap: Optional[float] = None
    draw_gap: Optional[float] = None
    away_gap: Optional[float] = None
    best_bookmaker: Optional[str] = None
    best_odds_home: Optional[float] = None
    best_odds_draw: Optional[float] = None
    best_odds_away: Optional[float] = None
    odds_timestamp: Optional[datetime] = None
    signal_status: str = "NO_SIGNAL"
    signal_reasons: List[str] = []
    model_uncertainty: Optional[float] = None
    player_data_coverage: float = 0.0
    team_data_coverage: float = 0.0
    created_at: datetime = Field(default_factory=datetime.utcnow)

    @field_validator("model_home_win", "model_draw", "model_away_win")
    @classmethod
    def validate_probabilities(cls, v):
        if not 0 <= v <= 1:
            raise ValueError("Probability must be between 0 and 1")
        return v


class SignalStatus(str, Enum):
    NO_SIGNAL = "NO_SIGNAL"
    WATCH = "WATCH"
    REVIEW = "REVIEW"
    CLOSED = "CLOSED"


class SignalDecision(BaseModel):
    decision_id: str
    prediction_id: str
    fixture_id: str
    signal_status: SignalStatus
    selected_outcome: Optional[Literal["home", "draw", "away"]] = None
    probability_gap: Optional[float] = None
    expected_value: Optional[float] = None
    reasons: List[str]
    paper_stake: float = 1.0
    hypothetical_return: Optional[float] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)


class SettledOutcome(BaseModel):
    outcome_id: str
    fixture_id: str
    prediction_id: str
    signal_decision_id: Optional[str] = None
    final_score_home: int
    final_score_away: int
    result: Literal["home", "draw", "away"]
    model_predicted: Literal["home", "draw", "away"]
    signal_status: SignalStatus
    paper_stake: float = 1.0
    paper_return: float = 0.0
    paper_pnl: float = 0.0
    settled_at: datetime = Field(default_factory=datetime.utcnow)