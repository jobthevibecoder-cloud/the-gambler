# Data ingestion service
import asyncio
import uuid
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any
from app.config import get_settings
from app.providers.factory import get_football_provider, get_odds_provider
from app.storage.database import get_db_session
from app.storage.models import (
    Fixture, Team, Player, Lineup, LineupPlayer, FixtureEvent, 
    TeamStatSnapshot, PlayerStatSnapshot, OddsSnapshot,
    ProviderHealth, MatchStatusEnum, FixtureEventTypeEnum
)
from app.normalization.schemas import (
    Fixture as SchemaFixture, Team as SchemaTeam, Player as SchemaPlayer,
    Lineup as SchemaLineup, FixtureEvent as SchemaFixtureEvent,
    TeamStatSnapshot as SchemaTeamStatSnapshot,
    PlayerStatSnapshot as SchemaPlayerStatSnapshot,
    OddsSnapshot as SchemaOddsSnapshot,
)


class IngestionService:
    """Service for ingesting live data from providers."""

    def __init__(self):
        self.settings = get_settings()
        self.football_provider = get_football_provider()
        self.odds_provider = get_odds_provider()
        self._running = False
        self._task: Optional[asyncio.Task] = None

    async def start(self):
        """Start the ingestion loop."""
        self._running = True
        self._task = asyncio.create_task(self._ingestion_loop())
        print("Ingestion service started")

    async def stop(self):
        """Stop the ingestion loop."""
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        print("Ingestion service stopped")

    async def _ingestion_loop(self):
        """Main ingestion loop."""
        while self._running:
            try:
                await self.ingest_live_data()
            except Exception as e:
                print(f"Ingestion error: {e}")
            
            # Wait before next cycle
            await asyncio.sleep(15)  # 15 second cycle

    async def ingest_live_data(self):
        """Ingest live fixtures, events, stats, and odds."""
        # 1. Get live fixtures
        live_fixtures = await self.football_provider.get_live_fixtures()
        
        if not live_fixtures:
            return

        # Limit to 20 concurrent matches
        live_fixtures = live_fixtures[:20]
        fixture_ids = [f.fixture_id for f in live_fixtures]

        # 2. Upsert fixtures and related data
        with get_db_session() as session:
            for fixture in live_fixtures:
                await self._upsert_fixture(session, fixture)
                await self._upsert_teams(session, fixture)
            
            session.commit()

        # 3. Fetch and store events, stats for each fixture
        for fixture in live_fixtures:
            try:
                await self._ingest_fixture_data(fixture.fixture_id)
            except Exception as e:
                print(f"Error ingesting data for {fixture.fixture_id}: {e}")

        # 4. Fetch and store odds (pre-match for free tier)
        await self._ingest_odds(fixture_ids)

    async def _upsert_fixture(self, session, fixture: SchemaFixture):
        """Upsert fixture to database."""
        db_fixture = session.query(Fixture).filter(
            Fixture.fixture_id == fixture.fixture_id
        ).first()

        if db_fixture:
            # Update existing
            db_fixture.status = fixture.status
            db_fixture.match_minute = fixture.match_minute
            db_fixture.score_home = fixture.score_home
            db_fixture.score_away = fixture.score_away
            db_fixture.score_halftime_home = fixture.score_halftime_home
            db_fixture.score_halftime_away = fixture.score_halftime_away
            db_fixture.updated_at = datetime.now(timezone.utc)
        else:
            # Create new
            db_fixture = Fixture(
                fixture_id=fixture.fixture_id,
                provider_fixture_id=fixture.provider_fixture_id,
                provider=fixture.provider,
                competition_id=fixture.competition_id,
                home_team_id=fixture.home_team_id,
                away_team_id=fixture.away_team_id,
                venue=fixture.venue,
                referee=fixture.referee,
                scheduled_at=fixture.scheduled_at,
                status=fixture.status,
                match_minute=fixture.match_minute,
                score_home=fixture.score_home,
                score_away=fixture.score_away,
                score_halftime_home=fixture.score_halftime_home,
                score_halftime_away=fixture.score_halftime_away,
            )
            session.add(db_fixture)

    async def _upsert_teams(self, session, fixture: SchemaFixture):
        """Upsert teams to database."""
        for team_id, team_name in [
            (fixture.home_team_id, fixture.home_team_name),
            (fixture.away_team_id, fixture.away_team_name),
        ]:
            db_team = session.query(Team).filter(Team.team_id == team_id).first()
            if not db_team:
                db_team = Team(
                    team_id=team_id,
                    provider_team_id=team_id.replace("api_football_", ""),
                    provider=fixture.provider,
                    name=team_name,
                )
                session.add(db_team)

    async def _ingest_fixture_data(self, fixture_id: str):
        """Ingest events, stats, lineups for a fixture."""
        with get_db_session() as session:
            # Events
            events = await self.football_provider.get_fixture_events(fixture_id)
            for event in events:
                await self._upsert_event(session, event)
            
            # Team stats
            team_stats = await self.football_provider.get_team_stats(fixture_id)
            for stat in team_stats:
                await self._upsert_team_stat(session, stat)
            
            # Player stats
            player_stats = await self.football_provider.get_player_stats(fixture_id)
            for stat in player_stats:
                await self._upsert_player_stat(session, stat)
            
            # Lineup
            lineup = await self.football_provider.get_lineup(fixture_id)
            if lineup:
                await self._upsert_lineup(session, lineup)
            
            session.commit()

    async def _upsert_event(self, session, event: SchemaFixtureEvent):
        """Upsert fixture event."""
        db_event = session.query(FixtureEvent).filter(
            FixtureEvent.event_id == event.event_id
        ).first()

        if not db_event:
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

    async def _upsert_team_stat(self, session, stat: SchemaTeamStatSnapshot):
        """Upsert team stat snapshot."""
        # Use composite key: fixture_id + team_id + minute + provider
        db_stat = session.query(TeamStatSnapshot).filter(
            TeamStatSnapshot.fixture_id == stat.fixture_id,
            TeamStatSnapshot.team_id == stat.team_id,
            TeamStatSnapshot.minute == stat.minute,
            TeamStatSnapshot.provider == stat.provider,
        ).first()

        if db_stat:
            # Update
            for key, value in stat.model_dump().items():
                if key not in ('fixture_id', 'team_id', 'minute', 'provider'):
                    setattr(db_stat, key, value)
            db_stat.ingested_at = datetime.now(timezone.utc)
        else:
            db_stat = TeamStatSnapshot(
                id=str(uuid.uuid4()),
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

    async def _upsert_player_stat(self, session, stat: SchemaPlayerStatSnapshot):
        """Upsert player stat snapshot."""
        db_stat = session.query(PlayerStatSnapshot).filter(
            PlayerStatSnapshot.fixture_id == stat.fixture_id,
            PlayerStatSnapshot.player_id == stat.player_id,
            PlayerStatSnapshot.minute == stat.minute,
            PlayerStatSnapshot.provider == stat.provider,
        ).first()

        if db_stat:
            for key, value in stat.model_dump().items():
                if key not in ('fixture_id', 'player_id', 'team_id', 'minute', 'provider'):
                    setattr(db_stat, key, value)
            db_stat.ingested_at = datetime.now(timezone.utc)
        else:
            db_stat = PlayerStatSnapshot(
                id=str(uuid.uuid4()),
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

    async def _upsert_lineup(self, session, lineup: SchemaLineup):
        """Upsert lineup."""
        # Check if lineup exists for this fixture + team
        db_lineup = session.query(Lineup).filter(
            Lineup.fixture_id == lineup.fixture_id,
            Lineup.team_id == lineup.team_id,
        ).first()

        if not db_lineup:
            db_lineup = Lineup(
                lineup_id=str(uuid.uuid4()),
                fixture_id=lineup.fixture_id,
                team_id=lineup.team_id,
                formation=lineup.formation,
                coach_name=lineup.coach_name,
                fetched_at=lineup.fetched_at,
            )
            session.add(db_lineup)
            session.flush()

            # Add players
            for player in lineup.players:
                db_player = LineupPlayer(
                    id=str(uuid.uuid4()),
                    lineup_id=db_lineup.lineup_id,
                    player_id=player.player_id,
                    team_id=player.team_id,
                    position=player.position,
                    grid_position=player.grid_position,
                    number=player.number,
                    is_starter=player.is_starter,
                    is_captain=player.is_captain,
                )
                session.add(db_player)

    async def _ingest_odds(self, fixture_ids: List[str]):
        """Ingest odds for fixtures (pre-match for free tier)."""
        # Try pre-match odds first (free tier), fallback to live odds
        odds_snapshots = []
        if hasattr(self.odds_provider, 'get_pre_match_odds'):
            odds_snapshots = await self.odds_provider.get_pre_match_odds(fixture_ids)
        else:
            odds_snapshots = await self.odds_provider.get_live_odds(fixture_ids)
        
        with get_db_session() as session:
            for odds in odds_snapshots:
                await self._upsert_odds(session, odds)
            session.commit()

    async def _upsert_odds(self, session, odds: SchemaOddsSnapshot):
        """Upsert odds snapshot."""
        db_odds = session.query(OddsSnapshot).filter(
            OddsSnapshot.odds_id == odds.odds_id
        ).first()

        if not db_odds:
            db_odds = OddsSnapshot(
                odds_id=odds.odds_id,
                fixture_id=odds.fixture_id,
                provider=odds.provider,
                bookmaker_id=odds.bookmaker_id,
                bookmaker_name=odds.bookmaker_name,
                market_id=odds.market_id,
                market_name=odds.market_name,
                home_odds=odds.home_odds,
                draw_odds=odds.draw_odds,
                away_odds=odds.away_odds,
                home_fair=odds.home_fair,
                draw_fair=odds.draw_fair,
                away_fair=odds.away_fair,
                is_suspended=odds.is_suspended,
                provider_timestamp=odds.provider_timestamp,
            )
            session.add(db_odds)

    async def update_provider_health(self, provider: str, endpoint: str, status: str, error: str = None):
        """Update provider health status."""
        with get_db_session() as session:
            health = ProviderHealth(
                id=str(uuid.uuid4()),
                provider=provider,
                endpoint=endpoint,
                status=status,
                last_success=datetime.now(timezone.utc) if status == "healthy" else None,
                last_error=error,
                checked_at=datetime.now(timezone.utc),
            )
            session.add(health)
            session.commit()


# Global ingestion service instance
_ingestion_service: Optional[IngestionService] = None


def get_ingestion_service() -> IngestionService:
    global _ingestion_service
    if _ingestion_service is None:
        _ingestion_service = IngestionService()
    return _ingestion_service