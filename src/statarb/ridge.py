"""Ridge entry filter. Each forward label must finish within the training window."""

from dataclasses import dataclass
from datetime import datetime

from .config import Config
from .data import ResearchError, Session
from .model import ModelVersion, zscore


@dataclass(frozen=True)
class TrainingRow:
    as_of: datetime
    label_start: datetime
    label_end: datetime
    features: tuple[float, float]
    change: float


@dataclass(frozen=True)
class RidgeFit:
    intercept: float
    z_weight: float
    delta_weight: float
    n_labels: int
    last_feature: datetime
    last_label_end: datetime
    version: str = "ridge-next-close-change-v1"

    def predict(self, z: float, delta: float) -> float:
        return self.intercept + self.z_weight * z + self.delta_weight * delta


def training_rows(train: list[Session], model: ModelVersion, cfg: Config) -> list[TrainingRow]:
    if train[-1].close != model.formed_at:
        raise ResearchError("label window differs from model formation window")
    spreads = [model.spread(day) for day in train]
    rows = []
    for i in range(cfg.lookback, len(train) - cfg.horizon - 1):
        start = i + 1
        end = start + cfg.horizon
        z = zscore(spreads[i], spreads[i - cfg.lookback : i], cfg.lookback)
        if z is not None:
            rows.append(
                TrainingRow(
                    train[i].close,
                    train[start].close,
                    train[end].close,
                    (z, spreads[i] - spreads[i - 1]),
                    spreads[end] - spreads[start],
                )
            )
    return rows


def fit_ridge(train: list[Session], model: ModelVersion, cfg: Config) -> RidgeFit:
    from sklearn.linear_model import Ridge
    from sklearn.preprocessing import StandardScaler

    rows = training_rows(train, model, cfg)
    if len(rows) < 10:
        raise ResearchError("insufficient complete ridge training labels")
    scaler = StandardScaler()
    features = scaler.fit_transform([r.features for r in rows])
    estimator = Ridge(alpha=cfg.ridge_alpha, solver="svd").fit(features, [r.change for r in rows])
    weights = estimator.coef_ / scaler.scale_
    bias = estimator.intercept_ - weights @ scaler.mean_
    return RidgeFit(
        float(bias),
        float(weights[0]),
        float(weights[1]),
        len(rows),
        rows[-1].as_of,
        rows[-1].label_end,
    )
