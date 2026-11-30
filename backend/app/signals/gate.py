# Signal gate logic
from typing import List, Optional, Tuple
from datetime import datetime, timezone
from app.normalization.schemas import (
    PredictionSnapshot, SignalStatus, SignalDecision, FeatureSnapshot
)
from app.pricing.calculations import calculate_signal_metrics, is_odds_fresh, is_market_complete
from app.config import get_settings
import uuid


class SignalGate:
    """Evaluates predictions and applies signal gates."""

    def __init__(self):
        self.settings = get_settings()
        # Configurable thresholds
        self.min_probability_gap = 0.03  # 3% minimum edge
        self.min_model_confidence = 0.55  # Minimum model probability for selected outcome
        self.max_odds_age_seconds = 30  # Maximum odds age
        self.min_data_coverage = 0.5  # Minimum team data coverage (0-1)
        self.max_model_uncertainty = 0.15  # Maximum model uncertainty

    def evaluate(self, prediction: PredictionSnapshot, features: FeatureSnapshot, 
                 odds_snapshots: list, replay_mode: bool = False) -> SignalDecision:
        """Evaluate a prediction and return a signal decision."""
        reasons = []
        signal_status = SignalStatus.NO_SIGNAL
        selected_outcome = None
        probability_gap = None
        expected_value = None

        # Check 1: Market completeness
        if not odds_snapshots:
            reasons.append("No odds available")
            return self._create_decision(prediction, SignalStatus.NO_SIGNAL, reasons)

        if not is_market_complete(
            prediction.best_odds_home or 0,
            prediction.best_odds_draw or 0,
            prediction.best_odds_away or 0
        ):
            reasons.append("Incomplete 1X2 market")
            return self._create_decision(prediction, SignalStatus.NO_SIGNAL, reasons)

        # Check 2: Odds freshness
        if not is_odds_fresh(prediction.odds_timestamp, self.max_odds_age_seconds, replay_mode):
            reasons.append(f"Odds stale (> {self.max_odds_age_seconds}s)")
            return self._create_decision(prediction, SignalStatus.NO_SIGNAL, reasons)

        # Check 3: Data coverage
        if features.team_data_coverage < self.min_data_coverage:
            reasons.append(f"Low team data coverage ({features.team_data_coverage:.1%})")
            return self._create_decision(prediction, SignalStatus.NO_SIGNAL, reasons)

        # Check 4: Model uncertainty
        if prediction.model_uncertainty and prediction.model_uncertainty > self.max_model_uncertainty:
            reasons.append(f"High model uncertainty ({prediction.model_uncertainty:.2f})")
            return self._create_decision(prediction, SignalStatus.NO_SIGNAL, reasons)

        # Check 5: Probability gap significance
        metrics = calculate_signal_metrics(prediction)
        max_gap = metrics["max_gap"]
        best_outcome = metrics["best_outcome"]
        
        if max_gap < self.min_probability_gap:
            reasons.append(f"Gap below threshold ({max_gap:.3f} < {self.min_probability_gap})")
            return self._create_decision(prediction, SignalStatus.NO_SIGNAL, reasons)

        # Check 6: Model confidence for selected outcome
        model_prob = getattr(prediction, f"model_{best_outcome}_win" if best_outcome != "draw" else "model_draw", 0)
        if model_prob < self.min_model_confidence:
            reasons.append(f"Low model confidence for {best_outcome} ({model_prob:.2f})")
            return self._create_decision(prediction, SignalStatus.WATCH, reasons)

        # Check 7: Market suspension
        if any(o.is_suspended for o in odds_snapshots):
            reasons.append("Market suspended")
            return self._create_decision(prediction, SignalStatus.NO_SIGNAL, reasons)

        # All checks passed - determine signal level
        if max_gap >= self.min_probability_gap * 2:  # Strong signal
            signal_status = SignalStatus.REVIEW
            reasons.append(f"Strong edge detected: {best_outcome} gap={max_gap:.3f}")
        else:
            signal_status = SignalStatus.WATCH
            reasons.append(f"Moderate edge: {best_outcome} gap={max_gap:.3f}")

        selected_outcome = best_outcome
        probability_gap = max_gap
        expected_value = metrics["expected_value"]

        return self._create_decision(
            prediction, signal_status, reasons,
            selected_outcome, probability_gap, expected_value
        )

    def _create_decision(self, prediction: PredictionSnapshot, 
                         status: SignalStatus, reasons: List[str],
                         selected_outcome: Optional[str] = None,
                         probability_gap: Optional[float] = None,
                         expected_value: Optional[float] = None) -> SignalDecision:
        """Create a signal decision record."""
        return SignalDecision(
            decision_id=str(uuid.uuid4()),
            prediction_id=prediction.prediction_id,
            fixture_id=prediction.fixture_id,
            signal_status=status,
            selected_outcome=selected_outcome,
            probability_gap=probability_gap,
            expected_value=expected_value,
            reasons=reasons,
            paper_stake=1.0,
            hypothetical_return=None,
        )


def create_signal_gate() -> SignalGate:
    """Factory function."""
    return SignalGate()