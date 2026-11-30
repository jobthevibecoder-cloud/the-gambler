# Replay engine for testing without live API credentials
import json
import uuid
import random
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Any, Generator, Optional
from dataclasses import dataclass, asdict
import time

from app.normalization.schemas import (
    Fixture, Team, Player, Lineup, LineupPlayer,
    FixtureEvent, TeamStatSnapshot, PlayerStatSnapshot,
    OddsSnapshot, MatchStatus, FixtureEventType
)


@dataclass
class ReplayMatch:
    """Configuration for a replay match."""
    fixture_id: str
    home_team: str
    away_team: str
    competition: str
    home_team_id: str
    away_team_id: str
    competition_id: str
    duration_minutes: int = 90
    events: List[Dict] = None
    initial_home_xg: float = 1.4
    initial_away_xg: float = 1.2
    home_advantage: float = 0.3


class ReplayEngine:
    """
    Deterministic replay engine that simulates live match data.
    
    Emits events, stats, and odds snapshots as if a match were unfolding.
    Uses a fixed seed for reproducibility.
    """
    
    def __init__(self, seed: int = 42, speed_multiplier: float = 10.0):
        """
        Initialize replay engine.
        
        Args:
            seed: Random seed for deterministic replay
            speed_multiplier: How many real seconds per match minute (10 = 1 min per 10 sec)
        """
        self.seed = seed
        self.speed_multiplier = speed_multiplier
        random.seed(seed)
        self.matches: List[ReplayMatch] = []
        self.current_minute: Dict[str, int] = {}
        self.match_states: Dict[str, Dict] = {}
        self.event_counters: Dict[str, int] = {}
        self.odds_counters: Dict[str, int] = {}
        
    def add_match(self, match: ReplayMatch):
        """Add a match to the replay."""
        self.matches.append(match)
        self.current_minute[match.fixture_id] = 0
        self.match_states[match.fixture_id] = {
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
        self.event_counters[match.fixture_id] = 0
        self.odds_counters[match.fixture_id] = 0
        
    def generate_replay_fixtures(self) -> List[Fixture]:
        """Generate fixture objects for all replay matches."""
        fixtures = []
        for match in self.matches:
            fixture = Fixture(
                fixture_id=match.fixture_id,
                provider_fixture_id=f"replay_{match.fixture_id}",
                provider="replay",
                competition_id=match.competition_id,
                provider_competition_id=f"replay_{match.competition_id}",
                competition_name=match.competition,
                season="2026",
                home_team_id=match.home_team_id,
                home_team_name=match.home_team,
                away_team_id=match.away_team_id,
                away_team_name=match.away_team,
                venue="Replay Stadium",
                referee="Replay Referee",
                scheduled_at=datetime.now(timezone.utc) - timedelta(minutes=5),
                status=MatchStatus.LIVE,
                match_minute=0,
                score_home=0,
                score_away=0,
            )
            fixtures.append(fixture)
        return fixtures
    
    def generate_replay_teams(self) -> List[Team]:
        """Generate team objects."""
        teams = []
        seen = set()
        for match in self.matches:
            for team_id, name in [(match.home_team_id, match.home_team), 
                                   (match.away_team_id, match.away_team)]:
                if team_id not in seen:
                    seen.add(team_id)
                    teams.append(Team(
                        team_id=team_id,
                        provider_team_id=f"replay_{team_id}",
                        provider="replay",
                        name=name,
                        short_name=name[:3].upper(),
                        country="Replay Land",
                    ))
        return teams
    
    def generate_replay_players(self) -> List[Player]:
        """Generate player objects for lineups."""
        players = []
        positions = ['GK', 'CB', 'CB', 'LB', 'RB', 'CM', 'CM', 'CAM', 'LW', 'RW', 'ST']
        seen_players = set()
        
        for match in self.matches:
            for team_id, team_name in [(match.home_team_id, match.home_team), 
                                        (match.away_team_id, match.away_team)]:
                for i, pos in enumerate(positions):
                    player_id = f"{team_id}_player_{i+1}"
                    if player_id in seen_players:
                        continue
                    seen_players.add(player_id)
                    players.append(Player(
                        player_id=player_id,
                        provider_player_id=f"replay_{player_id}",
                        provider="replay",
                        team_id=team_id,
                        name=f"{team_name} Player {i+1}",
                        firstname="Player",
                        lastname=f"{i+1}",
                        age=25 + (i % 10),
                        nationality="Replay",
                        height=180 + (i % 10),
                        weight=75 + (i % 5),
                        position=pos,
                    ))
                    # Bench players
                    for j in range(5):
                        bench_id = f"{team_id}_bench_{j+1}"
                        if bench_id in seen_players:
                            continue
                        seen_players.add(bench_id)
                        players.append(Player(
                            player_id=bench_id,
                            provider_player_id=f"replay_{bench_id}",
                            provider="replay",
                            team_id=team_id,
                            name=f"{team_name} Bench {j+1}",
                            firstname="Bench",
                            lastname=f"{j+1}",
                            age=23 + (j % 8),
                            nationality="Replay",
                            position=['GK', 'DF', 'MF', 'FW'][j % 4],
                        ))
        return players
    
    def generate_replay_lineups(self) -> List[Lineup]:
        """Generate lineup objects."""
        lineups = []
        positions = ['GK', 'CB', 'CB', 'LB', 'RB', 'CM', 'CM', 'CAM', 'LW', 'RW', 'ST']
        
        for match in self.matches:
            for team_id, team_name in [(match.home_team_id, match.home_team), 
                                        (match.away_team_id, match.away_team)]:
                players = []
                for i, pos in enumerate(positions):
                    player_id = f"{team_id}_player_{i+1}"
                    players.append(LineupPlayer(
                        player_id=player_id,
                        team_id=team_id,
                        position=pos,
                        grid_position=pos,
                        number=i+1,
                        is_starter=True,
                    ))
                for j in range(5):
                    bench_id = f"{team_id}_bench_{j+1}"
                    players.append(LineupPlayer(
                        player_id=bench_id,
                        team_id=team_id,
                        position=['GK', 'DF', 'MF', 'FW'][j % 4],
                        number=12+j,
                        is_starter=False,
                    ))
                
                lineups.append(Lineup(
                    lineup_id=str(uuid.uuid4()),
                    fixture_id=match.fixture_id,
                    team_id=team_id,
                    formation="4-3-3",
                    players=players,
                    coach_name=f"{team_name} Coach",
                    fetched_at=datetime.now(timezone.utc),
                ))
        return lineups
    
    def tick(self, fixture_id: str) -> Optional[int]:
        """Advance match by one minute. Returns new minute or None if finished."""
        if fixture_id not in self.current_minute:
            return None
            
        current = self.current_minute[fixture_id]
        match = next((m for m in self.matches if m.fixture_id == fixture_id), None)
        if not match:
            return None
            
        if current >= match.duration_minutes:
            return None
            
        self.current_minute[fixture_id] = current + 1
        return current + 1
    
    def get_fixture_status(self, fixture_id: str) -> MatchStatus:
        """Get current match status."""
        minute = self.current_minute.get(fixture_id, 0)
        match = next((m for m in self.matches if m.fixture_id == fixture_id), None)
        if not match:
            return MatchStatus.NOT_STARTED
            
        if minute == 0:
            return MatchStatus.LIVE
        elif minute >= 45 and minute < 46:
            return MatchStatus.HALFTIME
        elif minute >= match.duration_minutes:
            return MatchStatus.FINISHED
        else:
            return MatchStatus.LIVE
    
    def get_score(self, fixture_id: str) -> tuple:
        """Get current score."""
        state = self.match_states.get(fixture_id, {})
        return (state.get('score_home', 0), state.get('score_away', 0))
    
    def emit_events(self, fixture_id: str, minute: int) -> List[FixtureEvent]:
        """Emit events for the current minute."""
        match = next((m for m in self.matches if m.fixture_id == fixture_id), None)
        if not match or not match.events:
            return []
            
        events = []
        state = self.match_states[fixture_id]
        
        for event_config in match.events:
            if event_config.get('minute') == minute:
                event_type = FixtureEventType(event_config['type'])
                team_id = match.home_team_id if event_config['team'] == 'home' else match.away_team_id
                player_id = event_config.get('player_id')
                
                # Update state based on event
                if event_type == FixtureEventType.GOAL:
                    if event_config['team'] == 'home':
                        state['score_home'] += 1
                    else:
                        state['score_away'] += 1
                elif event_type == FixtureEventType.RED_CARD:
                    if event_config['team'] == 'home':
                        state['home_red_cards'] += 1
                    else:
                        state['away_red_cards'] += 1
                elif event_type == FixtureEventType.YELLOW_CARD:
                    if event_config['team'] == 'home':
                        state['home_yellow_cards'] += 1
                    else:
                        state['away_yellow_cards'] += 1
                
                self.event_counters[fixture_id] += 1
                event = FixtureEvent(
                    event_id=f"replay_{fixture_id}_evt_{self.event_counters[fixture_id]}",
                    provider_event_id=f"replay_evt_{self.event_counters[fixture_id]}",
                    provider="replay",
                    fixture_id=fixture_id,
                    minute=minute,
                    extra_minute=random.randint(0, 3) if minute >= 90 else None,
                    event_type=event_type,
                    team_id=team_id,
                    player_id=player_id,
                    assist_player_id=event_config.get('assist_player_id'),
                    detail=event_config.get('detail'),
                    comments=event_config.get('comments'),
                    provider_timestamp=datetime.now(timezone.utc),
                )
                events.append(event)
                state['events_emitted'].append(event)
        
        return events
    
    def emit_team_stats(self, fixture_id: str, minute: int) -> List[TeamStatSnapshot]:
        """Emit team statistics for the current minute."""
        match = next((m for m in self.matches if m.fixture_id == fixture_id), None)
        if not match:
            return []
            
        state = self.match_states[fixture_id]
        stats = []
        
        for team_id, is_home in [(match.home_team_id, True), (match.away_team_id, False)]:
            # Simulate stat progression
            base_shots = state.get(f'{"home" if is_home else "away"}_shots', 0)
            base_sot = state.get(f'{"home" if is_home else "away"}_shots_on_target', 0)
            base_corners = state.get(f'{"home" if is_home else "away"}_corners', 0)
            
            # Add random increments
            shot_inc = random.randint(0, 2) if random.random() < 0.3 else 0
            sot_inc = random.randint(0, 1) if shot_inc > 0 and random.random() < 0.4 else 0
            corner_inc = random.randint(0, 1) if random.random() < 0.1 else 0
            
            new_shots = base_shots + shot_inc
            new_sot = base_sot + sot_inc
            new_corners = base_corners + corner_inc
            
            state[f'{"home" if is_home else "away"}_shots'] = new_shots
            state[f'{"home" if is_home else "away"}_shots_on_target'] = new_sot
            state[f'{"home" if is_home else "away"}_corners'] = new_corners
            
            # Possession fluctuates
            if is_home:
                state['home_possession'] = max(30, min(70, state['home_possession'] + random.randint(-5, 5)))
                state['away_possession'] = 100 - state['home_possession']
            
            # xG estimation based on shots
            xg_per_shot = 0.08 + random.random() * 0.04
            xg = new_shots * xg_per_shot
            
            stat = TeamStatSnapshot(
                fixture_id=fixture_id,
                team_id=team_id,
                provider="replay",
                minute=minute,
                shots_total=new_shots,
                shots_on_target=new_sot,
                shots_off_target=new_shots - new_sot,
                shots_inside_box=int(new_shots * 0.6),
                shots_outside_box=int(new_shots * 0.4),
                corners=new_corners,
                possession=state['home_possession'] if is_home else state['away_possession'],
                attacks=new_shots + random.randint(5, 15),
                dangerous_attacks=new_shots + new_sot + random.randint(2, 8),
                passes_total=random.randint(300, 600),
                passes_accurate=random.randint(250, 500),
                pass_accuracy=random.uniform(75, 88),
                expected_goals=round(xg, 2),
                offsides=random.randint(0, 3),
                fouls=random.randint(5, 15),
                yellow_cards=state['home_yellow_cards'] if is_home else state['away_yellow_cards'],
                red_cards=state['home_red_cards'] if is_home else state['away_red_cards'],
                goalkeeper_saves=random.randint(0, 5),
                provider_timestamp=datetime.now(timezone.utc),
            )
            stats.append(stat)
            state['stats_emitted'].append(stat)
        
        return stats
    
    def emit_player_stats(self, fixture_id: str, minute: int) -> List[PlayerStatSnapshot]:
        """Emit player statistics for the current minute."""
        match = next((m for m in self.matches if m.fixture_id == fixture_id), None)
        if not match:
            return []
            
        state = self.match_states[fixture_id]
        stats = []
        
        for team_id, is_home in [(match.home_team_id, True), (match.away_team_id, False)]:
            # Only generate for a few key players to keep it manageable
            for i in range(11):  # 11 starters
                player_id = f"{team_id}_player_{i+1}"
                minutes_played = min(minute, 90)
                
                # Only some players get stats
                if random.random() > 0.3:
                    continue
                
                shots = random.randint(0, 3) if i in [8, 9, 10] else random.randint(0, 1)  # Forwards get more
                sot = random.randint(0, shots)
                goals = 1 if shots > 0 and random.random() < 0.15 else 0
                
                # Check if this player scored
                scored_events = [e for e in state['events_emitted'] 
                               if e.player_id == player_id and e.event_type == FixtureEventType.GOAL]
                if scored_events:
                    goals = len(scored_events)
                
                stat = PlayerStatSnapshot(
                    fixture_id=fixture_id,
                    player_id=player_id,
                    team_id=team_id,
                    provider="replay",
                    minute=minute,
                    minutes_played=minutes_played,
                    shots_total=shots,
                    shots_on_target=sot,
                    goals=goals,
                    assists=random.randint(0, 1) if random.random() < 0.1 else 0,
                    passes_total=random.randint(20, 80),
                    passes_accurate=random.randint(15, 70),
                    key_passes=random.randint(0, 3),
                    crosses_total=random.randint(0, 5),
                    crosses_accurate=random.randint(0, 3),
                    dribbles_attempted=random.randint(0, 5),
                    dribbles_successful=random.randint(0, 3),
                    duels_total=random.randint(5, 15),
                    duels_won=random.randint(2, 10),
                    interceptions=random.randint(0, 3),
                    tackles=random.randint(0, 4),
                    clearances=random.randint(0, 5),
                    blocks=random.randint(0, 2),
                    fouls_committed=random.randint(0, 3),
                    fouls_drawn=random.randint(0, 2),
                    offsides=random.randint(0, 2) if i in [8, 9, 10] else 0,
                    yellow_cards=1 if any(e.player_id == player_id and e.event_type == FixtureEventType.YELLOW_CARD 
                                         for e in state['events_emitted']) else 0,
                    red_cards=1 if any(e.player_id == player_id and e.event_type == FixtureEventType.RED_CARD 
                                      for e in state['events_emitted']) else 0,
                    expected_goals=round(shots * 0.1, 2),
                    expected_assists=round(random.random() * 0.2, 2),
                    provider_timestamp=datetime.now(timezone.utc),
                )
                stats.append(stat)
        
        return stats
    
    def emit_odds(self, fixture_id: str, minute: int) -> List[OddsSnapshot]:
        """Emit odds snapshots for the current minute."""
        match = next((m for m in self.matches if m.fixture_id == fixture_id), None)
        if not match:
            return []
            
        state = self.match_states[fixture_id]
        score_home, score_away = self.get_score(fixture_id)
        score_diff = score_home - score_away
        
        # Base odds (pre-match)
        base_home = 2.0
        base_draw = 3.4
        base_away = 3.8
        
        # Adjust for score and time
        time_factor = max(0.1, (90 - minute) / 90)
        
        if score_diff > 0:  # Home leading
            home_odds = base_home * (0.5 + 0.5 * time_factor)
            draw_odds = base_draw * (0.7 + 0.3 * time_factor)
            away_odds = base_away * (1.5 + 0.5 * time_factor)
        elif score_diff < 0:  # Away leading
            home_odds = base_home * (1.5 + 0.5 * time_factor)
            draw_odds = base_draw * (0.7 + 0.3 * time_factor)
            away_odds = base_away * (0.5 + 0.5 * time_factor)
        else:  # Level
            home_odds = base_home * (0.8 + 0.2 * time_factor)
            draw_odds = base_draw * (0.9 + 0.1 * time_factor)
            away_odds = base_away * (0.8 + 0.2 * time_factor)
        
        # Add some noise
        home_odds *= random.uniform(0.95, 1.05)
        draw_odds *= random.uniform(0.95, 1.05)
        away_odds *= random.uniform(0.95, 1.05)
        
        # Calculate fair odds
        qh, qd, qa = 1/home_odds, 1/draw_odds, 1/away_odds
        total = qh + qd + qa
        
        self.odds_counters[fixture_id] += 1
        odds = OddsSnapshot(
            odds_id=f"replay_{fixture_id}_odds_{self.odds_counters[fixture_id]}",
            fixture_id=fixture_id,
            provider="replay",
            bookmaker_id="replay_bookmaker",
            bookmaker_name="Replay Bookmaker",
            market_id="1X2",
            market_name="1X2",
            home_odds=round(home_odds, 2),
            draw_odds=round(draw_odds, 2),
            away_odds=round(away_odds, 2),
            home_fair=round(qh / total, 4),
            draw_fair=round(qd / total, 4),
            away_fair=round(qa / total, 4),
            is_suspended=False,
            provider_timestamp=datetime.now(timezone.utc),
        )
        
        return [odds]
    
    def run_replay(self, fixture_id: str, callback=None) -> Generator[Dict, None, None]:
        """Run full replay for a fixture, yielding data at each minute."""
        match = next((m for m in self.matches if m.fixture_id == fixture_id), None)
        if not match:
            return
        
        # Emit initial state
        yield {
            'type': 'initial',
            'fixtures': self.generate_replay_fixtures(),
            'teams': self.generate_replay_teams(),
            'players': self.generate_replay_players(),
            'lineups': self.generate_replay_lineups(),
        }
        
        for minute in range(1, match.duration_minutes + 1):
            self.tick(fixture_id)
            
            # Emit events
            events = self.emit_events(fixture_id, minute)
            
            # Emit stats
            team_stats = self.emit_team_stats(fixture_id, minute)
            player_stats = self.emit_player_stats(fixture_id, minute)
            
            # Emit odds
            odds = self.emit_odds(fixture_id, minute)
            
            # Current state
            status = self.get_fixture_status(fixture_id)
            score_home, score_away = self.get_score(fixture_id)
            
            data = {
                'type': 'update',
                'minute': minute,
                'fixture_id': fixture_id,
                'status': status.value,
                'score_home': score_home,
                'score_away': score_away,
                'events': events,
                'team_stats': team_stats,
                'player_stats': player_stats,
                'odds': odds,
            }
            
            yield data
            
            if callback:
                callback(data)
            
            # Simulate time passing
            time.sleep(1.0 / self.speed_multiplier)
        
        # Final state
        yield {
            'type': 'final',
            'fixture_id': fixture_id,
            'final_score': self.get_score(fixture_id),
        }


def create_demo_replay() -> ReplayEngine:
    """Create a demo replay with sample matches."""
    engine = ReplayEngine(seed=42, speed_multiplier=20.0)  # Fast demo
    
    # Match 1: Premier League style
    engine.add_match(ReplayMatch(
        fixture_id="replay_match_1",
        home_team="Arsenal",
        away_team="Liverpool",
        competition="Premier League",
        home_team_id="replay_team_arsenal",
        away_team_id="replay_team_liverpool",
        competition_id="replay_comp_epl",
        duration_minutes=90,
        events=[
            {'minute': 12, 'type': 'goal', 'team': 'home', 'detail': 'Goal', 'player_id': 'replay_team_arsenal_player_9'},
            {'minute': 23, 'type': 'yellow_card', 'team': 'away', 'detail': 'Yellow Card', 'player_id': 'replay_team_liverpool_player_4'},
            {'minute': 35, 'type': 'goal', 'team': 'away', 'detail': 'Goal', 'player_id': 'replay_team_liverpool_player_10'},
            {'minute': 55, 'type': 'goal', 'team': 'home', 'detail': 'Goal', 'player_id': 'replay_team_arsenal_player_10'},
            {'minute': 67, 'type': 'yellow_card', 'team': 'home', 'detail': 'Yellow Card', 'player_id': 'replay_team_arsenal_player_6'},
            {'minute': 78, 'type': 'substitution', 'team': 'home', 'detail': 'Substitution', 'player_id': 'replay_team_arsenal_player_10'},
            {'minute': 82, 'type': 'goal', 'team': 'away', 'detail': 'Goal', 'player_id': 'replay_team_liverpool_player_11'},
            {'minute': 89, 'type': 'yellow_card', 'team': 'away', 'detail': 'Yellow Card', 'player_id': 'replay_team_liverpool_player_5'},
        ],
        initial_home_xg=1.6,
        initial_away_xg=1.5,
    ))
    
    # Match 2: La Liga style
    engine.add_match(ReplayMatch(
        fixture_id="replay_match_2",
        home_team="Real Madrid",
        away_team="Barcelona",
        competition="La Liga",
        home_team_id="replay_team_real",
        away_team_id="replay_team_barca",
        competition_id="replay_comp_laliga",
        duration_minutes=90,
        events=[
            {'minute': 8, 'type': 'goal', 'team': 'home', 'detail': 'Goal', 'player_id': 'replay_team_real_player_9'},
            {'minute': 15, 'type': 'yellow_card', 'team': 'away', 'detail': 'Yellow Card', 'player_id': 'replay_team_barca_player_5'},
            {'minute': 42, 'type': 'goal', 'team': 'away', 'detail': 'Goal', 'player_id': 'replay_team_barca_player_11'},
            {'minute': 58, 'type': 'red_card', 'team': 'away', 'detail': 'Red Card', 'player_id': 'replay_team_barca_player_3'},
            {'minute': 72, 'type': 'goal', 'team': 'home', 'detail': 'Goal', 'player_id': 'replay_team_real_player_10'},
            {'minute': 85, 'type': 'substitution', 'team': 'home', 'detail': 'Substitution', 'player_id': 'replay_team_real_player_7'},
        ],
        initial_home_xg=1.7,
        initial_away_xg=1.6,
    ))
    
    # Match 3: Champions League
    engine.add_match(ReplayMatch(
        fixture_id="replay_match_3",
        home_team="Bayern Munich",
        away_team="PSG",
        competition="Champions League",
        home_team_id="replay_team_bayern",
        away_team_id="replay_team_psg",
        competition_id="replay_comp_ucl",
        duration_minutes=90,
        events=[
            {'minute': 20, 'type': 'goal', 'team': 'home', 'detail': 'Goal', 'player_id': 'replay_team_bayern_player_9'},
            {'minute': 38, 'type': 'goal', 'team': 'home', 'detail': 'Goal', 'player_id': 'replay_team_bayern_player_10'},
            {'minute': 52, 'type': 'yellow_card', 'team': 'away', 'detail': 'Yellow Card', 'player_id': 'replay_team_psg_player_6'},
            {'minute': 64, 'type': 'goal', 'team': 'away', 'detail': 'Goal', 'player_id': 'replay_team_psg_player_10'},
            {'minute': 76, 'type': 'substitution', 'team': 'home', 'detail': 'Substitution', 'player_id': 'replay_team_bayern_player_8'},
            {'minute': 88, 'type': 'goal', 'team': 'home', 'detail': 'Goal', 'player_id': 'replay_team_bayern_player_11'},
        ],
        initial_home_xg=1.8,
        initial_away_xg=1.4,
    ))
    
    # Add more matches to reach 20+
    teams_data = [
        ("Manchester City", "Chelsea", "Premier League", "replay_team_city", "replay_team_chelsea"),
        ("Inter Milan", "AC Milan", "Serie A", "replay_team_inter", "replay_team_milan"),
        ("Borussia Dortmund", "RB Leipzig", "Bundesliga", "replay_team_dortmund", "replay_team_leipzig"),
        ("Ajax", "PSV", "Eredivisie", "replay_team_ajax", "replay_team_psv"),
        ("Porto", "Benfica", "Primeira Liga", "replay_team_porto", "replay_team_benfica"),
        ("Atletico Madrid", "Sevilla", "La Liga", "replay_team_atletico", "replay_team_sevilla"),
        ("Juventus", "Napoli", "Serie A", "replay_team_juve", "replay_team_napoli"),
        ("Leverkusen", "Stuttgart", "Bundesliga", "replay_team_leverkusen", "replay_team_stuttgart"),
        ("Lyon", "Marseille", "Ligue 1", "replay_team_lyon", "replay_team_marseille"),
        ("Celtic", "Rangers", "Scottish Premiership", "replay_team_celtic", "replay_team_rangers"),
        ("Fenerbahce", "Galatasaray", "Süper Lig", "replay_team_fener", "replay_team_gala"),
        ("Boca Juniors", "River Plate", "Primera División", "replay_team_boca", "replay_team_river"),
        ("Flamengo", "Palmeiras", "Brasileirão", "replay_team_flamengo", "replay_team_palmeiras"),
        ("Al Hilal", "Al Nassr", "Saudi Pro League", "replay_team_hilal", "replay_team_nassr"),
        ("Sydney FC", "Melbourne Victory", "A-League", "replay_team_sydney", "replay_team_melbourne"),
        ("Club América", "Chivas", "Liga MX", "replay_team_america", "replay_team_chivas"),
        ("TP Mazembe", "AS Vita Club", "CAF Champions League", "replay_team_mazembe", "replay_team_vita"),
    ]
    
    comps = {
        "Premier League": "replay_comp_epl",
        "La Liga": "replay_comp_laliga",
        "Serie A": "replay_comp_seriea",
        "Bundesliga": "replay_comp_bundesliga",
        "Ligue 1": "replay_comp_ligue1",
        "Eredivisie": "replay_comp_eredivisie",
        "Primeira Liga": "replay_comp_primeira",
        "Scottish Premiership": "replay_comp_scottish",
        "Süper Lig": "replay_comp_superlig",
        "Primera División": "replay_comp_argentina",
        "Brasileirão": "replay_comp_brasil",
        "Saudi Pro League": "replay_comp_saudi",
        "A-League": "replay_comp_aleague",
        "Liga MX": "replay_comp_ligamx",
        "CAF Champions League": "replay_comp_caf",
    }
    
    for i, (home, away, comp, home_id, away_id) in enumerate(teams_data):
        # Generate random events
        events = []
        num_events = random.randint(3, 8)
        for _ in range(num_events):
            minute = random.randint(1, 90)
            event_type = random.choice(['goal', 'yellow_card', 'red_card', 'substitution'])
            team = random.choice(['home', 'away'])
            player_num = random.randint(1, 11)
            player_id = f"{home_id if team == 'home' else away_id}_player_{player_num}"
            
            events.append({
                'minute': minute,
                'type': event_type,
                'team': team,
                'detail': event_type.replace('_', ' ').title(),
                'player_id': player_id,
            })
        
        events.sort(key=lambda x: x['minute'])
        
        engine.add_match(ReplayMatch(
            fixture_id=f"replay_match_{i+4}",
            home_team=home,
            away_team=away,
            competition=comp,
            home_team_id=home_id,
            away_team_id=away_id,
            competition_id=comps.get(comp, "replay_comp_other"),
            duration_minutes=90,
            events=events,
            initial_home_xg=random.uniform(1.2, 2.0),
            initial_away_xg=random.uniform(1.0, 1.8),
        ))
    
    return engine


if __name__ == "__main__":
    # Test the replay engine
    engine = create_demo_replay()
    print(f"Created {len(engine.matches)} replay matches")
    
    # Print fixtures
    fixtures = engine.generate_replay_fixtures()
    for f in fixtures[:5]:
        print(f"  {f.home_team_name} vs {f.away_team_name} ({f.competition_name})")
    
    print("...")
    print(f"Total: {len(fixtures)} matches")