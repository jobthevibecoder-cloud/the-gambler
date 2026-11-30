# Pricing and de-vig calculations
from typing import List, Optional, Tuple
from datetime import datetime, timezone
from app.normalization.schemas import OddsSnapshot, PredictionSnapshot
import uuid


def calculate_fair_probabilities(home_odds: float, draw_odds: float, away_odds: float) -> Tuple[float, float, float]:
    """
    Calculate fair probabilities by removing overround via normalization.
    
    This is the simple normalization method (shin method would be more sophisticated).
    """
    q_home = 1.0 / home_odds
    q_draw = 1.0 / draw_odds
    q_away = 1.0 / away_odds
    
    total = q_home + q_draw + q_away
    
    return (
        q_home / total,
        q_draw / total,
        q_away / total,
    )


def calculate_overround(home_odds: float, draw_odds: float, away_odds: float) -> float:
    """Calculate the bookmaker's overround (margin)."""
    return (1.0 / home_odds) + (1.0 / draw_odds) + (1.0 / away_odds) - 1.0


def calculate_probability_gap(model_prob: float, market_fair_prob: float) -> float:
    """Calculate probability gap (model - market)."""
    return model_prob - market_fair_prob


def calculate_expected_value(model_prob: float, decimal_odds: float) -> float:
    """Calculate expected value per unit stake."""
    return model_prob * decimal_odds - 1.0


def calculate_kelly_fraction(model_prob: float, decimal_odds: float, kelly_fraction: float = 0.25) -> float:
    """
    Calculate Kelly criterion stake fraction.
    kelly_fraction: fraction of full Kelly to use (e.g., 0.25 = quarter Kelly)
    """
    b = decimal_odds - 1.0
    p = model_prob
    q = 1.0 - p
    
    if b <= 0:
        return 0.0
    
    full_kelly = (b * p - q) / b
    return max(0.0, full_kelly * kelly_fraction)


def find_best_odds(odds_snapshots: List[OddsSnapshot]) -> Optional[OddsSnapshot]:
    """Find the best available odds across bookmakers for each outcome."""
    if not odds_snapshots:
        return None
    
    # Filter out suspended markets
    active_odds = [o for o in odds_snapshots if not o.is_suspended]
    if not active_odds:
        return None
    
    # Find best for each outcome
    best_home = max(active_odds, key=lambda o: o.home_odds)
    best_draw = max(active_odds, key=lambda o: o.draw_odds)
    best_away = max(active_odds, key=lambda o: o.away_odds)
    
    # Create a composite "best" snapshot
    # In practice, you'd want to track which bookmaker has best for each outcome
    # For now, return the one with best overall value
    best_overall = max(active_odds, key=lambda o: o.home_odds + o.draw_odds + o.away_odds)
    
    return best_overall


def is_odds_fresh(odds_timestamp: datetime, max_age_seconds: int = 30, replay_mode: bool = False) -> bool:
    """Check if odds are within freshness threshold.
    
    Args:
        odds_timestamp: The timestamp of the odds
        max_age_seconds: Maximum age in seconds for production data
        replay_mode: If True, uses a more lenient threshold for replay/demo data
    """
    if not odds_timestamp:
        return False
    now = datetime.now(timezone.utc)
    # Ensure both datetimes are timezone-aware
    if odds_timestamp.tzinfo is None:
        odds_timestamp = odds_timestamp.replace(tzinfo=timezone.utc)
    age = (now - odds_timestamp).total_seconds()
    if replay_mode:
        # For replay/demo data, be more lenient (5 minutes)
        return age <= max(300, max_age_seconds)
    return age <= max_age_seconds


def is_market_complete(home_odds: float, draw_odds: float, away_odds: float) -> bool:
    """Check if 1X2 market has all three outcomes priced."""
    return all(o > 1.0 for o in [home_odds, draw_odds, away_odds])


def apply_pricing_to_prediction(prediction: PredictionSnapshot, odds_snapshots: List[OddsSnapshot]) -> PredictionSnapshot:
    """Apply pricing calculations to a prediction snapshot."""
    if not odds_snapshots:
        return prediction
    
    best_odds = find_best_odds(odds_snapshots)
    if not best_odds:
        return prediction
    
    # Calculate fair probabilities
    home_fair, draw_fair, away_fair = calculate_fair_probabilities(
        best_odds.home_odds, best_odds.draw_odds, best_odds.away_odds
    )
    
    # Update prediction
    prediction.market_home_fair = home_fair
    prediction.market_draw_fair = draw_fair
    prediction.market_away_fair = away_fair
    
    # Calculate gaps
    prediction.home_gap = calculate_probability_gap(prediction.model_home_win, home_fair)
    prediction.draw_gap = calculate_probability_gap(prediction.model_draw, draw_fair)
    prediction.away_gap = calculate_probability_gap(prediction.model_away_win, away_fair)
    
    # Best odds info
    prediction.best_bookmaker = best_odds.bookmaker_name
    prediction.best_odds_home = best_odds.home_odds
    prediction.best_odds_draw = best_odds.draw_odds
    prediction.best_odds_away = best_odds.away_odds
    prediction.odds_timestamp = best_odds.provider_timestamp
    
    return prediction


def calculate_signal_metrics(prediction: PredictionSnapshot) -> dict:
    """Calculate all signal-related metrics for a prediction."""
    gaps = {
        "home": prediction.home_gap,
        "draw": prediction.draw_gap,
        "away": prediction.away_gap,
    }
    
    # Find best gap
    valid_gaps = {k: v for k, v in gaps.items() if v is not None}
    if not valid_gaps:
        return {"best_gap": 0.0, "best_outcome": None, "max_gap": 0.0}
    
    best_outcome = max(valid_gaps, key=valid_gaps.get)
    max_gap = valid_gaps[best_outcome]
    
    # Expected value for best outcome
    best_odds = getattr(prediction, f"best_odds_{best_outcome}", None)
    model_prob = getattr(prediction, f"model_{best_outcome}_win" if best_outcome != "draw" else "model_draw", None)
    
    ev = calculate_expected_value(model_prob, best_odds) if best_odds and model_prob else 0.0
    
    return {
        "best_gap": max_gap,
        "best_outcome": best_outcome,
        "max_gap": max_gap,
        "expected_value": ev,
        "gaps": gaps,
    }