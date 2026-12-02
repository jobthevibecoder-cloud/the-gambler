# The Odds API provider adapter
# Docs: https://the-odds-api.com/liveapi/guides/v4/
# Free tier: 500 requests/month, no live odds, no Kenya region
# Rate limit: 10 requests/second

import httpx
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone
from app.providers.base import OddsProvider
from app.normalization.schemas import OddsSnapshot
from app.config import get_settings
import logging

logger = logging.getLogger(__name__)


class TheOddsAPIProvider(OddsProvider):
    """The Odds API provider adapter."""

    BASE_URL = "https://api.the-odds-api.com/v4"

    def __init__(self, api_key: Optional[str] = None):
        settings = get_settings()
        self.api_key = api_key or settings.odds_api_key
        if not self.api_key:
            raise ValueError("The Odds API key is required")

        self.client = httpx.AsyncClient(
            base_url=self.BASE_URL,
            timeout=30.0,
        )

    @property
    def provider_name(self) -> str:
        return "the_odds_api"

    async def _request(self, endpoint: str, params: Dict[str, Any] = None) -> Any:
        """Make authenticated GET request. Returns list or dict depending on endpoint."""
        params = params or {}
        params["apiKey"] = self.api_key
        response = await self.client.get(endpoint, params=params)
        response.raise_for_status()
        return response.json()

    async def get_live_odds(self, fixture_ids: List[str]) -> List[OddsSnapshot]:
        """Get live odds for fixtures.
        
        Note: Free tier does NOT include live odds. This will return empty list.
        Paid plans required for live/in-play odds.
        """
        # Free tier doesn't support live odds - return empty
        logger.warning("The Odds API free tier does not include live odds")
        return []

    async def get_fixture_odds(self, fixture_id: str) -> List[OddsSnapshot]:
        """Get pre-match odds for a specific fixture."""
        # Free tier supports pre-match odds
        all_odds = await self.get_pre_match_odds([fixture_id])
        return [o for o in all_odds if o.fixture_id == fixture_id]

    async def get_pre_match_odds(self, fixture_ids: List[str]) -> List[OddsSnapshot]:
        """Get pre-match odds for fixtures (free tier supported)."""
        all_odds = []

        try:
            # Get pre-match odds for soccer (free tier: uk, eu, us regions)
            data = await self._request("/sports/soccer/odds", {
                "regions": "uk,eu,us",  # Free tier regions (no 'ke' for Kenya)
                "markets": "h2h",      # 1X2 market
                "oddsFormat": "decimal",
                "dateFormat": "iso",
            })

            for event in data:
                matched_fixture_id = self._match_fixture(event, fixture_ids)
                if matched_fixture_id:
                    odds = self._parse_odds(event, matched_fixture_id)
                    all_odds.extend(odds)

        except Exception as e:
            logger.error(f"Error fetching pre-match odds: {e}")

        return all_odds

    async def get_bookmakers(self) -> List[str]:
        """Get available bookmaker IDs from pre-match odds."""
        try:
            data = await self._request("/sports/soccer/odds", {
                "regions": "uk,eu,us",  # Free tier regions
                "markets": "h2h",
                "oddsFormat": "decimal",
            })

            bookmakers = set()
            for event in data:
                for bm in event.get("bookmakers", []):
                    bookmakers.add(bm.get("key", ""))

            return list(bookmakers)
        except Exception as e:
            logger.error(f"Error fetching bookmakers: {e}")
            return []

    def _match_fixture(self, event: Dict[str, Any], fixture_ids: List[str]) -> Optional[str]:
        """Try to match an odds event to a fixture ID."""
        home_team = event.get("home_team", "").lower()
        away_team = event.get("away_team", "").lower()

        # Simple matching - in production use team name normalization
        for fid in fixture_ids:
            if home_team in fid.lower() or away_team in fid.lower():
                return fid

        # Return generated ID if no match
        return f"odds_{home_team}_{away_team}_{event.get('id', '')}"

    def _parse_odds(self, event: Dict[str, Any], fixture_id: str) -> List[OddsSnapshot]:
        """Parse odds from The Odds API event."""
        odds_list = []

        for bookmaker in event.get("bookmakers", []):
            bm_key = bookmaker.get("key", "")
            bm_title = bookmaker.get("title", "")

            for market in bookmaker.get("markets", []):
                if market.get("key") != "h2h":
                    continue

                outcomes = market.get("outcomes", [])
                home_odds = draw_odds = away_odds = None

                for outcome in outcomes:
                    name = outcome.get("name", "").lower()
                    price = outcome.get("price")

                    if "home" in name or event.get("home_team", "").lower() in name:
                        home_odds = price
                    elif "draw" in name or "tie" in name:
                        draw_odds = price
                    elif "away" in name or event.get("away_team", "").lower() in name:
                        away_odds = price

                if home_odds and draw_odds and away_odds:
                    qh, qd, qa = 1/home_odds, 1/draw_odds, 1/away_odds
                    total = qh + qd + qa

                    odds_list.append(OddsSnapshot(
                        odds_id=f"{self.provider_name}_{fixture_id}_{bm_key}_{market.get('last_update', '')}",
                        fixture_id=fixture_id,
                        provider=self.provider_name,
                        bookmaker_id=bm_key,
                        bookmaker_name=bm_title,
                        market_id=market.get("key", "h2h"),
                        market_name="1X2",
                        home_odds=home_odds,
                        draw_odds=draw_odds,
                        away_odds=away_odds,
                        home_fair=qh / total,
                        draw_fair=qd / total,
                        away_fair=qa / total,
                        is_suspended=False,
                        provider_timestamp=datetime.fromisoformat(
                            market.get("last_update", "").replace("Z", "+00:00")
                        ) if market.get("last_update") else datetime.now(timezone.utc),
                    ))

        return odds_list

    async def close(self):
        await self.client.aclose()