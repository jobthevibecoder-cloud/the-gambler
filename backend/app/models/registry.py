# Model registry and factory
from typing import Dict, Optional
from app.models.baseline import BaselineModel, create_baseline_model
from app.normalization.schemas import FeatureSnapshot


class ModelRegistry:
    """Registry for model versions."""

    def __init__(self):
        self._models: Dict[str, BaselineModel] = {}
        self._active_version: Optional[str] = None

    def register(self, version: str, model: BaselineModel):
        self._models[version] = model

    def get(self, version: str) -> Optional[BaselineModel]:
        return self._models.get(version)

    def get_active(self) -> Optional[BaselineModel]:
        if self._active_version:
            return self._models.get(self._active_version)
        return None

    def set_active(self, version: str):
        if version in self._models:
            self._active_version = version
        else:
            raise ValueError(f"Model version {version} not registered")

    def list_versions(self) -> list:
        return list(self._models.keys())


# Global registry
_model_registry = ModelRegistry()


def get_model_registry() -> ModelRegistry:
    return _model_registry


def initialize_models():
    """Initialize and register all model versions."""
    # Register baseline model
    baseline = create_baseline_model("v1-baseline")
    _model_registry.register("v1-baseline", baseline)
    _model_registry.set_active("v1-baseline")
    
    # TODO: Register v2 when implemented
    # v2 = create_live_model("v2-live")
    # _model_registry.register("v2-live", v2)


def predict_with_active_model(features: FeatureSnapshot) -> Dict[str, float]:
    """Generate prediction using active model."""
    model = _model_registry.get_active()
    if not model:
        raise RuntimeError("No active model registered")
    return model.predict(features)


def predict_with_uncertainty(features: FeatureSnapshot) -> tuple:
    """Generate prediction with uncertainty using active model."""
    model = _model_registry.get_active()
    if not model:
        raise RuntimeError("No active model registered")
    return model.predict_with_uncertainty(features)