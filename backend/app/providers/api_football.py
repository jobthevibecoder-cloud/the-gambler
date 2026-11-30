# API-Football provider adapter
import httpx
import os
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone
from app.providers.base import FootballDataProvider
from app.normalization.schemas import (
    Fixture, Team, Player, Lineup, LineupPlayer, 
    FixtureEvent, TeamStatSnapshot, PlayerStatSnapshot,
    MatchStatus, FixtureEventType
)
from app.config import get_settings


class APIFootballProvider(FootballDataProvider):
    """API-Football / API-Sports provider adapter."""

    BASE_URL = "https://v3.football.api-sports.io"

    def __init__(self, api_key: Optional[str] = None):
        settings = get_settings()
        self.api_key = api_key or settings.api_football_key
        if not self.api_key:
            raise ValueError("API-Football key is required")
        
        self.client = httpx.AsyncClient(
            base_url=self.BASE_URL,
            headers={
                "x-rapidapi-key": self.api_key,
                "x-rapidapi-host": "v3.football.api-sports.io",
            },
            timeout=30.0,
        )

    @property
    def provider_name(self) -> str:
        return "api_football"

    async def _request(self, endpoint: str, params: Dict[str, Any] = None) -> Dict[str, Any]:
        response = await self.client.get(endpoint, params=params or {})
        response.raise_for_status()
        data = response.json()
        
        if data.get("errors"):
            raise Exception(f"API-Football error: {data['errors']}")
        
        return data.get("response", [])

    async def get_live_fixtures(self) -> List[Fixture]:
        """Get currently live fixtures."""
        data = await self._request("/fixtures", {"live": "all"})
        
        fixtures = []
        for item in data:
            fixture = self._parse_fixture(item)
            if fixture and fixture.status in (MatchStatus.LIVE, MatchStatus.HALFTIME):
                fixtures.append(fixture)
        
        return fixtures

    async def get_fixture_details(self, fixture_id: str) -> Optional[Fixture]:
        """Get detailed fixture information."""
        data = await self._request("/fixtures", {"id": fixture_id})
        if not data:
            return None
        return self._parse_fixture(data[0])

    def _parse_fixture(self, item: Dict[str, Any]) -> Optional[Fixture]:
        try:
            fixture_data = item.get("fixture", {})
            league_data = item.get("league", {})
            teams_data = item.get("teams", {})
            goals_data = item.get("goals", {})
            score_data = item.get("score", {})

            # Parse status
            status_str = fixture_data.get("status", {}).get("short", "NS")
            status = self._map_status(status_str)

            # Parse timestamp
            timestamp = fixture_data.get("date")
            if timestamp:
                scheduled_at = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
            else:
                scheduled_at = datetime.now(timezone.utc)

            home_team = teams_data.get("home", {})
            away_team = teams_data.get("away", {})

            return Fixture(
                fixture_id=f"api_football_{fixture_data.get('id')}",
                provider_fixture_id=str(fixture_data.get("id")),
                provider="api_football",
                competition_id=f"api_football_{league_data.get('id')}",
                competition_name=league_data.get("name", "Unknown"),
                season=str(league_data.get("season", "")),
                home_team_id=f"api_football_{home_team.get('id')}",
                home_team_name=home_team.get("name", "Unknown"),
                away_team_id=f"api_football_{away_team.get('id')}",
                away_team_name=away_team.get("name", "Unknown"),
                venue=fixture_data.get("venue", {}).get("name"),
                referee=fixture_data.get("referee"),
                scheduled_at=scheduled_at,
                status=status,
                match_minute=fixture_data.get("status", {}).get("elapsed"),
                score_home=goals_data.get("home"),
                score_away=goals_data.get("away"),
                score_halftime_home=score_data.get("halftime", {}).get("home"),
                score_halftime_away=score_data.get("halftime", {}).get("away"),
            )
        except Exception as e:
            print(f"Error parsing fixture: {e}")
            return None

    def _map_status(self, status_short: str) -> MatchStatus:
        mapping = {
            "NS": MatchStatus.NOT_STARTED,
            "1H": MatchStatus.LIVE,
            "HT": MatchStatus.HALFTIME,
            "2H": MatchStatus.LIVE,
            "ET": MatchStatus.LIVE,
            "BT": MatchStatus.LIVE,
            "P": MatchStatus.LIVE,
            "FT": MatchStatus.FINISHED,
            "AET": MatchStatus.FINISHED,
            "PEN": MatchStatus.FINISHED,
            "PST": MatchStatus.POSTPONED,
            "CANC": MatchStatus.CANCELLED,
            "SUSP": MatchStatus.SUSPENDED,
            "ABD": MatchStatus.CANCELLED,
            "AWD": MatchStatus.FINISHED,
            "WO": MatchStatus.FINISHED,
        }
        return mapping.get(status_short, MatchStatus.NOT_STARTED)

    async def get_fixture_events(self, fixture_id: str) -> List[FixtureEvent]:
        """Get events for a fixture."""
        provider_fixture_id = fixture_id.replace("api_football_", "")
        data = await self._request("/fixtures/events", {"fixture": provider_fixture_id})
        
        events = []
        for item in data:
            event = self._parse_event(item, fixture_id)
            if event:
                events.append(event)
        
        return events

    def _parse_event(self, item: Dict[str, Any], fixture_id: str) -> Optional[FixtureEvent]:
        try:
            event_type_str = item.get("type", "").lower()
            detail = item.get("detail", "").lower()
            
            # Map event type
            event_type = self._map_event_type(event_type_str, detail)
            if not event_type:
                return None

            time_data = item.get("time", {})
            minute = time_data.get("elapsed", 0)
            extra = time_data.get("extra")

            team_data = item.get("team", {})
            player_data = item.get("player", {})
            assist_data = item.get("assist", {})

            return FixtureEvent(
                event_id=f"api_football_{fixture_id}_{item.get('id', '')}",
                provider_event_id=str(item.get("id", "")),
                provider="api_football",
                fixture_id=fixture_id,
                minute=minute,
                extra_minute=extra,
                event_type=event_type,
                team_id=f"api_football_{team_data.get('id')}",
                player_id=f"api_football_{player_data.get('id')}" if player_data.get("id") else None,
                assist_player_id=f"api_football_{assist_data.get('id')}" if assist_data.get("id") else None,
                detail=item.get("detail"),
                comments=item.get("comments"),
                provider_timestamp=datetime.now(timezone.utc),  # API doesn't provide event timestamp
            )
        except Exception as e:
            print(f"Error parsing event: {e}")
            return None

    def _map_event_type(self, type_str: str, detail: str) -> Optional[FixtureEventType]:
        if type_str == "goal":
            if "penalty" in detail:
                return FixtureEventType.PENALTY_GOAL
            elif "own goal" in detail:
                return FixtureEventType.OWN_GOAL
            return FixtureEventType.GOAL
        elif type_str == "card":
            if "yellow" in detail:
                return FixtureEventType.YELLOW_CARD
            elif "red" in detail:
                return FixtureEventType.RED_CARD
        elif type_str == "subst":
            return FixtureEventType.SUBSTITUTION
        elif type_str == "var":
            return FixtureEventType.VAR
        return None

    async def get_team_stats(self, fixture_id: str) -> List[TeamStatSnapshot]:
        """Get team statistics for a fixture."""
        provider_fixture_id = fixture_id.replace("api_football_", "")
        data = await self._request("/fixtures/statistics", {"fixture": provider_fixture_id})
        
        stats = []
        for team_data in data:
            team_id = f"api_football_{team_data.get('team', {}).get('id')}"
            statistics = team_data.get("statistics", [])
            
            stat_dict = {s.get("type"): s.get("value") for s in statistics}
            
            # Find the minute from the fixture
            fixture_detail = await self.get_fixture_details(fixture_id)
            minute = fixture_detail.match_minute if fixture_detail else 0
            
            stats.append(TeamStatSnapshot(
                fixture_id=fixture_id,
                team_id=team_id,
                provider="api_football",
                minute=minute,
                shots_total=self._parse_int(stat_dict.get("Shots on Target")) + self._parse_int(stat_dict.get("Shots off Target")),
                shots_on_target=self._parse_int(stat_dict.get("Shots on Target")),
                shots_off_target=self._parse_int(stat_dict.get("Shots off Target")),
                shots_inside_box=self._parse_int(stat_dict.get("Shots insidebox")),
                shots_outside_box=self._parse_int(stat_dict.get("Shots outsidebox")),
                corners=self._parse_int(stat_dict.get("Corner Kicks")),
                possession=self._parse_possession(stat_dict.get("Ball Possession")),
                attacks=self._parse_int(stat_dict.get("Attacks")),
                dangerous_attacks=self._parse_int(stat_dict.get("Dangerous Attacks")),
                passes_total=self._parse_int(stat_dict.get("Passes")),
                passes_accurate=self._parse_int(stat_dict.get("Passes accurate")),
                expected_goals=self._parse_float(stat_dict.get("Expected Goals")),
                offsides=self._parse_int(stat_dict.get("Offsides")),
                fouls=self._parse_int(stat_dict.get("Fouls")),
                yellow_cards=self._parse_int(stat_dict.get("Yellow Cards")),
                red_cards=self._parse_int(stat_dict.get("Red Cards")),
                goalkeeper_saves=self._parse_int(stat_dict.get("Goalkeeper Saves")),
                provider_timestamp=datetime.now(timezone.utc),
            ))
        
        return stats

    def _parse_int(self, value: Any) -> Optional[int]:
        if value is None:
            return None
        try:
            if isinstance(value, str):
                # Remove % sign if present
                value = value.replace("%", "")
            return int(float(value))
        except (ValueError, TypeError):
            return None

    def _parse_float(self, value: Any) -> Optional[float]:
        if value is None:
            return None
        try:
            if isinstance(value, str):
                value = value.replace("%", "")
            return float(value)
        except (ValueError, TypeError):
            return None

    def _parse_possession(self, value: Any) -> Optional[int]:
        if value is None:
            return None
        try:
            if isinstance(value, str):
                value = value.replace("%", "")
            return int(float(value))
        except (ValueError, TypeError):
            return None

    async def get_player_stats(self, fixture_id: str) -> List[PlayerStatSnapshot]:
        """Get player statistics for a fixture."""
        provider_fixture_id = fixture_id.replace("api_football_", "")
        data = await self._request("/fixtures/players", {"fixture": provider_fixture_id})
        
        stats = []
        for team_data in data:
            team_id = f"api_football_{team_data.get('team', {}).get('id')}"
            players = team_data.get("players", [])
            
            fixture_detail = await self.get_fixture_details(fixture_id)
            minute = fixture_detail.match_minute if fixture_detail else 0
            
            for player_data in players:
                player_info = player_data.get("player", {})
                statistics = player_data.get("statistics", [{}])[0]
                games = statistics.get("games", {})
                
                stats.append(PlayerStatSnapshot(
                    fixture_id=fixture_id,
                    player_id=f"api_football_{player_info.get('id')}",
                    team_id=team_id,
                    provider="api_football",
                    minute=minute,
                    minutes_played=self._parse_int(games.get("minutes")),
                    shots_total=self._parse_int(games.get("shots", {}).get("total")),
                    shots_on_target=self._parse_int(games.get("shots", {}).get("on")),
                    goals=self._parse_int(games.get("goals", {}).get("total")),
                    assists=self._parse_int(games.get("goals", {}).get("assists")),
                    passes_total=self._parse_int(games.get("passes", {}).get("total")),
                    passes_accurate=self._parse_int(games.get("passes", {}).get("accurate")),
                    key_passes=self._parse_int(games.get("passes", {}).get("key")),
                    crosses_total=self._parse_int(games.get("crosses", {}).get("total")),
                    crosses_accurate=self._parse_int(games.get("crosses", {}).get("accurate")),
                    dribbles_attempted=self._parse_int(games.get("dribbles", {}).get("attempts")),
                    dribbles_successful=self._parse_int(games.get("dribbles", {}).get("success")),
                    duels_total=self._parse_int(games.get("duels", {}).get("total")),
                    duels_won=self._parse_int(games.get("duels", {}).get("won")),
                    interceptions=self._parse_int(games.get("interceptions")),
                    tackles=self._parse_int(games.get("tackles")),
                    clearances=self._parse_int(games.get("clearances")),
                    blocks=self._parse_int(games.get("blocks")),
                    fouls_committed=self._parse_int(games.get("fouls", {}).get("committed")),
                    fouls_drawn=self._parse_int(games.get("fouls", {}).get("drawn")),
                    offsides=self._parse_int(games.get("offsides")),
                    yellow_cards=self._parse_int(games.get("cards", {}).get("yellow")),
                    red_cards=self._parse_int(games.get("cards", {}).get("red")),
                    expected_goals=self._parse_float(statistics.get("expected_goals")),
                    expected_assists=self._parse_float(statistics.get("expected_assists")),
                    provider_timestamp=datetime.now(timezone.utc),
                ))
        
        return stats

    async def get_lineup(self, fixture_id: str) -> Optional[Lineup]:
        """Get lineup for a fixture."""
        provider_fixture_id = fixture_id.replace("api_football_", "")
        data = await self._request("/fixtures/lineups", {"fixture": provider_fixture_id})
        
        if not data:
            return None
        
        # API returns lineups for both teams
        all_players = []
        formation = None
        coach_name = None
        
        for team_lineup in data:
            team_id = f"api_football_{team_lineup.get('team', {}).get('id')}"
            formation = team_lineup.get("formation")
            coach = team_lineup.get("coach", {})
            coach_name = coach.get("name")
            
            for player in team_lineup.get("startXI", []):
                p = player.get("player", {})
                all_players.append(LineupPlayer(
                    player_id=f"api_football_{p.get('id')}",
                    team_id=team_id,
                    position=p.get("pos", ""),
                    grid_position=p.get("grid"),
                    number=p.get("number"),
                    is_starter=True,
                    is_captain=False,
                ))
            
            for player in team_lineup.get("substitutes", []):
                p = player.get("player", {})
                all_players.append(LineupPlayer(
                    player_id=f"api_football_{p.get('id')}",
                    team_id=team_id,
                    position=p.get("pos", ""),
                    grid_position=p.get("grid"),
                    number=p.get("number"),
                    is_starter=False,
                    is_captain=False,
                ))
        
        return Lineup(
            fixture_id=fixture_id,
            team_id=all_players[0].team_id if all_players else "",
            formation=formation,
            players=all_players,
            coach_name=coach_name,
            fetched_at=datetime.now(timezone.utc),
        )

    async def search_teams(self, query: str) -> List[Team]:
        """Search teams by name."""
        data = await self._request("/teams", {"search": query})
        
        teams = []
        for item in data:
            team_data = item.get("team", {})
            venue_data = item.get("venue", {})
            teams.append(Team(
                team_id=f"api_football_{team_data.get('id')}",
                provider_team_id=str(team_data.get("id")),
                provider="api_football",
                name=team_data.get("name", ""),
                short_name=team_data.get("code"),
                country=team_data.get("country"),
                founded=team_data.get("founded"),
                venue=venue_data.get("name"),
                logo_url=team_data.get("logo"),
            ))
        
        return teams

    async def get_competitions(self) -> List[str]:
        """Get available competition IDs."""
        data = await self._request("/leagues")
        return [f"api_football_{item.get('league', {}).get('id')}" for item in data if item.get("league", {}).get("id")]

    async def close(self):
        await self.client.aclose()