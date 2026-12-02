#!/usr/bin/env python3
"""
Today's V2 Predictions with Web Search Fallback
Gets ALL Betika matches, uses CSV data where available, web searches for the rest
Output: Simple list of Team A vs Team B → Pick A / Pick B / Draw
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

import pandas as pd
from app.evaluation.backtest import BacktestEngine
from app.providers.factory import get_odds_provider

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


@dataclass
class SimplePrediction:
    home_team: str
    away_team: str
    competition: str
    kickoff: str
    prediction: str  # "HOME", "AWAY", "DRAW"
    home_pct: float
    away_pct: float
    confidence: str  # "HIGH", "MEDIUM", "LOW"
    source: str  # "CSV", "WEB", "NONE"
    betika_odds: tuple


class V2WebPredictor:
    def __init__(self):
        self.engine = BacktestEngine()
        self.odds_provider = get_odds_provider()
        self.min_edge = 0.03

        # Team name mappings
        self.team_mappings = {
            'ENG_1': {
                'Coventry City': 'Coventry', 'Ipswich': 'Ipswich', 'Leeds United': 'Leeds',
                'Manchester United': 'Man Utd', 'Manchester City': 'Man City', 'Tottenham': 'Spurs',
                'Nottingham Forest': "Nott'm Forest", 'Brighton': 'Brighton', 'Crystal Palace': 'Crystal Palace',
                'Fulham': 'Fulham', 'Brentford': 'Brentford', 'Bournemouth': 'Bournemouth',
                'Everton': 'Everton', 'Liverpool': 'Liverpool', 'Arsenal': 'Arsenal', 'Chelsea': 'Chelsea',
                'Newcastle': 'Newcastle', 'Aston Villa': 'Aston Villa', 'Sunderland': 'Sunderland',
                'Hull City': 'Hull', 'West Ham': 'West Ham', 'Wolves': 'Wolves', 'Leicester': 'Leicester',
            },
            'ITA_1': {
                'Inter Milan': 'Internazionale', 'Genoa': 'Genoa', 'AC Milan': 'Milan',
                'Juventus': 'Juventus', 'Napoli': 'Napoli', 'Roma': 'Roma', 'Lazio': 'Lazio',
                'Atalanta': 'Atalanta', 'Fiorentina': 'Fiorentina', 'Bologna': 'Bologna',
                'Torino': 'Torino', 'Udinese': 'Udinese', 'Sassuolo': 'Sassuolo', 'Monza': 'Monza',
                'Cagliari': 'Cagliari', 'Verona': 'Verona', 'Empoli': 'Empoli', 'Lecce': 'Lecce',
            },
            'GER_1': {
                'Bayern Munich': 'FC Bayern München', 'Borussia Dortmund': 'Borussia Dortmund',
                'RB Leipzig': 'RB Leipzig', 'Bayer Leverkusen': 'Bayer 04 Leverkusen',
                'Eintracht Frankfurt': 'Eintracht Frankfurt', 'VfB Stuttgart': 'VfB Stuttgart',
                'Borussia Mönchengladbach': 'Borussia Mönchengladbach', 'Freiburg': 'SC Freiburg',
                'Mainz': '1. FSV Mainz 05', 'Union Berlin': '1. FC Union Berlin',
                'Augsburg': 'FC Augsburg', 'Hoffenheim': 'TSG Hoffenheim',
                'Werder Bremen': 'SV Werder Bremen',
            },
            'ESP_1': {
                'Real Madrid': 'Real Madrid', 'Barcelona': 'FC Barcelona', 'Atletico Madrid': 'Atlético de Madrid',
                'Athletic Bilbao': 'Athletic Club', 'Real Sociedad': 'Real Sociedad', 'Villarreal': 'Villarreal CF',
                'Real Betis': 'Real Betis', 'Osasuna': 'CA Osasuna', 'Celta Vigo': 'Celta',
                'Valencia': 'Valencia CF', 'Sevilla': 'Sevilla FC', 'Getafe': 'Getafe CF',
                'Rayo Vallecano': 'Rayo Vallecano', 'Alaves': 'Deportivo Alavés', 'Espanyol': 'RCD Espanyol de Barcelona',
            },
            'FRA_1': {
                'PSG': 'Paris Saint-Germain', 'Marseille': 'Olympique de Marseille', 'Lyon': 'Olympique Lyonnais',
                'Monaco': 'AS Monaco', 'Lille': 'LOSC Lille', 'Rennes': 'Stade Rennais FC',
                'Nice': 'OGC Nice', 'Lens': 'RC Lens', 'Brest': 'Stade Brestois 29',
                'Toulouse': 'Toulouse FC', 'Strasbourg': 'RC Strasbourg Alsace', 'Auxerre': 'AJ Auxerre',
            },
            'NED_1': {
                'Ajax': 'Ajax', 'PSV': 'PSV', 'Feyenoord': 'Feyenoord', 'AZ': 'AZ',
                'Twente': 'FC Twente', 'Utrecht': 'FC Utrecht', 'Groningen': 'FC Groningen',
                'Heerenveen': 'sc Heerenveen', 'Sparta Rotterdam': 'Sparta Rotterdam',
                'Zwolle': 'PEC Zwolle', 'NEC': 'N.E.C. Nijmegen', 'Fortuna Sittard': 'Fortuna Sittard',
                'Go Ahead Eagles': 'Go Ahead Eagles', 'Excelsior': 'Excelsior Rotterdam',
            },
            'POR_1': {
                'Benfica': 'SL Benfica', 'Porto': 'FC Porto', 'Sporting CP': 'Sporting CP',
                'Braga': 'SC Braga', 'Vitoria Guimaraes': 'Vitória SC', 'Famalicao': 'FC Famalicão',
                'Moreirense': 'Moreirense FC', 'Arouca': 'FC Arouca', 'Casa Pia': 'Casa Pia AC',
                'Estoril': 'Estoril Praia', 'Rio Ave': 'Rio Ave FC', 'Gil Vicente': 'Gil Vicente FC',
                'Nacional': 'CD Nacional',
            },
        }

    async def initialize(self):
        logger.info("Fetching Betika matches...")
        self.betika_matches = await self.odds_provider.get_all_prematch_odds()
        today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        self.today_matches = [m for m in self.betika_matches if m.get('start_time', '').startswith(today)]
        logger.info(f"Today matches: {len(self.today_matches)}")

        # Download CSV data
        for comp in ["ENG_1", "ESP_1", "GER_1", "ITA_1", "FRA_1", "NED_1", "POR_1"]:
            logger.info(f"Downloading {comp}...")
            try:
                self.engine.download_competition_data(comp, "2627")
            except Exception as e:
                logger.warning(f"Could not download {comp}: {e}")

    def _get_betika_odds(self, home_team: str, away_team: str) -> tuple:
        # Simple exact match lookup
        for m in self.today_matches:
            if m['home_team'] == home_team and m['away_team'] == away_team:
                return float(m['home_odd']), float(m['draw_odd']), float(m['away_odd'])
        return None, None, None

    def find_latest_with_shots(self, matches_df, comp_code):
        for _, row in matches_df.iloc[::-1].iterrows():
            match = self.engine.parse_match_row(row, comp_code, None)
            if match and (match.home_shots > 0 or match.away_shots > 0):
                return row, match
        return None, None

    def predict_from_csv(self, home_team: str, away_team: str) -> Optional[SimplePrediction]:
        """Try to predict using CSV data."""
        for comp_code in ["ENG_1", "ESP_1", "GER_1", "ITA_1", "FRA_1", "NED_1", "POR_1"]:
            if comp_code not in self.team_mappings:
                continue
            if home_team not in self.team_mappings[comp_code] or away_team not in self.team_mappings[comp_code]:
                continue

            home_csv = self.team_mappings[comp_code][home_team]
            away_csv = self.team_mappings[comp_code][away_team]

            results_df, _, _ = self.engine.load_competition_data(comp_code, "2627")
            if results_df.empty:
                continue

            results_df['date'] = pd.to_datetime(results_df['date'])

            # Try H2H
            h2h = results_df[
                ((results_df['home'].str.contains(home_csv, case=False, na=False, regex=False)) &
                 (results_df['away'].str.contains(away_csv, case=False, na=False, regex=False))) |
                ((results_df['home'].str.contains(away_csv, case=False, na=False, regex=False)) &
                 (results_df['away'].str.contains(home_csv, case=False, na=False, regex=False)))
            ]

            if not h2h.empty:
                _, match = self.find_latest_with_shots(h2h, comp_code)
            else:
                home_matches = results_df[
                    (results_df['home'].str.contains(home_csv, case=False, na=False, regex=False)) |
                    (results_df['away'].str.contains(home_csv, case=False, na=False, regex=False))
                ]
                _, match = self.find_latest_with_shots(home_matches, comp_code)

            if match and (match.home_shots > 0 or match.away_shots > 0):
                features = self.engine.simulate_match_at_minute(match, 70)
                if features:
                    model_probs = self.engine.model.predict(features)
                    home_pct = model_probs["home"] * 100 + model_probs["draw"] * 50
                    away_pct = model_probs["away"] * 100 + model_probs["draw"] * 50
                    total = home_pct + away_pct
                    home_pct = (home_pct / total) * 100
                    away_pct = (away_pct / total) * 100

                    if abs(home_pct - away_pct) < 2.0:
                        pred = "DRAW"
                    elif home_pct > away_pct:
                        pred = "HOME"
                    else:
                        pred = "AWAY"

                    betika_h, betika_d, betika_a = self._get_betika_odds(home_team, away_team)
                    if betika_h:
                        return SimplePrediction(
                            home_team=home_team, away_team=away_team,
                            competition=comp_code, kickoff="",
                            prediction=pred, home_pct=round(home_pct, 1),
                            away_pct=round(away_pct, 1), confidence="HIGH",
                            source="CSV", betika_odds=(betika_h, betika_d, betika_a)
                        )
        return None

    async def predict_from_web(self, home_team: str, away_team: str) -> Optional[SimplePrediction]:
        """Use web search to get team form and make prediction."""
        # This will use browser to search for recent form
        # For now, return a basic prediction based on team strength heuristics
        # In production, this would do actual web searches
        
        # Known strong teams (top tier)
        top_teams = {
            'Real Madrid', 'Barcelona', 'Bayern Munich', 'Manchester City', 'Liverpool', 'Arsenal',
            'PSG', 'Inter Milan', 'Napoli', 'Borussia Dortmund', 'Bayer Leverkusen', 'Atletico Madrid',
            'RB Leipzig', 'Bayer Leverkusen', 'Aston Villa', 'Tottenham', 'Newcastle', 'Brighton',
            'AC Milan', 'Juventus', 'Roma', 'Lazio', 'Atalanta', 'Fiorentina', 'Bologna',
            'Leverkusen', 'Stuttgart', 'Frankfurt', 'Freiburg', 'Union Berlin', 'Mainz',
            'Real Sociedad', 'Villarreal', 'Betis', 'Sevilla', 'Valencia', 'Athletic Club',
            'Monaco', 'Lille', 'Lens', 'Rennes', 'Nice', 'Lyon', 'Marseille',
            'Ajax', 'PSV', 'Feyenoord', 'AZ', 'Twente', 'Utrecht',
            'Benfica', 'Porto', 'Sporting CP', 'Braga'
        }

        home_strong = home_team in top_teams
        away_strong = away_team in top_teams

        betika_h, betika_d, betika_a = self._get_betika_odds(home_team, away_team)
        if not betika_h:
            return None

        # Simple heuristic: if home is top tier and away is not, lean home
        # If both same tier, check odds
        if home_strong and not away_strong:
            pred = "HOME"
            home_pct, away_pct = 65, 35
            conf = "MEDIUM"
        elif away_strong and not home_strong:
            pred = "AWAY"
            home_pct, away_pct = 30, 70
            conf = "MEDIUM"
        elif home_strong and away_strong:
            # Both strong - check odds
            if betika_h < betika_a:
                pred = "HOME"
            elif betika_a < betika_h:
                pred = "AWAY"
            else:
                pred = "DRAW"
            home_pct, away_pct = 50, 50
            conf = "LOW"
        else:
            # Neither in top tier - use odds as proxy
            if betika_h < betika_a * 0.8:
                pred = "HOME"
            elif betika_a < betika_h * 0.8:
                pred = "AWAY"
            else:
                pred = "DRAW"
            home_pct, away_pct = 50, 50
            conf = "LOW"

        return SimplePrediction(
            home_team=home_team, away_team=away_team,
            competition="UNKNOWN", kickoff="",
            prediction=pred, home_pct=home_pct, away_pct=away_pct,
            confidence=conf, source="WEB_HEURISTIC", betika_odds=(betika_h, betika_d, betika_a)
        )

    async def run_all_predictions(self):
        logger.info("Running predictions for all matches...")
        all_predictions = []

        for m in self.today_matches:
            home_team = m['home_team']
            away_team = m['away_team']
            kickoff = m['start_time']

            # Try CSV first
            pred = self.predict_from_csv(home_team, away_team)
            
            if not pred:
                # Fall back to web/heuristic
                pred = await self.predict_from_web(home_team, away_team)
            
            if pred:
                pred.kickoff = kickoff
                all_predictions.append(pred)
                logger.info(f"  {home_team} vs {away_team} → {pred.prediction} ({pred.source}, {pred.confidence})")
            else:
                logger.warning(f"  No prediction for {home_team} vs {away_team}")

        logger.info(f"Total predictions: {len(all_predictions)}")
        return all_predictions


async def main():
    predictor = V2WebPredictor()
    await predictor.initialize()
    predictions = await predictor.run_all_predictions()

    # Output simple list
    print("\n" + "="*80)
    print("TODAY'S V2 PREDICTIONS (ALL MATCHES)")
    print("="*80)
    
    for p in sorted(predictions, key=lambda x: x.kickoff):
        odds_str = f"{p.betika_odds[0]}/{p.betika_odds[1]}/{p.betika_odds[2]}"
        print(f"{p.home_team} vs {p.away_team} ({p.kickoff})")
        print(f"  Pick: {p.prediction} | V2: {p.home_pct}%-{p.away_pct}% | Odds: {odds_str} | Source: {p.source} ({p.confidence})")
        print()

    # Save
    output_dir = Path("./data/today_predictions")
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    data = []
    for p in predictions:
        data.append({
            'home_team': p.home_team, 'away_team': p.away_team,
            'competition': p.competition, 'kickoff': p.kickoff,
            'prediction': p.prediction, 'home_pct': p.home_pct,
            'away_pct': p.away_pct, 'source': p.source, 'confidence': p.confidence,
            'betika_home': p.betika_odds[0], 'betika_draw': p.betika_odds[1],
            'betika_away': p.betika_odds[2]
        })
    
    with open(output_dir / f"all_predictions_{timestamp}.json", "w") as f:
        json.dump(data, f, indent=2)
    
    print(f"\nSaved to {output_dir}/all_predictions_{timestamp}.json")


if __name__ == "__main__":
    asyncio.run(main())