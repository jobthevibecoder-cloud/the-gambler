#!/usr/bin/env python3
"""
Provider Coverage Probe Script

Tests configured football data and odds providers to document:
- Available competitions/leagues
- Field coverage (fixtures, events, stats, lineups, player data)
- Update cadence and rate limits
- Kenyan bookmaker odds availability
- Latency and reliability

Outputs: docs/PROVIDER_COVERAGE.md
"""

import asyncio
import os
import sys
from datetime import datetime
from pathlib import Path

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.config import get_settings
from app.providers.factory import get_football_provider, get_odds_provider, close_providers


async def probe_football_provider(provider_name: str, provider):
    """Probe a football data provider for coverage."""
    print(f"\n{'='*60}")
    print(f"Probing {provider_name} ({provider.provider_name})")
    print(f"{'='*60}")
    
    results = {
        "provider": provider_name,
        "provider_class": provider.provider_name,
        "timestamp": datetime.now().isoformat(),
        "competitions": [],
        "live_fixtures": 0,
        "sample_fixture": None,
        "events_coverage": False,
        "team_stats_coverage": False,
        "player_stats_coverage": False,
        "lineup_coverage": False,
        "rate_limit_info": {},
        "errors": []
    }
    
    try:
        # Get competitions
        print("  Getting competitions...")
        competitions = await provider.get_competitions()
        results["competitions"] = competitions
        print(f"  Found {len(competitions)} competitions: {competitions[:10]}...")
        
        # Get live fixtures
        print("  Getting live fixtures...")
        live_fixtures = await provider.get_live_fixtures()
        results["live_fixtures"] = len(live_fixtures)
        print(f"  Found {len(live_fixtures)} live fixtures")
        
        if live_fixtures:
            # Test detailed fixture data
            fixture = live_fixtures[0]
            results["sample_fixture"] = {
                "fixture_id": fixture.fixture_id,
                "competition": fixture.competition_name,
                "home": fixture.home_team_name,
                "away": fixture.away_team_name,
                "status": fixture.status.value,
                "minute": fixture.match_minute,
                "score": f"{fixture.score_home}-{fixture.score_away}",
            }
            print(f"  Sample: {fixture.home_team_name} vs {fixture.away_team_name} ({fixture.status.value} {fixture.match_minute}')")
            
            # Test events
            print("  Testing events...")
            try:
                events = await provider.get_fixture_events(fixture.fixture_id)
                results["events_coverage"] = len(events) > 0
                print(f"    Events: {len(events)}")
            except Exception as e:
                results["errors"].append(f"events: {e}")
                print(f"    Events: ERROR - {e}")
            
            # Test team stats
            print("  Testing team stats...")
            try:
                stats = await provider.get_team_stats(fixture.fixture_id)
                results["team_stats_coverage"] = len(stats) > 0
                print(f"    Team stats: {len(stats)}")
            except Exception as e:
                results["errors"].append(f"team_stats: {e}")
                print(f"    Team stats: ERROR - {e}")
            
            # Test player stats
            print("  Testing player stats...")
            try:
                stats = await provider.get_player_stats(fixture.fixture_id)
                results["player_stats_coverage"] = len(stats) > 0
                print(f"    Player stats: {len(stats)}")
            except Exception as e:
                results["errors"].append(f"player_stats: {e}")
                print(f"    Player stats: ERROR - {e}")
            
            # Test lineup
            print("  Testing lineup...")
            try:
                lineup = await provider.get_lineup(fixture.fixture_id)
                results["lineup_coverage"] = lineup is not None
                print(f"    Lineup: {'YES' if lineup else 'NO'}")
            except Exception as e:
                results["errors"].append(f"lineup: {e}")
                print(f"    Lineup: ERROR - {e}")
        
        # Test fixture details
        if live_fixtures:
            print("  Testing fixture details...")
            try:
                detail = await provider.get_fixture_details(live_fixtures[0].fixture_id)
                print(f"    Detail: {'OK' if detail else 'NONE'}")
            except Exception as e:
                results["errors"].append(f"fixture_details: {e}")
                print(f"    Detail: ERROR - {e}")
        
    except Exception as e:
        results["errors"].append(f"general: {e}")
        print(f"  GENERAL ERROR: {e}")
    
    return results


async def probe_odds_provider(provider_name: str, provider):
    """Probe an odds provider for coverage."""
    print(f"\n{'='*60}")
    print(f"Probing {provider_name} ({provider.provider_name})")
    print(f"{'='*60}")
    
    results = {
        "provider": provider_name,
        "provider_class": provider.provider_name,
        "timestamp": datetime.now().isoformat(),
        "bookmakers": [],
        "kenyan_bookmakers": [],
        "sample_odds": None,
        "errors": []
    }
    
    try:
        # Get bookmakers
        print("  Getting bookmakers...")
        bookmakers = await provider.get_bookmakers()
        results["bookmakers"] = bookmakers
        print(f"  Found {len(bookmakers)} bookmakers: {bookmakers[:20]}...")
        
        # Check for Kenyan bookmakers
        kenyan_keywords = ["sportpesa", "betika", "odibets", "pepeta", "sportybet", "yowin", "finix", "bongobongo", "gamemania", "wezabet", "betnare"]
        kenyan_found = [b for b in bookmakers if any(k in b.lower() for k in kenyan_keywords)]
        results["kenyan_bookmakers"] = kenyan_found
        print(f"  Kenyan bookmakers found: {kenyan_found if kenyan_found else 'NONE'}")
        
        # Test odds for a sample fixture if we have live fixtures
        # (This would need a fixture ID from football provider)
        
    except Exception as e:
        results["errors"].append(f"general: {e}")
        print(f"  GENERAL ERROR: {e}")
    
    return results


async def main():
    """Run provider coverage probes."""
    print("Provider Coverage Probe")
    print(f"Started at {datetime.now().isoformat()}")
    
    settings = get_settings()
    print(f"Configured football provider: {settings.football_data_provider}")
    print(f"Configured odds provider: {settings.odds_provider}")
    
    football_results = []
    odds_results = []
    
    # Probe football provider
    try:
        football_provider = get_football_provider()
        result = await probe_football_provider(settings.football_data_provider, football_provider)
        football_results.append(result)
    except Exception as e:
        print(f"Failed to init football provider: {e}")
        football_results.append({
            "provider": settings.football_data_provider,
            "error": str(e),
            "timestamp": datetime.now().isoformat()
        })
    
    # Probe odds provider
    try:
        odds_provider = get_odds_provider()
        result = await probe_odds_provider(settings.odds_provider, odds_provider)
        odds_results.append(result)
    except Exception as e:
        print(f"Failed to init odds provider: {e}")
        odds_results.append({
            "provider": settings.odds_provider,
            "error": str(e),
            "timestamp": datetime.now().isoformat()
        })
    
    # Close providers
    await close_providers()
    
    # Generate report
    report_path = Path(__file__).parent.parent / "docs" / "PROVIDER_COVERAGE.md"
    report_path.parent.mkdir(exist_ok=True)
    
    with open(report_path, "w") as f:
        f.write("# Provider Coverage Report\n\n")
        f.write(f"**Generated:** {datetime.now().isoformat()}\n")
        f.write(f"**Configured Football Provider:** {settings.football_data_provider}\n")
        f.write(f"**Configured Odds Provider:** {settings.odds_provider}\n\n")
        
        f.write("## Football Data Provider Results\n\n")
        for r in football_results:
            f.write(f"### {r.get('provider', 'Unknown')} ({r.get('provider_class', 'Unknown')})\n\n")
            f.write(f"- **Timestamp:** {r.get('timestamp', 'N/A')}\n")
            f.write(f"- **Competitions:** {len(r.get('competitions', []))} available\n")
            f.write(f"- **Live Fixtures:** {r.get('live_fixtures', 0)} found\n")
            
            if r.get('sample_fixture'):
                s = r['sample_fixture']
                f.write(f"- **Sample Fixture:** {s['home']} vs {s['away']} ({s['competition']}) - {s['status']} {s['minute']}' {s['score']}\n")
            
            f.write(f"- **Events Coverage:** {'✅' if r.get('events_coverage') else '❌'}\n")
            f.write(f"- **Team Stats Coverage:** {'✅' if r.get('team_stats_coverage') else '❌'}\n")
            f.write(f"- **Player Stats Coverage:** {'✅' if r.get('player_stats_coverage') else '❌'}\n")
            f.write(f"- **Lineup Coverage:** {'✅' if r.get('lineup_coverage') else '❌'}\n")
            
            if r.get('errors'):
                f.write(f"- **Errors:**\n")
                for err in r['errors']:
                    f.write(f"  - {err}\n")
            f.write("\n")
        
        f.write("## Odds Provider Results\n\n")
        for r in odds_results:
            f.write(f"### {r.get('provider', 'Unknown')} ({r.get('provider_class', 'Unknown')})\n\n")
            f.write(f"- **Timestamp:** {r.get('timestamp', 'N/A')}\n")
            f.write(f"- **Bookmakers:** {len(r.get('bookmakers', []))} total\n")
            
            kenyan = r.get('kenyan_bookmakers', [])
            if kenyan:
                f.write(f"- **Kenyan Bookmakers:** {'✅'} {', '.join(kenyan)}\n")
            else:
                f.write(f"- **Kenyan Bookmakers:** {'❌'} None found\n")
            
            if r.get('errors'):
                f.write(f"- **Errors:**\n")
                for err in r['errors']:
                    f.write(f"  - {err}\n")
            f.write("\n")
        
        f.write("## Summary & Recommendations\n\n")
        f.write("- Add API keys to `.env` to enable live data\n")
        f.write("- Verify Kenyan bookmaker coverage with The Odds API\n")
        f.write("- Consider multiple football providers for redundancy\n")
        f.write("- Monitor rate limits and implement backoff\n")
    
    print(f"\nReport written to: {report_path}")


if __name__ == "__main__":
    asyncio.run(main())