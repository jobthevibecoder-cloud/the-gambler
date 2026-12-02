# Provider factory for dependency injection
from typing import Optional
from app.config import get_settings
from app.providers.base import FootballDataProvider, OddsProvider
from app.providers.api_football import APIFootballProvider
from app.providers.the_odds_api import TheOddsAPIProvider
from app.providers.football_data_org import FootballDataOrgProvider
from app.providers.api_ninjas import ApiNinjasProvider
from app.providers.sportmonks import SportmonksProvider
from app.providers.betika_odds import BetikaOddsProvider


_football_provider: Optional[FootballDataProvider] = None
_odds_provider: Optional[OddsProvider] = None


def get_football_provider() -> FootballDataProvider:
    """Get the configured football data provider."""
    global _football_provider
    
    if _football_provider is not None:
        return _football_provider
    
    settings = get_settings()
    
    if settings.football_data_provider == "api_football":
        _football_provider = APIFootballProvider(settings.api_football_key)
    elif settings.football_data_provider == "football_data_org":
        _football_provider = FootballDataOrgProvider()
    elif settings.football_data_provider == "api_ninjas":
        _football_provider = ApiNinjasProvider()
    elif settings.football_data_provider == "sportmonks":
        _football_provider = SportmonksProvider()
    else:
        raise ValueError(f"Unknown football data provider: {settings.football_data_provider}")
    
    return _football_provider


def get_odds_provider() -> OddsProvider:
    """Get the configured odds provider."""
    global _odds_provider
    
    if _odds_provider is not None:
        return _odds_provider
    
    settings = get_settings()
    
    if settings.odds_provider == "the_odds_api":
        _odds_provider = TheOddsAPIProvider(settings.odds_api_key)
    elif settings.odds_provider == "betika":
        _odds_provider = BetikaOddsProvider()
    elif settings.odds_provider == "the_odd_api":
        # TODO: Implement The Odd API provider
        raise NotImplementedError("The Odd API provider not yet implemented")
    else:
        raise ValueError(f"Unknown odds provider: {settings.odds_provider}")
    
    return _odds_provider


async def close_providers():
    """Close provider connections."""
    global _football_provider, _odds_provider
    
    if _football_provider and hasattr(_football_provider, 'close'):
        await _football_provider.close()
    if _odds_provider and hasattr(_odds_provider, 'close'):
        await _odds_provider.close()
    
    _football_provider = None
    _odds_provider = None