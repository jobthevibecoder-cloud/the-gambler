# Database models using SQLAlchemy
from sqlalchemy import (
    Column, String, Integer, Float, DateTime, Boolean, Text, ForeignKey, Index, Enum as SQLEnum
)
from sqlalchemy.orm import declarative_base, relationship
from sqlalchemy.dialects.postgresql import UUID
import uuid
from datetime import datetime
import enum

Base = declarative_base()


class MatchStatusEnum(str, enum.Enum):
    NOT_STARTED = "not_started"
    LIVE = "live"
    HALFTIME = "halftime"
    FINISHED = "finished"
    POSTPONED = "postponed"
    CANCELLED = "cancelled"
    SUSPENDED = "suspended"


class SignalStatusEnum(str, enum.Enum):
    NO_SIGNAL = "NO_SIGNAL"
    WATCH = "WATCH"
    REVIEW = "REVIEW"
    CLOSED = "CLOSED"


class ResultEnum(str, enum.Enum):
    HOME = "home"
    DRAW = "draw"
    AWAY = "away"


class Competition(Base):
    __tablename__ = "competitions"
    competition_id = Column(String, primary_key=True)
    provider_competition_id = Column(String, nullable=False)
    provider = Column(String, nullable=False)
    name = Column(String, nullable=False)
    country = Column(String)
    logo_url = Column(String)
    season = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    fixtures = relationship("Fixture", back_populates="competition")


class Team(Base):
    __tablename__ = "teams"
    team_id = Column(String, primary_key=True)
    provider_team_id = Column(String, nullable=False)
    provider = Column(String, nullable=False)
    name = Column(String, nullable=False)
    short_name = Column(String)
    country = Column(String)
    founded = Column(Integer)
    venue = Column(String)
    logo_url = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    home_fixtures = relationship("Fixture", foreign_keys="Fixture.home_team_id", back_populates="home_team")
    away_fixtures = relationship("Fixture", foreign_keys="Fixture.away_team_id", back_populates="away_team")
    players = relationship("Player", back_populates="team")


class Player(Base):
    __tablename__ = "players"
    player_id = Column(String, primary_key=True)
    provider_player_id = Column(String, nullable=False)
    provider = Column(String, nullable=False)
    team_id = Column(String, ForeignKey("teams.team_id"), nullable=False)
    name = Column(String, nullable=False)
    firstname = Column(String)
    lastname = Column(String)
    age = Column(Integer)
    nationality = Column(String)
    height = Column(Integer)
    weight = Column(Integer)
    position = Column(String)
    photo_url = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    team = relationship("Team", back_populates="players")


class Fixture(Base):
    __tablename__ = "fixtures"
    fixture_id = Column(String, primary_key=True)
    provider_fixture_id = Column(String, nullable=False, index=True)
    provider = Column(String, nullable=False)
    competition_id = Column(String, ForeignKey("competitions.competition_id"), nullable=False)
    home_team_id = Column(String, ForeignKey("teams.team_id"), nullable=False)
    away_team_id = Column(String, ForeignKey("teams.team_id"), nullable=False)
    venue = Column(String)
    referee = Column(String)
    scheduled_at = Column(DateTime, nullable=False)
    status = Column(SQLEnum(MatchStatusEnum), default=MatchStatusEnum.NOT_STARTED, nullable=False, index=True)
    match_minute = Column(Integer)
    score_home = Column(Integer)
    score_away = Column(Integer)
    score_halftime_home = Column(Integer)
    score_halftime_away = Column(Integer)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    competition = relationship("Competition", back_populates="fixtures")
    home_team = relationship("Team", foreign_keys=[home_team_id], back_populates="home_fixtures")
    away_team = relationship("Team", foreign_keys=[away_team_id], back_populates="away_fixtures")
    events = relationship("FixtureEvent", back_populates="fixture")
    team_stats = relationship("TeamStatSnapshot", back_populates="fixture")
    player_stats = relationship("PlayerStatSnapshot", back_populates="fixture")
    odds = relationship("OddsSnapshot", back_populates="fixture")
    features = relationship("FeatureSnapshot", back_populates="fixture")
    predictions = relationship("PredictionSnapshot", back_populates="fixture")
    signals = relationship("SignalDecision", back_populates="fixture")
    outcomes = relationship("SettledOutcome", back_populates="fixture")


class Lineup(Base):
    __tablename__ = "lineups"
    lineup_id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    fixture_id = Column(String, ForeignKey("fixtures.fixture_id"), nullable=False)
    team_id = Column(String, ForeignKey("teams.team_id"), nullable=False)
    formation = Column(String)
    coach_id = Column(String)
    coach_name = Column(String)
    fetched_at = Column(DateTime, default=datetime.utcnow)
    created_at = Column(DateTime, default=datetime.utcnow)

    players = relationship("LineupPlayer", backref="lineup", lazy="joined")


class LineupPlayer(Base):
    __tablename__ = "lineup_players"
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    lineup_id = Column(String, ForeignKey("lineups.lineup_id"), nullable=False)
    player_id = Column(String, ForeignKey("players.player_id"), nullable=False)
    team_id = Column(String, ForeignKey("teams.team_id"), nullable=False)
    position = Column(String)
    grid_position = Column(String)
    number = Column(Integer)
    is_starter = Column(Boolean, default=True)
    is_captain = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class FixtureEventTypeEnum(str, enum.Enum):
    GOAL = "goal"
    PENALTY_GOAL = "penalty_goal"
    OWN_GOAL = "own_goal"
    PENALTY_MISSED = "penalty_missed"
    YELLOW_CARD = "yellow_card"
    RED_CARD = "red_card"
    SUBSTITUTION = "substitution"
    VAR = "var"
    INJURY = "injury"


class FixtureEvent(Base):
    __tablename__ = "fixture_events"
    event_id = Column(String, primary_key=True)
    provider_event_id = Column(String, nullable=False)
    provider = Column(String, nullable=False)
    fixture_id = Column(String, ForeignKey("fixtures.fixture_id"), nullable=False, index=True)
    minute = Column(Integer, nullable=False)
    extra_minute = Column(Integer)
    event_type = Column(SQLEnum(FixtureEventTypeEnum), nullable=False)
    team_id = Column(String, ForeignKey("teams.team_id"), nullable=False)
    player_id = Column(String, ForeignKey("players.player_id"))
    assist_player_id = Column(String, ForeignKey("players.player_id"))
    detail = Column(Text)
    comments = Column(Text)
    provider_timestamp = Column(DateTime, nullable=False)
    ingested_at = Column(DateTime, default=datetime.utcnow)

    fixture = relationship("Fixture", back_populates="events")


class TeamStatSnapshot(Base):
    __tablename__ = "team_stat_snapshots"
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    fixture_id = Column(String, ForeignKey("fixtures.fixture_id"), nullable=False, index=True)
    team_id = Column(String, ForeignKey("teams.team_id"), nullable=False)
    provider = Column(String, nullable=False)
    minute = Column(Integer, nullable=False)
    shots_total = Column(Integer)
    shots_on_target = Column(Integer)
    shots_off_target = Column(Integer)
    shots_inside_box = Column(Integer)
    shots_outside_box = Column(Integer)
    corners = Column(Integer)
    possession = Column(Integer)
    attacks = Column(Integer)
    dangerous_attacks = Column(Integer)
    passes_total = Column(Integer)
    passes_accurate = Column(Integer)
    pass_accuracy = Column(Float)
    expected_goals = Column(Float)
    offsides = Column(Integer)
    fouls = Column(Integer)
    yellow_cards = Column(Integer)
    red_cards = Column(Integer)
    goalkeeper_saves = Column(Integer)
    provider_timestamp = Column(DateTime, nullable=False)
    ingested_at = Column(DateTime, default=datetime.utcnow)

    fixture = relationship("Fixture", back_populates="team_stats")


class PlayerStatSnapshot(Base):
    __tablename__ = "player_stat_snapshots"
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    fixture_id = Column(String, ForeignKey("fixtures.fixture_id"), nullable=False, index=True)
    player_id = Column(String, ForeignKey("players.player_id"), nullable=False)
    team_id = Column(String, ForeignKey("teams.team_id"), nullable=False)
    provider = Column(String, nullable=False)
    minute = Column(Integer, nullable=False)
    minutes_played = Column(Integer)
    shots_total = Column(Integer)
    shots_on_target = Column(Integer)
    goals = Column(Integer)
    assists = Column(Integer)
    passes_total = Column(Integer)
    passes_accurate = Column(Integer)
    key_passes = Column(Integer)
    crosses_total = Column(Integer)
    crosses_accurate = Column(Integer)
    dribbles_attempted = Column(Integer)
    dribbles_successful = Column(Integer)
    duels_total = Column(Integer)
    duels_won = Column(Integer)
    interceptions = Column(Integer)
    tackles = Column(Integer)
    clearances = Column(Integer)
    blocks = Column(Integer)
    fouls_committed = Column(Integer)
    fouls_drawn = Column(Integer)
    offsides = Column(Integer)
    yellow_cards = Column(Integer)
    red_cards = Column(Integer)
    expected_goals = Column(Float)
    expected_assists = Column(Float)
    provider_timestamp = Column(DateTime, nullable=False)
    ingested_at = Column(DateTime, default=datetime.utcnow)

    fixture = relationship("Fixture", back_populates="player_stats")


class OddsSnapshot(Base):
    __tablename__ = "odds_snapshots"
    odds_id = Column(String, primary_key=True)
    fixture_id = Column(String, ForeignKey("fixtures.fixture_id"), nullable=False, index=True)
    provider = Column(String, nullable=False)
    bookmaker_id = Column(String, nullable=False)
    bookmaker_name = Column(String, nullable=False)
    market_id = Column(String, nullable=False)
    market_name = Column(String, default="1X2")
    home_odds = Column(Float, nullable=False)
    draw_odds = Column(Float, nullable=False)
    away_odds = Column(Float, nullable=False)
    home_fair = Column(Float)
    draw_fair = Column(Float)
    away_fair = Column(Float)
    is_suspended = Column(Boolean, default=False)
    provider_timestamp = Column(DateTime, nullable=False)
    ingested_at = Column(DateTime, default=datetime.utcnow)

    fixture = relationship("Fixture", back_populates="odds")


class FeatureSnapshot(Base):
    __tablename__ = "feature_snapshots"
    snapshot_id = Column(String, primary_key=True)
    fixture_id = Column(String, ForeignKey("fixtures.fixture_id"), nullable=False, index=True)
    model_version = Column(String, nullable=False)
    minute = Column(Integer, nullable=False)
    score_home = Column(Integer, nullable=False)
    score_away = Column(Integer, nullable=False)
    score_diff = Column(Integer, nullable=False)
    home_red_cards = Column(Integer, default=0)
    away_red_cards = Column(Integer, default=0)
    home_yellow_cards = Column(Integer, default=0)
    away_yellow_cards = Column(Integer, default=0)
    time_remaining = Column(Integer, nullable=False)
    home_team_strength = Column(Float)
    away_team_strength = Column(Float)
    home_advantage = Column(Float)
    home_form = Column(Float)
    away_form = Column(Float)
    home_xg_season = Column(Float)
    away_xg_season = Column(Float)
    home_xga_season = Column(Float)
    away_xga_season = Column(Float)
    home_shots_5m = Column(Integer)
    home_shots_10m = Column(Integer)
    home_shots_15m = Column(Integer)
    away_shots_5m = Column(Integer)
    away_shots_10m = Column(Integer)
    away_shots_15m = Column(Integer)
    home_shots_on_target_5m = Column(Integer)
    away_shots_on_target_5m = Column(Integer)
    home_possession_5m = Column(Float)
    away_possession_5m = Column(Float)
    home_xg_5m = Column(Float)
    away_xg_5m = Column(Float)
    home_corners_10m = Column(Integer)
    away_corners_10m = Column(Integer)
    home_player_impact = Column(Float)
    away_player_impact = Column(Float)
    created_at = Column(DateTime, default=datetime.utcnow)

    fixture = relationship("Fixture", back_populates="features")


class PredictionSnapshot(Base):
    __tablename__ = "prediction_snapshots"
    prediction_id = Column(String, primary_key=True)
    fixture_id = Column(String, ForeignKey("fixtures.fixture_id"), nullable=False, index=True)
    model_version = Column(String, nullable=False)
    feature_snapshot_id = Column(String, ForeignKey("feature_snapshots.snapshot_id"), nullable=False)
    minute = Column(Integer, nullable=False)
    score_home = Column(Integer, nullable=False)
    score_away = Column(Integer, nullable=False)
    model_home_win = Column(Float, nullable=False)
    model_draw = Column(Float, nullable=False)
    model_away_win = Column(Float, nullable=False)
    market_home_fair = Column(Float)
    market_draw_fair = Column(Float)
    market_away_fair = Column(Float)
    home_gap = Column(Float)
    draw_gap = Column(Float)
    away_gap = Column(Float)
    best_bookmaker = Column(String)
    best_odds_home = Column(Float)
    best_odds_draw = Column(Float)
    best_odds_away = Column(Float)
    odds_timestamp = Column(DateTime)
    signal_status = Column(SQLEnum(SignalStatusEnum), default=SignalStatusEnum.NO_SIGNAL, nullable=False)
    signal_reasons = Column(Text)  # JSON array as text
    model_uncertainty = Column(Float)
    player_data_coverage = Column(Float, default=0.0)
    team_data_coverage = Column(Float, default=0.0)
    created_at = Column(DateTime, default=datetime.utcnow)

    fixture = relationship("Fixture", back_populates="predictions")
    feature_snapshot = relationship("FeatureSnapshot")


class SignalDecision(Base):
    __tablename__ = "signal_decisions"
    decision_id = Column(String, primary_key=True)
    prediction_id = Column(String, ForeignKey("prediction_snapshots.prediction_id"), nullable=False)
    fixture_id = Column(String, ForeignKey("fixtures.fixture_id"), nullable=False, index=True)
    signal_status = Column(SQLEnum(SignalStatusEnum), nullable=False)
    selected_outcome = Column(SQLEnum(ResultEnum))
    probability_gap = Column(Float)
    expected_value = Column(Float)
    reasons = Column(Text)  # JSON array as text
    paper_stake = Column(Float, default=1.0)
    hypothetical_return = Column(Float)
    created_at = Column(DateTime, default=datetime.utcnow)

    fixture = relationship("Fixture", back_populates="signals")


class SettledOutcome(Base):
    __tablename__ = "settled_outcomes"
    outcome_id = Column(String, primary_key=True)
    fixture_id = Column(String, ForeignKey("fixtures.fixture_id"), nullable=False, index=True)
    prediction_id = Column(String, ForeignKey("prediction_snapshots.prediction_id"), nullable=False)
    signal_decision_id = Column(String, ForeignKey("signal_decisions.decision_id"))
    final_score_home = Column(Integer, nullable=False)
    final_score_away = Column(Integer, nullable=False)
    result = Column(SQLEnum(ResultEnum), nullable=False)
    model_predicted = Column(SQLEnum(ResultEnum), nullable=False)
    signal_status = Column(SQLEnum(SignalStatusEnum), nullable=False)
    paper_stake = Column(Float, default=1.0)
    paper_return = Column(Float, default=0.0)
    paper_pnl = Column(Float, default=0.0)
    settled_at = Column(DateTime, default=datetime.utcnow)

    fixture = relationship("Fixture", back_populates="outcomes")


class ProviderCoverage(Base):
    __tablename__ = "provider_coverage"
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    provider = Column(String, nullable=False)
    competition_id = Column(String, nullable=False)
    has_live_fixtures = Column(Boolean, default=False)
    has_events = Column(Boolean, default=False)
    has_team_stats = Column(Boolean, default=False)
    has_player_stats = Column(Boolean, default=False)
    has_lineups = Column(Boolean, default=False)
    has_xg = Column(Boolean, default=False)
    has_odds = Column(Boolean, default=False)
    kenyan_operators = Column(Text)  # JSON array
    rate_limit_per_minute = Column(Integer)
    observed_latency_ms = Column(Integer)
    last_checked = Column(DateTime, default=datetime.utcnow)


class ProviderHealth(Base):
    __tablename__ = "provider_health"
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    provider = Column(String, nullable=False)
    endpoint = Column(String, nullable=False)
    status = Column(String, nullable=False)  # healthy, degraded, down
    last_success = Column(DateTime)
    last_error = Column(Text)
    error_count = Column(Integer, default=0)
    requests_last_minute = Column(Integer, default=0)
    quota_remaining = Column(Integer)
    checked_at = Column(DateTime, default=datetime.utcnow)


class ModelVersion(Base):
    __tablename__ = "model_versions"
    version = Column(String, primary_key=True)
    method = Column(String, nullable=False)
    trained_at = Column(DateTime, nullable=False)
    training_fixtures = Column(Integer)
    validation_fixtures = Column(Integer)
    brier_score = Column(Float)
    log_loss = Column(Float)
    calibration_data = Column(Text)  # JSON
    is_active = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    action = Column(String, nullable=False)
    entity_type = Column(String, nullable=False)
    entity_id = Column(String)
    user_id = Column(String)
    details = Column(Text)  # JSON
    created_at = Column(DateTime, default=datetime.utcnow)


# Indexes
Index("ix_fixtures_scheduled_status", Fixture.scheduled_at, Fixture.status)
Index("ix_fixture_events_fixture_minute", FixtureEvent.fixture_id, FixtureEvent.minute)
Index("ix_team_stats_fixture_minute", TeamStatSnapshot.fixture_id, TeamStatSnapshot.minute)
Index("ix_player_stats_fixture_minute", PlayerStatSnapshot.fixture_id, PlayerStatSnapshot.minute)
Index("ix_odds_fixture_provider_time", OddsSnapshot.fixture_id, OddsSnapshot.provider, OddsSnapshot.provider_timestamp)
Index("ix_predictions_fixture_created", PredictionSnapshot.fixture_id, PredictionSnapshot.created_at)
Index("ix_signals_fixture_created", SignalDecision.fixture_id, SignalDecision.created_at)