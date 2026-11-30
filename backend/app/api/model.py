# Model evaluation and info API routes
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime
from app.storage.database import get_db
from app.storage.models import ModelVersion, PredictionSnapshot, SettledOutcome
from app.models.registry import get_model_registry
from pydantic import BaseModel


router = APIRouter()


class ModelInfoResponse(BaseModel):
    version: str
    method: str
    trained_at: datetime
    training_fixtures: int
    validation_fixtures: int
    brier_score: Optional[float]
    log_loss: Optional[float]
    is_active: bool


class CalibrationDataResponse(BaseModel):
    minute_bands: dict
    score_states: dict
    red_card_states: dict
    competitions: dict


class EvaluationMetricsResponse(BaseModel):
    total_predictions: int
    brier_score: Optional[float]
    log_loss: Optional[float]
    calibration: CalibrationDataResponse
    by_minute_band: dict
    by_score_state: dict
    coverage: float


@router.get("/model/info", response_model=List[ModelInfoResponse])
async def get_model_info(db: Session = Depends(get_db)):
    """Get registered model versions."""
    models = db.query(ModelVersion).order_by(ModelVersion.trained_at.desc()).all()
    return [ModelInfoResponse.model_validate(m) for m in models]


@router.get("/model/active", response_model=ModelInfoResponse)
async def get_active_model():
    """Get active model info."""
    registry = get_model_registry()
    active = registry.get_active()
    if not active:
        return {"error": "No active model"}, 404
    
    return ModelInfoResponse(
        version=active.model_version,
        method="Poisson goal model",
        trained_at=datetime.utcnow(),
        training_fixtures=0,
        validation_fixtures=0,
        brier_score=None,
        log_loss=None,
        is_active=True,
    )


@router.get("/model/evaluation", response_model=EvaluationMetricsResponse)
async def get_model_evaluation(db: Session = Depends(get_db)):
    """Get model evaluation metrics from settled outcomes."""
    # Get predictions that have settled outcomes
    settled = db.query(SettledOutcome).join(PredictionSnapshot).all()
    
    if not settled:
        return EvaluationMetricsResponse(
            total_predictions=0,
            brier_score=None,
            log_loss=None,
            calibration=CalibrationDataResponse(
                minute_bands={}, score_states={}, red_card_states={}, competitions={}
            ),
            by_minute_band={},
            by_score_state={},
            coverage=0.0,
        )
    
    # Calculate Brier score and log loss
    import math
    
    brier_sum = 0.0
    log_loss_sum = 0.0
    count = 0
    
    for o in settled:
        pred = o.prediction
        if not pred:
            continue
        
        # True outcome as one-hot
        true_probs = {"home": 0.0, "draw": 0.0, "away": 0.0}
        true_probs[o.result.value] = 1.0
        
        # Predicted probabilities
        pred_probs = {
            "home": pred.model_home_win,
            "draw": pred.model_draw,
            "away": pred.model_away_win,
        }
        
        # Brier score
        for outcome in ["home", "draw", "away"]:
            diff = pred_probs[outcome] - true_probs[outcome]
            brier_sum += diff * diff
        
        # Log loss
        true_outcome = o.result.value
        pred_prob = max(pred_probs[true_outcome], 1e-15)
        log_loss_sum += -math.log(pred_prob)
        
        count += 1
    
    brier_score = brier_sum / (count * 3) if count > 0 else None
    log_loss = log_loss_sum / count if count > 0 else None
    
    # By minute band
    by_minute = {}
    for o in settled:
        pred = o.prediction
        if not pred:
            continue
        minute = pred.minute
        if minute < 30:
            band = "0-29"
        elif minute < 45:
            band = "30-44"
        elif minute < 60:
            band = "45-59"
        elif minute < 75:
            band = "60-74"
        elif minute < 90:
            band = "75-89"
        else:
            band = "90+"
        
        if band not in by_minute:
            by_minute[band] = {"count": 0, "brier": 0.0, "log_loss": 0.0, "correct": 0}
        
        by_minute[band]["count"] += 1
        
        # Brier for this prediction
        true_probs = {"home": 0.0, "draw": 0.0, "away": 0.0}
        true_probs[o.result.value] = 1.0
        pred_probs = {"home": pred.model_home_win, "draw": pred.model_draw, "away": pred.model_away_win}
        
        for outcome in ["home", "draw", "away"]:
            diff = pred_probs[outcome] - true_probs[outcome]
            by_minute[band]["brier"] += diff * diff
        
        pred_prob = max(pred_probs[o.result.value], 1e-15)
        by_minute[band]["log_loss"] += -math.log(pred_prob)
        
        probs = {"home": pred.model_home_win, "draw": pred.model_draw, "away": pred.model_away_win}
        model_pred = max(probs, key=probs.get)
        if model_pred == o.result.value:
            by_minute[band]["correct"] += 1
    
    # Average by band
    for band in by_minute.values():
        n = band["count"]
        band["brier"] = band["brier"] / (n * 3) if n > 0 else 0
        band["log_loss"] = band["log_loss"] / n if n > 0 else 0
        band["accuracy"] = band["correct"] / n if n > 0 else 0
    
    # By score state
    by_score = {}
    for o in settled:
        pred = o.prediction
        if not pred:
            continue
        
        diff = pred.score_home - pred.score_away
        if diff == 0:
            state = "level"
        elif diff == 1:
            state = "home_lead_1"
        elif diff == -1:
            state = "away_lead_1"
        elif diff >= 2:
            state = "home_lead_2+"
        else:
            state = "away_lead_2+"
        
        if state not in by_score:
            by_score[state] = {"count": 0, "brier": 0.0, "log_loss": 0.0, "correct": 0}
        
        by_score[state]["count"] += 1
        
        true_probs = {"home": 0.0, "draw": 0.0, "away": 0.0}
        true_probs[o.result.value] = 1.0
        pred_probs = {"home": pred.model_home_win, "draw": pred.model_draw, "away": pred.model_away_win}
        
        for outcome in ["home", "draw", "away"]:
            diff = pred_probs[outcome] - true_probs[outcome]
            by_score[state]["brier"] += diff * diff
        
        pred_prob = max(pred_probs[o.result.value], 1e-15)
        by_score[state]["log_loss"] += -math.log(pred_prob)
        
        probs = {"home": pred.model_home_win, "draw": pred.model_draw, "away": pred.model_away_win}
        model_pred = max(probs, key=probs.get)
        if model_pred == o.result.value:
            by_score[state]["correct"] += 1
    
    for state in by_score.values():
        n = state["count"]
        state["brier"] = state["brier"] / (n * 3) if n > 0 else 0
        state["log_loss"] = state["log_loss"] / n if n > 0 else 0
        state["accuracy"] = state["correct"] / n if n > 0 else 0
    
    # Coverage: percentage of live fixtures with valid predictions
    total_live = db.query(PredictionSnapshot).join(
        ModelVersion, PredictionSnapshot.model_version == ModelVersion.version
    ).count()  # Simplified
    
    return EvaluationMetricsResponse(
        total_predictions=count,
        brier_score=brier_score,
        log_loss=log_loss,
        calibration=CalibrationDataResponse(
            minute_bands={}, score_states={}, red_card_states={}, competitions={}
        ),
        by_minute_band=by_minute,
        by_score_state=by_score,
        coverage=0.0,  # Would need live fixture count
    )


@router.post("/model/activate/{version}")
async def activate_model(version: str, db: Session = Depends(get_db)):
    """Activate a model version."""
    registry = get_model_registry()
    try:
        registry.set_active(version)
        
        # Update database
        db.query(ModelVersion).update({ModelVersion.is_active: False})
        model = db.query(ModelVersion).filter(ModelVersion.version == version).first()
        if model:
            model.is_active = True
        db.commit()
        
        return {"activated": version}
    except ValueError as e:
        return {"error": str(e)}, 400