# Feature engineering from raw data
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone
from app.storage.models import (
    Fixture, TeamStatSnapshot, PlayerStatSnapshot, 
    FixtureEvent, Lineup, LineupPlayer
)
from app.normalization.schemas import FeatureSnapshot
import uuid


def calculate_rolling_stats(stats: List[TeamStatSnapshot], 
                            current_minute: int, 
                            window_minutes: int) -> Dict[str, Optional[int]]:
    """Calculate rolling statistics for a time window."""
    window_start = max(0, current_minute - window_minutes)
    
    relevant_stats = [
        s for s in stats 
        if window_start <= s.minute <= current_minute
    ]
    
    if not relevant_stats:
        return {
            f"shots_{window_minutes}m": None,
            f"shots_on_target_{window_minutes}m": None,
            f"corners_{window_minutes}m": None,
        }
    
    # Get latest snapshot in window
    latest = max(relevant_stats, key=lambda s: s.minute)
    earliest = min(relevant_stats, key=lambda s: s.minute)
    
    # Calculate delta (activity in window)
    shots_delta = (latest.shots_total or 0) - (earliest.shots_total or 0)
    sot_delta = (latest.shots_on_target or 0) - (earliest.shots_on_target or 0)
    corners_delta = (latest.corners or 0) - (earliest.corners or 0)
    
    return {
        f"shots_{window_minutes}m": shots_delta,
        f"shots_on_target_{window_minutes}m": sot_delta,
        f"corners_{window_minutes}m": corners_delta,
    }


def calculate_possession_trend(stats: List[TeamStatSnapshot], 
                               current_minute: int, 
                               window_minutes: int = 5) -> Optional[float]:
    """Calculate possession trend over window."""
    window_start = max(0, current_minute - window_minutes)
    
    relevant_stats = [
        s for s in stats 
        if window_start <= s.minute <= current_minute and s.possession is not None
    ]
    
    if len(relevant_stats) < 2:
        return None
    
    # Average possession in window
    return sum(s.possession for s in relevant_stats) / len(relevant_stats)


def count_red_cards(events: List[FixtureEvent], team_id: str, up_to_minute: int) -> int:
    """Count red cards for a team up to a minute."""
    return sum(1 for e in events 
               if e.team_id == team_id 
               and e.minute <= up_to_minute
               and e.event_type.value == "red_card")


def count_yellow_cards(events: List[FixtureEvent], team_id: str, up_to_minute: int) -> int:
    """Count yellow cards for a team up to a minute."""
    return sum(1 for e in events 
               if e.team_id == team_id 
               and e.minute <= up_to_minute
               and e.event_type.value == "yellow_card")


def calculate_player_impact(player_stats: List[PlayerStatSnapshot], 
                            lineup: Optional[Lineup],
                            team_id: str,
                            current_minute: int) -> float:
    """
    Calculate aggregate player impact for a team.
    Based on players currently on pitch and their performance vs baseline.
    """
    if not lineup or not player_stats:
        return 0.0
    
    # Get players currently on pitch (starters minus substituted off)
    on_pitch = set()
    for lp in lineup.players:
        if lp.team_id == team_id and lp.is_starter:
            on_pitch.add(lp.player_id)
    
    # Remove substituted off players
    for event in []:  # Would need events passed in
        pass
    
    # For now, use all starters
    total_impact = 0.0
    count = 0
    
    for ps in player_stats:
        if ps.team_id == team_id and ps.player_id in on_pitch:
            # Simple impact: goals + assists + xG contribution per 90
            minutes = ps.minutes_played or 1
            per90_factor = 90 / minutes
            
            goals = (ps.goals or 0) * per90_factor
            assists = (ps.assists or 0) * per90_factor
            xg = (ps.expected_goals or 0) * per90_factor
            xa = (ps.expected_assists or 0) * per90_factor
            
            impact = goals * 1.0 + assists * 0.7 + xg * 0.5 + xa * 0.3
            total_impact += impact
            count += 1
    
    return total_impact / max(count, 1)


def build_feature_snapshot(fixture: Fixture,
                           home_team_stats: List[TeamStatSnapshot],
                           away_team_stats: List[TeamStatSnapshot],
                           home_player_stats: List[PlayerStatSnapshot],
                           away_player_stats: List[PlayerStatSnapshot],
                           events: List[FixtureEvent],
                           home_lineup: Optional[Lineup],
                           away_lineup: Optional[Lineup],
                           model_version: str = "v1-baseline") -> FeatureSnapshot:
    """Build a feature snapshot from raw data."""
    
    minute = fixture.match_minute or 0
    score_home = fixture.score_home or 0
    score_away = fixture.score_away or 0
    
    # Red/yellow cards
    home_red = count_red_cards(events, fixture.home_team_id, minute)
    away_red = count_red_cards(events, fixture.away_team_id, minute)
    home_yellow = count_yellow_cards(events, fixture.home_team_id, minute)
    away_yellow = count_yellow_cards(events, fixture.away_team_id, minute)
    
    # Rolling stats (5, 10, 15 min windows)
    home_5m = calculate_rolling_stats(home_team_stats, minute, 5)
    home_10m = calculate_rolling_stats(home_team_stats, minute, 10)
    home_15m = calculate_rolling_stats(home_team_stats, minute, 15)
    away_5m = calculate_rolling_stats(away_team_stats, minute, 5)
    away_10m = calculate_rolling_stats(away_team_stats, minute, 10)
    away_15m = calculate_rolling_stats(away_team_stats, minute, 15)
    
    # Possession
    home_poss_5m = calculate_possession_trend(home_team_stats, minute, 5)
    away_poss_5m = calculate_possession_trend(away_team_stats, minute, 5)
    
    # xG in last 5 min (would need xG per snapshot)
    # For now, use latest xG if available
    home_xg_5m = None
    away_xg_5m = None
    if home_team_stats:
        latest = max(home_team_stats, key=lambda s: s.minute)
        home_xg_5m = latest.expected_goals
    if away_team_stats:
        latest = max(away_team_stats, key=lambda s: s.minute)
        away_xg_5m = latest.expected_goals
    
    # Corners
    home_corners_10m = home_10m.get("corners_10m")
    away_corners_10m = away_10m.get("corners_10m")
    
    # Player impact
    home_player_impact = calculate_player_impact(
        home_player_stats, home_lineup, fixture.home_team_id, minute
    )
    away_player_impact = calculate_player_impact(
        away_player_stats, away_lineup, fixture.away_team_id, minute
    )
    
    # Data coverage
    team_data_coverage = 1.0 if (home_team_stats and away_team_stats) else 0.5
    player_data_coverage = 1.0 if (home_player_stats and away_player_stats) else 0.0
    
    return FeatureSnapshot(
        snapshot_id=str(uuid.uuid4()),
        fixture_id=fixture.fixture_id,
        model_version=model_version,
        minute=minute,
        score_home=score_home,
        score_away=score_away,
        score_diff=score_home - score_away,
        home_red_cards=home_red,
        away_red_cards=away_red,
        home_yellow_cards=home_yellow,
        away_yellow_cards=away_yellow,
        time_remaining=max(90 + 5 - minute, 0),
        # Team strength (would come from pre-match data)
        home_team_strength=None,
        away_team_strength=None,
        home_advantage=0.3,
        home_form=None,
        away_form=None,
        home_xg_season=None,
        away_xg_season=None,
        home_xga_season=None,
        away_xga_season=None,
        # Rolling stats
        home_shots_5m=home_5m.get("shots_5m"),
        home_shots_10m=home_10m.get("shots_10m"),
        home_shots_15m=home_15m.get("shots_15m"),
        away_shots_5m=away_5m.get("shots_5m"),
        away_shots_10m=away_10m.get("shots_10m"),
        away_shots_15m=away_15m.get("shots_15m"),
        home_shots_on_target_5m=home_5m.get("shots_on_target_5m"),
        away_shots_on_target_5m=away_5m.get("shots_on_target_5m"),
        home_possession_5m=home_poss_5m,
        away_possession_5m=away_poss_5m,
        home_xg_5m=home_xg_5m,
        away_xg_5m=away_xg_5m,
        home_corners_10m=home_corners_10m,
        away_corners_10m=away_corners_10m,
        home_player_impact=home_player_impact,
        away_player_impact=away_player_impact,
    )