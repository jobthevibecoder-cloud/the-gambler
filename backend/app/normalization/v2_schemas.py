# V2 Schemas - Team/Player Analysis and Two-Team Percentage Model
from pydantic import BaseModel, Field, field_validator
from typing import Optional, List, Literal
from datetime import datetime
from enum import Enum


class PlayerPosition(str, Enum):
    GOALKEEPER = "goalkeeper"
    DEFENDER = "defender"
    MIDFIELDER = "midfielder"
    STRIKER = "striker"
    ATTACKER = "attacker"


class PlayerRole(str, Enum):
    STARTER = "starter"
    BENCH = "bench"


class TeamSide(str, Enum):
    HOME = "home"
    AWAY = "away"


class MatchStatus(str, Enum):
    NOT_STARTED = "not_started"
    LIVE = "live"
    HALFTIME = "halftime"
    FINISHED = "finished"
    POSTPONED = "postponed"
    CANCELLED = "cancelled"
    SUSPENDED = "suspended"


class AnalysisType(str, Enum):
    PRE_MATCH = "pre_match"
    LIVE_70MIN = "live_70min"


# ============================================================
# Player Analysis
# ============================================================

class PlayerStrengthWeakness(BaseModel):
    """Individual player strength/weakness assessment."""
    strength: str
    weakness: str
    evidence: str  # e.g., "3 goals in last 5 matches", "poor aerial duels"


class PlayerForm(BaseModel):
    """Recent form for a player."""
    last_5_matches: List[dict]  # [{date, opponent, minutes, rating, goals, assists, ...}]
    avg_rating: float
    goals: int
    assists: int
    minutes_per_match: float


class PlayerAnalysis(BaseModel):
    """Complete analysis for a single player."""
    player_id: str
    name: str
    position: PlayerPosition
    role: PlayerRole
    team_id: str
    team_side: TeamSide
    age: Optional[int] = None
    nationality: Optional[str] = None
    height_cm: Optional[int] = None
    weight_kg: Optional[int] = None
    
    # Form and performance
    form: Optional[PlayerForm] = None
    strengths_weaknesses: List[PlayerStrengthWeakness] = []
    
    # Season stats
    season_matches: int = 0
    season_goals: int = 0
    season_assists: int = 0
    season_minutes: int = 0
    
    # Availability
    is_injured: bool = False
    is_suspended: bool = False
    injury_details: Optional[str] = None
    
    # Overall assessment
    overall_rating: float = 0.0  # 0-10
    impact_score: float = 0.0  # Expected impact on match
    
    # Data availability
    data_available: bool = True
    data_notes: Optional[str] = None


# ============================================================
# Team Analysis
# ============================================================

class MatchResult(BaseModel):
    """Single match result from last 10."""
    date: datetime
    opponent: str
    home_away: Literal["home", "away"]
    result: Literal["win", "draw", "loss"]
    score: str  # "2-1"
    competition: str
    possession_pct: Optional[float] = None
    shots: Optional[int] = None
    shots_on_target: Optional[int] = None
    xg: Optional[float] = None
    goals_for: int
    goals_against: int


class TeamForm(BaseModel):
    """Team form from last 10 matches."""
    last_10_matches: List[MatchResult] = []
    wins: int = 0
    draws: int = 0
    losses: int = 0
    goals_for: int = 0
    goals_against: int = 0
    avg_possession: Optional[float] = None
    avg_shots: Optional[float] = None
    avg_xg: Optional[float] = None
    form_rating: float = 0.0  # 0-10


class TeamAnalysis(BaseModel):
    """Complete pre-match analysis for one team."""
    team_id: str
    name: str
    side: TeamSide  # home or away
    
    # Last 10 matches
    form: TeamForm
    
    # Squad analysis
    players: List[PlayerAnalysis] = []
    starters: List[PlayerAnalysis] = []
    bench: List[PlayerAnalysis] = []
    
    # Positional breakdown
    goalkeepers: List[PlayerAnalysis] = []
    defenders: List[PlayerAnalysis] = []
    midfielders: List[PlayerAnalysis] = []
    attackers: List[PlayerAnalysis] = []
    
    # Tactical assessment
    formation: Optional[str] = None
    tactical_style: Optional[str] = None  # "possession", "counter-attack", "high-press", etc.
    key_players: List[str] = []  # player_ids
    
    # Strengths/weaknesses
    team_strengths: List[str] = []
    team_weaknesses: List[str] = []
    
    # Overall assessment
    overall_rating: float = 0.0  # 0-10
    attack_rating: float = 0.0
    defence_rating: float = 0.0
    midfield_rating: float = 0.0
    bench_quality: float = 0.0
    
    # Initial percentage (will be set after both teams analyzed)
    initial_percentage: float = 0.0  # 0-100
    
    # Data availability
    data_available: bool = True
    data_notes: Optional[str] = None
    
    @field_validator("initial_percentage")
    @classmethod
    def validate_percentage(cls, v):
        if not 0 <= v <= 100:
            raise ValueError("Percentage must be between 0 and 100")
        return v


# ============================================================
# Live Analysis (70-minute)
# ============================================================

class TeamLiveStats(BaseModel):
    """Live statistics for a team at a specific minute."""
    minute: int
    possession_pct: float
    shots: int
    shots_on_target: int
    shots_inside_box: int
    shots_outside_box: int
    corners: int
    fouls: int
    yellow_cards: int
    red_cards: int
    xg: float
    passes_completed: int
    passes_attempted: int
    pass_accuracy_pct: float
    interceptions: int
    tackles: int
    clearances: int
    blocks: int
    offsides: int


class PlayerLivePerformance(BaseModel):
    """Live performance for a player at 70 minutes."""
    player_id: str
    name: str
    position: PlayerPosition
    minutes_played: int
    rating: float  # 0-10
    goals: int = 0
    assists: int = 0
    shots: int = 0
    shots_on_target: int = 0
    key_passes: int = 0
    passes_completed: int = 0
    passes_attempted: int = 0
    dribbles_attempted: int = 0
    dribbles_successful: int = 0
    tackles: int = 0
    interceptions: int = 0
    clearances: int = 0
    blocks: int = 0
    fouls_committed: int = 0
    fouls_drawn: int = 0
    duels_won: int = 0
    duels_lost: int = 0
    distance_covered_km: Optional[float] = None


class TeamLiveAnalysis(BaseModel):
    """Live analysis for one team at 70 minutes."""
    team_id: str
    name: str
    side: TeamSide
    minute: int = 70
    
    # Score state
    score: int = 0
    opponent_score: int = 0
    
    # Live stats
    stats: TeamLiveStats
    
    # Player performances
    players: List[PlayerLivePerformance] = []
    starters_performance: List[PlayerLivePerformance] = []
    bench_impact: List[PlayerLivePerformance] = []  # subs who came on
    
    # Assessment
    is_attacking: bool = False
    defence_performing: bool = False
    possession_interpretation: str = ""  # Contextual interpretation
    goals_scored: int = 0
    creating_chances: bool = False
    attackers_effective: bool = False
    players_performing_as_expected: bool = False
    score_reason: str = ""  # Why the score is what it is
    draw_breakout_likelihood: str = ""  # "high", "medium", "low", "none"
    draw_breakout_reason: str = ""
    
    # Comparison to pre-match expectations
    vs_expectations: str = ""  # "above", "as expected", "below"
    
    # Overall live rating
    live_rating: float = 0.0  # 0-10
    attack_live_rating: float = 0.0
    defence_live_rating: float = 0.0
    
    # Data availability
    data_available: bool = True
    data_notes: Optional[str] = None


# ============================================================
# Match Assessment (Combined)
# ============================================================

class MatchAssessment(BaseModel):
    """Complete match assessment combining both teams."""
    fixture_id: str
    competition: str
    home_team: str
    away_team: str
    match_date: datetime
    status: MatchStatus
    current_minute: int = 0
    score_home: int = 0
    score_away: int = 0
    
    # Pre-match analysis
    home_team_analysis: Optional[TeamAnalysis] = None
    away_team_analysis: Optional[TeamAnalysis] = None
    
    # Initial percentage split (after pre-match)
    home_initial_pct: float = 0.0
    away_initial_pct: float = 0.0
    
    # 70-minute live analysis
    home_live_analysis: Optional[TeamLiveAnalysis] = None
    away_live_analysis: Optional[TeamLiveAnalysis] = None
    
    # Final percentages at 70 minutes
    home_final_pct: float = 0.0
    away_final_pct: float = 0.0
    
    # Prediction
    prediction: Optional[Literal["home", "away", "draw"]] = None
    prediction_reason: str = ""
    prediction_timestamp: Optional[datetime] = None
    
    # Actual result
    actual_result: Optional[Literal["home", "away", "draw"]] = None
    final_score_home: Optional[int] = None
    final_score_away: Optional[int] = None
    result_recorded_at: Optional[datetime] = None
    prediction_correct: Optional[bool] = None
    
    # Data availability
    pre_match_complete: bool = False
    live_analysis_complete: bool = False
    data_notes: Optional[str] = None


# ============================================================
# Dashboard Display Models
# ============================================================

class MatchListItem(BaseModel):
    """Match item for dashboard list."""
    fixture_id: str
    competition: str
    home_team: str
    away_team: str
    match_date: datetime
    status: MatchStatus
    current_minute: int
    score_home: int
    score_away: int
    home_initial_pct: float
    away_initial_pct: float
    prediction: Optional[str] = None
    actual_result: Optional[str] = None


class DashboardMatchDetail(BaseModel):
    """Complete match detail for dashboard."""
    assessment: MatchAssessment
    
    # UI state
    current_view: Literal["pre_match", "waiting", "live_70min", "prediction", "result"] = "pre_match"
    minutes_until_70: Optional[int] = None