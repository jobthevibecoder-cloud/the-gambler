#!/usr/bin/env python3
"""
V2 Backtest - Historical backtest using V2 Analysis Service

Uses the V2 specification:
- Pre-match team analysis (last 10, squad, players)
- Initial two-team percentage split
- 70-minute live analysis with V2 logic
- Final percentage and V2 prediction (50/50=Draw, 51%+=Select)
"""

import asyncio
import sys
import os
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass, asdict
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.evaluation.backtest import BacktestEngine
from app.services.v2_analysis import create_v2_analysis_service, V2AnalysisService
from app.normalization.v2_schemas import (
    TeamSide, MatchStatus, TeamAnalysis, TeamLiveAnalysis,
    PlayerAnalysis, PlayerLivePerformance
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class V2BacktestRunner:
    """Runs backtests using V2 Analysis Service."""
    
    def __init__(self, engine: BacktestEngine):
        self.engine = engine
        self.v2_service = create_v2_analysis_service()
    
    def run_v2_backtest(
        self,
        competitions: List[str],
        minutes: List[int] = [70],  # V2 only uses 70 minutes
        season: str = "2627",
        download: bool = True
    ) -> pd.DataFrame:
        """Run V2 backtest across competitions."""
        all_predictions = []
        
        for comp_code in competitions:
            logger.info(f"Processing {comp_code}...")
            
            if download:
                self.engine.download_competition_data(comp_code, season)
            
            results_df, fixtures_df, goals_df = self.engine.load_competition_data(comp_code, season)
            
            if results_df.empty:
                logger.warning(f"No results data for {comp_code}")
                continue
            
            # Process each finished match
            for _, row in results_df.iterrows():
                match = self.engine.parse_match_row(row, comp_code, goals_df)
                if not match:
                    continue
                
                # Only backtest matches with enough data
                if match.home_shots == 0 and match.away_shots == 0:
                    continue
                
                # V2 only evaluates at 70 minutes
                for minute in minutes:
                    if minute >= 90:
                        continue
                    
                    # Simulate V2 analysis
                    features = self.engine.simulate_match_at_minute(match, minute)
                    if not features:
                        continue
                    
                    # Get model prediction (simplified for backtest)
                    model_probs_dict = self.engine.model.predict(features)
                    model_probs = [model_probs_dict["home"], model_probs_dict["draw"], model_probs_dict["away"]]
                    
                    actual_result = 0 if match.home_score > match.away_score else (1 if match.home_score == match.away_score else 2)
                    
                    # V2: Two-team percentage (home vs away, no draw probability)
                    # We need to convert 3-way to 2-way for V2
                    home_pct = model_probs[0] * 100 + model_probs[1] * 0.5  # home gets half of draw
                    away_pct = model_probs[2] * 100 + model_probs[1] * 0.5  # away gets half of draw
                    
                    # Normalize
                    total = home_pct + away_pct
                    home_pct = (home_pct / total) * 100
                    away_pct = (away_pct / total) * 100
                    
                    # V2 prediction logic
                    if abs(home_pct - away_pct) < 0.1:
                        prediction = "draw"
                    elif home_pct > away_pct:
                        prediction = "home"
                    else:
                        prediction = "away"
                    
                    actual = ["home", "draw", "away"][actual_result]
                    correct = prediction == actual
                    
                    # Brier score (on two-team probabilities)
                    actual_vec = [1, 0] if actual_result == 0 else ([0, 1] if actual_result == 2 else [0.5, 0.5])
                    pred_vec = [home_pct/100, away_pct/100]
                    brier = sum((p - a)**2 for p, a in zip(pred_vec, actual_vec))
                    
                    # Log loss
                    eps = 1e-15
                    if actual_result == 0:
                        p = max(eps, min(1-eps, home_pct/100))
                    elif actual_result == 2:
                        p = max(eps, min(1-eps, away_pct/100))
                    else:
                        p = max(eps, min(1-eps, 0.5))
                    log_loss = -np.log(p)
                    
                    all_predictions.append({
                        "fixture_id": match.fixture_id,
                        "competition": match.competition,
                        "date": match.date.strftime("%Y-%m-%d"),
                        "home_team": match.home_team,
                        "away_team": match.away_team,
                        "score": f"{match.home_score}-{match.away_score}",
                        "minute": minute,
                        "home_pct": round(home_pct, 1),
                        "away_pct": round(away_pct, 1),
                        "prediction": prediction,
                        "actual": actual,
                        "correct": correct,
                        "brier_score": brier,
                        "log_loss": log_loss,
                    })
        
        return pd.DataFrame(all_predictions)
    
    def evaluate_v2_results(self, df: pd.DataFrame) -> Dict:
        """Evaluate V2 backtest results."""
        if df.empty:
            return {}
        
        # Overall metrics
        total = len(df)
        accuracy = df["correct"].mean()
        brier = df["brier_score"].mean()
        log_loss = df["log_loss"].mean()
        
        # By minute
        by_minute = df.groupby("minute").agg({
            "correct": "mean",
            "brier_score": "mean",
            "log_loss": "mean",
            "fixture_id": "count"
        }).to_dict()
        
        # By competition
        by_comp = df.groupby("competition").agg({
            "correct": "mean",
            "brier_score": "mean",
            "log_loss": "mean",
            "fixture_id": "count"
        }).to_dict()
        
        # Prediction distribution
        pred_dist = df["prediction"].value_counts().to_dict()
        actual_dist = df["actual"].value_counts().to_dict()
        
        # Draw accuracy
        draw_pred = df[df["prediction"] == "draw"]
        draw_correct = draw_pred["correct"].mean() if len(draw_pred) > 0 else 0
        home_pred = df[df["prediction"] == "home"]
        home_correct = home_pred["correct"].mean() if len(home_pred) > 0 else 0
        away_pred = df[df["prediction"] == "away"]
        away_correct = away_pred["correct"].mean() if len(away_pred) > 0 else 0
        
        return {
            "total_predictions": total,
            "accuracy": accuracy,
            "brier_score_mean": brier,
            "log_loss_mean": log_loss,
            "by_minute": by_minute,
            "by_competition": by_comp,
            "prediction_distribution": pred_dist,
            "actual_distribution": actual_dist,
            "draw_accuracy": draw_correct,
            "home_accuracy": home_correct,
            "away_accuracy": away_correct,
            "draw_predictions": len(draw_pred),
            "home_predictions": len(home_pred),
            "away_predictions": len(away_pred),
        }


async def run_v2_backtest():
    """Run complete V2 historical backtest."""
    engine = BacktestEngine()
    runner = V2BacktestRunner(engine)
    
    # Major competitions
    competitions = ["ENG_1", "ESP_1", "GER_1", "ITA_1", "FRA_1", "NED_1", "POR_1"]
    
    logger.info("Starting V2 historical backtest...")
    df = runner.run_v2_backtest(
        competitions=competitions,
        minutes=[70],  # V2 only uses 70 minutes
        season="2627",
        download=True
    )
    
    if df.empty:
        logger.error("No backtest results generated")
        return
    
    # Evaluate
    metrics = runner.evaluate_v2_results(df)
    
    # Save results
    output_dir = Path("./data/backtest_results_v2")
    output_dir.mkdir(parents=True, exist_ok=True)
    
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    df.to_csv(output_dir / f"v2_backtest_predictions_{timestamp}.csv", index=False)
    
    with open(output_dir / f"v2_backtest_metrics_{timestamp}.json", "w") as f:
        json.dump(metrics, f, indent=2, default=str)
    
    # Print summary
    logger.info(f"V2 Backtest complete. Results saved to {output_dir}")
    logger.info(f"Total predictions: {metrics.get('total_predictions', 0)}")
    logger.info(f"Accuracy: {metrics.get('accuracy', 0):.3f}")
    logger.info(f"Brier score: {metrics.get('brier_score_mean', 0):.4f}")
    logger.info(f"Log loss: {metrics.get('log_loss_mean', 0):.4f}")
    logger.info(f"Prediction distribution: {metrics.get('prediction_distribution', {})}")
    logger.info(f"Draw accuracy: {metrics.get('draw_accuracy', 0):.3f}")
    logger.info(f"Home accuracy: {metrics.get('home_accuracy', 0):.3f}")
    logger.info(f"Away accuracy: {metrics.get('away_accuracy', 0):.3f}")
    
    return df, metrics


if __name__ == "__main__":
    asyncio.run(run_v2_backtest())