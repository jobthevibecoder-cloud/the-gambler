#!/usr/bin/env python3
"""
Script to run replay engine and populate database with replay data.
This bridges the replay engine (which generates data on-the-fly) 
with the database (which the prediction service reads from).
"""
import asyncio
import sys
import os
import uuid

# Add backend to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'backend'))

from app.replay.engine import create_demo_replay
from app.storage.database import get_db_session
from app.storage.models import (
    Fixture, Team, Player, Lineup, LineupPlayer, 
    FixtureEvent, TeamStatSnapshot, PlayerStatSnapshot, OddsSnapshot
)
from app.normalization.schemas import MatchStatus


async def populate_replay_data():
    """Run replay engine and save all data to database."""
    engine = create_demo_replay()
    
    # Drop and recreate database
    from app.storage.database import drop_db, init_db
    drop_db()
    init_db()
    print("Database reset")
    
    with get_db_session() as session:
        # 1. Save fixtures
        fixtures = engine.generate_replay_fixtures()
        # Collect unique competitions from fixtures
        competitions = {}
        for fx in fixtures:
            if fx.competition_id not in competitions:
                competitions[fx.competition_id] = {
                    'competition_id': fx.competition_id,
                    'provider_competition_id': fx.provider_competition_id,
                    'provider': fx.provider,
                    'name': fx.competition_name,
                    'country': None,
                    'logo_url': None,
                    'season': fx.season,
                }
        
        # Save competitions
        for comp_data in competitions.values():
            from app.storage.models import Competition
            db_comp = Competition(**comp_data)
            session.add(db_comp)
        print(f"Saved {len(competitions)} competitions")
        
        # Save fixtures
        for fx in fixtures:
            db_fixture = Fixture(
                fixture_id=fx.fixture_id,
                provider_fixture_id=fx.provider_fixture_id,
                provider=fx.provider,
                competition_id=fx.competition_id,
                home_team_id=fx.home_team_id,
                away_team_id=fx.away_team_id,
                venue=fx.venue,
                referee=fx.referee,
                scheduled_at=fx.scheduled_at,
                status=fx.status,
                match_minute=fx.match_minute,
                score_home=fx.score_home,
                score_away=fx.score_away,
            )
            session.add(db_fixture)
        print(f"Saved {len(fixtures)} fixtures")
        
        # 2. Save teams
        teams = engine.generate_replay_teams()
        for team in teams:
            db_team = Team(
                team_id=team.team_id,
                provider_team_id=team.provider_team_id,
                provider=team.provider,
                name=team.name,
                short_name=team.short_name,
                country=team.country,
            )
            session.add(db_team)
        print(f"Saved {len(teams)} teams")
        
        # 3. Save players
        players = engine.generate_replay_players()
        for player in players:
            db_player = Player(
                player_id=player.player_id,
                provider_player_id=player.provider_player_id,
                provider=player.provider,
                team_id=player.team_id,
                name=player.name,
                firstname=player.firstname,
                lastname=player.lastname,
                age=player.age,
                nationality=player.nationality,
                height=player.height,
                weight=player.weight,
                position=player.position,
            )
            session.add(db_player)
        print(f"Saved {len(players)} players")
        
        session.commit()
        print(f"Saved {len(fixtures)} fixtures, {len(competitions)} competitions, {len(teams)} teams, {len(players)} players")
        
        # 4. Save lineups (in separate transaction after teams committed)
        lineups = engine.generate_replay_lineups()
        with get_db_session() as session:
            for lineup in lineups:
                db_lineup = Lineup(
                    lineup_id=lineup.lineup_id,
                    fixture_id=lineup.fixture_id,
                    team_id=lineup.team_id,
                    formation=lineup.formation,
                    coach_name=lineup.coach_name,
                    fetched_at=lineup.fetched_at,
                )
                session.add(db_lineup)
                session.flush()
                
                for lp in lineup.players:
                    db_lp = LineupPlayer(
                        lineup_id=lineup.lineup_id,
                        player_id=lp.player_id,
                        team_id=lp.team_id,
                        position=lp.position,
                        grid_position=lp.grid_position,
                        number=lp.number,
                        is_starter=lp.is_starter,
                        is_captain=lp.is_captain,
                    )
                    session.add(db_lp)
            session.commit()
        print(f"Saved {len(lineups)} lineups")
    
    # 5. Run replay for each match and save events, stats, odds
    for match in engine.matches:
        print(f"\nRunning replay for {match.fixture_id}...")
        
        # Reset match state
        engine.current_minute[match.fixture_id] = 0
        engine.match_states[match.fixture_id] = {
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
        engine.event_counters[match.fixture_id] = 0
        engine.odds_counters[match.fixture_id] = 0
        
        for minute in range(1, match.duration_minutes + 1):
            engine.tick(match.fixture_id)
            
            # Emit and save events
            events = engine.emit_events(match.fixture_id, minute)
            with get_db_session() as session:
                for event in events:
                    db_event = FixtureEvent(
                        event_id=event.event_id,
                        provider_event_id=event.provider_event_id,
                        provider=event.provider,
                        fixture_id=event.fixture_id,
                        minute=event.minute,
                        extra_minute=event.extra_minute,
                        event_type=event.event_type,
                        team_id=event.team_id,
                        player_id=event.player_id,
                        assist_player_id=event.assist_player_id,
                        detail=event.detail,
                        comments=event.comments,
                        provider_timestamp=event.provider_timestamp,
                    )
                    session.add(db_event)
                
                # Emit and save team stats
                team_stats = engine.emit_team_stats(match.fixture_id, minute)
                for stat in team_stats:
                    db_stat = TeamStatSnapshot(
                        fixture_id=stat.fixture_id,
                        team_id=stat.team_id,
                        provider=stat.provider,
                        minute=stat.minute,
                        shots_total=stat.shots_total,
                        shots_on_target=stat.shots_on_target,
                        shots_off_target=stat.shots_off_target,
                        shots_inside_box=stat.shots_inside_box,
                        shots_outside_box=stat.shots_outside_box,
                        corners=stat.corners,
                        possession=stat.possession,
                        attacks=stat.attacks,
                        dangerous_attacks=stat.dangerous_attacks,
                        passes_total=stat.passes_total,
                        passes_accurate=stat.passes_accurate,
                        pass_accuracy=stat.pass_accuracy,
                        expected_goals=stat.expected_goals,
                        offsides=stat.offsides,
                        fouls=stat.fouls,
                        yellow_cards=stat.yellow_cards,
                        red_cards=stat.red_cards,
                        goalkeeper_saves=stat.goalkeeper_saves,
                        provider_timestamp=stat.provider_timestamp,
                    )
                    session.add(db_stat)
                
                # Emit and save player stats
                player_stats = engine.emit_player_stats(match.fixture_id, minute)
                for stat in player_stats:
                    db_stat = PlayerStatSnapshot(
                        fixture_id=stat.fixture_id,
                        player_id=stat.player_id,
                        team_id=stat.team_id,
                        provider=stat.provider,
                        minute=stat.minute,
                        minutes_played=stat.minutes_played,
                        shots_total=stat.shots_total,
                        shots_on_target=stat.shots_on_target,
                        goals=stat.goals,
                        assists=stat.assists,
                        passes_total=stat.passes_total,
                        passes_accurate=stat.passes_accurate,
                        key_passes=stat.key_passes,
                        crosses_total=stat.crosses_total,
                        crosses_accurate=stat.crosses_accurate,
                        dribbles_attempted=stat.dribbles_attempted,
                        dribbles_successful=stat.dribbles_successful,
                        duels_total=stat.duels_total,
                        duels_won=stat.duels_won,
                        interceptions=stat.interceptions,
                        tackles=stat.tackles,
                        clearances=stat.clearances,
                        blocks=stat.blocks,
                        fouls_committed=stat.fouls_committed,
                        fouls_drawn=stat.fouls_drawn,
                        offsides=stat.offsides,
                        yellow_cards=stat.yellow_cards,
                        red_cards=stat.red_cards,
                        expected_goals=stat.expected_goals,
                        expected_assists=stat.expected_assists,
                        provider_timestamp=stat.provider_timestamp,
                    )
                    session.add(db_stat)
                
                # Emit and save odds
                odds = engine.emit_odds(match.fixture_id, minute)
                for o in odds:
                    db_odds = OddsSnapshot(
                        odds_id=o.odds_id,
                        fixture_id=o.fixture_id,
                        provider=o.provider,
                        bookmaker_id=o.bookmaker_id,
                        bookmaker_name=o.bookmaker_name,
                        market_id=o.market_id,
                        market_name=o.market_name,
                        home_odds=o.home_odds,
                        draw_odds=o.draw_odds,
                        away_odds=o.away_odds,
                        home_fair=o.home_fair,
                        draw_fair=o.draw_fair,
                        away_fair=o.away_fair,
                        is_suspended=o.is_suspended,
                        provider_timestamp=o.provider_timestamp,
                    )
                    session.add(db_odds)
                
                session.commit()
            
            # Update fixture status and score in database
            with get_db_session() as session:
                status = engine.get_fixture_status(match.fixture_id)
                score_home, score_away = engine.get_score(match.fixture_id)
                
                db_fixture = session.query(Fixture).filter(
                    Fixture.fixture_id == match.fixture_id
                ).first()
                if db_fixture:
                    db_fixture.status = status
                    db_fixture.match_minute = minute
                    db_fixture.score_home = score_home
                    db_fixture.score_away = score_away
                    session.commit()
        
        print(f"  Completed {match.duration_minutes} minutes for {match.fixture_id}")
    
    print("\nAll replay data populated!")


if __name__ == "__main__":
    asyncio.run(populate_replay_data())