# football-data.org provider adapter
# Docs: https://www.football-data.org/documentation
# Free tier: top competitions, fixtures, results, squads, lineups
# Rate limit: 10 requests/minute (free), 10/second (paid)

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

# Competition code mapping for football-data.org
COMPETITION_MAP = {
    "PL": "Premier League",
    "PD": "La Liga",
    "BL1": "Bundesliga",
    "SA": "Serie A",
    "FL1": "Ligue 1",
    "CL": "Champions League",
    "EL": "Europa League",
    "EC": "European Championship",
    "WC": "World Cup",
    "PPL": "Primeira Liga",
    "DED": "Eredivisie",
    "BSA": "Brasileirão",
    "ELC": "Championship",
}


class FootballDataOrgProvider(FootballDataProvider):
    """Adapter for football-data.org API v4."""

    def __init__(self):
        self.settings = get_settings()
        self.api_key = self.settings.football_data_org_key
        self.base_url = "https://api.football-data.org/v4"
        self.client = httpx.AsyncClient(
            timeout=30.0,
            headers={"X-Auth-Token": self.api_key} if self.api_key else {}
        )
        self._competition_cache: Optional[List[str]] = None

    @property
    def provider_name(self) -> str:
        return "football_data_org"

    def _headers(self) -> dict:
        return {"X-Auth-Token": self.api_key} if self.api_key else {}

    async def _get(self, endpoint: str, params: dict = None) -> dict:
        """Make authenticated GET request."""
        if not self.api_key:
            raise ValueError("FOOTBALL_DATA_ORG_KEY not configured")
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        resp = await self.client.get(url, params=params, headers=self._headers())
        resp.raise_for_status()
        return resp.json()

    async def get_live_fixtures(self) -> List[Fixture]:
        """Get currently live fixtures across all competitions."""
        try:
            # football-data.org doesn't have a single "live" endpoint
            # We need to check matches for each competition with status=LIVE
            # For free tier, we'll check major competitions
            live_fixtures = []
            competitions = await self.get_competitions()
            
            for comp_code in competitions[:10]:  # Limit to avoid rate limits
                try:
                    data = await self._get(f"/competitions/{comp_code}/matches", 
                                          {"status": "LIVE", "limit": 50})
                    for match in data.get("matches", []):
                        fixture = self._map_fixture(match, comp_code)
                        if fixture:
                            live_fixtures.append(fixture)
                except Exception as e:
                    logger.warning(f"Failed to get live fixtures for {comp_code}: {e}")
                    continue
            
            return live_fixtures
        except Exception as e:
            logger.error(f"get_live_fixtures failed: {e}")
            return []

    async def get_fixture_details(self, fixture_id: str) -> Optional[Fixture]:
        """Get detailed fixture information."""
        try:
            # fixture_id format: "competition_code:match_id"
            comp_code, match_id = fixture_id.split(":", 1)
            data = await self._get(f"/competitions/{comp_code}/matches/{match_id}")
            return self._map_fixture(data, comp_code)
        except Exception as e:
            logger.error(f"get_fixture_details failed for {fixture_id}: {e}")
            return None

    async def get_fixture_events(self, fixture_id: str) -> List[FixtureEvent]:
        """Get events for a fixture (goals, cards, subs)."""
        try:
            comp_code, match_id = fixture_id.split(":", 1)
            data = await self._get(f"/matches/{match_id}")
            events = []
            
            match = data.get("match", data)  # Handle different response structures
            
            for event in match.get("events", []):
                events.append(FixtureEvent(
                    event_id=f"{fixture_id}:{event.get('id', len(events))}",
                    fixture_id=fixture_id,
                    minute=event.get("minute", 0),
                    event_type=event.get("type", "").lower(),
                    team_id=event.get("team", {}).get("id", ""),
                    player_id=event.get("player", {}).get("id"),
                    player_name=event.get("player", {}).get("name"),
                    description=event.get("comment", ""),
                    created_at=datetime.now(timezone.utc)
                ))
            return events
        except Exception as e:
            logger.error(f"get_fixture_events failed for {fixture_id}: {e}")
            return []

    async def get_team_stats(self, fixture_id: str) -> List[TeamStatSnapshot]:
        """Get team statistics for a fixture."""
        # football-data.org doesn't provide live team stats in free tier
        # Return empty list - stats would need match-level detail endpoint
        return []

    async def get_player_stats(self, fixture_id: str) -> List[PlayerStatSnapshot]:
        """Get player statistics for a fixture."""
        # Not available in free tier
        return []

    async def get_lineup(self, fixture_id: str) -> Optional[Lineup]:
        """Get lineup for a fixture."""
        try:
            comp_code, match_id = fixture_id.split(":", 1)
            data = await self._get(f"/matches/{match_id}")
            match = data.get("match", data)
            
            lineups = []
            for side in ["homeTeam", "awayTeam"]:
                team_data = match.get(side, {})
                for player in team_data.get("lineup", []):
                    lineups.append(Lineup(
                        lineup_id=f"{fixture_id}:{player.get('id')}",
                        fixture_id=fixture_id,
                        team_id=str(team_data.get("id")),
                        player_id=str(player.get("id")),
                        position=player.get("position"),
                        number=player.get("shirtNumber"),
                        is_starter=True,
                        is_captain=False
                    ))
            
            if not lineups:
                return None
                
            return Lineup(
                lineup_id=f"{fixture_id}:combined",
                fixture_id=fixture_id,
                team_id="",  # Combined lineup
                formation="",
                players=lineups
            )
        except Exception as e:
            logger.error(f"get_lineup failed for {fixture_id}: {e}")
            return None

    async def search_teams(self, query: str) -> List[Team]:
        """Search teams by name."""
        # football-data.org doesn't have a team search endpoint
        # Would need to iterate competitions
        return []

    async def get_competitions(self) -> List[str]:
        """Get available competition IDs."""
        if self._competition_cache:
            return self._competition_cache
        
        try:
            data = await self._get("/competitions")
            codes = [c["code"] for c in data.get("competitions", [])]
            self._competition_cache = codes
            return codes
        except Exception as e:
            logger.error(f"get_competitions failed: {e}")
            return list(COMPETITION_MAP.keys())

    def _map_fixture(self, match: dict, comp_code: str) -> Optional[Fixture]:
        """Map football-data.org match to canonical Fixture."""
        try:
            match_id = str(match.get("id"))
            fixture_id = f"{comp_code}:{match_id}"
            
            # Parse UTC datetime
            utc_str = match.get("utcDate")
            if utc_str:
                scheduled = datetime.fromisoformat(utc_str.replace("Z", "+00:00"))
            else:
                scheduled = datetime.now(timezone.utc)
            
            # Map status
            status_map = {
                "SCHEDULED": MatchStatus.SCHEDULED,
                "LIVE": MatchStatus.LIVE,
                "IN_PLAY": MatchStatus.LIVE,
                "PAUSED": MatchStatus.LIVE,
                "FINISHED": MatchStatus.FINISHED,
                "POSTPONED": MatchStatus.POSTPONED,
                "SUSPENDED": MatchStatus.SUSPENDED,
                "CANCELLED": MatchStatus.CANCELLED,
            }
            status = status_map.get(match.get("status", "SCHEDULED"), MatchStatus.SCHEDULED)
            
            # Score
            score = match.get("score", {})
            ft = score.get("fullTime", {})
            score_home = ft.get("home", 0) if ft.get("home") is not None else 0
            score_away = ft.get("away", 0) if ft.get("away") is not None else 0
            
            # Minute (only for live matches)
            minute = 0
            if status == MatchStatus.LIVE:
                # football-data.org provides minute in match data
                minute = match.get("minute", 0) or 0
            
            home_team = match.get("homeTeam", {})
            away_team = match.get("awayTeam", {})
            competition = match.get("competition", {})
            
            return Fixture(
                fixture_id=fixture_id,
                competition_id=comp_code,
                competition_name=COMPETITION_MAP.get(comp_code, competition.get("name", comp_code)),
                season=match.get("season", {}).get("startDate", "")[:4] if match.get("season") else "",
                home_team_id=str(home_team.get("id")),
                home_team_name=home_team.get("name", ""),
                away_team_id=str(away_team.get("id")),
                away_team_name=away_team.get("name", ""),
                scheduled_at=scheduled,
                status=status,
                match_minute=minute,
                score_home=score_home,
                score_away=score_away,
                venue=match.get("venue"),
                referee=match.get("referees", [{}])[0].get("name") if match.get("referees") else None,
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc)
            )
        except Exception as e:
            logger.error(f"_map_fixture failed: {e}")
            return None

    async def close(self):
        await self.client.aclose()