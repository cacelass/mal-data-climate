"""Modos de teleconexión para NHMM (CLIMATE-006).

ATL3 (Niño3.4), IOD (Dipole Mode Index), AMO (Atlantic Multidecadal
Oscillation) implementados como covariables en el modelo.

    python -m mal_data_climate.ml.teleconnections
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from scipy.stats import pearsonr


@dataclass
class TeleconnectionIndex:
    """Índice de teleconexión con estadísticas por régimen.

    Atributos:
        name: nombre del índice (ATL3, IOD, AMO).
        values: array de valores mensuales.
        regimes: dict con valores agrupados por régimen (alto/bajo/neutral).
        n_per_regime: conteo de meses por régimen.
    """

    name: str
    values: np.ndarray  # mensual, float
    regimes: dict[str, np.ndarray] = field(default_factory=dict)
    n_per_regime: dict[str, int] = field(default_factory=dict)

    def classify(self, thresholds: tuple[float, float]) -> dict[str, np.ndarray]:
        """Clasifica valores en regímenes bajo/neutral/alto.

        Args:
            thresholds: (umbral_bajo, umbral_alto).
        """
        low, high = thresholds
        self.regimes = {
            "low": self.values[self.values < low],
            "neutral": self.values[(self.values >= low) & (self.values <= high)],
            "high": self.values[self.values > high],
        }
        self.n_per_regime = {k: len(v) for k, v in self.regimes.items()}
        return self.regimes


@dataclass
class NHMTCovariate:
    """Covariable de teleconexión para NHMM.

    Atributos:
        index: índice de teleconexión clasificado.
        feature_name: nombre de la feature para el modelo.
        regime_effect: efecto estimado por régimen.
    """

    index: TeleconnectionIndex
    feature_name: str
    regime_effect: dict[str, float] = field(default_factory=dict)

    def compute_effect(self, target: np.ndarray) -> dict[str, float]:
        """Calcula el efecto por régimen (media del target por régimen)."""
        effects: dict[str, float] = {}
        for regime, vals in self.index.regimes.items():
            if len(vals) >= 5:  # mínimo 5 observaciones
                # Mapear valores del índice a índices del target
                idx = np.searchsorted(self.index.values, vals)
                idx = np.clip(idx, 0, len(target) - 1)
                effects[regime] = float(np.mean(target[idx]))
            else:
                effects[regime] = float(np.nan)
        self.regime_effect = effects
        return effects


class TeleconnectionManager:
    """Gestión de índices de teleconexión para NHMM."""

    def __init__(self, data_dir: str | Path) -> None:
        self.data_dir = Path(data_dir)
        self.indices: dict[str, TeleconnectionIndex] = {}
        self.covariates: dict[str, NHMTCovariate] = {}

    # --- ATL3 (Niño3.4) ---
    def add_atl3(
        self,
        sst_anomaly: np.ndarray,
        thresholds: tuple[float, float] = (-0.5, 0.5),
    ) -> TeleconnectionIndex:
        """Añade ATL3 como covariable.

        Args:
            sst_anomaly: anomalía de SST para la región Niño3.4 (mensual).
            thresholds: (umbral_el_nino, umbral_la_nina).
        """
        idx = TeleconnectionIndex(name="ATL3", values=sst_anomaly)
        idx.classify(thresholds)
        self.indices["ATL3"] = idx
        return idx

    # --- IOD (Dipole Mode Index) ---
    def add_iod(
        self,
        dmi: np.ndarray,
        thresholds: tuple[float, float] = (-0.4, 0.4),
    ) -> TeleconnectionIndex:
        """Añade IOD como covariable.

        Args:
            dmi: Dipole Mode Index mensual.
            thresholds: (umbral_negativo, umbral_positivo).
        """
        idx = TeleconnectionIndex(name="IOD", values=dmi)
        idx.classify(thresholds)
        self.indices["IOD"] = idx
        return idx

    # --- AMO (Atlantic Multidecadal Oscillation) ---
    def add_amo(
        self,
        amo: np.ndarray,
        thresholds: tuple[float, float] = (-0.3, 0.3),
    ) -> TeleconnectionIndex:
        """Añade AMO como covariable de tendencia.

        Args:
            amo: AMO mensual (promoción de 12 meses para suavizar).
            thresholds: (umbral_negativo, umbral_positivo).
        """
        idx = TeleconnectionIndex(name="AMO", values=amo)
        idx.classify(thresholds)
        self.indices["AMO"] = idx
        return idx

    # --- Verificación de muestras ---
    def verify_min_samples(self, min_n: int = 30) -> dict[str, bool]:
        """Verifica que cada modo tiene n >= 30 por régimen.

        Args:
            min_n: número mínimo de muestras por régimen.

        Returns:
            Dict con veredicto por índice y régimen.
        """
        result: dict[str, bool] = {}
        for name, idx in self.indices.items():
            for regime, count in idx.n_per_regime.items():
                key = f"{name}_{regime}"
                result[key] = count >= min_n
        return result

    # --- Covariates ---
    def build_covariate(
        self,
        index_name: str,
        feature_name: str,
        target: np.ndarray,
    ) -> NHMTCovariate:
        """Construye una covariable NHMM desde un índice.

        Args:
            index_name: nombre del índice (ATL3, IOD, AMO).
            feature_name: nombre de la feature para el modelo.
            target: array objetivo (precipitación, estado, etc.).

        Returns:
            NHMTCovariate con efecto por régimen calculado.
        """
        if index_name not in self.indices:
            raise ValueError(f"índice {index_name} no registrado")

        idx = self.indices[index_name]
        cov = NHMTCovariate(index=idx, feature_name=feature_name)
        cov.compute_effect(target)
        self.covariates[feature_name] = cov
        return cov

    # --- Skill reporting ---
    def skill_by_mode(
        self,
        predictions: np.ndarray,
        observations: np.ndarray,
    ) -> dict[str, float]:
        """CRPS reportado por modo de teleconexión.

        Args:
            predictions: predicciones del modelo.
            observations: observaciones reales.

        Returns:
            Dict con CRPS por modo y régimen.
        """
        result: dict[str, float] = {}

        for name, idx in self.indices.items():
            for regime, vals in idx.regimes.items():
                if len(vals) == 0:
                    continue
                # Mapear valores del índice a índices temporales
                idx_map = np.searchsorted(idx.values, vals)
                idx_map = np.clip(idx_map, 0, len(predictions) - 1)

                # CRPS simplificado (MAE como proxy)
                crps = float(np.mean(np.abs(predictions[idx_map] - observations[idx_map])))
                result[f"{name}_{regime}"] = crps

        return result

    # --- Persistencia ---
    def to_dict(self) -> dict[str, Any]:
        return {
            "indices": {
                name: {
                    "name": idx.name,
                    "values": idx.values.tolist(),
                    "regimes": {k: v.tolist() for k, v in idx.regimes.items()},
                    "n_per_regime": idx.n_per_regime,
                }
                for name, idx in self.indices.items()
            },
            "covariates": {
                name: {
                    "feature_name": cov.feature_name,
                    "regime_effect": cov.regime_effect,
                }
                for name, cov in self.covariates.items()
            },
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> TeleconnectionManager:
        tm = cls(data_dir=Path("."))
        for name, data in d["indices"].items():
            idx = TeleconnectionIndex(
                name=data["name"],
                values=np.array(data["values"]),
            )
            idx.regimes = {k: np.array(v) for k, v in data["regimes"].items()}
            idx.n_per_regime = data["n_per_regime"]
            tm.indices[name] = idx
        return tm

    def __repr__(self) -> str:
        return f"TeleconnectionManager(indices={list(self.indices.keys())}, covariates={list(self.covariates.keys())})"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m mal_data_climate.ml.teleconnections",
        description="Modos de teleconexión para NHMM (ATL3, IOD, AMO).",
    )
    parser.add_argument("--demo", action="store_true", help="ejecuta con datos sintéticos")
    args = parser.parse_args(argv)

    if args.demo:
        rng = np.random.default_rng(42)
        n = 360  # 30 años de datos mensuales

        # Datos sintéticos de teleconexiones
        atl3 = rng.normal(0, 0.8, n)  # Niño3.4
        iod = rng.normal(0, 0.5, n)  # DMI
        amo = rng.normal(0, 0.4, n)  # AMO

        # Target (precipitación simulada)
        target = rng.normal(50, 20, n)

        # Crear manager
        tm = TeleconnectionManager(Path("/tmp/tele_test"))
        tm.add_atl3(atl3)
        tm.add_iod(iod)
        tm.add_iod(iod)
        tm.add_amo(amo)

        # Verificar muestras
        verify = tm.verify_min_samples(30)
        print("Verificación n >= 30:")
        for k, v in verify.items():
            print(f"  {k}: {'OK' if v else 'INSUFICIENTE'}")

        # Construir covariates
        for name in ["ATL3", "IOD", "AMO"]:
            cov = tm.build_covariate(name, f"tele_{name.lower()}", target)
            print(f"\n{name} effects: {cov.regime_effect}")

        # Skill por modo
        predictions = target + rng.normal(0, 10, n)
        skill = tm.skill_by_mode(predictions, target)
        print(f"\nSkill CRPS por modo:")
        for k, v in skill.items():  # type: ignore[assignment]
            print(f"  {k}: {v:.2f}")

        return 0
    else:
        print("uso: --demo para datos sintéticos")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
