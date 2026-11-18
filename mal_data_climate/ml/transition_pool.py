"""Pool incremental de la matriz de transicion por bioma (GLOBAL-005).

Almacena observaciones (bioma, estado_inicial, fase_ENSO, estado_siguiente)
de forma persistente y re-estima las matrices de transicion 3x3 a partir del
pool completo. La estimacion por celda individual no se intenta (muestras
insuficientes); se usa el prior de bioma con efecto local via pooling
jerarquico (Maher).

    python -m mal_data_climate.ml.transition_pool
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

N_ESTADOS = 3
N_BIOMAS = 4


class TransitionPool:
    """Pool persistente e incremental de transiciones por bioma x ENSO."""

    def __init__(self, path: Path | str | None = None) -> None:
        self.path = Path(path) if path is not None else None
        self.observations: list[dict[str, int]] = []
        if self.path is not None and self.path.exists():
            self.load(self.path)

    # ------------------------------------------------------------------ #
    # Observaciones
    # ------------------------------------------------------------------ #
    def add(
        self,
        bioma: int,
        start_state: int,
        enso_phase: int,
        next_state: int,
    ) -> None:
        if not (0 <= bioma < N_BIOMAS):
            raise ValueError(f"bioma fuera de rango: {bioma}")
        if not (0 <= start_state < N_ESTADOS):
            raise ValueError(f"start_state fuera de rango: {start_state}")
        if not (0 <= enso_phase < 3):
            raise ValueError(f"enso_phase fuera de rango: {enso_phase}")
        if not (0 <= next_state < N_ESTADOS):
            raise ValueError(f"next_state fuera de rango: {next_state}")
        self.observations.append(
            {
                "bioma": int(bioma),
                "start_state": int(start_state),
                "enso_phase": int(enso_phase),
                "next_state": int(next_state),
            }
        )

    def add_many(self, records: list[dict[str, int]] | pd.DataFrame) -> int:
        if isinstance(records, pd.DataFrame):
            records = records.to_dict("records")
        n = 0
        for r in records:
            self.add(
                int(r["bioma"]),
                int(r["start_state"]),
                int(r["enso_phase"]),
                int(r["next_state"]),
            )
            n += 1
        return n

    # ------------------------------------------------------------------ #
    # Estimacion
    # ------------------------------------------------------------------ #
    def counts(self) -> np.ndarray:
        """Matriz (bioma, enso_phase, start_state, next_state) de conteos."""
        out = np.zeros((N_BIOMAS, 3, N_ESTADOS, N_ESTADOS), dtype=int)
        for obs in self.observations:
            out[obs["bioma"], obs["enso_phase"], obs["start_state"], obs["next_state"]] += 1
        return out

    def estimate(self, alpha: float = 1.0) -> np.ndarray:
        """Matrices de transicion 3x3 por (bioma, enso_phase) con suavizado.

        Devuelve array de forma (N_BIOMAS, 3, N_ESTADOS, N_ESTADOS). Cada
        matriz fila-suma a 1 (o uniforme si no hay observaciones).
        """
        counts = self.counts()
        # Suavizado de Laplace
        smoothed = counts.astype(float) + alpha
        row_sums = smoothed.sum(axis=-1, keepdims=True)
        row_sums = np.where(row_sums == 0, 1.0, row_sums)
        return smoothed / row_sums

    def skill_by_bioma(self) -> dict[int, float]:
        """Fraccion de observaciones correctamente predichas por el prior de bioma."""
        result: dict[int, float] = {}
        counts = self.counts()
        for b in range(N_BIOMAS):
            total = int(counts[b].sum())
            if total == 0:
                result[b] = 0.0
                continue
            # Prediccion: estado mas frecuente por (enso, start)
            correct = 0
            for e in range(3):
                for s in range(N_ESTADOS):
                    row = counts[b, e, s]
                    if row.sum() == 0:
                        continue
                    correct += int(row.max())
            result[b] = correct / total
        return result

    # ------------------------------------------------------------------ #
    # Persistencia
    # ------------------------------------------------------------------ #
    def save(self, path: Path | str | None = None) -> Path:
        target = Path(path) if path is not None else self.path
        if target is None:
            raise ValueError("no se indico ruta de guardado")
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = {"observations": self.observations}
        target.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        self.path = target
        return target

    def load(self, path: Path | str) -> None:
        target = Path(path)
        if not target.exists():
            self.observations = []
            return
        payload = json.loads(target.read_text(encoding="utf-8"))
        self.observations = list(payload.get("observations", []))
        self.path = target

    def __len__(self) -> int:
        return len(self.observations)

    def __repr__(self) -> str:
        return f"TransitionPool(n={len(self.observations)}, path={self.path})"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m mal_data_climate.ml.transition_pool",
        description="Pool incremental de transiciones por bioma x ENSO.",
    )
    parser.add_argument("--path", type=Path, default=None)
    parser.add_argument("--demo", action="store_true", help="genera observaciones sinteticas")
    args = parser.parse_args(argv)

    path = args.path or (Path("models") / "transition_pool.json")
    pool = TransitionPool(path)

    if args.demo:
        rng = np.random.default_rng(0)
        for _ in range(200):
            pool.add(
                int(rng.integers(0, N_BIOMAS)),
                int(rng.integers(0, N_ESTADOS)),
                int(rng.integers(0, 3)),
                int(rng.integers(0, N_ESTADOS)),
            )
        pool.save(path)
        print(f"pool demo: {len(pool)} observaciones -> {path}")
        print("skill por bioma:", pool.skill_by_bioma())
    else:
        print(f"pool: {len(pool)} observaciones en {path}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
