"""Decisiones puras. Ninguna de ellas escribe en producción."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class FeatureDrift:
    name: str
    kind: str
    psi: float
    ks: float | None
    drift: bool

    def as_dict(self) -> dict:
        payload = asdict(self)
        payload["psi"] = round(self.psi, 4)
        if self.ks is not None:
            payload["ks"] = round(self.ks, 4)
        return payload


@dataclass(frozen=True)
class DriftDecision:
    drift: bool
    reason: str
    rows: int
    features: tuple[FeatureDrift, ...]

    def as_dict(self) -> dict:
        return {
            "drift": self.drift,
            "reason": self.reason,
            "rows": self.rows,
            "features": [item.as_dict() for item in self.features],
        }


def decide_drift(
    features: list[FeatureDrift],
    *,
    rows: int,
    min_rows: int,
    psi_threshold: float,
) -> DriftDecision:
    if rows < min_rows:
        return DriftDecision(
            drift=False,
            reason=f"lote con {rows} filas, por debajo del minimo {min_rows}",
            rows=rows,
            features=tuple(features),
        )
    drifted = [item.name for item in features if item.drift]
    if drifted:
        names = ", ".join(drifted)
        return DriftDecision(
            drift=True,
            reason=f"PSI por encima de {psi_threshold} en {names}",
            rows=rows,
            features=tuple(features),
        )
    return DriftDecision(
        drift=False,
        reason=f"ninguna feature supera PSI {psi_threshold}",
        rows=rows,
        features=tuple(features),
    )


@dataclass(frozen=True)
class PromotionDecision:
    promote_to_staging: bool
    promote_to_production: bool
    reason: str
    candidate_auc: float | None
    champion_auc: float | None
    frozen: bool
    trainer_decision: str | None

    def as_dict(self) -> dict:
        return asdict(self)


def decide_promotion(
    *,
    candidate_auc: float | None,
    champion_auc: float | None,
    trainer_decision: str | None,
    frozen: bool,
    min_auc: float = 0.75,
    margin: float = 0.0,
) -> PromotionDecision:
    """La vía automática nunca pone promote_to_production a True."""

    def reject(reason: str) -> PromotionDecision:
        return PromotionDecision(
            promote_to_staging=False,
            promote_to_production=False,
            reason=reason,
            candidate_auc=(
                candidate_auc if candidate_auc is None or math.isfinite(candidate_auc) else None
            ),
            champion_auc=(
                champion_auc if champion_auc is None or math.isfinite(champion_auc) else None
            ),
            frozen=frozen,
            trainer_decision=trainer_decision,
        )

    if frozen:
        return reject("promotion_frozen: el reentreno queda registrado y staging no se mueve")
    if trainer_decision == "rejected":
        return reject("el trainer no promovio al candidato dentro del volumen de trabajo")
    if candidate_auc is None:
        return reject("el candidato no trae ROC AUC")
    # NaN makes ordered comparisons false, so threshold checks alone fail open.
    if not math.isfinite(candidate_auc) or not 0 <= candidate_auc <= 1:
        return reject("ROC AUC del candidato no valido: debe ser finito entre 0 y 1")
    if champion_auc is not None and (not math.isfinite(champion_auc) or not 0 <= champion_auc <= 1):
        return reject("ROC AUC del campeon no valido: debe ser finito entre 0 y 1")
    if not math.isfinite(min_auc) or not 0 <= min_auc <= 1:
        return reject("umbral ROC AUC no valido: debe ser finito entre 0 y 1")
    if not math.isfinite(margin):
        return reject("margen de promocion no valido: debe ser finito")
    if candidate_auc < min_auc:
        return reject(f"AUC {candidate_auc:.4f} por debajo del minimo {min_auc}")
    if champion_auc is not None and candidate_auc < champion_auc - margin:
        return reject(f"AUC {candidate_auc:.4f} < campeon {champion_auc:.4f} - margen {margin}")
    compared = "sin campeon previo" if champion_auc is None else f"campeon {champion_auc:.4f}"
    return PromotionDecision(
        promote_to_staging=True,
        promote_to_production=False,
        reason=f"AUC {candidate_auc:.4f} supera el gate ({compared}); solo staging",
        candidate_auc=candidate_auc,
        champion_auc=champion_auc,
        frozen=frozen,
        trainer_decision=trainer_decision,
    )
