# API-Ninjas Football provider adapter
# Docs: https://api-ninjas.com/api/football
# Free tier: current season fixtures, results, tables, squads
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

# League code mapping for API-Ninjas
LEAGUE_MAP = {
    "epl": "Premier League",
    "la_liga": "La Liga",
    "bundesliga": "Bundesliga",
    "serie_a": "Serie A",
    "ligue_1": "Ligue 1",
    "champions_league": "Champions League",
    "europa_league": "Europa League",
    "mls": "MLS",
}


class ApiNinjasProvider(FootballDataProvider):
    """Adapter for API-Ninjas Football API."""

    def __init__(self):
        self.settings = get_settings()
        self.api_key = self.settings.API_NINJAS_KEY
        self.base_url = "https://api.api-ninjas.com/v1"
        self.client = httpx.AsyncClient(
            timeout=30.0,
            headers={"X-Api-Key": self.api_key} if self.api_key else {}
        )

    @property
    def provider_name(self) -> str:
        return "api_ninjas"

    def _headers(self) -> dict:
        return {"X-Api-Key": self.api_key} if self.api_key else {}

    async def _get(self, endpoint: str, params: dict = None) -> list:
        """Make authenticated GET request."""
        if not self.api_key:
            raise ValueError("API_NINJAS_KEY not configured")
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        resp = await self.client.get(url, params=params, headers=self._headers())
        resp.raise_for_status()
        return resp.json()

    async def get_live_fixtures(self) -> List[Fixture]:
        """Get currently live fixtures across all leagues."""
        live_fixtures = []
        
        for league_code in LEAGUE_MAP.keys():
            try:
                # Get today's matches for this league
                data = await self._get("soccermatches", {"league": league_code})
                
                for match in data:
                    fixture = self._map_fixture(match, league_code)
                    if fixture and fixture.status == MatchStatus.LIVE:
                        live_fixtures.append(fixture)
                        
            except Exception as e:
                logger.warning(f"Failed to get live fixtures for {league_code}: {e}")
                continue
        
        return live_fixtures

    async def get_fixture_details(self, fixture_id: str) -> Optional[Fixture]:
        """Get detailed fixture information."""
        try:
            # fixture_id format: "league_code:match_id"
            league_code, match_id = fixture_id.split(":", 1)
            data = await self._get("soccermatches", {"league": league_code, "match_id": match_id})
            
            if data:
                return self._map_fixture(data[0], league_code)
            return None
        except Exception as e:
            logger.error(f"get_fixture_details failed for {fixture_id}: {e}")
            return None

    async def get_fixture_events(self, fixture_id: str) -> List[FixtureEvent]:
        """Get events for a fixture (goals, cards, subs)."""
        # API-Ninjas free tier doesn't provide match events
        # Paid tier might have minute-by-minute updates
        return []

    async def get_team_stats(self, fixture_id: str) -> List[TeamStatSnapshot]:
        """Get team statistics for a fixture."""
        # Not available in free tier
        return []

    async def get_player_stats(self, fixture_id: str) -> List[PlayerStatSnapshot]:
        """Get player statistics for a fixture."""
        # Not available in free tier
        return []

    async def get_lineup(self, fixture_id: str) -> Optional[Lineup]:
        """Get lineup for a fixture."""
        # Not available in free tier
        return None

    async def search_teams(self, query: str) -> List[Team]:
        """Search teams by name."""
        # API-Ninjas has soccerclubs endpoint
        try:
            # Would need to search across all leagues
            return []
        except Exception as e:
            logger.error(f"search_teams failed: {e}")
            return []

    async def get_competitions(self) -> List[str]:
        """Get available competition IDs."""
        return list(LEAGUE_MAP.keys())

    def _map_fixture(self, match: dict, league_code: str) -> Optional[Fixture]:
        """Map API-Ninjas match to canonical Fixture."""
        try:
            match_id = str(match.get("match_id", match.get("id", "")))
            fixture_id = f"{league_code}:{match_id}"
            
            # Parse date
            date_str = match.get("date", "")
            if date_str:
                # Format: "2026-11-30 15:00:00"
                try:
                    scheduled = datetime.fromisoformat(date_str.replace(" ", "T"))
                except ValueError:
                    scheduled = datetime.now(timezone.utc)
            else:
                scheduled = datetime.now(timezone.utc)
            
            # Map status
            status_str = match.get("status", "").upper()
            status_map = {
                "NOT_STARTED": MatchStatus.SCHEDULED,
                "SCHEDULED": MatchStatus.SCHEDULED,
                "LIVE": MatchStatus.LIVE,
                "IN_PLAY": MatchStatus.LIVE,
                "HT": MatchStatus.LIVE,
                "FT": MatchStatus.FINISHED,
                "FINISHED": MatchStatus.FINISHED,
                "POSTPONED": MatchStatus.POSTPONED,
                "CANCELLED": MatchStatus.CANCELLED,
            }
            status = status_map.get(status_str, MatchStatus.SCHEDULED)
            
            # Score
            score_home = match.get("home_score", 0)
            score_away = match.get("away_score", 0)
            
            # Minute (only for live matches)
            minute = 0
            if status == MatchStatus.LIVE:
                minute = match.get("minute", 0) or 0
            
            return Fixture(
                fixture_id=fixture_id,
                provider_fixture_id=match_id,
                provider=self.provider_name,
                competition_id=league_code,
                provider_competition_id=league_code,
                competition_name=LEAGUE_MAP.get(league_code, league_code),
                season=date_str[:4] if date_str else "",
                home_team_id=str(match.get("home_team_id", "")),
                home_team_name=match.get("home_team", ""),
                away_team_id=str(match.get("away_team_id", "")),
                away_team_name=match.get("away_team", ""),
                venue=match.get("venue"),
                scheduled_at=scheduled,
                status=status,
                match_minute=minute,
                score_home=score_home,
                score_away=score_away,
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc)
            )
        except Exception as e:
            logger.error(f"_map_fixture failed: {e}")
            return None

    async def close(self):
        await self.client.aclose()