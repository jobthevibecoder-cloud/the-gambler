# Prediction service - orchestrates the full prediction pipeline
from typing import List, Optional
from datetime import datetime, timezone
from app.storage.database import get_db_session
from app.storage.models import (
    Fixture, TeamStatSnapshot, PlayerStatSnapshot,
    FixtureEvent, Lineup, OddsSnapshot,
    FeatureSnapshot as DBFeatureSnapshot,
    PredictionSnapshot as DBPredictionSnapshot,
    SignalDecision as DBSignalDecision,
)
from app.normalization.schemas import FeatureSnapshot, PredictionSnapshot, SignalDecision
from app.models.registry import get_model_registry
from app.features.engineering import build_feature_snapshot
from app.pricing.calculations import apply_pricing_to_prediction, calculate_signal_metrics
from app.signals.gate import create_signal_gate, SignalGate
import uuid


class PredictionService:
    """Orchestrates the full prediction pipeline for live fixtures."""

    def __init__(self):
        self.model_registry = get_model_registry()
        self.signal_gate = create_signal_gate()

    def generate_predictions_for_live_fixtures(self) -> List[PredictionSnapshot]:
        """Generate predictions for all live fixtures."""
        predictions = []
        
        with get_db_session() as session:
            # Get live fixtures
            live_fixtures = session.query(Fixture).filter(
                Fixture.status.in_(["live", "halftime"])
            ).all()
            
            for fixture in live_fixtures:
                try:
                    prediction = self._generate_prediction_for_fixture(session, fixture)
                    if prediction:
                        predictions.append(prediction)
                except Exception as e:
                    print(f"Error generating prediction for {fixture.fixture_id}: {e}")
        
        return predictions

    def _generate_prediction_for_fixture(self, session, fixture: Fixture) -> Optional[PredictionSnapshot]:
        """Generate prediction for a single fixture."""
        # 1. Get latest data
        home_team_stats = session.query(TeamStatSnapshot).filter(
            TeamStatSnapshot.fixture_id == fixture.fixture_id,
            TeamStatSnapshot.team_id == fixture.home_team_id,
        ).order_by(TeamStatSnapshot.minute.desc()).limit(20).all()
        
        away_team_stats = session.query(TeamStatSnapshot).filter(
            TeamStatSnapshot.fixture_id == fixture.fixture_id,
            TeamStatSnapshot.team_id == fixture.away_team_id,
        ).order_by(TeamStatSnapshot.minute.desc()).limit(20).all()
        
        home_player_stats = session.query(PlayerStatSnapshot).filter(
            PlayerStatSnapshot.fixture_id == fixture.fixture_id,
            PlayerStatSnapshot.team_id == fixture.home_team_id,
        ).all()
        
        away_player_stats = session.query(PlayerStatSnapshot).filter(
            PlayerStatSnapshot.fixture_id == fixture.fixture_id,
            PlayerStatSnapshot.team_id == fixture.away_team_id,
        ).all()
        
        events = session.query(FixtureEvent).filter(
            FixtureEvent.fixture_id == fixture.fixture_id,
        ).all()
        
        home_lineup = session.query(Lineup).filter(
            Lineup.fixture_id == fixture.fixture_id,
            Lineup.team_id == fixture.home_team_id,
        ).first()
        
        away_lineup = session.query(Lineup).filter(
            Lineup.fixture_id == fixture.fixture_id,
            Lineup.team_id == fixture.away_team_id,
        ).first()
        
        # 2. Build feature snapshot
        features = build_feature_snapshot(
            fixture=fixture,
            home_team_stats=home_team_stats,
            away_team_stats=away_team_stats,
            home_player_stats=home_player_stats,
            away_player_stats=away_player_stats,
            events=events,
            home_lineup=home_lineup,
            away_lineup=away_lineup,
            model_version=self.model_registry._active_version or "v1-baseline",
        )
        
        # 3. Get model prediction
        model = self.model_registry.get_active()
        if not model:
            return None
        
        probs, uncertainty = model.predict_with_uncertainty(features)
        
        # 4. Create prediction snapshot
        prediction = PredictionSnapshot(
            prediction_id=str(uuid.uuid4()),
            fixture_id=fixture.fixture_id,
            model_version=model.model_version,
            feature_snapshot_id=features.snapshot_id,
            minute=features.minute,
            score_home=features.score_home,
            score_away=features.score_away,
            model_home_win=probs["home"],
            model_draw=probs["draw"],
            model_away_win=probs["away"],
            model_uncertainty=uncertainty,
            player_data_coverage=features.player_data_coverage or 0.0,
            team_data_coverage=features.team_data_coverage or 0.0,
        )
        
        # 5. Get odds and apply pricing
        odds_snapshots = session.query(OddsSnapshot).filter(
            OddsSnapshot.fixture_id == fixture.fixture_id,
        ).order_by(OddsSnapshot.provider_timestamp.desc()).limit(10).all()
        
        prediction = apply_pricing_to_prediction(prediction, odds_snapshots)
        
        # 6. Apply signal gate (replay_mode=True for demo data)
        signal_decision = self.signal_gate.evaluate(prediction, features, odds_snapshots, replay_mode=True)
        
        # Update prediction with signal
        prediction.signal_status = signal_decision.signal_status.value
        prediction.signal_reasons = signal_decision.reasons
        
        # 7. Persist feature snapshot
        db_features = DBFeatureSnapshot(
            snapshot_id=features.snapshot_id,
            fixture_id=features.fixture_id,
            model_version=features.model_version,
            minute=features.minute,
            score_home=features.score_home,
            score_away=features.score_away,
            score_diff=features.score_diff,
            home_red_cards=features.home_red_cards,
            away_red_cards=features.away_red_cards,
            home_yellow_cards=features.home_yellow_cards,
            away_yellow_cards=features.away_yellow_cards,
            time_remaining=features.time_remaining,
            home_team_strength=features.home_team_strength,
            away_team_strength=features.away_team_strength,
            home_advantage=features.home_advantage,
            home_form=features.home_form,
            away_form=features.away_form,
            home_xg_season=features.home_xg_season,
            away_xg_season=features.away_xg_season,
            home_xga_season=features.home_xga_season,
            away_xga_season=features.away_xga_season,
            home_shots_5m=features.home_shots_5m,
            home_shots_10m=features.home_shots_10m,
            home_shots_15m=features.home_shots_15m,
            away_shots_5m=features.away_shots_5m,
            away_shots_10m=features.away_shots_10m,
            away_shots_15m=features.away_shots_15m,
            home_shots_on_target_5m=features.home_shots_on_target_5m,
            away_shots_on_target_5m=features.away_shots_on_target_5m,
            home_possession_5m=features.home_possession_5m,
            away_possession_5m=features.away_possession_5m,
            home_xg_5m=features.home_xg_5m,
            away_xg_5m=features.away_xg_5m,
            home_corners_10m=features.home_corners_10m,
            away_corners_10m=features.away_corners_10m,
            home_player_impact=features.home_player_impact,
            away_player_impact=features.away_player_impact,
        )
        session.add(db_features)
        
        # 8. Persist prediction
        db_prediction = DBPredictionSnapshot(
            prediction_id=prediction.prediction_id,
            fixture_id=prediction.fixture_id,
            model_version=prediction.model_version,
            feature_snapshot_id=prediction.feature_snapshot_id,
            minute=prediction.minute,
            score_home=prediction.score_home,
            score_away=prediction.score_away,
            model_home_win=prediction.model_home_win,
            model_draw=prediction.model_draw,
            model_away_win=prediction.model_away_win,
            market_home_fair=prediction.market_home_fair,
            market_draw_fair=prediction.market_draw_fair,
            market_away_fair=prediction.market_away_fair,
            home_gap=prediction.home_gap,
            draw_gap=prediction.draw_gap,
            away_gap=prediction.away_gap,
            best_bookmaker=prediction.best_bookmaker,
            best_odds_home=prediction.best_odds_home,
            best_odds_draw=prediction.best_odds_draw,
            best_odds_away=prediction.best_odds_away,
            odds_timestamp=prediction.odds_timestamp,
            signal_status=prediction.signal_status,
            signal_reasons=str(prediction.signal_reasons),
            model_uncertainty=prediction.model_uncertainty,
            player_data_coverage=prediction.player_data_coverage,
            team_data_coverage=prediction.team_data_coverage,
        )
        session.add(db_prediction)
        session.flush()
        
        # 9. Persist signal decision
        db_signal = DBSignalDecision(
            decision_id=signal_decision.decision_id,
            prediction_id=signal_decision.prediction_id,
            fixture_id=signal_decision.fixture_id,
            signal_status=signal_decision.signal_status,
            selected_outcome=signal_decision.selected_outcome,
            probability_gap=signal_decision.probability_gap,
            expected_value=signal_decision.expected_value,
            reasons=str(signal_decision.reasons),
            paper_stake=signal_decision.paper_stake,
            hypothetical_return=signal_decision.hypothetical_return,
        )
        session.add(db_signal)
        
        session.commit()
        
        return prediction


def create_prediction_service() -> PredictionService:
    """Factory function."""
    return PredictionService()