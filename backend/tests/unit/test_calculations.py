# Unit tests for core calculations
import pytest
from datetime import timedelta
from app.pricing.calculations import (
    calculate_fair_probabilities,
    calculate_overround,
    calculate_probability_gap,
    calculate_expected_value,
    calculate_kelly_fraction,
    is_odds_fresh,
    is_market_complete,
)
from app.models.baseline import BaselineModel
from app.normalization.schemas import FeatureSnapshot
from datetime import datetime, timezone


class TestPricingCalculations:
    """Tests for pricing and de-vig calculations."""

    def test_calculate_fair_probabilities(self):
        """Test fair probability calculation removes overround."""
        home_odds, draw_odds, away_odds = 2.0, 3.4, 3.8
        home_fair, draw_fair, away_fair = calculate_fair_probabilities(
            home_odds, draw_odds, away_odds
        )
        
        # Should sum to 1
        total = home_fair + draw_fair + away_fair
        assert abs(total - 1.0) < 0.001
        
        # Each should be less than raw implied probability
        assert home_fair < 1/home_odds
        assert draw_fair < 1/draw_odds
        assert away_fair < 1/away_odds

    def test_calculate_overround(self):
        """Test overround calculation."""
        # Standard 1X2 market
        overround = calculate_overround(2.0, 3.4, 3.8)
        # Raw implied: 0.5 + 0.294 + 0.263 = 1.057
        assert abs(overround - 0.057) < 0.01

    def test_calculate_probability_gap(self):
        """Test probability gap calculation."""
        gap = calculate_probability_gap(0.55, 0.45)
        assert abs(gap - 0.10) < 0.001
        
        gap = calculate_probability_gap(0.40, 0.50)
        assert abs(gap - (-0.10)) < 0.001

    def test_calculate_expected_value(self):
        """Test expected value calculation."""
        # Model prob 0.55, odds 2.0 -> EV = 0.55 * 2.0 - 1 = 0.10
        ev = calculate_expected_value(0.55, 2.0)
        assert abs(ev - 0.10) < 0.001
        
        # Negative EV
        ev = calculate_expected_value(0.40, 2.0)
        assert abs(ev - (-0.20)) < 0.001

    def test_calculate_kelly_fraction(self):
        """Test Kelly criterion calculation."""
        # Full Kelly: (1.0 * 0.55 - 0.45) / 1.0 = 0.10
        kelly = calculate_kelly_fraction(0.55, 2.0, kelly_fraction=1.0)
        assert abs(kelly - 0.10) < 0.001
        
        # Quarter Kelly
        kelly = calculate_kelly_fraction(0.55, 2.0, kelly_fraction=0.25)
        assert abs(kelly - 0.025) < 0.001
        
        # Zero or negative edge -> 0
        kelly = calculate_kelly_fraction(0.40, 2.0)
        assert kelly == 0.0

    def test_is_odds_fresh(self):
        """Test odds freshness check."""
        now = datetime.now(timezone.utc)
        recent = now - timedelta(seconds=10)
        old = now - timedelta(seconds=60)
        
        assert is_odds_fresh(recent, max_age_seconds=30) is True
        assert is_odds_fresh(old, max_age_seconds=30) is False
        assert is_odds_fresh(None, max_age_seconds=30) is False

    def test_is_market_complete(self):
        """Test market completeness check."""
        assert is_market_complete(2.0, 3.4, 3.8) is True
        assert is_market_complete(0, 3.4, 3.8) is False
        assert is_market_complete(2.0, 0, 3.8) is False
        assert is_market_complete(2.0, 3.4, 0) is False


class TestBaselineModel:
    """Tests for baseline probability model."""

    def test_predict_probabilities_sum_to_one(self):
        """Test that model probabilities sum to 1."""
        model = BaselineModel()
        
        features = FeatureSnapshot(
            snapshot_id="test",
            fixture_id="test",
            model_version="v1-baseline",
            minute=60,
            score_home=1,
            score_away=1,
            score_diff=0,
            home_red_cards=0,
            away_red_cards=0,
            home_yellow_cards=1,
            away_yellow_cards=1,
            time_remaining=35,
            home_team_strength=1.0,
            away_team_strength=1.0,
            home_advantage=0.3,
            home_form=1.0,
            away_form=1.0,
            home_xg_season=1.5,
            away_xg_season=1.3,
            home_xga_season=1.2,
            away_xga_season=1.4,
        )
        
        probs = model.predict(features)
        
        total = probs["home"] + probs["draw"] + probs["away"]
        assert abs(total - 1.0) < 0.01
        
        # All probabilities should be between 0 and 1
        for p in probs.values():
            assert 0 <= p <= 1

    def test_predict_home_advantage(self):
        """Test that home team has advantage when equal."""
        model = BaselineModel()
        
        features = FeatureSnapshot(
            snapshot_id="test",
            fixture_id="test",
            model_version="v1-baseline",
            minute=0,
            score_home=0,
            score_away=0,
            score_diff=0,
            home_red_cards=0,
            away_red_cards=0,
            home_yellow_cards=0,
            away_yellow_cards=0,
            time_remaining=95,
            home_team_strength=1.0,
            away_team_strength=1.0,
            home_advantage=0.3,
            home_form=1.0,
            away_form=1.0,
            home_xg_season=1.4,
            away_xg_season=1.4,
            home_xga_season=1.4,
            away_xga_season=1.4,
        )
        
        probs = model.predict(features)
        
        # Home should have higher win probability than away at kickoff
        assert probs["home"] > probs["away"]

    def test_predict_score_effect(self):
        """Test that score affects probabilities correctly."""
        model = BaselineModel()
        
        base_features = FeatureSnapshot(
            snapshot_id="test",
            fixture_id="test",
            model_version="v1-baseline",
            minute=60,
            score_home=0,
            score_away=0,
            score_diff=0,
            home_red_cards=0,
            away_red_cards=0,
            home_yellow_cards=0,
            away_yellow_cards=0,
            time_remaining=35,
            home_team_strength=1.0,
            away_team_strength=1.0,
            home_advantage=0.3,
            home_form=1.0,
            away_form=1.0,
            home_xg_season=1.4,
            away_xg_season=1.4,
            home_xga_season=1.4,
            away_xga_season=1.4,
        )
        
        # Home leading 1-0
        leading_features = FeatureSnapshot(
            **{**base_features.model_dump(), 'score_home': 1, 'score_diff': 1}
        )
        
        # Away leading 0-1
        trailing_features = FeatureSnapshot(
            **{**base_features.model_dump(), 'score_away': 1, 'score_diff': -1}
        )
        
        base_probs = model.predict(base_features)
        leading_probs = model.predict(leading_features)
        trailing_probs = model.predict(trailing_features)
        
        # Home leading should increase home win prob
        assert leading_probs["home"] > base_probs["home"]
        # Away leading should increase away win prob
        assert trailing_probs["away"] > base_probs["away"]

    def test_predict_red_card_effect(self):
        """Test that red cards affect probabilities."""
        model = BaselineModel()
        
        base_features = FeatureSnapshot(
            snapshot_id="test",
            fixture_id="test",
            model_version="v1-baseline",
            minute=60,
            score_home=0,
            score_away=0,
            score_diff=0,
            home_red_cards=0,
            away_red_cards=0,
            home_yellow_cards=0,
            away_yellow_cards=0,
            time_remaining=35,
            home_team_strength=1.0,
            away_team_strength=1.0,
            home_advantage=0.3,
            home_form=1.0,
            away_form=1.0,
            home_xg_season=1.4,
            away_xg_season=1.4,
            home_xga_season=1.4,
            away_xga_season=1.4,
        )
        
        # Home team gets red card
        home_red_features = FeatureSnapshot(
            **{**base_features.model_dump(), 'home_red_cards': 1}
        )
        
        base_probs = model.predict(base_features)
        home_red_probs = model.predict(home_red_features)
        
        # Home red card should decrease home win probability
        assert home_red_probs["home"] < base_probs["home"]
        assert home_red_probs["away"] > base_probs["away"]

    def test_predict_time_effect(self):
        """Test that time remaining affects probabilities."""
        model = BaselineModel()
        
        early_features = FeatureSnapshot(
            snapshot_id="test",
            fixture_id="test",
            model_version="v1-baseline",
            minute=10,
            score_home=0,
            score_away=0,
            score_diff=0,
            home_red_cards=0,
            away_red_cards=0,
            home_yellow_cards=0,
            away_yellow_cards=0,
            time_remaining=85,
            home_team_strength=1.0,
            away_team_strength=1.0,
            home_advantage=0.3,
            home_form=1.0,
            away_form=1.0,
            home_xg_season=1.4,
            away_xg_season=1.4,
            home_xga_season=1.4,
            away_xga_season=1.4,
        )
        
        late_features = FeatureSnapshot(
            **{**early_features.model_dump(), 'minute': 85, 'time_remaining': 10}
        )
        
        early_probs = model.predict(early_features)
        late_probs = model.predict(late_features)
        
        # With less time, draw probability should increase when level
        assert late_probs["draw"] > early_probs["draw"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])