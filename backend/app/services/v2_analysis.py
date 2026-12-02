# V2 Analysis Service - Pre-match and 70-minute Live Analysis
"""
Implements the V2 specification:
1. Pre-match team analysis (last 10 matches, squad, players)
2. Initial two-team percentage split (totals 100%)
3. Wait until 70th minute
4. Live analysis at 70 minutes (both teams)
5. Final percentage split and prediction using V2 logic:
   - 50/50 = Draw
   - 51%+ = Select that team
"""

import asyncio
import logging
from datetime import datetime, timezone
from typing import Optional, List, Dict, Tuple
from dataclasses import dataclass
import numpy as np

from app.normalization.v2_schemas import (
    TeamAnalysis, PlayerAnalysis, TeamForm, MatchResult,
    PlayerForm, PlayerStrengthWeakness, PlayerPosition, PlayerRole,
    TeamSide, TeamLiveAnalysis, TeamLiveStats, PlayerLivePerformance,
    PlayerPosition, PlayerRole, MatchAssessment, MatchStatus,
    TeamLiveStats, PlayerLivePerformance,
)
from app.providers.factory import get_football_provider
from app.storage.database import get_db_session
from app.storage.models import Fixture, Team, Player, Lineup, LineupPlayer, FixtureEvent, TeamStatSnapshot

logger = logging.getLogger(__name__)


@dataclass
class V2AnalysisConfig:
    """Configuration for V2 analysis."""
    min_matches_for_form: int = 10
    live_analysis_minute: int = 70
    min_data_coverage: float = 0.5


class V2AnalysisService:
    """Main V2 analysis service implementing the full V2 specification."""
    
    def __init__(self, config: Optional[V2AnalysisConfig] = None):
        self.config = config or V2AnalysisConfig()
        self.provider = get_football_provider()
    
    # ============================================================
    # 1. PRE-MATCH TEAM ANALYSIS
    # ============================================================
    
    async def analyze_team_pre_match(
        self, 
        fixture_id: str, 
        team_id: str, 
        team_side: TeamSide
    ) -> TeamAnalysis:
        """
        Complete pre-match analysis for one team:
        - Last 10 matches
        - Squad and expected lineup
        - Player analysis (all positions, starters + bench)
        - Strengths/weaknesses
        """
        logger.info(f"Starting pre-match analysis for team {team_id} ({team_side}) in fixture {fixture_id}")
        
        # Get fixture and team details
        fixture = await self._get_fixture(fixture_id)
        if not fixture:
            raise ValueError(f"Fixture {fixture_id} not found")
        
        # Get team's last 10 matches
        form = await self._get_team_form(team_id)
        
        # Get squad and expected lineup
        lineup = await self._get_expected_lineup(fixture_id, team_id)
        
        # Get all players for this team
        players = await self._analyze_squad(fixture_id, team_id, team_side, lineup)
        
        # Build team analysis
        analysis = TeamAnalysis(
            team_id=team_id,
            name=fixture.home_team_name if team_side == TeamSide.HOME else fixture.away_team_name,
            side=team_side,
            form=form,
            players=players,
            starters=[p for p in players if p.role == PlayerRole.STARTER],
            bench=[p for p in players if p.role == PlayerRole.BENCH],
        )
        
        # Categorize by position
        analysis.goalkeepers = [p for p in players if p.position == PlayerPosition.GOALKEEPER]
        analysis.defenders = [p for p in players if p.position == PlayerPosition.DEFENDER]
        analysis.midfielders = [p for p in players if p.position == PlayerPosition.MIDFIELDER]
        analysis.attackers = [p for p in players if p.position in (PlayerPosition.STRIKER, PlayerPosition.ATTACKER)]
        
        # Assess team ratings
        self._assess_team_ratings(analysis)
        
        # Identify key players
        analysis.key_players = self._identify_key_players(analysis)
        
        # Assess strengths/weaknesses
        self._assess_team_strengths_weaknesses(analysis)
        
        logger.info(f"Completed pre-match analysis for team {team_id}: rating={analysis.overall_rating:.1f}")
        return analysis
    
    async def _get_team_form(self, team_id: str) -> TeamForm:
        """Get team's last 10 matches and assess form."""
        # Get matches from provider
        matches_data = await self.provider.get_team_matches(team_id, limit=10)
        
        form = TeamForm()
        for match in matches_data[:10]:
            # Determine if team was home or away
            is_home = match.get("home_team_id") == team_id
            opponent = match.get("away_team_name") if is_home else match.get("home_team_name")
            score = f"{match.get('score_home', 0)}-{match.get('score_away', 0)}"
            
            # Determine result
            if is_home:
                if match.get("score_home", 0) > match.get("score_away", 0):
                    result = "win"
                elif match.get("score_home", 0) == match.get("score_away", 0):
                    result = "draw"
                else:
                    result = "loss"
            else:
                if match.get("score_away", 0) > match.get("score_home", 0):
                    result = "win"
                elif match.get("score_away", 0) == match.get("score_home", 0):
                    result = "draw"
                else:
                    result = "loss"
            
            match_result = MatchResult(
                date=datetime.fromisoformat(match.get("date", datetime.now().isoformat())),
                opponent=opponent,
                home_away="home" if is_home else "away",
                result=result,
                score=score,
                competition=match.get("competition", ""),
                possession_pct=match.get("possession"),
                shots=match.get("shots"),
                shots_on_target=match.get("shots_on_target"),
                xg=match.get("xg"),
                goals_for=match.get("score_home", 0) if is_home else match.get("score_away", 0),
                goals_against=match.get("score_away", 0) if is_home else match.get("score_home", 0),
            )
            form.last_10_matches.append(match_result)
        
        # Calculate form stats
        if form.last_10_matches:
            form.wins = sum(1 for m in form.last_10_matches if m.result == "win")
            form.draws = sum(1 for m in form.last_10_matches if m.result == "draw")
            form.losses = sum(1 for m in form.last_10_matches if m.result == "loss")
            form.goals_for = sum(m.goals_for for m in form.last_10_matches)
            form.goals_against = sum(m.goals_against for m in form.last_10_matches)
            form.avg_possession = np.mean([m.possession_pct for m in form.last_10_matches if m.possession_pct]) if any(m.possession_pct for m in form.last_10_matches) else None
            form.avg_shots = np.mean([m.shots for m in form.last_10_matches if m.shots]) if any(m.shots for m in form.last_10_matches) else None
            form.avg_xg = np.mean([m.xg for m in form.last_10_matches if m.xg]) if any(m.xg for m in form.last_10_matches) else None
            
            # Form rating: 0-10 based on points per game
            ppg = (form.wins * 3 + form.draws) / len(form.last_10_matches) if form.last_10_matches else 0
            form.form_rating = min(10, ppg * 3.33)  # Scale: 3 PPG = 10
        
        return form
    
    async def _get_expected_lineup(self, fixture_id: str, team_id: str) -> Optional[dict]:
        """Get expected lineup for the match."""
        try:
            lineup_data = await self.provider.get_lineup(fixture_id)
            if lineup_data:
                for lineup in lineup_data.get("lineups", []):
                    if lineup.get("team_id") == team_id:
                        return lineup
        except Exception as e:
            logger.warning(f"Could not get lineup for {team_id}: {e}")
        return None
    
    async def _analyze_squad(
        self, 
        fixture_id: str, 
        team_id: str, 
        team_side: TeamSide,
        lineup_data: Optional[dict]
    ) -> List[PlayerAnalysis]:
        """Analyze all players in the squad."""
        players = []
        
        # Get all players for the team
        squad = await self.provider.get_team_squad(team_id)
        
        # Extract starter IDs from lineup
        starter_ids = set()
        if lineup_data:
            for player in lineup_data.get("players", []):
                if player.get("formation_place", 0) <= 11:
                    starter_ids.add(str(player.get("player_id")))
        
        for player_data in squad:
            player_id = str(player_data.get("id"))
            is_starter = player_id in starter_ids
            
            # Get player's recent form
            player_form = await self._get_player_form(player_id)
            
            # Determine position
            position = self._map_position(player_data.get("position", ""))
            
            # Analyze strengths/weaknesses
            strengths_weaknesses = self._analyze_player_strengths_weaknesses(player_data, player_form)
            
            # Calculate impact score
            impact_score = self._calculate_player_impact(player_data, player_form, is_starter)
            
            # Overall rating
            overall_rating = self._calculate_player_rating(player_data, player_form)
            
            player = PlayerAnalysis(
                player_id=player_id,
                name=player_data.get("name", ""),
                position=position,
                role=PlayerRole.STARTER if is_starter else PlayerRole.BENCH,
                team_id=team_id,
                team_side=team_side,
                age=player_data.get("age"),
                nationality=player_data.get("nationality"),
                height_cm=player_data.get("height"),
                weight_kg=player_data.get("weight"),
                form=player_form,
                strengths_weaknesses=strengths_weaknesses,
                season_matches=player_data.get("season_matches", 0),
                season_goals=player_data.get("season_goals", 0),
                season_assists=player_data.get("season_assists", 0),
                season_minutes=player_data.get("season_minutes", 0),
                is_injured=player_data.get("injured", False),
                is_suspended=player_data.get("suspended", False),
                injury_details=player_data.get("injury_details"),
                overall_rating=overall_rating,
                impact_score=impact_score,
                data_available=True,
            )
            players.append(player)
        
        return players
    
    async def _get_player_form(self, player_id: str) -> Optional[PlayerForm]:
        """Get player's last 5 matches form."""
        try:
            matches = await self.provider.get_player_matches(player_id, limit=5)
            if not matches:
                return None
            
            form = PlayerForm(last_5_matches=[])
            total_rating = 0
            goals = 0
            assists = 0
            minutes = 0
            
            for match in matches:
                form.last_5_matches.append({
                    "date": match.get("date"),
                    "opponent": match.get("opponent"),
                    "minutes": match.get("minutes", 0),
                    "rating": match.get("rating", 0),
                    "goals": match.get("goals", 0),
                    "assists": match.get("assists", 0),
                })
                rating = match.get("rating", 0)
                if rating:
                    total_rating += rating
                goals += match.get("goals", 0)
                assists += match.get("assists", 0)
                minutes += match.get("minutes", 0)
            
            form.avg_rating = total_rating / len(matches) if matches else 0
            form.goals = goals
            form.assists = assists
            form.minutes_per_match = minutes / len(matches) if matches else 0
            
            return form
        except Exception as e:
            logger.warning(f"Could not get player form for {player_id}: {e}")
            return None
    
    def _map_position(self, position_str: str) -> PlayerPosition:
        """Map provider position string to enum."""
        pos = position_str.lower()
        if "goalkeeper" in pos or "gk" in pos:
            return PlayerPosition.GOALKEEPER
        elif "defender" in pos or "cb" in pos or "lb" in pos or "rb" in pos or "wb" in pos:
            return PlayerPosition.DEFENDER
        elif "midfielder" in pos or "cm" in pos or "dm" in pos or "am" in pos or "lm" in pos or "rm" in pos:
            return PlayerPosition.MIDFIELDER
        elif "striker" in pos or "forward" in pos or "cf" in pos or "lf" in pos or "rf" in pos:
            return PlayerPosition.STRIKER
        elif "attacker" in pos or "winger" in pos:
            return PlayerPosition.ATTACKER
        return PlayerPosition.MIDFIELDER  # Default
    
    def _analyze_player_strengths_weaknesses(
        self, 
        player_data: dict, 
        form: Optional[PlayerForm]
    ) -> List[PlayerStrengthWeakness]:
        """Analyze player strengths and weaknesses."""
        sw = []
        
        if form and form.avg_rating > 7:
            sw.append(PlayerStrengthWeakness(
                strength="In good form",
                weakness="",
                evidence=f"Avg rating {form.avg_rating:.1f} in last 5 matches"
            ))
        elif form and form.avg_rating < 6:
            sw.append(PlayerStrengthWeakness(
                strength="",
                weakness="Poor recent form",
                evidence=f"Avg rating {form.avg_rating:.1f} in last 5 matches"
            ))
        
        if form and form.goals > 0:
            sw.append(PlayerStrengthWeakness(
                strength="Scoring threat",
                weakness="",
                evidence=f"{form.goals} goals in last 5 matches"
            ))
        
        if form and form.assists > 0:
            sw.append(PlayerStrengthWeakness(
                strength="Creative outlet",
                weakness="",
                evidence=f"{form.assists} assists in last 5 matches"
            ))
        
        # Position-specific
        if player_data.get("position", "").lower() in ["striker", "forward", "cf"]:
            if form and form.goals == 0:
                sw.append(PlayerStrengthWeakness(
                    strength="",
                    weakness="Not scoring",
                    evidence="0 goals in last 5 matches"
                ))
        
        return sw
    
    def _calculate_player_impact(
        self, 
        player_data: dict, 
        form: Optional[PlayerForm], 
        is_starter: bool
    ) -> float:
        """Calculate expected impact score (0-10)."""
        impact = 0.0
        
        if is_starter:
            impact += 3.0
        else:
            impact += 1.0
        
        if form:
            impact += form.avg_rating * 0.5
            impact += form.goals * 1.0
            impact += form.assists * 0.5
        
        # Position weight
        pos = player_data.get("position", "").lower()
        if "striker" in pos or "forward" in pos:
            impact += 2.0
        elif "midfielder" in pos:
            impact += 1.5
        elif "defender" in pos:
            impact += 1.0
        elif "goalkeeper" in pos:
            impact += 1.0
        
        return min(10, impact)
    
    def _calculate_player_rating(
        self, 
        player_data: dict, 
        form: Optional[PlayerForm]
    ) -> float:
        """Calculate overall rating (0-10)."""
        rating = 5.0  # Base
        
        if form:
            rating = form.avg_rating
        
        # Adjust for season stats
        goals_per_game = player_data.get("season_goals", 0) / max(1, player_data.get("season_matches", 1))
        assists_per_game = player_data.get("season_assists", 0) / max(1, player_data.get("season_matches", 1))
        
        rating += goals_per_game * 2
        rating += assists_per_game * 1
        
        return min(10, max(0, rating))
    
    def _identify_key_players(self, analysis: TeamAnalysis) -> List[str]:
        """Identify top 3-5 key players by impact."""
        sorted_players = sorted(analysis.players, key=lambda p: p.impact_score, reverse=True)
        return [p.player_id for p in sorted_players[:5]]
    
    def _assess_team_ratings(self, analysis: TeamAnalysis):
        """Calculate team ratings from player analysis."""
        starters = analysis.starters
        if not starters:
            return
        
        # Attack rating: strikers + attacking midfielders
        attackers = [p for p in starters if p.position in (PlayerPosition.STRIKER, PlayerPosition.ATTACKER)]
        midfielders = [p for p in starters if p.position == PlayerPosition.MIDFIELDER]
        defenders = [p for p in starters if p.position == PlayerPosition.DEFENDER]
        goalkeepers = [p for p in starters if p.position == PlayerPosition.GOALKEEPER]
        
        analysis.attack_rating = np.mean([p.overall_rating for p in attackers]) if attackers else 5.0
        analysis.defence_rating = np.mean([p.overall_rating for p in defenders + goalkeepers]) if (defenders or goalkeepers) else 5.0
        analysis.midfield_rating = np.mean([p.overall_rating for p in midfielders]) if midfielders else 5.0
        
        # Bench quality
        bench = analysis.bench
        analysis.bench_quality = np.mean([p.overall_rating for p in bench]) if bench else 5.0
        
        # Overall rating (weighted)
        analysis.overall_rating = (
            analysis.attack_rating * 0.3 +
            analysis.midfield_rating * 0.3 +
            analysis.defence_rating * 0.3 +
            analysis.bench_quality * 0.1
        )
    
    def _assess_team_strengths_weaknesses(self, analysis: TeamAnalysis):
        """Assess team strengths and weaknesses."""
        if analysis.attack_rating >= 7:
            analysis.team_strengths.append("Strong attack")
        elif analysis.attack_rating <= 4:
            analysis.team_weaknesses.append("Weak attack")
        
        if analysis.defence_rating >= 7:
            analysis.team_strengths.append("Solid defence")
        elif analysis.defence_rating <= 4:
            analysis.team_weaknesses.append("Leaky defence")
        
        if analysis.midfield_rating >= 7:
            analysis.team_strengths.append("Dominant midfield")
        elif analysis.midfield_rating <= 4:
            analysis.team_weaknesses.append("Midfield lacks control")
        
        if analysis.bench_quality >= 6.5:
            analysis.team_strengths.append("Quality bench options")
        elif analysis.bench_quality <= 4:
            analysis.team_weaknesses.append("Thin squad depth")
    
    # ============================================================
    # 2. INITIAL PERCENTAGE SPLIT
    # ============================================================
    
    def calculate_initial_percentages(
        self, 
        home_analysis: TeamAnalysis, 
        away_analysis: TeamAnalysis
    ) -> Tuple[float, float]:
        """
        Calculate initial percentage split between two teams.
        Must total 100%.
        """
        # Weighted comparison
        home_score = (
            home_analysis.overall_rating * 0.4 +
            home_analysis.attack_rating * 0.2 +
            home_analysis.defence_rating * 0.2 +
            home_analysis.midfield_rating * 0.1 +
            home_analysis.bench_quality * 0.1
        )
        
        away_score = (
            away_analysis.overall_rating * 0.4 +
            away_analysis.attack_rating * 0.2 +
            away_analysis.defence_rating * 0.2 +
            away_analysis.midfield_rating * 0.1 +
            away_analysis.bench_quality * 0.1
        )
        
        # Home advantage boost
        home_score *= 1.05
        
        # Normalize to 100%
        total = home_score + away_score
        home_pct = (home_score / total) * 100
        away_pct = (away_score / total) * 100
        
        return round(home_pct, 1), round(away_pct, 1)
    
    # ============================================================
    # 3. 70-MINUTE LIVE ANALYSIS
    # ============================================================
    
    async def analyze_team_live_70min(
        self,
        fixture_id: str,
        team_id: str,
        team_side: TeamSide
    ) -> TeamLiveAnalysis:
        """
        Analyze team performance at 70th minute.
        Must cover: attack, defence, possession, goals, players, draw breakout.
        """
        logger.info(f"Starting 70-min live analysis for team {team_id} in fixture {fixture_id}")
        
        # Get fixture and current state
        fixture = await self._get_fixture(fixture_id)
        if not fixture:
            raise ValueError(f"Fixture {fixture_id} not found")
        
        # Get live stats at 70 minutes
        live_stats = await self._get_live_stats_at_minute(fixture_id, team_id, 70)
        
        # Get player performances
        player_performances = await self._get_player_live_performances(fixture_id, team_id, 70)
        
        # Determine score
        score = fixture.score_home if team_side == TeamSide.HOME else fixture.score_away
        opponent_score = fixture.score_away if team_side == TeamSide.HOME else fixture.score_home
        
        # Build live analysis
        analysis = TeamLiveAnalysis(
            team_id=team_id,
            name=fixture.home_team_name if team_side == TeamSide.HOME else fixture.away_team_name,
            side=team_side,
            minute=70,
            score=score,
            opponent_score=opponent_score,
            stats=live_stats,
            players=player_performances,
        )
        
        # Categorize players
        analysis.starters_performance = [p for p in player_performances if p.minutes_played > 60]
        analysis.bench_impact = [p for p in player_performances if 0 < p.minutes_played <= 60]
        
        # Assess performance
        self._assess_live_performance(analysis, fixture)
        
        logger.info(f"Completed 70-min live analysis for team {team_id}: live_rating={analysis.live_rating:.1f}")
        return analysis
    
    def _assess_live_performance(self, analysis: TeamLiveAnalysis, fixture: Fixture):
        """Assess team's live performance at 70 minutes."""
        stats = analysis.stats
        
        # Attacking assessment
        analysis.is_attacking = (
            stats.shots >= 8 or 
            stats.shots_on_target >= 3 or 
            stats.xg >= 1.0 or
            stats.dangerous_attacks >= 5
        )
        
        analysis.creating_chances = (
            stats.shots_on_target >= 2 or
            stats.xg >= 0.8
        )
        
        analysis.attackers_effective = (
            stats.shots_on_target >= 2 and 
            stats.goals >= 1
        ) if hasattr(stats, 'goals') else False
        
        # Defence assessment
        analysis.defence_performing = (
            stats.shots_on_target <= 2 and
            stats.xg <= 0.5
        )
        
        # Possession interpretation
        analysis.possession_interpretation = self._interpret_possession(
            stats.possession_pct, 
            analysis.score, 
            analysis.opponent_score
        )
        
        # Goals analysis
        analysis.goals_scored = analysis.score
        analysis.score_reason = self._explain_score(
            analysis.score, 
            analysis.opponent_score, 
            stats
        )
        
        # Draw breakout assessment
        analysis.draw_breakout_likelihood = self._assess_draw_breakout(
            analysis.score, 
            analysis.opponent_score, 
            stats
        )
        analysis.draw_breakout_reason = self._explain_draw_breakout(
            analysis.draw_breakout_likelihood,
            stats
        )
        
        # Player performance
        analysis.players_performing_as_expected = self._check_players_vs_expectations(
            analysis.players
        )
        
        # vs expectations
        analysis.vs_expectations = self._compare_to_expectations(analysis)
        
        # Calculate live ratings
        analysis.attack_live_rating = self._calculate_attack_live_rating(stats)
        analysis.defence_live_rating = self._calculate_defence_live_rating(stats)
        analysis.live_rating = (
            analysis.attack_live_rating * 0.5 + 
            analysis.defence_live_rating * 0.5
        )
    
    def _interpret_possession(self, possession: float, score: int, opponent_score: int) -> str:
        """Interpret possession in context of score."""
        if possession >= 65:
            if score == 0 and opponent_score > 0:
                return f"High possession ({possession:.0f}%) but trailing - possession is sterile, not creating clear chances"
            elif score > opponent_score:
                return f"Controlling possession ({possession:.0f}%) while leading - managing game well"
            else:
                return f"Dominating possession ({possession:.0f}%) but not converting to goals"
        elif possession >= 50:
            return f"Balanced possession ({possession:.0f}%) - neither team controlling"
        else:
            if score > opponent_score:
                return f"Low possession ({possession:.0f}%) but leading - effective counter-attacking"
            else:
                return f"Ceding possession ({possession:.0f}%) - defending deep"
    
    def _explain_score(self, score: int, opponent_score: int, stats: TeamLiveStats) -> str:
        """Explain why the score is what it is."""
        if score > opponent_score:
            if stats.shots_on_target >= 3:
                return "Clinical finishing from chances created"
            elif stats.xg < 0.5:
                return "Efficient finishing from limited chances"
            else:
                return "Deserved lead based on chances created"
        elif score == opponent_score:
            if stats.shots_on_target >= 3:
                return "Creating chances but lacking finishing"
            elif stats.shots_on_target == 0:
                return "Neither side creating clear openings"
            else:
                return "Both sides cancelling each other out"
        else:
            if stats.shots_on_target >= 3:
                return "Creating chances but conceding on counter-attacks"
            else:
                return "Outplayed - not creating enough, conceding chances"
    
    def _assess_draw_breakout(self, score: int, opponent_score: int, stats: TeamLiveStats) -> str:
        """Assess likelihood of breaking out of a draw."""
        if score != opponent_score:
            return "none"
        
        # Factors favoring breakout
        attacking_factors = (
            stats.shots >= 10,
            stats.shots_on_target >= 4,
            stats.xg >= 1.5,
            stats.corners >= 6,
            stats.dangerous_attacks >= 7
        )
        attacking_score = sum(attacking_factors)
        
        if attacking_score >= 4:
            return "high"
        elif attacking_score >= 2:
            return "medium"
        else:
            return "low"
    
    def _explain_draw_breakout(self, likelihood: str, stats: TeamLiveStats) -> str:
        """Explain draw breakout assessment."""
        if likelihood == "high":
            return "Team creating multiple clear chances, high xG - likely to score soon"
        elif likelihood == "medium":
            return "Some attacking threat but lacking final ball or finishing"
        elif likelihood == "low":
            return "Little attacking threat, few shots on target - unlikely to break draw"
        return "Match not drawn"
    
    def _check_players_vs_expectations(self, players: List[PlayerLivePerformance]) -> bool:
        """Check if players performing as expected."""
        if not players:
            return True
        good_performances = sum(1 for p in players if p.rating >= 6.5)
        return good_performances / len(players) >= 0.6
    
    def _compare_to_expectations(self, analysis: TeamLiveAnalysis) -> str:
        """Compare live performance to pre-match expectations."""
        # Would need pre-match analysis to compare
        # Simplified version
        if analysis.is_attacking and analysis.defence_performing:
            return "above"
        elif not analysis.is_attacking and not analysis.defence_performing:
            return "below"
        return "as expected"
    
    def _calculate_attack_live_rating(self, stats: TeamLiveStats) -> float:
        """Calculate live attack rating (0-10)."""
        rating = 5.0
        rating += min(2, stats.shots_on_target * 0.3)
        rating += min(2, stats.xg * 1.5)
        rating += min(1.5, stats.dangerous_attacks * 0.3)
        rating += min(1, stats.shots_inside_box * 0.1)
        return min(10, rating)
    
    def _calculate_defence_live_rating(self, stats: TeamLiveStats) -> float:
        """Calculate live defence rating (0-10)."""
        rating = 7.0  # Start positive
        rating -= min(3, stats.shots_on_target * 0.5)
        rating -= min(2, stats.xg * 1.0)
        rating -= min(1.5, stats.shots_inside_box * 0.2)
        return max(0, rating)
    
    async def _get_live_stats_at_minute(
        self, 
        fixture_id: str, 
        team_id: str, 
        minute: int
    ) -> TeamLiveStats:
        """Get live statistics for a team at specific minute."""
        # Get from provider
        try:
            stats_data = await self.provider.get_team_stats(fixture_id, minute)
            return TeamLiveStats(
                minute=minute,
                possession_pct=stats_data.get("possession", 50),
                shots=stats_data.get("shots", 0),
                shots_on_target=stats_data.get("shots_on_target", 0),
                shots_inside_box=stats_data.get("shots_inside_box", 0),
                shots_outside_box=stats_data.get("shots_outside_box", 0),
                corners=stats_data.get("corners", 0),
                fouls=stats_data.get("fouls", 0),
                yellow_cards=stats_data.get("yellow_cards", 0),
                red_cards=stats_data.get("red_cards", 0),
                xg=stats_data.get("xg", 0),
                passes_completed=stats_data.get("passes_completed", 0),
                passes_attempted=stats_data.get("passes_attempted", 0),
                pass_accuracy_pct=stats_data.get("pass_accuracy", 80),
                interceptions=stats_data.get("interceptions", 0),
                tackles=stats_data.get("tackles", 0),
                clearances=stats_data.get("clearances", 0),
                blocks=stats_data.get("blocks", 0),
                offsides=stats_data.get("offsides", 0),
            )
        except Exception as e:
            logger.warning(f"Could not get live stats: {e}")
            # Return defaults
            return TeamLiveStats(
                minute=minute,
                possession_pct=50,
                shots=0,
                shots_on_target=0,
                shots_inside_box=0,
                shots_outside_box=0,
                corners=0,
                fouls=0,
                yellow_cards=0,
                red_cards=0,
                xg=0,
                passes_completed=0,
                passes_attempted=0,
                pass_accuracy_pct=80,
                interceptions=0,
                tackles=0,
                clearances=0,
                blocks=0,
                offsides=0,
            )
    
    async def _get_player_live_performances(
        self, 
        fixture_id: str, 
        team_id: str, 
        minute: int
    ) -> List[PlayerLivePerformance]:
        """Get live player performances."""
        performances = []
        try:
            player_stats = await self.provider.get_player_stats(fixture_id, minute)
            for ps in player_stats:
                if str(ps.get("team_id")) == team_id:
                    performances.append(PlayerLivePerformance(
                        player_id=str(ps.get("player_id")),
                        name=ps.get("name", ""),
                        position=PlayerPosition.MIDFIELDER,  # Would map from data
                        minutes_played=ps.get("minutes_played", 0),
                        rating=ps.get("rating", 6.0),
                        goals=ps.get("goals", 0),
                        assists=ps.get("assists", 0),
                        shots=ps.get("shots", 0),
                        shots_on_target=ps.get("shots_on_target", 0),
                        key_passes=ps.get("key_passes", 0),
                        passes_completed=ps.get("passes_completed", 0),
                        passes_attempted=ps.get("passes_attempted", 0),
                        dribbles_attempted=ps.get("dribbles_attempted", 0),
                        dribbles_successful=ps.get("dribbles_successful", 0),
                        tackles=ps.get("tackles", 0),
                        interceptions=ps.get("interceptions", 0),
                        clearances=ps.get("clearances", 0),
                        blocks=ps.get("blocks", 0),
                        fouls_committed=ps.get("fouls_committed", 0),
                        fouls_drawn=ps.get("fouls_drawn", 0),
                        duels_won=ps.get("duels_won", 0),
                        duels_lost=ps.get("duels_lost", 0),
                        distance_covered_km=ps.get("distance_covered"),
                    ))
        except Exception as e:
            logger.warning(f"Could not get player live performances: {e}")
        return performances
    
    # ============================================================
    # 4. FINAL PERCENTAGE AND PREDICTION
    # ============================================================
    
    def calculate_final_percentages(
        self,
        home_analysis: TeamAnalysis,
        away_analysis: TeamAnalysis,
        home_live: TeamLiveAnalysis,
        away_live: TeamLiveAnalysis,
    ) -> Tuple[float, float]:
        """
        Calculate final percentages at 70 minutes.
        Blends pre-match assessment with live performance.
        """
        # Pre-match weight
        pre_match_weight = 0.3
        live_weight = 0.7
        
        # Pre-match scores
        home_pre = (
            home_analysis.overall_rating * 0.4 +
            home_analysis.attack_rating * 0.2 +
            home_analysis.defence_rating * 0.2 +
            home_analysis.midfield_rating * 0.1 +
            home_analysis.bench_quality * 0.1
        )
        
        away_pre = (
            away_analysis.overall_rating * 0.4 +
            away_analysis.attack_rating * 0.2 +
            away_analysis.defence_rating * 0.2 +
            away_analysis.midfield_rating * 0.1 +
            away_analysis.bench_quality * 0.1
        )
        
        # Live scores
        home_live = (
            home_live.attack_live_rating * 0.5 +
            home_live.defence_live_rating * 0.5
        )
        
        away_live = (
            away_live.attack_live_rating * 0.5 +
            away_live.defence_live_rating * 0.5
        )
        
        # Blend
        home_final = (home_pre * pre_match_weight) + (home_live * live_weight)
        away_final = (away_pre * pre_match_weight) + (away_live * live_weight)
        
        # Apply home advantage to pre-match portion only
        home_pre *= 1.05
        
        # Normalize to 100%
        total = home_final + away_final
        home_pct = (home_final / total) * 100
        away_pct = (away_final / total) * 100
        
        return round(home_pct, 1), round(away_pct, 1)
    
    def make_prediction(self, home_pct: float, away_pct: float) -> Tuple[str, str]:
        """
        Apply V2 selection logic EXACTLY:
        - 50/50 = Draw
        - 51%+ = Select that team
        """
        if abs(home_pct - away_pct) < 0.1:  # 50/50
            return "draw", "Both teams assessed at 50% - evenly matched at 70 minutes"
        elif home_pct > away_pct:
            return "home", f"Home team assessed at {home_pct}% vs away {away_pct}% - home team more likely to win"
        else:
            return "away", f"Away team assessed at {away_pct}% vs home {home_pct}% - away team more likely to win"
    
    # ============================================================
    # MAIN ORCHESTRATION
    # ============================================================
    
    async def run_full_analysis(self, fixture_id: str) -> MatchAssessment:
        """
        Run complete V2 analysis for a fixture:
        1. Pre-match analysis for both teams
        2. Initial percentage split
        3. Wait until 70 minutes (or use replay data)
        4. Live analysis at 70 minutes
        5. Final percentages and prediction
        """
        logger.info(f"Starting full V2 analysis for fixture {fixture_id}")
        
        fixture = await self._get_fixture(fixture_id)
        if not fixture:
            raise ValueError(f"Fixture {fixture_id} not found")
        
        # Initialize assessment
        assessment = MatchAssessment(
            fixture_id=fixture_id,
            competition=fixture.competition_name,
            home_team=fixture.home_team_name,
            away_team=fixture.away_team_name,
            match_date=fixture.scheduled_at,
            status=fixture.status,
            current_minute=fixture.match_minute or 0,
            score_home=fixture.score_home or 0,
            score_away=fixture.score_away or 0,
        )
        
        # 1. Pre-match analysis
        logger.info("Running pre-match analysis for both teams...")
        home_analysis = await self.analyze_team_pre_match(
            fixture_id, fixture.home_team_id, TeamSide.HOME
        )
        away_analysis = await self.analyze_team_pre_match(
            fixture_id, fixture.away_team_id, TeamSide.AWAY
        )
        
        assessment.home_team_analysis = home_analysis
        assessment.away_team_analysis = away_analysis
        
        # 2. Initial percentage split
        home_init, away_init = self.calculate_initial_percentages(home_analysis, away_analysis)
        assessment.home_initial_pct = home_init
        assessment.away_initial_pct = away_init
        assessment.pre_match_complete = True
        
        logger.info(f"Initial percentages: Home {home_init}% - Away {away_init}%")
        
        # 3. Check if we can do live analysis (minute >= 70 or replay)
        if fixture.match_minute and fixture.match_minute >= 70:
            logger.info("Fixture at or past 70 minutes - running live analysis")
            await self._run_live_analysis(assessment, fixture)
        elif fixture.status == MatchStatus.FINISHED:
            logger.info("Fixture finished - running live analysis on final state")
            await self._run_live_analysis(assessment, fixture)
        else:
            logger.info(f"Fixture at minute {fixture.match_minute} - waiting for 70th minute")
            # In real system, would wait or use replay
        
        return assessment
    
    async def _run_live_analysis(self, assessment: MatchAssessment, fixture: Fixture):
        """Run 70-minute live analysis for both teams."""
        logger.info("Running 70-minute live analysis...")
        
        home_live = await self.analyze_team_live_70min(
            assessment.fixture_id, 
            fixture.home_team_id, 
            TeamSide.HOME
        )
        away_live = await self.analyze_team_live_70min(
            assessment.fixture_id,
            fixture.away_team_id,
            TeamSide.AWAY
        )
        
        assessment.home_live_analysis = home_live
        assessment.away_live_analysis = away_live
        assessment.live_analysis_complete = True
        
        # Final percentages
        home_final, away_final = self.calculate_final_percentages(
            assessment.home_team_analysis,
            assessment.away_team_analysis,
            home_live,
            away_live
        )
        
        assessment.home_final_pct = home_final
        assessment.away_final_pct = away_final
        
        # Prediction using V2 logic
        prediction, reason = self.make_prediction(home_final, away_final)
        assessment.prediction = prediction
        assessment.prediction_reason = reason
        assessment.prediction_timestamp = datetime.now(timezone.utc)
        
        logger.info(f"Final percentages: Home {home_final}% - Away {away_final}%")
        logger.info(f"Prediction: {prediction} - {reason}")
        
        # Record actual result if finished
        if fixture.status == MatchStatus.FINISHED:
            assessment.actual_result = self._determine_result(
                fixture.score_home, fixture.score_away
            )
            assessment.final_score_home = fixture.score_home
            assessment.final_score_away = fixture.score_away
            assessment.result_recorded_at = datetime.now(timezone.utc)
            assessment.prediction_correct = (prediction == assessment.actual_result)
    
    def _determine_result(self, home_score: int, away_score: int) -> str:
        if home_score > away_score:
            return "home"
        elif home_score == away_score:
            return "draw"
        return "away"
    
    async def _get_fixture(self, fixture_id: str) -> Optional[Fixture]:
        """Get fixture from provider."""
        try:
            return await self.provider.get_fixture_details(fixture_id)
        except Exception as e:
            logger.error(f"Could not get fixture {fixture_id}: {e}")
            return None


# Factory function
def create_v2_analysis_service(config: Optional[V2AnalysisConfig] = None) -> V2AnalysisService:
    return V2AnalysisService(config)