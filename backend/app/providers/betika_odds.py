# Betika Odds Provider Adapter
# Direct integration with Betika Kenya API
# Docs: https://api.betika.com/v1/uo/matches
# Markets: sub_type_id=1 (1X2), 10 (Double Chance), 18 (Over/Under), 29 (BTTS)

import httpx
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone
import logging

from app.providers.base import OddsProvider
from app.normalization.schemas import OddsSnapshot
from app.config import get_settings

logger = logging.getLogger(__name__)


class BetikaOddsProvider(OddsProvider):
    """Betika Kenya odds provider adapter."""

    BASE_URL = "https://api.betika.com/v1"
    LIVE_URL = "https://live.betika.com/v1"
    
    # Market sub_type_ids for soccer
    MARKET_1X2 = 1
    MARKET_DOUBLE_CHANCE = 10
    MARKET_OVER_UNDER = 18
    MARKET_BTTS = 29

    def __init__(self, api_key: Optional[str] = None, country: str = "ke"):
        self.settings = get_settings()
        self.api_key = api_key or getattr(self.settings, 'BETIKA_API_KEY', None)
        self.country = country
        
        # Betika doesn't require API key for public odds, but may need it for higher limits
        headers = {
            "Accept": "application/json",
            "User-Agent": "Probabilitz/1.0",
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        
        self.client = httpx.AsyncClient(
            base_url=self.BASE_URL,
            timeout=30.0,
            headers=headers,
        )
        self.live_client = httpx.AsyncClient(
            base_url=self.LIVE_URL,
            timeout=30.0,
            headers=headers,
        )

    @property
    def provider_name(self) -> str:
        return "betika"

    async def _get_prematch(self, endpoint: str, params: Dict[str, Any]) -> List[Dict]:
        """Get prematch odds from Betika."""
        params.setdefault("page", 1)
        params.setdefault("limit", 100)
        params.setdefault("sport_id", 14)  # Soccer
        params.setdefault("sub_type_id", self.MARKET_1X2)
        
        try:
            resp = await self.client.get(endpoint, params=params)
            resp.raise_for_status()
            data = resp.json()
            return data.get("data", [])
        except httpx.HTTPStatusError as e:
            logger.error(f"Betika HTTP error: {e.response.status_code} - {e.response.text}")
            return []
        except Exception as e:
            logger.error(f"Betika request error: {e}")
            return []

    async def _get_live(self, endpoint: str, params: Dict[str, Any]) -> List[Dict]:
        """Get live odds from Betika live endpoint."""
        params.setdefault("page", 1)
        params.setdefault("limit", 100)
        params.setdefault("sport_id", 14)
        params.setdefault("sub_type_id", self.MARKET_1X2)
        
        try:
            resp = await self.live_client.get(endpoint, params=params)
            resp.raise_for_status()
            data = resp.json()
            return data.get("data", [])
        except httpx.HTTPStatusError as e:
            logger.error(f"Betika live HTTP error: {e.response.status_code}")
            return []
        except Exception as e:
            logger.error(f"Betika live request error: {e}")
            return []

    async def get_live_odds(self, fixture_ids: List[str]) -> List[OddsSnapshot]:
        """Get live odds for fixtures."""
        # Betika live endpoint doesn't support filtering by fixture IDs directly
        # We fetch all live matches and filter
        matches = await self._get_live("/uo/matches", {})
        
        odds_snapshots = []
        fixture_id_set = set(fixture_ids)
        
        for match in matches:
            # Match by Betika's match_id or parent_match_id (SportRadar ID)
            betika_match_id = str(match.get("match_id", ""))
            sportradar_id = str(match.get("parent_match_id", ""))
            
            if betika_match_id in fixture_id_set or sportradar_id in fixture_id_set:
                odds = self._parse_match_odds(match, fixture_id=betika_match_id or sportradar_id)
                odds_snapshots.extend(odds)
        
        return odds_snapshots

    async def get_fixture_odds(self, fixture_id: str) -> List[OddsSnapshot]:
        """Get all odds for a specific fixture (prematch + live)."""
        # Try live first
        live_odds = await self.get_live_odds([fixture_id])
        if live_odds:
            return live_odds
        
        # Fall back to prematch
        matches = await self._get_prematch("/uo/matches", {"match_id": fixture_id})
        
        odds_snapshots = []
        for match in matches:
            if str(match.get("match_id", "")) == fixture_id or str(match.get("parent_match_id", "")) == fixture_id:
                odds = self._parse_match_odds(match, fixture_id=fixture_id)
                odds_snapshots.extend(odds)
        
        return odds_snapshots

    async def get_prematch_odds(self, fixture_ids: List[str] = None) -> List[OddsSnapshot]:
        """Get pre-match odds for fixtures (supports filtering by fixture IDs)."""
        params = {}
        if fixture_ids:
            # Betika supports match_id filter
            params["match_id"] = ",".join(fixture_ids[:50])  # API limit
        
        matches = await self._get_prematch("/uo/matches", params)
        
        odds_snapshots = []
        for match in matches:
            betika_match_id = str(match.get("match_id", ""))
            sportradar_id = str(match.get("parent_match_id", ""))
            
            # If specific IDs requested, filter
            if fixture_ids and (betika_match_id not in fixture_ids and sportradar_id not in fixture_ids):
                continue
            
            odds = self._parse_match_odds(match, fixture_id=betika_match_id or sportradar_id)
            odds_snapshots.extend(odds)
        
        return odds_snapshots
    
    async def get_all_prematch_odds(self) -> List[Dict]:
        """Get ALL pre-match odds with team names from Betika (handles pagination)."""
        all_matches = []
        page = 1
        limit = 200
        
        while True:
            matches = await self._get_prematch("/uo/matches", {
                "page": page,
                "limit": 200,
                "sport_id": 14,
                "sub_type_id": self.MARKET_1X2
            })
            
            if not matches:
                break
            
            for match in matches:
                match_data = {
                    "match_id": str(match.get("match_id", "")),
                    "parent_match_id": str(match.get("parent_match_id", "")),
                    "home_team": match.get("home_team", ""),
                    "away_team": match.get("away_team", ""),
                    "home_odd": match.get("home_odd"),
                    "draw_odd": match.get("neutral_odd"),
                    "away_odd": match.get("away_odd"),
                    "start_time": match.get("start_time"),
                    "competition_name": match.get("competition_name"),
                    "competition_id": match.get("competition_id"),
                }
                all_matches.append(match_data)
            
            if len(matches) < 200:
                break
            page += 1
        
        return all_matches

    async def get_bookmakers(self) -> List[str]:
        """Get available bookmaker identifiers (Betika is the bookmaker)."""
        return ["betika"]

    def _parse_match_odds(self, match: Dict[str, Any], fixture_id: str) -> List[OddsSnapshot]:
        """Parse Betika match data into OddsSnapshot objects."""
        odds_snapshots = []
        
        try:
            # Extract match info
            match_id = str(match.get("match_id", ""))
            parent_match_id = str(match.get("parent_match_id", ""))
            home_team = match.get("home_team", "")
            away_team = match.get("away_team", "")
            competition = match.get("competition_name", "")
            start_time = match.get("start_time", "")
            
            # Use the fixture_id passed in (could be match_id or parent_match_id)
            final_fixture_id = fixture_id or match.get("match_id", "") or match.get("parent_match_id", "")
            
            # Parse start time
            provider_timestamp = datetime.now(timezone.utc)
            if start_time:
                try:
                    provider_timestamp = datetime.fromisoformat(start_time.replace("Z", "+00:00"))
                except Exception:
                    pass
            
            # Extract 1X2 odds
            home_odds = None
            draw_odds = None
            away_odds = None
            
            # Direct fields (prematch response)
            if match.get("home_odd"):
                home_odds = float(match.get("home_odd", 0))
            if match.get("neutral_odd"):
                draw_odds = float(match.get("neutral_odd", 0))
            if match.get("away_odd"):
                away_odds = float(match.get("away_odd", 0))
            
            # Also check nested odds structure (live response)
            for odds_group in match.get("odds", []):
                if odds_group.get("sub_type_id") == self.MARKET_1X2 or odds_group.get("name") == "1X2":
                    for outcome in odds_group.get("odds", []):
                        display = outcome.get("display", "")
                        odd_value = float(outcome.get("odd_value", 0))
                        if display == "1" or outcome.get("odd_key") == home_team:
                            home_odds = odd_value
                        elif display == "X" or outcome.get("odd_key") == "draw":
                            draw_odds = odd_value
                        elif display == "2" or outcome.get("odd_key") == away_team:
                            away_odds = odd_value
            
            if home_odds and draw_odds and away_odds:
                # Calculate fair odds
                qh, qd, qa = 1/home_odds, 1/draw_odds, 1/away_odds
                total = qh + qd + qa
                
                odds_snapshots.append(OddsSnapshot(
                    odds_id=f"betika_{final_fixture_id}_{provider_timestamp.isoformat()}",
                    fixture_id=final_fixture_id,
                    provider=self.provider_name,
                    bookmaker_id="betika",
                    bookmaker_name="Betika Kenya",
                    market_id="1X2",
                    market_name="1X2",
                    home_odds=home_odds,
                    draw_odds=draw_odds,
                    away_odds=away_odds,
                    home_fair=qh / total,
                    draw_fair=qd / total,
                    away_fair=qa / total,
                    is_suspended=False,
                    provider_timestamp=provider_timestamp,
                ))
        
        except Exception as e:
            logger.error(f"Error parsing Betika match odds: {e}")
        
        return odds_snapshots

    async def get_kenya_league_odds(self) -> List[OddsSnapshot]:
        """Get odds specifically for Kenya Premier League matches."""
        matches = await self._get_prematch("/uo/matches", {"competition_id": "701"})  # Kenya Premier League competition_id
        odds_snapshots = []
        
        for match in matches:
            odds = self._parse_match_odds(match, fixture_id=str(match.get("match_id", "")))
            odds_snapshots.extend(odds)
        
        return odds_snapshots

    async def close(self):
        await self.client.aclose()
        await self.live_client.aclose()


# Factory function
def create_betika_odds_provider(api_key: Optional[str] = None, country: str = "ke") -> BetikaOddsProvider:
    return BetikaOddsProvider(api_key=api_key, country=country)