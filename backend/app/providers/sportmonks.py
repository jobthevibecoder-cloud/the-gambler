# Sportmonks Football provider adapter
# Docs: https://www.sportmonks.com/football-api/how-football-api-works/
# Authentication: Bearer token in Authorization header
# Rate limit: varies by plan

from typing import List, Optional
from datetime import datetime, timezone
import httpx
from app.providers.base import FootballDataProvider
from app.normalization.schemas import (
    Fixture, Team, Player, Lineup, FixtureEvent, 
    TeamStatSnapshot, PlayerStatSnapshot, MatchStatus
)
from app.config import get_settings
import logging

logger = logging.getLogger(__name__)


class SportmonksProvider(FootballDataProvider):
    """Adapter for Sportmonks Football API."""

    BASE_URL = "https://api.sportmonks.com/v3/football"

    def __init__(self):
        self.settings = get_settings()
        self.api_token = self.settings.sportmonks_token
        if not self.api_token:
            raise ValueError("SPORTMONKS_TOKEN not configured")
        
        self.client = httpx.AsyncClient(
            base_url=self.BASE_URL,
            timeout=30.0,
            # Sportmonks accepts token as query parameter, not Authorization header
        )

    @property
    def provider_name(self) -> str:
        return "sportmonks"

    async def _get(self, endpoint: str, params: dict = None) -> dict:
        """Make authenticated GET request."""
        if not self.api_token:
            raise ValueError("SPORTMONKS_TOKEN not configured")
        url = f"{self.BASE_URL}/{endpoint.lstrip('/')}"
        # Sportmonks uses api_token query parameter
        if params is None:
            params = {}
        params["api_token"] = self.api_token
        resp = await self.client.get(url, params=params)
        resp.raise_for_status()
        data = resp.json()
        # Sportmonks wraps response in {data: ..., subscription: ..., rate_limit: ..., timezone: ...}
        # Read only the data key
        return data.get("data", data)

    async def get_live_fixtures(self) -> List[Fixture]:
        """Get currently live fixtures."""
        try:
            # Sportmonks livescore endpoint
            data = await self._get("livescores", {"include": "participants;scores;venue;league"})
            live_fixtures = []
            
            for item in data:
                fixture = self._map_fixture(item)
                if fixture and fixture.status == MatchStatus.LIVE:
                    live_fixtures.append(fixture)
            
            return live_fixtures
        except Exception as e:
            logger.error(f"get_live_fixtures failed: {e}")
            return []

    async def get_fixture_details(self, fixture_id: str) -> Optional[Fixture]:
        """Get detailed fixture information."""
        try:
            data = await self._get(f"fixtures/{fixture_id}", {
                "include": "participants;scores;venue;league;events;lineups;statistics"
            })
            if data:
                return self._map_fixture(data)
            return None
        except Exception as e:
            logger.error(f"get_fixture_details failed for {fixture_id}: {e}")
            return None

    async def get_fixture_events(self, fixture_id: str) -> List[FixtureEvent]:
        """Get events for a fixture (goals, cards, subs)."""
        try:
            data = await self._get(f"fixtures/{fixture_id}", {"include": "events"})
            events = []
            
            for event in data.get("events", []):
                # event.type is a dict with code
                type_code = event.get("type", {}).get("code", "")
                
                events.append(FixtureEvent(
                    event_id=f"{fixture_id}:{event.get('id', len(events))}",
                    fixture_id=fixture_id,
                    minute=event.get("minute", 0),
                    event_type=type_code.lower(),
                    team_id=str(event.get("team_id", "")),
                    player_id=str(event.get("player_id", "")) if event.get("player_id") else None,
                    player_name=event.get("player_name"),
                    description=event.get("info", ""),
                    created_at=datetime.now(timezone.utc)
                ))
            return events
        except Exception as e:
            logger.error(f"get_fixture_events failed for {fixture_id}: {e}")
            return []

    async def get_team_stats(self, fixture_id: str) -> List[TeamStatSnapshot]:
        """Get team statistics for a fixture."""
        try:
            data = await self._get(f"fixtures/{fixture_id}", {"include": "statistics"})
            stats = []
            
            for entry in data.get("statistics", []):
                # Normalize: statistic_type on season, type on team/player
                stat_type = entry.get("statistic_type") or entry.get("type", {})
                code = stat_type.get("code", "") if isinstance(stat_type, dict) else ""
                
                # Map codes to our schema
                stat = TeamStatSnapshot(
                    stat_id=f"{fixture_id}:{entry.get('id', '')}",
                    fixture_id=fixture_id,
                    team_id=str(entry.get("team_id", "")),
                    minute=entry.get("minute", 0),
                    period=entry.get("period", ""),
                    shots=self._get_stat_by_code(entry, "shots"),
                    shots_on_target=self._get_stat_by_code(entry, "shots_on_target"),
                    corners=self._get_stat_by_code(entry, "corners"),
                    possession=self._get_stat_by_code(entry, "possession"),
                    passes=self._get_stat_by_code(entry, "passes"),
                    pass_accuracy=self._get_stat_by_code(entry, "pass_accuracy"),
                    fouls=self._get_stat_by_code(entry, "fouls"),
                    yellow_cards=self._get_stat_by_code(entry, "yellow_cards"),
                    red_cards=self._get_stat_by_code(entry, "red_cards"),
                    offsides=self._get_stat_by_code(entry, "offsides"),
                    saves=self._get_stat_by_code(entry, "saves"),
                    xg=self._get_stat_by_code(entry, "xg"),
                    created_at=datetime.now(timezone.utc)
                )
                stats.append(stat)
            
            return stats
        except Exception as e:
            logger.error(f"get_team_stats failed for {fixture_id}: {e}")
            return []

    def _get_stat_by_code(self, entry: dict, code: str) -> Optional[float]:
        """Extract stat value by code from Sportmonks entry."""
        # Sportmonks provides statistics as a list of objects with type.code
        for stat in entry.get("statistics", []):
            stat_type = stat.get("type", {})
            if stat_type.get("code") == code:
                value = stat.get("value")
                if value is not None:
                    return float(value)
        return None

    async def get_player_stats(self, fixture_id: str) -> List[PlayerStatSnapshot]:
        """Get player statistics for a fixture."""
        try:
            data = await self._get(f"fixtures/{fixture_id}", {"include": "player_statistics"})
            stats = []
            
            for entry in data.get("player_statistics", []):
                # Normalize type.code
                stat_type = entry.get("type", {})
                code = stat_type.get("code", "") if isinstance(stat_type, dict) else ""
                
                stat = PlayerStatSnapshot(
                    stat_id=f"{fixture_id}:{entry.get('id', '')}",
                    fixture_id=fixture_id,
                    player_id=str(entry.get("player_id", "")),
                    team_id=str(entry.get("team_id", "")),
                    minute=entry.get("minute", 0),
                    period=entry.get("period", ""),
                    shots=self._get_player_stat_by_code(entry, "shots"),
                    shots_on_target=self._get_player_stat_by_code(entry, "shots_on_target"),
                    goals=self._get_player_stat_by_code(entry, "goals"),
                    assists=self._get_player_stat_by_code(entry, "assists"),
                    passes=self._get_player_stat_by_code(entry, "passes"),
                    pass_accuracy=self._get_player_stat_by_code(entry, "pass_accuracy"),
                    dribbles=self._get_player_stat_by_code(entry, "dribbles"),
                    tackles=self._get_player_stat_by_code(entry, "tackles"),
                    interceptions=self._get_player_stat_by_code(entry, "interceptions"),
                    fouls=self._get_player_stat_by_code(entry, "fouls"),
                    yellow_cards=self._get_player_stat_by_code(entry, "yellow_cards"),
                    red_cards=self._get_player_stat_by_code(entry, "red_cards"),
                    xg=self._get_player_stat_by_code(entry, "xg"),
                    created_at=datetime.now(timezone.utc)
                )
                stats.append(stat)
            
            return stats
        except Exception as e:
            logger.error(f"get_player_stats failed for {fixture_id}: {e}")
            return []

    def _get_player_stat_by_code(self, entry: dict, code: str) -> Optional[float]:
        for stat in entry.get("statistics", []):
            stat_type = stat.get("type", {})
            if stat_type.get("code") == code:
                value = stat.get("value")
                if value is not None:
                    return float(value)
        return None

    async def get_lineup(self, fixture_id: str) -> Optional[Lineup]:
        """Get lineup for a fixture."""
        try:
            data = await self._get(f"fixtures/{fixture_id}", {"include": "lineups"})
            
            lineups = []
            for lineup_entry in data.get("lineups", []):
                team_id = str(lineup_entry.get("team_id", ""))
                for player in lineup_entry.get("players", []):
                    lineups.append(Lineup(
                        lineup_id=f"{fixture_id}:{player.get('player_id', '')}",
                        fixture_id=fixture_id,
                        team_id=team_id,
                        player_id=str(player.get("player_id", "")),
                        position=player.get("position"),
                        number=player.get("jersey_number"),
                        is_starter=player.get("formation_place", 0) <= 11,
                        is_captain=player.get("captain", False)
                    ))
            
            if not lineups:
                return None
                
            return Lineup(
                lineup_id=f"{fixture_id}:combined",
                fixture_id=fixture_id,
                team_id="",  # Combined
                formation="",
                players=lineups
            )
        except Exception as e:
            logger.error(f"get_lineup failed for {fixture_id}: {e}")
            return None

    async def search_teams(self, query: str) -> List[Team]:
        """Search teams by name."""
        try:
            data = await self._get("teams", {"search": query})
            teams = []
            for item in data:
                teams.append(Team(
                    team_id=str(item.get("id")),
                    provider_team_id=str(item.get("id")),
                    provider=self.provider_name,
                    name=item.get("name", ""),
                    short_name=item.get("short_code", ""),
                    country=item.get("country", {}).get("name") if item.get("country") else None,
                    logo_url=item.get("image_path"),
                ))
            return teams
        except Exception as e:
            logger.error(f"search_teams failed: {e}")
            return []

    async def get_competitions(self) -> List[str]:
        """Get available competition IDs."""
        try:
            data = await self._get("leagues")
            return [str(league.get("id")) for league in data]
        except Exception as e:
            logger.error(f"get_competitions failed: {e}")
            return []

    def _map_fixture(self, item: dict) -> Optional[Fixture]:
        """Map Sportmonks fixture to canonical Fixture."""
        try:
            fixture_id = str(item.get("id"))
            
            # Parse UTC datetime
            utc_str = item.get("starting_at")
            if utc_str:
                scheduled = datetime.fromisoformat(utc_str.replace("Z", "+00:00"))
            else:
                scheduled = datetime.now(timezone.utc)
            
            # Map status - Sportmonks uses state_id
            # 1=NS, 2=LIVE, 3=HT, 4=FT, 5=PST, 6=CANC, 7=ABD, 8=DEL, 9=WO
            state_id = item.get("state_id", 1)
            status_map = {
                1: MatchStatus.SCHEDULED,
                2: MatchStatus.LIVE,
                3: MatchStatus.LIVE,
                4: MatchStatus.FINISHED,
                5: MatchStatus.POSTPONED,
                6: MatchStatus.CANCELLED,
                7: MatchStatus.CANCELLED,
                8: MatchStatus.SUSPENDED,
                9: MatchStatus.FINISHED,
            }
            status = status_map.get(state_id, MatchStatus.SCHEDULED)
            
            # Scores from scores[] with description=CURRENT
            score_home = 0
            score_away = 0
            for score in item.get("scores", []):
                if score.get("description") == "CURRENT":
                    score_home = score.get("score", {}).get("home", 0) or 0
                    score_away = score.get("score", {}).get("away", 0) or 0
                    break
            
            # Minute for live matches
            minute = 0
            if status == MatchStatus.LIVE:
                minute = item.get("time", {}).get("minute", 0) or 0
            
            # Participants with location
            home_team = {}
            away_team = {}
            for p in item.get("participants", []):
                if p.get("meta", {}).get("location") == "home":
                    home_team = p
                elif p.get("meta", {}).get("location") == "away":
                    away_team = p
            
            # League
            league = item.get("league", {})
            
            return Fixture(
                fixture_id=fixture_id,
                provider_fixture_id=fixture_id,
                provider=self.provider_name,
                competition_id=str(league.get("id", "")),
                provider_competition_id=str(league.get("id", "")),
                competition_name=league.get("name", ""),
                season=str(item.get("season_id", "")),
                home_team_id=str(home_team.get("id", "")),
                home_team_name=home_team.get("name", ""),
                away_team_id=str(away_team.get("id", "")),
                away_team_name=away_team.get("name", ""),
                scheduled_at=scheduled,
                status=status,
                match_minute=minute,
                score_home=score_home,
                score_away=score_away,
                venue=item.get("venue", {}).get("name") if item.get("venue") else None,
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc)
            )
        except Exception as e:
            logger.error(f"_map_fixture failed: {e}")
            return None

    async def close(self):
        await self.client.aclose()