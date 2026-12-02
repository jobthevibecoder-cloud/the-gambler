#!/usr/bin/env python3
"""
Table Tennis V2 Model using Betika odds
sport_id=45 for Table Tennis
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
import numpy as np
import aiohttp

from app.providers.factory import get_odds_provider

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


@dataclass
class TTPrediction:
    player_a: str
    player_b: str
    competition: str
    kickoff: str
    prediction: str  # "PLAYER_A", "PLAYER_B"
    prob_a: float
    prob_b: float
    confidence: str
    betika_odds: tuple
    source: str


class BetikaTTProvider:
    """Betika Table Tennis odds provider"""
    
    BASE_URL = "https://api.betika.com/v1/uo/matches"
    
    def __init__(self):
        self.session = None
    
    async def __aenter__(self):
        self.session = aiohttp.ClientSession()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()
    
    async def get_tt_matches(self) -> List[Dict]:
        """Get all table tennis matches from Betika"""
        if not self.session:
            self.session = aiohttp.ClientSession()
        
        # Table Tennis sport_id = 45
        url = f"{self.BASE_URL}?page=1&limit=200&sport_id=45&sub_type_id=1"
        async with self.session.get(url) as resp:
            data = await resp.json()
            logger.info(f"Raw API response type: {type(data)}, keys if dict: {data.keys() if isinstance(data, dict) else 'N/A'}")
            
            # API response structure varies - handle both
            matches = []
            if isinstance(data, list):
                matches = data
            elif isinstance(data, dict):
                if 'data' in data:
                    if isinstance(data['data'], list):
                        matches = data['data']
                    elif isinstance(data['data'], dict) and 'matches' in data['data']:
                        matches = data['data']['matches']
                elif 'matches' in data:
                    matches = data['matches']
            
            logger.info(f"Fetched {len(matches)} table tennis matches")
            return matches


class TTV2Model:
    """Simple V2-style model for Table Tennis"""
    
    def __init__(self):
        # Known strong players/heuristics
        # In production, this would be replaced with Elo ratings, H2H, recent form, etc.
        self.known_strong_players = {
            # Czech Liga Pro players
            'Buben', 'Knejzlik', 'Reitspies', 'Kucerova', 'Trubik', 
            'Sevcik', 'Putuntica', 'Benes', 'Sisman', 'Matas',
            # International/TT Cup
            'Ivanov', 'Petrov', 'Kozlov', 'Smirnov', 'Volkov',
            # Generic patterns
        }
    
    def get_player_strength(self, player_name: str) -> float:
        """Estimate player strength (0-1)"""
        name_lower = player_name.lower()
        for strong in self.known_strong_players:
            if strong.lower() in name_lower:
                return 0.7
        # Check for "Jr" or "U" indicating junior/young player
        if 'jr' in name_lower or ' u' in name_lower or 'u19' in name_lower or 'u17' in name_lower:
            return 0.3
        # Default
        return 0.5
    
    def predict(self, player_a: str, player_b: str) -> Dict:
        """Simple prediction based on name recognition + odds"""
        strength_a = self.get_player_strength(player_a)
        strength_b = self.get_player_strength(player_b)
        
        # Normalize
        total = strength_a + strength_b
        if total == 0:
            prob_a = prob_b = 0.5
        else:
            prob_a = strength_a / total
            prob_b = strength_b / total
        
        # Determine prediction
        if prob_a > prob_b + 0.1:
            pred = "PLAYER_A"
        elif prob_b > prob_a + 0.1:
            pred = "PLAYER_B"
        else:
            pred = "UNCERTAIN"
        
        # Confidence
        diff = abs(prob_a - prob_b)
        if diff > 0.3:
            conf = "HIGH"
        elif diff > 0.15:
            conf = "MEDIUM"
        else:
            conf = "LOW"
        
        return {
            'prediction': pred,
            'prob_a': round(prob_a * 100, 1),
            'prob_b': round(prob_b * 100, 1),
            'confidence': conf
        }


async def run_tt_predictions():
    logger.info("Starting Table Tennis V2 predictions...")
    
    async with BetikaTTProvider() as provider:
        matches = await provider.get_tt_matches()
        
        today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        today_matches = [m for m in matches if m.get('start_time', '').startswith(today)]
        logger.info(f"Today's TT matches: {len(today_matches)}")
        
        model = TTV2Model()
        predictions = []
        
        for m in today_matches:
            player_a = m.get('home_team', '')
            player_b = m.get('away_team', '')
            competition = m.get('competition_name', 'Unknown')
            kickoff = m.get('start_time', '')
            
            betika_h = float(m.get('home_odd', 0))
            betika_d = float(m.get('draw_odd', 0))
            betika_a = float(m.get('away_odd', 0))
            
            if betika_h <= 0 or betika_a <= 0:
                logger.warning(f"No valid odds for {player_a} vs {player_b}")
                continue
            
            # Get model prediction
            pred = model.predict(player_a, player_b)
            
            # Use market odds as additional signal
            market_implied_a = 1 / betika_h
            market_implied_b = 1 / betika_a
            
            # Combine model with market (simple average)
            final_prob_a = (pred['prob_a'] / 100 + market_implied_a) / 2
            final_prob_b = (pred['prob_b'] / 100 + market_implied_b) / 2
            
            # Renormalize
            total = final_prob_a + final_prob_b
            final_prob_a = final_prob_a / total * 100
            final_prob_b = final_prob_b / total * 100
            
            # Final prediction
            if final_prob_a > final_prob_b + 2:
                final_pred = "PLAYER_A"
            elif final_prob_b > final_prob_a + 2:
                final_pred = "PLAYER_B"
            else:
                final_pred = "DRAW"
            
            # Confidence
            diff = abs(final_prob_a - final_prob_b)
            if diff > 20:
                conf = "HIGH"
            elif diff > 10:
                conf = "MEDIUM"
            else:
                conf = "LOW"
            
            prediction = TTPrediction(
                player_a=player_a,
                player_b=player_b,
                competition=competition,
                kickoff=kickoff,
                prediction=final_pred,
                prob_a=round(final_prob_a, 1),
                prob_b=round(final_prob_b, 1),
                confidence=conf,
                betika_odds=(betika_h, betika_d, betika_a),
                source="MODEL+MARKET"
            )
            predictions.append(prediction)
            
            logger.info(f"  {player_a} vs {player_b} ({competition})")
            logger.info(f"    V2: A {final_prob_a:.1f}% - B {final_prob_b:.1f}% -> {final_pred} ({conf})")
            logger.info(f"    Betika: {betika_h}/{betika_d}/{betika_a}")
        
        # Summary
        print("\n" + "="*80)
        print("TODAY'S TABLE TENNIS PREDICTIONS")
        print("="*80)
        
        for p in sorted(predictions, key=lambda x: x.kickoff):
            odds_str = f"{p.betika_odds[0]}/{p.betika_odds[1]}/{p.betika_odds[2]}"
            print(f"\n{p.player_a} vs {p.player_b} ({p.competition})")
            print(f"  Time: {p.kickoff}")
            print(f"  Pick: {p.prediction} | {p.prob_a}%-{p.prob_b}% | Odds: {odds_str} | {p.confidence} ({p.source})")
        
        # Save
        output_dir = Path("./data/tt_predictions")
        output_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        data = []
        for p in predictions:
            data.append({
                'player_a': p.player_a, 'player_b': p.player_b,
                'competition': p.competition, 'kickoff': p.kickoff,
                'prediction': p.prediction, 'prob_a': p.prob_a,
                'prob_b': p.prob_b, 'confidence': p.confidence,
                'source': p.source, 'betika_home': p.betika_odds[0],
                'betika_draw': p.betika_odds[1], 'betika_away': p.betika_odds[2]
            })
        
        with open(output_dir / f"tt_predictions_{timestamp}.json", "w") as f:
            json.dump(data, f, indent=2)
        
        print(f"\nSaved {len(predictions)} predictions to {output_dir}/tt_predictions_{timestamp}.json")


if __name__ == "__main__":
    asyncio.run(run_tt_predictions())