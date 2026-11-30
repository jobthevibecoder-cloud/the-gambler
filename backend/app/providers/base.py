# Base provider interfaces
from abc import ABC, abstractmethod
from typing import List, Optional, AsyncGenerator
from datetime import datetime
from app.normalization.schemas import (
    Fixture, Team, Player, Lineup, FixtureEvent, TeamStatSnapshot, 
    PlayerStatSnapshot, OddsSnapshot
)


class FootballDataProvider(ABC):
    """Base interface for football data providers."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Unique provider identifier."""
        pass

    @abstractmethod
    async def get_live_fixtures(self) -> List[Fixture]:
        """Get currently live fixtures."""
        pass

    @abstractmethod
    async def get_fixture_events(self, fixture_id: str) -> List[FixtureEvent]:
        """Get events for a fixture."""
        pass

    @abstractmethod
    async def get_team_stats(self, fixture_id: str) -> List[TeamStatSnapshot]:
        """Get team statistics for a fixture."""
        pass

    @abstractmethod
    async def get_player_stats(self, fixture_id: str) -> List[PlayerStatSnapshot]:
        """Get player statistics for a fixture."""
        pass

    @abstractmethod
    async def get_lineup(self, fixture_id: str) -> Optional[Lineup]:
        """Get lineup for a fixture."""
        pass

    @abstractmethod
    async def get_fixture_details(self, fixture_id: str) -> Optional[Fixture]:
        """Get detailed fixture information."""
        pass

    @abstractmethod
    async def search_teams(self, query: str) -> List[Team]:
        """Search teams by name."""
        pass

    @abstractmethod
    async def get_competitions(self) -> List[str]:
        """Get available competition IDs."""
        pass

    async def health_check(self) -> bool:
        """Check provider health."""
        try:
            await self.get_live_fixtures()
            return True
        except Exception:
            return False


class OddsProvider(ABC):
    """Base interface for odds providers."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Unique provider identifier."""
        pass

    @abstractmethod
    async def get_live_odds(self, fixture_ids: List[str]) -> List[OddsSnapshot]:
        """Get live odds for fixtures."""
        pass

    @abstractmethod
    async def get_fixture_odds(self, fixture_id: str) -> List[OddsSnapshot]:
        """Get all odds for a specific fixture."""
        pass

    @abstractmethod
    async def get_bookmakers(self) -> List[str]:
        """Get available bookmaker IDs."""
        pass

    async def health_check(self) -> bool:
        """Check provider health."""
        try:
            await self.get_bookmakers()
            return True
        except Exception:
            return False