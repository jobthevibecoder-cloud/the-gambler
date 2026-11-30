# Baseline probability model (V1) - Time-aware Poisson goal model
import numpy as np
import pandas as pd
from scipy.stats import poisson
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timezone
from app.normalization.schemas import FeatureSnapshot, PredictionSnapshot
import uuid


class BaselineModel:
    """
    Version 1: Time-aware Poisson goal model for 1X2 probabilities.
    
    Uses:
    - Pre-match team strength and home advantage
    - Historical scoring/conceding rates
    - Time remaining
    - Current score difference
    - Red card state
    - Competition effects
    """

    def __init__(self, model_version: str = "v1-baseline"):
        self.model_version = model_version
        # Default parameters (would be learned from historical data)
        self.default_home_advantage = 0.3  # goals
        self.avg_goals_per_match = 2.6
        self.goal_decay_rate = 0.015  # per minute

    def calculate_team_strength(self, 
                                home_xg_season: Optional[float],
                                away_xg_season: Optional[float],
                                home_xga_season: Optional[float],
                                away_xga_season: Optional[float],
                                home_form: Optional[float],
                                away_form: Optional[float]) -> Tuple[float, float]:
        """Calculate attack/defense strength for both teams."""
        # Default league averages
        league_avg_xg = 1.3
        league_avg_xga = 1.3
        
        home_attack = (home_xg_season or league_avg_xg) / league_avg_xg
        home_defense = league_avg_xga / (home_xga_season or league_avg_xga)
        away_attack = (away_xg_season or league_avg_xg) / league_avg_xg
        away_defense = league_avg_xga / (away_xga_season or league_avg_xga)
        
        # Adjust for recent form (weight: 0.3)
        if home_form is not None:
            home_attack = 0.7 * home_attack + 0.3 * home_form
            home_defense = 0.7 * home_defense + 0.3 * (2 - home_form)  # inverse for defense
        if away_form is not None:
            away_attack = 0.7 * away_attack + 0.3 * away_form
            away_defense = 0.7 * away_defense + 0.3 * (2 - away_form)
        
        return (home_attack * home_defense, away_attack * away_defense)

    def calculate_remaining_goal_rates(self,
                                       home_strength: float,
                                       away_strength: float,
                                       home_advantage: float,
                                       minute: int,
                                       home_red_cards: int,
                                       away_red_cards: int,
                                       score_diff: int) -> Tuple[float, float]:
        """Calculate expected goals for remaining time."""
        # Time remaining (including stoppage time estimate)
        time_remaining = max(90 + 5 - minute, 0)  # 90 + 5 min stoppage
        time_fraction = time_remaining / 90.0
        
        # Base rates
        home_base_rate = self.avg_goals_per_match / 2 * home_strength * (1 + home_advantage)
        away_base_rate = self.avg_goals_per_match / 2 * away_strength * (1 - home_advantage * 0.5)
        
        # Red card adjustments (each red card reduces team strength by ~30%)
        home_red_factor = max(1 - 0.3 * home_red_cards, 0.4)
        away_red_factor = max(1 - 0.3 * away_red_cards, 0.4)
        
        # Score state adjustments (leading team defends more)
        # Trailing team attacks more
        score_factor_home = 1.0
        score_factor_away = 1.0
        
        if score_diff > 0:  # Home leading
            score_factor_home = 0.85  # Home defends
            score_factor_away = 1.15  # Away attacks
        elif score_diff < 0:  # Away leading
            score_factor_home = 1.15
            score_factor_away = 0.85
        # If tied, both neutral
        
        # Remaining expected goals
        home_lambda = home_base_rate * time_fraction * home_red_factor * score_factor_home
        away_lambda = away_base_rate * time_fraction * away_red_factor * score_factor_away
        
        return (home_lambda, away_lambda)

    def simulate_remaining_match(self,
                                  home_lambda: float,
                                  away_lambda: float,
                                  current_home: int,
                                  current_away: int,
                                  n_simulations: int = 10000) -> Dict[str, float]:
        """Simulate remaining match using Poisson distribution."""
        # Simulate remaining goals
        home_remaining = np.random.poisson(home_lambda, n_simulations)
        away_remaining = np.random.poisson(away_lambda, n_simulations)
        
        # Full time scores
        ft_home = current_home + home_remaining
        ft_away = current_away + away_remaining
        
        # Calculate probabilities
        home_wins = np.mean(ft_home > ft_away)
        draws = np.mean(ft_home == ft_away)
        away_wins = np.mean(ft_home < ft_away)
        
        return {
            "home": float(home_wins),
            "draw": float(draws),
            "away": float(away_wins),
        }

    def predict(self, features: FeatureSnapshot) -> Dict[str, float]:
        """Generate 1X2 probabilities from features."""
        # Calculate team strengths
        home_strength, away_strength = self.calculate_team_strength(
            features.home_xg_season,
            features.away_xg_season,
            features.home_xga_season,
            features.away_xga_season,
            features.home_form,
            features.away_form,
        )
        
        # Home advantage
        ha = features.home_advantage or self.default_home_advantage
        
        # Score difference
        score_diff = features.score_home - features.score_away
        
        # Remaining goal rates
        home_lambda, away_lambda = self.calculate_remaining_goal_rates(
            home_strength=home_strength,
            away_strength=away_strength,
            home_advantage=ha,
            minute=features.minute,
            home_red_cards=features.home_red_cards,
            away_red_cards=features.away_red_cards,
            score_diff=score_diff,
        )
        
        # Simulate
        probs = self.simulate_remaining_match(
            home_lambda=home_lambda,
            away_lambda=away_lambda,
            current_home=features.score_home,
            current_away=features.score_away,
            n_simulations=20000,
        )
        
        # Ensure probabilities sum to 1
        total = probs["home"] + probs["draw"] + probs["away"]
        probs = {k: v / total for k, v in probs.items()}
        
        return probs

    def predict_with_uncertainty(self, features: FeatureSnapshot, n_bootstrap: int = 100) -> Tuple[Dict[str, float], float]:
        """Predict with uncertainty estimate via bootstrap."""
        predictions = []
        
        for _ in range(n_bootstrap):
            # Add noise to parameters
            probs = self.predict(features)
            predictions.append([probs["home"], probs["draw"], probs["away"]])
        
        predictions = np.array(predictions)
        mean_probs = {
            "home": float(np.mean(predictions[:, 0])),
            "draw": float(np.mean(predictions[:, 1])),
            "away": float(np.mean(predictions[:, 2])),
        }
        
        # Uncertainty = average standard deviation across outcomes
        uncertainty = float(np.mean(np.std(predictions, axis=0)))
        
        return mean_probs, uncertainty


def create_baseline_model(model_version: str = "v1-baseline") -> BaselineModel:
    """Factory function to create baseline model."""
    return BaselineModel(model_version)