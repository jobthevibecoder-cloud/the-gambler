#!/usr/bin/env python3
"""
Run V2 model on today's Betika matches with 30 KSH starting balance
"""

import asyncio
import sys
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Dict, Optional
from dataclasses import dataclass

sys.path.insert(0, str(Path(__file__).parent.parent))

import numpy as np
import pandas as pd

from app.evaluation.backtest import BacktestEngine
from app.services.v2_analysis import create_v2_analysis_service
from app.providers.factory import get_odds_provider, get_football_provider

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


@dataclass
class TodaysBet:
    fixture_id: str
    date: str
    competition: str
    home_team: str
    away_team: str
    kickoff: str
    home_pct: float
    away_pct: float
    prediction: str
    betika_home_odds: float
    betika_draw_odds: float
    betika_away_odds: float
    stake: float
    market_odds: float
    edge: float


class V2TodaysSimulator:
    """Run V2 model against today's Betika matches."""

    def __init__(self, starting_balance: float = 30.0):
        self.engine = BacktestEngine()
        self.v2_service = create_v2_analysis_service()
        self.odds_provider = get_odds_provider()
        self.football_provider = get_football_provider()
        self.starting_balance = starting_balance
        self.balance = starting_balance
        self.bets: List = []

        # Betting parameters
        self.min_stake = 1.0
        self.max_stake_pct = 0.10
        self.min_edge = 0.03
        self.kelly_fraction = 0.25

    async def initialize(self):
        """Initialize providers and download today's data."""
        logger.info("Initializing providers...")

        # Get Betika odds for today
        logger.info("Fetching ALL Betika prematch odds with team names...")
        self.betika_matches = await self.odds_provider.get_all_prematch_odds()
        
        # Filter to today
        today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        self.today_matches = [m for m in self.betika_matches if m.get('start_time', '').startswith(today)]
        logger.info(f"Today matches: {len(self.today_matches)}")

        # Build odds lookup by team names
        self.betika_lookup = {}
        for m in self.today_matches:
            key = f"{m['home_team'].lower().strip()}_{m['away_team'].lower().strip()}"
            self.betika_lookup[key] = m
            rev_key = f"{m['away_team'].lower().strip()}_{m['home_team'].lower().strip()}"
            self.betika_lookup[rev_key] = m

        # Download competition data for today's matches
        # Get unique competitions from today's matches
        # We'll download the major ones we have data for
        competitions = ["ENG_1", "ESP_1", "GER_1", "ITA_1", "FRA_1", "NED_1", "POR_1"]
        for comp in competitions:
            logger.info(f"Downloading {comp} data...")
            try:
                self.engine.download_competition_data(comp, "2627")
            except Exception as e:
                logger.warning(f"Could not download {comp}: {e}")

    def _calculate_edge(self, model_pct: float, market_odds: float) -> float:
        """Calculate edge: model probability - market implied probability."""
        if market_odds <= 1:
            return -1
        market_prob = 1 / market_odds
        return (model_pct / 100) - market_prob

    def _calculate_kelly_stake(self, model_pct: float, market_odds: float, balance: float) -> float:
        """Calculate Kelly stake."""
        if market_odds <= 1:
            return 0

        market_prob = 1 / market_odds
        model_prob = model_pct / 100

        if model_prob <= market_prob:
            return 0

        kelly = (model_prob * market_odds - 1) / (market_odds - 1)
        kelly = max(0, min(kelly, 0.25))

        stake = balance * kelly * 0.25
        stake = max(1.0, min(stake, balance * 0.10))
        stake = min(stake, balance)

        return round(stake, 2)

    def _get_betika_odds(self, home_team: str, away_team: str) -> tuple:
        """Get Betika odds for a fixture by matching team names."""
        # Try exact match first
        key = f"{home_team.lower().strip()}_{away_team.lower().strip()}"
        if key in self.betika_lookup:
            m = self.betika_lookup[key]
            return float(m['home_odd']), float(m['draw_odd']), float(m['away_odd'])

        # Try reverse
        rev_key = f"{away_team.lower().strip()}_{home_team.lower().strip()}"
        if rev_key in self.betika_lookup:
            m = self.betika_lookup[rev_key]
            return float(m['away_odd']), float(m['draw_odd']), float(m['home_odd'])

        # Fuzzy matching
        home_norm = home_team.lower().strip().replace("'", "").replace(" ", "")
        away_norm = away_team.lower().strip().replace("'", "").replace(" ", "")

        for key, m in self.betika_lookup.items():
            if (home_norm in key.replace(" ", "") or key.replace(" ", "") in home_norm) and \
               (away_norm in key.replace(" ", "") or key.replace(" ", "") in away_norm):
                return float(m['home_odd']), float(m['draw_odd']), float(m['away_odd'])

        return None, None, None

    async def _find_sportmonks_fixture(self, home_team: str, away_team: str, match_date: str):
        """Try to find the fixture in Sportmonks data."""
        # Search for teams in Sportmonks
        home_results = await self.football_provider.search_teams(home_team)
        away_results = await self.football_provider.search_teams(away_team)
        
        if not home_results or not away_results:
            return None
            
        # Get the best match for each team
        home_team_sm = home_results[0]
        away_team_sm = away_results[0]
        
        logger.info(f"Sportmonks teams: {home_team_sm.name} (ID: {home_team_sm.team_id}) vs {away_team_sm.name} (ID: {away_team_sm.team_id})")
        
        # Try to get fixtures for today for these teams
        # We'll need to check competition fixtures
        return home_team_sm, away_team_sm

    async def run_today_simulation(self):
        """Run simulation for today's matches."""
        logger.info("Starting today's simulation...")

        all_bets = []

        # Explicit team name mappings from Betika to CSV data
        team_mappings = {
            'ENG_1': {
                'Coventry City': 'Coventry',
                'Ipswich': 'Ipswich',
                'Leeds United': 'Leeds',
                'Manchester United': 'Man Utd',
                'Manchester City': 'Man City',
                'Tottenham': 'Spurs',
                'Nottingham Forest': "Nott'm Forest",
                'Brighton': 'Brighton',
                'Crystal Palace': 'Crystal Palace',
                'Fulham': 'Fulham',
                'Brentford': 'Brentford',
                'Bournemouth': 'Bournemouth',
                'Everton': 'Everton',
                'Liverpool': 'Liverpool',
                'Arsenal': 'Arsenal',
                'Chelsea': 'Chelsea',
                'Newcastle': 'Newcastle',
                'Aston Villa': 'Aston Villa',
                'Sunderland': 'Sunderland',
                'Hull City': 'Hull',
                'West Ham': 'West Ham',
                'Wolves': 'Wolves',
                'Leicester': 'Leicester',
            },
            'ITA_1': {
                'Inter Milan': 'Internazionale',
                'Genoa': 'Genoa',
                'AC Milan': 'Milan',
                'Juventus': 'Juventus',
                'Napoli': 'Napoli',
                'Roma': 'Roma',
                'Lazio': 'Lazio',
                'Atalanta': 'Atalanta',
                'Fiorentina': 'Fiorentina',
                'Bologna': 'Bologna',
                'Torino': 'Torino',
                'Udinese': 'Udinese',
                'Sassuolo': 'Sassuolo',
                'Monza': 'Monza',
                'Cagliari': 'Cagliari',
                'Verona': 'Verona',
                'Empoli': 'Empoli',
                'Salernitana': 'Salernitana',
                'Lecce': 'Lecce',
                'Frosinone': 'Frosinone',
            },
            'GER_1': {
                'Bayern Munich': 'FC Bayern München',
                'Borussia Dortmund': 'Borussia Dortmund',
                'RB Leipzig': 'RB Leipzig',
                'Bayer Leverkusen': 'Bayer 04 Leverkusen',
                'Eintracht Frankfurt': 'Eintracht Frankfurt',
                'VfB Stuttgart': 'VfB Stuttgart',
                'Borussia Mönchengladbach': 'Borussia Mönchengladbach',
                'Freiburg': 'SC Freiburg',
                'Wolfsburg': 'VfL Wolfsburg',
                'Mainz': '1. FSV Mainz 05',
                'Union Berlin': '1. FC Union Berlin',
                'Augsburg': 'FC Augsburg',
                'Hoffenheim': 'TSG Hoffenheim',
                'Werder Bremen': 'SV Werder Bremen',
                'St. Pauli': 'FC St. Pauli',
                'Heidenheim': '1. FC Heidenheim',
                'Bochum': 'VfL Bochum',
                'Darmstadt': 'SV Darmstadt 98',
            },
            'ESP_1': {
                'Real Madrid': 'Real Madrid',
                'Barcelona': 'FC Barcelona',
                'Atletico Madrid': 'Atlético de Madrid',
                'Athletic Bilbao': 'Athletic Club',
                'Real Sociedad': 'Real Sociedad',
                'Villarreal': 'Villarreal CF',
                'Real Betis': 'Real Betis',
                'Osasuna': 'CA Osasuna',
                'Celta Vigo': 'Celta',
                'Valencia': 'Valencia CF',
                'Sevilla': 'Sevilla FC',
                'Getafe': 'Getafe CF',
                'Rayo Vallecano': 'Rayo Vallecano',
                'Mallorca': 'RCD Mallorca',
                'Girona': 'Girona FC',
                'Las Palmas': 'UD Las Palmas',
                'Alaves': 'Deportivo Alavés',
                'Espanyol': 'RCD Espanyol de Barcelona',
                'Cadiz': 'Cádiz CF',
            },
            'FRA_1': {
                'PSG': 'Paris Saint-Germain',
                'Marseille': 'Olympique de Marseille',
                'Lyon': 'Olympique Lyonnais',
                'Monaco': 'AS Monaco',
                'Lille': 'LOSC Lille',
                'Rennes': 'Stade Rennais FC',
                'Nice': 'OGC Nice',
                'Lens': 'RC Lens',
                'Reims': 'Stade de Reims',
                'Brest': 'Stade Brestois 29',
                'Toulouse': 'Toulouse FC',
                'Montpellier': 'Montpellier HSC',
                'Nantes': 'FC Nantes',
                'Strasbourg': 'RC Strasbourg Alsace',
                'Auxerre': 'AJ Auxerre',
                'Angers': 'Angers SCO',
                'Le Havre': 'Havre Athletic Club',
                'Metz': 'FC Metz',
            },
            'NED_1': {
                'Ajax': 'Ajax',
                'PSV': 'PSV',
                'Feyenoord': 'Feyenoord',
                'AZ': 'AZ',
                'Twente': 'FC Twente',
                'Utrecht': 'FC Utrecht',
                'Groningen': 'FC Groningen',
                'Heerenveen': 'sc Heerenveen',
                'Sparta Rotterdam': 'Sparta Rotterdam',
                'Zwolle': 'PEC Zwolle',
                'NEC': 'N.E.C. Nijmegen',
                'Fortuna Sittard': 'Fortuna Sittard',
                'Go Ahead Eagles': 'Go Ahead Eagles',
                'Heracles': 'Heracles Almelo',
                'Almere City': 'Almere City FC',
                'RKC Waalwijk': 'RKC Waalwijk',
                'Excelsior': 'Excelsior Rotterdam',
                'Volendam': 'FC Volendam',
            },
            'POR_1': {
                'Benfica': 'SL Benfica',
                'Porto': 'FC Porto',
                'Sporting CP': 'Sporting CP',
                'Braga': 'SC Braga',
                'Vitoria Guimaraes': 'Vitória SC',
                'Famalicao': 'FC Famalicão',
                'Moreirense': 'Moreirense FC',
                'Arouca': 'FC Arouca',
                'Casa Pia': 'Casa Pia AC',
                'Estoril': 'Estoril Praia',
                'Rio Ave': 'Rio Ave FC',
                'Gil Vicente': 'Gil Vicente FC',
                'Chaves': 'GD Chaves',
                'Portimonense': 'Portimonense SC',
                'Vizela': 'FC Vizela',
                'Aves': 'CD Aves',
                'Boavista': 'Boavista FC',
                'Nacional': 'CD Nacional',
            },
        }

        def find_latest_with_shots(matches_df, comp_code, team_name):
            """Find the most recent match with non-zero shots."""
            for _, row in matches_df.iloc[::-1].iterrows():
                match = self.engine.parse_match_row(row, comp_code, None)
                if match and (match.home_shots > 0 or match.away_shots > 0):
                    return row, match
            return None, None

        for m in self.today_matches:
            home_team = m['home_team']
            away_team = m['away_team']
            kickoff = m['start_time']
            
            logger.info(f"\nAnalyzing: {home_team} vs {away_team} at {kickoff}")
            
            # Get Betika odds
            betika_home, betika_draw, betika_away = self._get_betika_odds(home_team, away_team)
            
            if not betika_home:
                logger.info(f"  No odds found for {home_team} vs {away_team}")
                continue
            
            # Search across all competitions with explicit mappings
            match_found = False
            
            for comp_code in ["ENG_1", "ESP_1", "GER_1", "ITA_1", "FRA_1", "NED_1", "POR_1"]:
                results_df, _, goals_df = self.engine.load_competition_data(comp_code, "2627")
                if results_df.empty:
                    continue
                
                # Check if we have mappings for both teams in this competition
                if comp_code not in team_mappings:
                    continue
                
                comp_mappings = team_mappings[comp_code]
                if home_team not in comp_mappings or away_team not in comp_mappings:
                    continue
                
                home_csv_team = comp_mappings[home_team]
                away_csv_team = comp_mappings[away_team]
                
                logger.info(f"  Matched to {comp_code}: {home_csv_team} vs {away_csv_team}")
                
                results_df['date'] = pd.to_datetime(results_df['date'])
                
                # First, try to find head-to-head match
                h2h = results_df[
                    ((results_df['home'].str.contains(home_csv_team, case=False, na=False, regex=False)) & 
                     (results_df['away'].str.contains(away_csv_team, case=False, na=False, regex=False))) |
                    ((results_df['home'].str.contains(away_csv_team, case=False, na=False, regex=False)) & 
                     (results_df['away'].str.contains(home_csv_team, case=False, na=False, regex=False)))
                ]
                
                if not h2h.empty:
                    # Use the most recent head-to-head match with shots
                    latest_h2h_row, match = find_latest_with_shots(h2h, comp_code, home_csv_team)
                    if match:
                        logger.info(f"  Using H2H: {latest_h2h_row['date']} {latest_h2h_row['home']} vs {latest_h2h_row['away']}")
                    else:
                        continue
                else:
                    # No head-to-head, use latest home team match with shots
                    home_matches = results_df[
                        (results_df['home'].str.contains(home_csv_team, case=False, na=False, regex=False)) |
                        (results_df['away'].str.contains(home_csv_team, case=False, na=False, regex=False))
                    ]
                    latest_home_row, match = find_latest_with_shots(home_matches, comp_code, home_csv_team)
                    if not match:
                        logger.info(f"  No recent match with shots for {home_csv_team}")
                        continue
                    logger.info(f"  Using home team latest: {latest_home_row['date']} {latest_home_row['home']} vs {latest_home_row['away']}")
                
                if match and (match.home_shots > 0 or match.away_shots > 0):
                    # Simulate at 70 minutes
                    features = self.engine.simulate_match_at_minute(match, 70)
                    if features:
                        model_probs_dict = self.engine.model.predict(features)
                        model_probs = [model_probs_dict["home"], model_probs_dict["draw"], model_probs_dict["away"]]
                        
                        # V2 two-team percentages
                        home_pct = model_probs[0] * 100 + model_probs[1] * 50
                        away_pct = model_probs[2] * 100 + model_probs[1] * 50
                        total = home_pct + away_pct
                        home_pct = (home_pct / total) * 100
                        away_pct = (away_pct / total) * 100
                        
                        # V2 prediction logic
                        if abs(home_pct - away_pct) < 2.0:
                            prediction = "draw"
                        elif home_pct > away_pct:
                            prediction = "home"
                        else:
                            prediction = "away"
                        
                        # Determine market odds based on prediction
                        if prediction == "home":
                            market_odds = betika_home
                            model_pct = home_pct
                        elif prediction == "away":
                            market_odds = betika_away
                            model_pct = away_pct
                        else:
                            market_odds = betika_draw
                            model_pct = 100 - home_pct - away_pct
                        
                        # Check edge
                        edge = self._calculate_edge(model_pct, market_odds)
                        
                        if edge >= self.min_edge:
                            stake = self._calculate_kelly_stake(model_pct, market_odds, self.balance)
                            
                            if stake >= 1.0 and stake <= self.balance:
                                bet = TodaysBet(
                                    fixture_id=f"{home_team}_{away_team}_{kickoff}",
                                    date=kickoff.split()[0],
                                    competition=comp_code,
                                    home_team=home_team,
                                    away_team=away_team,
                                    kickoff=kickoff,
                                    home_pct=round(home_pct, 1),
                                    away_pct=round(away_pct, 1),
                                    prediction=prediction,
                                    betika_home_odds=betika_home,
                                    betika_draw_odds=betika_draw,
                                    betika_away_odds=betika_away,
                                    stake=stake,
                                    market_odds=market_odds,
                                    edge=edge
                                )
                                all_bets.append(bet)
                                
                                logger.info(f"  BET: {home_team} vs {away_team}")
                                logger.info(f"    V2: Home {home_pct:.1f}% - Away {away_pct:.1f}%")
                                logger.info(f"    Prediction: {prediction}")
                                logger.info(f"    Betika odds: {betika_home}/{betika_draw}/{betika_away}")
                                logger.info(f"    Market odds: {market_odds:.2f} | Model: {model_pct:.1f}% | Edge: {edge*100:.1f}%")
                                logger.info(f"    Stake: {stake:.2f} KSH")
                                match_found = True
                                break
            
            if not match_found:
                logger.info(f"  No matching historical data found or no edge")

        logger.info(f"\nTotal bets placed: {len(all_bets)}")
        return all_bets

async def run_today_30ksh():
    """Run today's simulation with 30 KSH starting balance."""
    simulator = V2TodaysSimulator(starting_balance=30.0)
    await simulator.initialize()
    bets = await simulator.run_today_simulation()

    # Summary
    if not bets:
        logger.info("No bets placed")
        return

    print("\n=== TODAY'S V2 PREDICTIONS (30 KSH START) ===")
    print(f"Starting balance: 30.00 KSH")
    print(f"Total bets: {len(bets)}")
    
    total_stake = 0
    for b in bets:
        total_stake += b.stake
        print(f"\n{b.home_team} vs {b.away_team} ({b.competition})")
        print(f"  Kickoff: {b.kickoff}")
        print(f"  V2: Home {b.home_pct}% - Away {b.away_pct}%")
        print(f"  Prediction: {b.prediction.upper()}")
        print(f"  Betika 1X2: {b.betika_home_odds}/{b.betika_draw_odds}/{b.betika_away_odds}")
        print(f"  Market odds: {b.market_odds:.2f} | Model: {b.home_pct if b.prediction=='home' else b.away_pct:.1f}% | Edge: {b.edge*100:.1f}%")
        print(f"  Stake: {b.stake:.2f} KSH")
    
    print(f"\nTotal stake: {total_stake:.2f} KSH")
    print(f"Remaining balance: {30.0 - total_stake:.2f} KSH")

    # Save results
    output_dir = Path("./data/today_predictions")
    output_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    bets_data = []
    for b in bets:
        bets_data.append({
            'fixture_id': b.fixture_id,
            'date': b.date,
            'competition': b.competition,
            'home_team': b.home_team,
            'away_team': b.away_team,
            'kickoff': b.kickoff,
            'home_pct': b.home_pct,
            'away_pct': b.away_pct,
            'prediction': b.prediction,
            'betika_home_odds': b.betika_home_odds,
            'betika_draw_odds': b.betika_draw_odds,
            'betika_away_odds': b.betika_away_odds,
            'stake': b.stake,
            'market_odds': b.market_odds,
            'edge_pct': round(b.edge * 100, 1),
        })

    bets_df = pd.DataFrame(bets_data)
    bets_df.to_csv(output_dir / f"today_bets_{timestamp}.csv", index=False)

    summary = {
        "starting_balance": 30.0,
        "total_bets": len(bets),
        "total_stake": total_stake,
        "remaining_balance": 30.0 - total_stake,
        "timestamp": datetime.now().isoformat(),
        "bets": bets_data
    }

    with open(output_dir / f"today_summary_{timestamp}.json", "w") as f:
        json.dump(summary, f, indent=2, default=str)

    print(f"\nResults saved to {output_dir}")


if __name__ == "__main__":
    asyncio.run(run_today_30ksh())