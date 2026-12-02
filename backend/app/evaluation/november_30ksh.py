#!/usr/bin/env python3
"""
V2 Model Live Forward Test - November 2026
Starting balance: 30 KSH (Betika minimum 1 bob = 0.01 KSH)
Uses: Sportmonks football data + Betika odds
"""

import asyncio
import sys
import os
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Dict, Optional
from dataclasses import dataclass, asdict

sys.path.insert(0, str(Path(__file__).parent.parent))

import numpy as np
import pandas as pd

from app.evaluation.backtest import BacktestEngine
from app.services.v2_analysis import create_v2_analysis_service
from app.providers.factory import get_odds_provider
from app.normalization.v2_schemas import TeamSide

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


@dataclass
class BetRecord:
    date: str
    fixture_id: str
    competition: str
    home_team: str
    away_team: str
    score: str
    minute: int
    home_pct: float
    away_pct: float
    prediction: str
    actual: str
    betika_home_odds: float
    betika_draw_odds: float
    betika_away_odds: float
    stake: float
    return_amt: float
    pnl: float
    won: bool
    balance_after: float


class V2NovemberSimulator:
    """Run V2 model against November 2026 matches with 30 KSH starting balance."""
    
    def __init__(self, starting_balance: float = 30.0):
        self.engine = BacktestEngine()
        self.v2_service = create_v2_analysis_service()
        self.odds_provider = get_odds_provider()  # Betika
        self.starting_balance = starting_balance
        self.balance = starting_balance
        self.bets: List = []
        
        # Betting parameters
        self.min_stake = 1.0  # 1 KSH (Betika allows 1 bob = 0.01 KSH, but we'll use 1 KSH min)
        self.max_stake_pct = 0.10  # Max 10% of balance per bet
        self.min_edge = 0.03  # Minimum 3% edge over Betika market
        self.kelly_fraction = 0.25  # Quarter Kelly
        
    async def initialize(self):
        """Initialize providers and download November data."""
        logger.info("Initializing providers...")

        # Football data from Sportmonks (already configured)
        self.v2_service.provider = self.v2_service.provider

        # Betika odds
        self.odds_provider = get_odds_provider()

        # Download November 2026 data for all competitions
        competitions = ["ENG_1", "ESP_1", "GER_1", "ITA_1", "FRA_1", "NED_1", "POR_1"]
        for comp in competitions:
            logger.info(f"Downloading {comp} data...")
            self.engine.download_competition_data(comp, "2627")

        # Get Betika ALL prematch odds with team names
        logger.info("Fetching ALL Betika prematch odds with team names...")
        self.betika_matches = await self.odds_provider.get_all_prematch_odds()
        logger.info(f"Loaded {len(self.betika_matches)} Betika matches with team names")

        # Build odds lookup by team names
        self.betika_lookup = {}
        for m in self.betika_matches:
            key = f"{m['home_team'].lower().strip()}_{m['away_team'].lower().strip()}"
            self.betika_lookup[key] = m
            # Also add reverse key
            rev_key = f"{m['away_team'].lower().strip()}_{m['home_team'].lower().strip()}"
            self.betika_lookup[rev_key] = m

        logger.info(f"Loaded {len(self.betika_matches)} Betika matches with team names, {len(self.betika_lookup)} lookup entries")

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
        
        # Kelly fraction
        kelly = (model_prob * market_odds - 1) / (market_odds - 1)
        kelly = max(0, min(kelly, 0.25))  # Cap at quarter Kelly
        
        stake = balance * kelly * 0.25  # Quarter Kelly
        stake = max(1.0, min(stake, balance * 0.10))  # Min 1 KSH, max 10% of balance
        stake = min(stake, balance)  # Can't bet more than balance
        
        return round(stake, 2)
    
    def _get_betika_odds(self, home_team: str, away_team: str, match_date: str) -> tuple:
        """Get Betika odds for a fixture by matching team names."""
        # Normalize team names
        home_norm = home_team.lower().strip().replace("'", "").replace(" ", "")
        away_norm = away_team.lower().strip().replace("'", "").replace(" ", "")
        
        # Try exact match first
        key = f"{home_team.lower().strip()}_{away_team.lower().strip()}"
        if key in self.betika_lookup:
            m = self.betika_lookup[key]
            return float(m['home_odd']), float(m['draw_odd']), float(m['away_odd'])
        
        # Try reverse (teams might be swapped)
        rev_key = f"{away_team.lower().strip()}_{home_team.lower().strip()}"
        if rev_key in self.betika_lookup:
            m = self.betika_lookup[rev_key]
            return float(m['away_odd']), float(m['draw_odd']), float(m['home_odd'])
        
        # Try fuzzy matching
        home_norm = home_team.lower().strip().replace("'", "").replace(" ", "")
        away_norm = away_team.lower().strip().replace("'", "").replace(" ", "")
        
        for key, m in self.betika_lookup.items():
            # Check if both team names are contained in the key
            if (home_norm in key.replace(" ", "") or key.replace(" ", "") in home_norm) and \
               (away_norm in key.replace(" ", "") or key.replace(" ", "") in away_norm):
                return float(m['home_odd']), float(m['draw_odd']), float(m['away_odd'])
        
        return None, None, None
    
    async def run_november_simulation(self):
        """Run simulation for all November 2026 matches."""
        logger.info("Starting November 2026 simulation...")
        
        competitions = ["ENG_1", "ESP_1", "GER_1", "ITA_1", "FRA_1", "NED_1", "POR_1"]
        
        all_bets = []
        total_matches = 0
        
        for comp_code in ["ENG_1", "ESP_1", "GER_1", "ITA_1", "FRA_1", "NED_1", "POR_1"]:
            logger.info(f"Processing {comp_code}...")
            
            results_df, _, goals_df = self.engine.load_competition_data(comp_code, "2627")
            if results_df.empty:
                continue
            
            # Filter to November 2026 matches only
            results_df['date'] = pd.to_datetime(results_df['date'])
            nov_matches = results_df[
                (results_df['date'] >= '2026-11-01') & 
                (results_df['date'] <= '2026-11-30')
            ]
            
            logger.info(f"  {comp_code}: {len(nov_matches)} matches in November")
            total_matches += len(nov_matches)
            
            for _, row in nov_matches.iterrows():
                match = self.engine.parse_match_row(row, comp_code, None)
                if not match or (match.home_shots == 0 and match.away_shots == 0):
                    continue
                
                # Simulate at 70 minutes (V2 spec)
                features = self.engine.simulate_match_at_minute(match, 70)
                if not features:
                    continue
                
                # Get model prediction
                model_probs_dict = self.engine.model.predict(features)
                model_probs = [model_probs_dict["home"], model_probs_dict["draw"], model_probs_dict["away"]]
                
                # V2 two-team percentages
                home_pct = model_probs[0] * 100 + model_probs[1] * 50
                away_pct = model_probs[2] * 100 + model_probs[1] * 50
                total = home_pct + away_pct
                home_pct = (home_pct / total) * 100
                away_pct = (away_pct / total) * 100
                
                # V2 prediction logic
                if abs(home_pct - away_pct) < 2.0:  # 49-51% draw zone
                    prediction = "draw"
                elif home_pct > away_pct:
                    prediction = "home"
                else:
                    prediction = "away"
                
                actual_result = 0 if match.home_score > match.away_score else (1 if match.home_score == match.away_score else 2)
                actual = ["home", "draw", "away"][actual_result]
                
                # Get Betika odds
                betika_home, betika_draw, betika_away = self._get_betika_odds(
                    match.home_team, match.away_team, match.date.strftime('%Y-%m-%d')
                )
                
                if not betika_home or not betika_draw or not betika_away:
                    continue
                
                # Determine which odds to use based on prediction
                if prediction == "home":
                    market_odds = betika_home
                    model_pct = home_pct
                elif prediction == "away":
                    market_odds = betika_away
                    model_pct = away_pct
                else:
                    market_odds = betika_draw
                    model_pct = 100 - home_pct - away_pct  # draw pct
                
                # Check edge
                edge = self._calculate_edge(model_pct, market_odds)
                
                if edge < 0.03:  # Minimum 3% edge
                    continue
                
                # Calculate stake
                stake = self._calculate_kelly_stake(model_pct, market_odds, self.balance)
                
                if stake < 1.0 or stake > self.balance:
                    continue
                
                # Place bet
                won = (prediction == ["home", "draw", "away"][actual_result])
                return_amt = stake * market_odds if won else 0
                pnl = return_amt - stake
                
                self.balance += pnl
                
                bet = {
                    'date': match.date.strftime('%Y-%m-%d'),
                    'fixture_id': match.fixture_id,
                    'competition': match.competition,
                    'home_team': match.home_team,
                    'away_team': match.away_team,
                    'score': f"{match.home_score}-{match.away_score}",
                    'minute': 70,
                    'home_pct': round(home_pct, 1),
                    'away_pct': round(away_pct, 1),
                    'prediction': prediction,
                    'actual': ["home", "draw", "away"][actual_result],
                    'betika_home_odds': betika_home,
                    'betika_draw_odds': betika_draw,
                    'betika_away_odds': betika_away,
                    'stake': stake,
                    'return_amt': return_amt,
                    'pnl': pnl,
                    'won': won,
                    'balance_after': self.balance,
                }
                all_bets.append(bet)
                
                logger.info(f"  BET: {match.home_team} vs {match.away_team} | Pred: {prediction} ({home_pct:.1f}%) | Odds: {market_odds:.2f} | Stake: {stake:.2f} KSH | {'WIN' if won else 'LOSS'} | Balance: {self.balance:.2f} KSH")
    
        logger.info(f"Total matches processed: {total_matches}")
        logger.info(f"Total bets placed: {len(all_bets)}")
        
        return all_bets



async def run_november_30ksh():
    """Run November 2026 simulation with 30 KSH starting balance."""
    simulator = V2NovemberSimulator(starting_balance=30.0)
    await simulator.initialize()
    bets = await simulator.run_november_simulation()
    
    # Summary
    if not bets:
        logger.info("No bets placed")
        return
    
    total_bets = len(bets)
    total_stake = sum(b['stake'] for b in bets)
    total_return = sum(b['return_amt'] for b in bets)
    total_pnl = sum(b['pnl'] for b in bets)
    wins = sum(1 for b in bets if b['won'])
    final_balance = 30.0 + total_pnl
    roi_pct = total_pnl / 30.0 * 100
    win_rate = wins / total_bets * 100 if total_bets > 0 else 0

    print("\n=== NOVEMBER 2026 V2 SIMULATION (30 KSH START) ===")
    print(f"Starting balance: 30.00 KSH")
    print(f"Final balance: {final_balance:.2f} KSH")
    print(f"Total bets: {total_bets}")
    print(f"Total stake: {total_stake:.2f} KSH")
    print(f"Total return: {total_return:.2f} KSH")
    print(f"Net P&L: {total_pnl:.2f} KSH")
    print(f"ROI: {roi_pct:.1f}%")
    print(f"Win rate: {wins}/{total_bets} = {win_rate:.1f}%")

    # Save detailed results
    output_dir = Path("./data/november_2026_v2")
    output_dir.mkdir(parents=True, exist_ok=True)
    
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    # Save bets
    bets_df = pd.DataFrame(bets)
    bets_df.to_csv(output_dir / f"november_2026_bets_{timestamp}.csv", index=False)
    
    # Save summary
    summary = {
        "starting_balance": 30.0,
        "final_balance": final_balance,
        "total_bets": total_bets,
        "total_stake": total_stake,
        "total_return": total_return,
        "net_pnl": total_pnl,
        "roi_pct": roi_pct,
        "win_rate": win_rate,
        "total_matches_analyzed": 0,
        "timestamp": datetime.now().isoformat(),
    }
    
    with open(output_dir / f"november_2026_summary_{timestamp}.json", "w") as f:
        json.dump(summary, f, indent=2, default=str)
    
    print(f"Results saved to {output_dir}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
    asyncio.run(run_november_30ksh())