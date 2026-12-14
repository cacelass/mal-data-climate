"""Adaptación del método En-Peu (ANFAIA) a charcas en depresiones (HAB-002).

Honestidad de origen (criterio 1 y 5):

- Este módulo **no** usa datos reales de En-Peu ni copia código de ANFAIA.
- Se reutiliza el *método* (regresión tabular con RF/HistGradientBoosting,
  importancia por permutación y PDP, validación espacial por bloques) y el
  diseño experimental, no el código ni los datos. El repo ANFAIA/En-Peu no
  declara LICENSE, así que esa es la decisión de licencia registrada en
  ``docs/references/12-enpeu-charcas.md``.
- Sin un DEM real de depresiones en este entorno, el builder acepta
  registros de depresiones (lat/lon, área, profundidad geométrica y,
  opcionales, pendiente y distancia a la red de drenaje) aportados por el
  llamante. Los targets observados pueden venir en el propio registro.
- Solo como fixture de demo/test (``synthetic_targets=True`` o
  :func:`make_synthetic_depressions`) los targets ``depth_m`` /
  ``duration_days`` se generan con una regla física documentada + ruido
  con semilla, y el dataset queda **etiquetado** como sintético
  (``provenance="synthetic_physical_rule_fixture_NOT_real_data"``).

Regla física de la fixture (``physical_targets``):

    V_cap ≈ shape_factor · A · D_geom        (paraboloide: profundidad media D/2)
    depth_m = shape_factor · fill_eff · D_geom
    fill_eff = fill_fraction · clip(1 − 0.8·slope, 0.55, 1.0)
    duration_days = depth_mm / [(evap + infilt) · (1 + 0.3·exp(−dist/500))]

multiplicados por ruido gaussiano relativo con semilla (``DatasetConfig``).
El área se cancela en la profundidad media: ``depth ≈ k · D_geom``. Esa es
la regla física que actúa como baseline adicional sencillo.

Uso:

    python -m mal_data_climate.habitat.enpeu --demo
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np
from numpy.typing import NDArray
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.inspection import partial_dependence, permutation_importance
from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error
from sklearn.pipeline import Pipeline

# ---------------------------------------------------------------------------
# Constantes del contrato / orden de evaluación
# ---------------------------------------------------------------------------

#: Columnas de features, siempre en este orden (las opcionales van como NaN
#: si ningún registro las trae; los modelos ML las imputan por mediana).
FEATURE_NAMES: tuple[str, ...] = (
    "area_m2",
    "geom_depth_m",
    "log_area_m2",
    "volume_capacity_m3",
    "slope",
    "distance_to_network_m",
)

TARGET_NAMES: tuple[str, ...] = ("depth_m", "duration_days")

#: Baseline trivial declarado ANTES de modelar: predictors en este orden en
#: :func:`evaluate_models` (media → regla física → modelos ML).
MODEL_ORDER: tuple[str, ...] = (
    "mean_baseline",
    "physical_rule_geom_depth",
    "random_forest",
    "hist_gradient_boosting",
)

ML_MODELS: tuple[str, ...] = ("random_forest", "hist_gradient_boosting")

SYNTHETIC_PROVENANCE = "synthetic_physical_rule_fixture_NOT_real_data"
OBSERVED_PROVENANCE = "observed_targets_supplied_by_caller"

GEOM_DEPTH_FEATURE = "geom_depth_m"


# ---------------------------------------------------------------------------
# Configuración y registros de entrada
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DatasetConfig:
    """Configuración reproducible del builder (entra en el hash)."""

    block_size_deg: float = 0.5
    fill_fraction: float = 0.65
    shape_factor: float = 0.5
    evaporation_mm_day: float = 3.0
    infiltration_mm_day: float = 5.0
    noise_depth_rel: float = 0.08
    noise_duration_rel: float = 0.10
    seed: int = 42

    def __post_init__(self) -> None:
        if not self.block_size_deg > 0:
            raise ValueError("block_size_deg debe ser > 0")
        if not 0.0 < self.fill_fraction <= 1.0:
            raise ValueError("fill_fraction debe estar en (0, 1]")
        if not 0.0 < self.shape_factor <= 1.0:
            raise ValueError("shape_factor debe estar en (0, 1]")
        if self.evaporation_mm_day < 0 or self.infiltration_mm_day < 0:
            raise ValueError("evaporación e infiltración deben ser >= 0")
        if self.evaporation_mm_day + self.infiltration_mm_day <= 0:
            raise ValueError("evaporación + infiltración debe ser > 0")
        if self.noise_depth_rel < 0 or self.noise_duration_rel < 0:
            raise ValueError("los ruidos relativos deben ser >= 0")


@dataclass(frozen=True)
class DepressionRecord:
    """Registro de una depresión (p. ej. salida de un detector 30 m).

    ``slope`` (pendiente aprox., adimensional m/m) y
    ``distance_to_network_m`` son opcionales: si no vienen, la feature
    queda como NaN y se imputa en los modelos. ``depth_m`` /
    ``duration_days`` son targets observados opcionales (requeridos si el
    builder no genera targets sintéticos).
    """

    lat: float
    lon: float
    area_m2: float
    geom_depth_m: float
    slope: float | None = None
    distance_to_network_m: float | None = None
    depth_m: float | None = None
    duration_days: float | None = None

    def __post_init__(self) -> None:
        for name, value in (
            ("lat", self.lat),
            ("lon", self.lon),
            ("area_m2", self.area_m2),
            ("geom_depth_m", self.geom_depth_m),
        ):
            if not math.isfinite(float(value)):
                raise ValueError(f"{name} debe ser finito")
        if not self.area_m2 > 0:
            raise ValueError("area_m2 debe ser > 0")
        if self.geom_depth_m < 0:
            raise ValueError("geom_depth_m debe ser >= 0")
        if self.slope is not None and self.slope < 0:
            raise ValueError("slope debe ser >= 0")
        if self.distance_to_network_m is not None and self.distance_to_network_m < 0:
            raise ValueError("distance_to_network_m debe ser >= 0")
        if self.depth_m is not None and self.depth_m < 0:
            raise ValueError("depth_m debe ser >= 0")
        if self.duration_days is not None and self.duration_days < 0:
            raise ValueError("duration_days debe ser >= 0")


# ---------------------------------------------------------------------------
# Regla física (solo fixture sintética) y generador sintético
# ---------------------------------------------------------------------------


def physical_targets(record: DepressionRecord, config: DatasetConfig, rng: np.random.Generator) -> tuple[float, float]:
    """Targets de la fixture sintética vía la regla física documentada.

    Ver la fórmula completa en el docstring del módulo. Devuelve
    ``(depth_m, duration_days)`` con ruido multiplicativo de semilla.
    """
    slope_factor = 1.0
    if record.slope is not None:
        slope_factor = float(min(1.0, max(0.55, 1.0 - 0.8 * float(record.slope))))
    fill_eff = config.fill_fraction * slope_factor
    depth_clean = config.shape_factor * fill_eff * float(record.geom_depth_m)

    proximity_factor = 1.0
    if record.distance_to_network_m is not None:
        proximity_factor = 1.0 + 0.3 * math.exp(-float(record.distance_to_network_m) / 500.0)
    loss_mm_day = (config.evaporation_mm_day + config.infiltration_mm_day) * proximity_factor
    duration_clean = depth_clean * 1000.0 / loss_mm_day if loss_mm_day > 0 else 0.0

    depth_noise = max(0.05, 1.0 + float(rng.normal(0.0, config.noise_depth_rel)))
    duration_noise = max(0.05, 1.0 + float(rng.normal(0.0, config.noise_duration_rel)))
    return (max(0.0, depth_clean * depth_noise), max(0.0, duration_clean * duration_noise))


def make_synthetic_depressions(n: int = 240, seed: int = 42) -> list[DepressionRecord]:
    """Fixture sintética de depresiones (NO datos reales).

    Coordenadas en una extensión tipo sur de Ghana solo para ejercitar los
    bloques espaciales del demo/test; ningún valor procede de En-Peu ni de
    un DEM real. Determinista para una ``seed`` dada.
    """
    if n <= 0:
        raise ValueError("n debe ser > 0")
    rng = np.random.default_rng(seed)
    lat = rng.uniform(4.8, 6.8, size=n)
    lon = rng.uniform(-2.5, -0.5, size=n)
    area = np.clip(np.exp(rng.normal(math.log(800.0), 0.7, size=n)), 50.0, 20_000.0)
    geom = np.clip(np.exp(rng.normal(math.log(0.55), 0.45, size=n)) * (area / 800.0) ** 0.15, 0.12, 2.5)
    slope = rng.uniform(0.005, 0.30, size=n)
    distance = np.clip(rng.exponential(400.0, size=n), 5.0, 3_000.0)
    return [
        DepressionRecord(
            lat=float(lat[i]),
            lon=float(lon[i]),
            area_m2=float(area[i]),
            geom_depth_m=float(geom[i]),
            slope=float(slope[i]),
            distance_to_network_m=float(distance[i]),
        )
        for i in range(n)
    ]


# ---------------------------------------------------------------------------
# Dataset construido + hash
# ---------------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class EnpeuDataset:
    """Dataset tabular construido por :func:`build_dataset`."""

    feature_names: tuple[str, ...]
    x: NDArray[np.float64]
    lat: NDArray[np.float64]
    lon: NDArray[np.float64]
    depth_m: NDArray[np.float64]
    duration_days: NDArray[np.float64]
    config: DatasetConfig
    provenance: str
    dataset_hash: str

    @property
    def n(self) -> int:
        return int(self.x.shape[0])

    def target_array(self, target_name: str) -> NDArray[np.float64]:
        if target_name == "depth_m":
            return self.depth_m
        if target_name == "duration_days":
            return self.duration_days
        raise KeyError(f"target desconocido: {target_name!r} (válidos: {TARGET_NAMES})")


def _compute_hash(config: DatasetConfig, x: NDArray[np.float64], depth: NDArray[np.float64], duration: NDArray[np.float64]) -> str:
    """sha256 canónico de features + targets + config (versionado)."""
    payload: dict[str, Any] = {
        "config": asdict(config),
        "feature_names": list(FEATURE_NAMES),
        "x": x.tolist(),
        "depth_m": depth.tolist(),
        "duration_days": duration.tolist(),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def build_dataset(
    records: list[DepressionRecord],
    config: DatasetConfig | None = None,
    *,
    synthetic_targets: bool = False,
) -> EnpeuDataset:
    """Construye el dataset desde registros de depresiones.

    Args:
        records: depresiones con lat/lon, área y profundidad geométrica
            (pendiente y distancia a la red opcionales).
        config: configuración reproducible (por defecto, semilla 42).
        synthetic_targets: si True, genera ``depth_m``/``duration_days``
            con la regla física documentada + ruido con semilla y etiqueta
            el dataset como sintético. Si False, cada registro debe traer
            targets observados.
    """
    cfg = config if config is not None else DatasetConfig()
    if not records:
        raise ValueError("se necesita al menos un registro de depresión")

    rng = np.random.default_rng(cfg.seed)
    rows: list[list[float]] = []
    depth_list: list[float] = []
    duration_list: list[float] = []

    for record in records:
        if synthetic_targets:
            depth_m, duration_days = physical_targets(record, cfg, rng)
        elif record.depth_m is not None and record.duration_days is not None:
            depth_m, duration_days = float(record.depth_m), float(record.duration_days)
        else:
            raise ValueError("registro sin targets observados: pasa synthetic_targets=True (fixture sintética etiquetada) o aporta depth_m/duration_days")

        area = float(record.area_m2)
        geom_depth = float(record.geom_depth_m)
        volume_capacity = cfg.shape_factor * area * geom_depth
        rows.append(
            [
                area,
                geom_depth,
                float(math.log1p(area)),
                volume_capacity,
                float(record.slope) if record.slope is not None else math.nan,
                float(record.distance_to_network_m) if record.distance_to_network_m is not None else math.nan,
            ]
        )
        depth_list.append(float(depth_m))
        duration_list.append(float(duration_days))

    x = np.asarray(rows, dtype=np.float64)
    depth_arr = np.asarray(depth_list, dtype=np.float64)
    duration_arr = np.asarray(duration_list, dtype=np.float64)
    provenance = SYNTHETIC_PROVENANCE if synthetic_targets else OBSERVED_PROVENANCE
    return EnpeuDataset(
        feature_names=FEATURE_NAMES,
        x=x,
        lat=np.asarray([float(r.lat) for r in records], dtype=np.float64),
        lon=np.asarray([float(r.lon) for r in records], dtype=np.float64),
        depth_m=depth_arr,
        duration_days=duration_arr,
        config=cfg,
        provenance=provenance,
        dataset_hash=_compute_hash(cfg, x, depth_arr, duration_arr),
    )


# ---------------------------------------------------------------------------
# Validación espacial por bloques (prohibido split aleatorio)
# ---------------------------------------------------------------------------


def block_id(lat: float, lon: float, block_size_deg: float) -> tuple[int, int]:
    """Bloque de rejilla lat/lon que contiene al punto (floor determinista)."""
    if not block_size_deg > 0:
        raise ValueError("block_size_deg debe ser > 0")
    return (math.floor(float(lat) / block_size_deg), math.floor(float(lon) / block_size_deg))


def spatial_block_folds(
    lat: NDArray[np.float64],
    lon: NDArray[np.float64],
    block_size_deg: float = 0.5,
    n_splits: int = 4,
) -> list[tuple[NDArray[np.int64], NDArray[np.int64]]]:
    """Folds por bloques espaciales completos: ningún bloque se parte.

    Los bloques únicos ordenados se asignan round-robin a los folds
    (determinista, sin RNG). Limitación honesta: bloques adyacentes pueden
    caer en folds distintos (no hay buffer entre train/test).
    """
    if n_splits < 2:
        raise ValueError("n_splits debe ser >= 2")
    if lat.shape[0] != lon.shape[0]:
        raise ValueError("lat y lon deben tener la misma longitud")
    blocks = [block_id(float(la), float(lo), block_size_deg) for la, lo in zip(lat, lon, strict=True)]
    unique_blocks = sorted(set(blocks))
    if len(unique_blocks) < 2:
        raise ValueError("se necesitan al menos 2 bloques espaciales distintos para validar por bloques")
    effective_splits = min(n_splits, len(unique_blocks))
    fold_of_block = {block: idx % effective_splits for idx, block in enumerate(unique_blocks)}

    folds: list[tuple[NDArray[np.int64], NDArray[np.int64]]] = []
    for fold in range(effective_splits):
        test_idx = np.asarray([i for i, b in enumerate(blocks) if fold_of_block[b] == fold], dtype=np.int64)
        train_idx = np.asarray([i for i, b in enumerate(blocks) if fold_of_block[b] != fold], dtype=np.int64)
        if test_idx.size > 0 and train_idx.size > 0:
            folds.append((train_idx, test_idx))
    return folds


# ---------------------------------------------------------------------------
# Métricas, modelos y evaluación
# ---------------------------------------------------------------------------


def compute_metrics(y_true: NDArray[np.float64], y_pred: NDArray[np.float64]) -> dict[str, float]:
    """R2, RMSE y MAE de unas predicciones."""
    return {
        "r2": float(r2_score(y_true, y_pred)),
        "rmse": float(root_mean_squared_error(y_true, y_pred)),
        "mae": float(mean_absolute_error(y_true, y_pred)),
    }


def _make_model(model_name: str, seed: int, x_train: NDArray[np.float64]) -> Any:
    """Factory de modelos ML; imputa por mediana si hay NaN (opcionales)."""
    if model_name == "random_forest":
        estimator: Any = RandomForestRegressor(n_estimators=200, min_samples_leaf=2, n_jobs=1, random_state=seed)
    elif model_name == "hist_gradient_boosting":
        estimator = HistGradientBoostingRegressor(random_state=seed, max_iter=200, learning_rate=0.06, max_leaf_nodes=15)
    else:
        raise ValueError(f"modelo ML desconocido: {model_name!r}")
    if bool(np.isnan(x_train).any()):
        return Pipeline(steps=[("imputer", SimpleImputer(strategy="median")), ("model", estimator)])
    return estimator


def _fit_physical_coef(geom_depth: NDArray[np.float64], y: NDArray[np.float64]) -> float:
    """Coeficiente through-origin ``y ≈ k · geom_depth`` ajustado en train."""
    denom = float(np.dot(geom_depth, geom_depth))
    if denom <= 0:
        return float(np.mean(y))
    return float(np.dot(geom_depth, y) / denom)


@dataclass(frozen=True)
class Explanation:
    """Importancia por permutación (desc.) y PDP por feature numérica."""

    permutation_importance: tuple[tuple[str, float], ...]
    #: feature -> (grid de valores, promedio PDP) con la misma longitud
    pdp: dict[str, tuple[tuple[float, ...], tuple[float, ...]]]


@dataclass
class EvaluationResult:
    """Métricas OOF por target/modelo, mejor ML y explicaciones."""

    metrics: dict[str, dict[str, dict[str, float]]]
    best_ml_model: dict[str, str]
    explanations: dict[str, Explanation]
    oof_predictions: dict[str, dict[str, NDArray[np.float64]]] = field(default_factory=dict)
    n_splits: int = 0


def _pdp_grid_and_average(result: Any) -> tuple[tuple[float, ...], tuple[float, ...]]:
    """Normaliza la salida (Bunch) de ``partial_dependence`` a tuplas."""
    average_arr = np.asarray(result["average"], dtype=np.float64)
    if average_arr.ndim == 2:
        average_arr = average_arr[0]
    average_arr = average_arr.reshape(-1)

    grid_raw: Any = result["grid_values"] if "grid_values" in result else result["values"]
    if isinstance(grid_raw, (list, tuple)):
        grid_arr = np.asarray(grid_raw[0], dtype=np.float64).reshape(-1)
    else:
        grid_arr = np.asarray(grid_raw, dtype=np.float64).reshape(-1)
    return (tuple(float(v) for v in grid_arr), tuple(float(v) for v in average_arr))


def _explain_best_model(dataset: EnpeuDataset, target_name: str, model_name: str, seed: int) -> Explanation:
    """Permutation importance + PDP (solo numéricos) del mejor modelo ML.

    Ambos se calculan sobre el modelo ajustado con todo el dataset: son
    diagnósticos descriptivos (optimistas), no una estimación held-out.
    """
    y = dataset.target_array(target_name)
    estimator = _make_model(model_name, seed, dataset.x)
    estimator.fit(dataset.x, y)

    perm = permutation_importance(
        estimator,
        dataset.x,
        y,
        n_repeats=5,
        random_state=seed,
        scoring="neg_root_mean_squared_error",
    )
    pairs = sorted(
        zip(dataset.feature_names, (float(v) for v in perm.importances_mean), strict=True),
        key=lambda pair: pair[1],
        reverse=True,
    )

    pdp: dict[str, tuple[tuple[float, ...], tuple[float, ...]]] = {}
    for idx, feature_name in enumerate(dataset.feature_names):
        result: Any = partial_dependence(estimator, dataset.x, features=[idx], kind="average", grid_resolution=10)
        pdp[feature_name] = _pdp_grid_and_average(result)

    return Explanation(permutation_importance=tuple(pairs), pdp=pdp)


def ml_vs_physical_verdict(metrics_for_target: dict[str, dict[str, float]]) -> str:
    """Veredicto explícito ML vs regla física para un target."""
    physical_rmse = metrics_for_target["physical_rule_geom_depth"]["rmse"]
    best_ml_rmse = min(metrics_for_target[name]["rmse"] for name in ML_MODELS)
    if best_ml_rmse < 0.95 * physical_rmse:
        return "aporta frente a la regla física (RMSE ML < 0.95·RMSE regla) en este dataset"
    if best_ml_rmse < physical_rmse:
        return "aporta solo marginalmente frente a la regla física en este dataset"
    return "NO aporta frente a la regla física en este dataset (la geometría ya lo explica)"


def evaluate_models(dataset: EnpeuDataset, *, n_splits: int = 4, seed: int | None = None) -> EvaluationResult:
    """Evalúa baseline trivial, regla física y ML con CV espacial por bloques.

    Orden declarado antes de modelar: primero ``mean_baseline``, después la
    regla física de geometría y solo entonces RandomForest /
    HistGradientBoosting. Se generan predicciones out-of-fold (cada muestra
    es test en exactamente un fold) y las métricas se calculan sobre el OOF.

    Ambos targets (``depth_m`` y ``duration_days``) se evalúan; ninguno se
    excluye.
    """
    effective_seed = dataset.config.seed if seed is None else seed
    folds = spatial_block_folds(dataset.lat, dataset.lon, dataset.config.block_size_deg, n_splits)
    geom_idx = dataset.feature_names.index(GEOM_DEPTH_FEATURE)

    metrics_all: dict[str, dict[str, dict[str, float]]] = {}
    best_ml: dict[str, str] = {}
    explanations: dict[str, Explanation] = {}
    oof_all: dict[str, dict[str, NDArray[np.float64]]] = {}

    for target_name in TARGET_NAMES:
        y = dataset.target_array(target_name)
        oof: dict[str, NDArray[np.float64]] = {name: np.full(dataset.n, np.nan, dtype=np.float64) for name in MODEL_ORDER}

        for train_idx, test_idx in folds:
            x_train, y_train = dataset.x[train_idx], y[train_idx]
            x_test = dataset.x[test_idx]

            # 1) Baseline trivial (predictor media), declarado antes de modelar.
            oof["mean_baseline"][test_idx] = float(np.mean(y_train))

            # 2) Regla física sencilla: y ≈ k · profundidad geométrica (k en train).
            coef = _fit_physical_coef(x_train[:, geom_idx], y_train)
            oof["physical_rule_geom_depth"][test_idx] = coef * x_test[:, geom_idx]

            # 3) Modelos ML.
            for model_name in ML_MODELS:
                estimator = _make_model(model_name, effective_seed, x_train)
                estimator.fit(x_train, y_train)
                oof[model_name][test_idx] = np.asarray(estimator.predict(x_test), dtype=np.float64)

        metrics_for_target = {name: compute_metrics(y, oof[name]) for name in MODEL_ORDER}
        metrics_all[target_name] = metrics_for_target
        oof_all[target_name] = oof

        best = min(ML_MODELS, key=lambda model_name: metrics_for_target[model_name]["rmse"])
        best_ml[target_name] = best
        explanations[target_name] = _explain_best_model(dataset, target_name, best, effective_seed)

    return EvaluationResult(
        metrics=metrics_all,
        best_ml_model=best_ml,
        explanations=explanations,
        oof_predictions=oof_all,
        n_splits=len(folds),
    )


# ---------------------------------------------------------------------------
# CLI / demo
# ---------------------------------------------------------------------------


def _print_evaluation(dataset: EnpeuDataset, evaluation: EvaluationResult) -> None:
    print(f"dataset_hash (sha256 features+targets+config): {dataset.dataset_hash}")
    print(f"provenance: {dataset.provenance}")
    print(f"n={dataset.n}  features={list(dataset.feature_names)}  folds_bloques={evaluation.n_splits}")
    print("")
    print(f"{'target':<16} {'modelo':<28} {'R2':>8} {'RMSE':>10} {'MAE':>10}")
    for target_name in TARGET_NAMES:
        for model_name in MODEL_ORDER:
            m = evaluation.metrics[target_name][model_name]
            print(f"{target_name:<16} {model_name:<28} {m['r2']:>+8.3f} {m['rmse']:>10.4f} {m['mae']:>10.4f}")
        print(f"  mejor ML ({target_name}): {evaluation.best_ml_model[target_name]}")
        print(f"  veredicto ({target_name}): {ml_vs_physical_verdict(evaluation.metrics[target_name])}")
        explanation = evaluation.explanations[target_name]
        top = ", ".join(f"{name}={value:.4f}" for name, value in explanation.permutation_importance[:3])
        print(f"  permutación top3 ({target_name}): {top}")
        grid, average = explanation.pdp[GEOM_DEPTH_FEATURE]
        if grid and average:
            print(f"  PDP {GEOM_DEPTH_FEATURE} ({target_name}): primero={average[0]:.4f} último={average[-1]:.4f} (grid {grid[0]:.3f}..{grid[-1]:.3f})")
        print("")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m mal_data_climate.habitat.enpeu",
        description="Adaptación del método En-Peu a charcas (HAB-002). Los defaults usan fixture sintética etiquetada.",
    )
    parser.add_argument("--demo", action="store_true", help="ejecuta con fixture sintética etiquetada (no datos reales En-Peu)")
    parser.add_argument("--n", type=int, default=240, help="nº de depresiones sintéticas de la fixture")
    parser.add_argument("--seed", type=int, default=42, help="semilla (fixture, ruido, modelos)")
    parser.add_argument("--block-size", type=float, default=0.5, help="tamaño de bloque espacial en grados")
    parser.add_argument("--n-splits", type=int, default=4, help="nº de folds de bloques espaciales")
    args = parser.parse_args(argv)

    if not args.demo:
        parser.print_help()
        return 2

    print("HAB-002 demo — FIXTURE SINTÉTICA etiquetada (regla física + ruido con semilla).")
    print("No son datos reales En-Peu: se reutiliza el MÉTODO, no el código ni los datos de ANFAIA.")
    records = make_synthetic_depressions(n=args.n, seed=args.seed)
    config = DatasetConfig(seed=args.seed, block_size_deg=args.block_size)
    dataset = build_dataset(records, config, synthetic_targets=True)
    evaluation = evaluate_models(dataset, n_splits=args.n_splits, seed=args.seed)
    _print_evaluation(dataset, evaluation)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
