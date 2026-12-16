"""VAL-004: split literal de VAL-001 sobre la serie real completa 2000-01..2024-12.

Serie real (misma fuente que VAL-003, sin duplicar su logica):

- Precipitacion: cache local CHIRPS v2.0 mensual
  ``data/raw/chirps/.cache/chirps_monthly_*.npy``, completa 1981-2024 tras
  DATA-011. Se reutiliza :func:`evaluation.real_data.load_real_precip`, que
  agrega la media espacial por bandas de latitud y, si faltase algun mes, lo
  rellena con LOCF solo-pasado (ningun hueco usa datos futuros).
- ENSO: ONI de NOAA CPC en ``data/raw/enso/oni.csv`` (triadas trimestrales
  asignadas a su mes central), alineado con
  :func:`evaluation.real_data.align_enso`.

Split LITERAL del criterio de VAL-001 («Separacion estricta temporal:
train 2000-2018 / eval 2019-2024»):

- train: 2000-01..2018-12 (228 meses); eval: 2019-01..2024-12 (72 meses).
- El hindcast usa origenes expandentes dentro del periodo de evaluacion:
  ``min_train_months=228`` hace que el primer origen sea 2019-01 y, en cada
  origen, el modelo se ajusta solo con fechas ``< origin``
  (:func:`evaluation.hindcast.run_hindcast`): sin fuga temporal.

Hindcast: mismos horizontes (1, 3, 6, 12, 24), CRPS/skill contra
climatologia, PIT y block bootstrap por anos que VAL-002/003
(``run_hindcast`` sin cambios de firma).

Covariables estaticas (contexto, NO predictores temporales): elevacion media
y ocurrencia de agua por banda de latitud desde el DEM Copernicus y el JRC
GSW occurrence locales, leidos a la rejilla CHIRPS con
``dem_to_grid``/``gsw_to_grid`` (lectura por franjas acotada en memoria).

Resultados, tabla y comparacion con VAL-003:
``docs/references/27-split-literal.md``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .hindcast import (
    HindcastConfig,
    HindcastResult,
    block_bootstrap_skill_ci,
    crps_skill,
    run_hindcast,
)
from .real_data import (
    CPC_ONI_URL,
    GHANA_BBOX,
    LAT_BANDS,
    RealPrecipDataset,
    align_enso,
    default_cache_dir,
    filter_imputed_cases,
    grid_latitudes,
    load_real_precip,
)
from .walk_forward import BoolArray, FloatArray, generate_origins

__all__ = [
    "GATE_SKILL",
    "N_EVAL_MONTHS",
    "N_TRAIN_MONTHS",
    "SPLIT_EVAL_END",
    "SPLIT_EVAL_START",
    "SPLIT_TRAIN_END",
    "SPLIT_TRAIN_START",
    "VAL003_OVERALL_SKILL",
    "LiteralSplit",
    "band_context_from_grids",
    "build_literal_payload",
    "default_dem_path",
    "default_gsw_path",
    "default_oni_csv",
    "horizon_entries",
    "literal_config",
    "literal_split",
    "load_literal_series",
    "main",
    "overall_entry",
    "run_literal_hindcast",
    "static_band_context",
]

#: Split literal de VAL-001: meses de train y eval (primer dia de cada mes).
SPLIT_TRAIN_START = "2000-01-01"
SPLIT_TRAIN_END = "2018-12-01"
SPLIT_EVAL_START = "2019-01-01"
SPLIT_EVAL_END = "2024-12-01"

#: 19 anos de train (2000-2018) y 6 de eval (2019-2024), un mes por fila.
N_TRAIN_MONTHS = 228
N_EVAL_MONTHS = 72

#: Gate de ``references/00-objetivo.md``: con S < 0.05 se degrada a climatologia.
GATE_SKILL = 0.05

#: Skill global publicado por VAL-003 (2000-01..2018-03, origenes desde 2010-01).
VAL003_OVERALL_SKILL = -0.0532


@dataclass(frozen=True)
class LiteralSplit:
    """Mascaras disjuntas y exhaustivas del split literal train/eval."""

    train_mask: BoolArray
    eval_mask: BoolArray
    n_train: int
    n_eval: int

    def to_dict(self) -> dict[str, object]:
        return {
            "train": {"start": SPLIT_TRAIN_START, "end": SPLIT_TRAIN_END, "n_months": self.n_train},
            "eval": {"start": SPLIT_EVAL_START, "end": SPLIT_EVAL_END, "n_months": self.n_eval},
            "rule": "train = fecha <= 2018-12; eval = fecha >= 2019-01 (disjunto y exhaustivo)",
        }


def default_oni_csv() -> Path:
    """ONI de CPC por defecto: ``data/raw/enso/oni.csv`` en la raiz del repo."""
    return Path(__file__).resolve().parents[2] / "data" / "raw" / "enso" / "oni.csv"


def default_dem_path() -> Path:
    """DEM Copernicus por defecto: ``data/raw/dem/ghana_dem_glo30.tif``."""
    return Path(__file__).resolve().parents[2] / "data" / "raw" / "dem" / "ghana_dem_glo30.tif"


def default_gsw_path() -> Path:
    """GSW occurrence por defecto: ``data/raw/jrc_gsw/ghana_gsw_occurrence.tif``."""
    return Path(__file__).resolve().parents[2] / "data" / "raw" / "jrc_gsw" / "ghana_gsw_occurrence.tif"


def literal_split(dates: pd.DatetimeIndex) -> LiteralSplit:
    """Parte ``dates`` en train (<= 2018-12) y eval (>= 2019-01), sin solape.

    Exige que toda fecha caiga en un lado: un hueco en la serie implicaria una
    fecha fuera de ambos periodos y se rechaza en vez de clasificarse a ojo.
    """
    if len(dates) == 0:
        raise ValueError("literal_split: fechas vacias")
    if not dates.is_monotonic_increasing:
        raise ValueError("literal_split: las fechas deben ser crecientes")
    train_end = pd.Timestamp(SPLIT_TRAIN_END)
    eval_start = pd.Timestamp(SPLIT_EVAL_START)
    train_mask: BoolArray = np.array([bool(d <= train_end) for d in dates], dtype=np.bool_)
    eval_mask: BoolArray = np.array([bool(d >= eval_start) for d in dates], dtype=np.bool_)
    if bool(np.any(train_mask & eval_mask)):
        raise ValueError("literal_split: train y eval se solapan")
    if not bool(np.all(train_mask | eval_mask)):
        raise ValueError("literal_split: hay fechas fuera de train/eval (serie no contigua 2018-12 -> 2019-01)")
    return LiteralSplit(train_mask=train_mask, eval_mask=eval_mask, n_train=int(train_mask.sum()), n_eval=int(eval_mask.sum()))


def load_literal_series(
    cache_dir: Path | str | None = None,
    oni_csv: Path | str | None = None,
) -> tuple[RealPrecipDataset, FloatArray]:
    """Carga CHIRPS + ONI para 2000-01..2024-12 y verifica que el split es 228/72.

    Reutiliza :func:`evaluation.real_data.load_real_precip` (agregacion por
    bandas de latitud y LOCF solo-pasado) y :func:`align_enso`. Un hueco de la
    cache se rellena como en VAL-003 y queda en ``missing_months``; el ONI sin
    dato para un mes es un error, no se inventa.
    """
    dataset = load_real_precip(
        default_cache_dir() if cache_dir is None else cache_dir,
        start=SPLIT_TRAIN_START,
        end=SPLIT_EVAL_END,
    )
    expected = N_TRAIN_MONTHS + N_EVAL_MONTHS
    if len(dataset.dates) != expected:
        raise ValueError(f"load_literal_series: {len(dataset.dates)} fechas != {expected} del rango literal 2000-2024")
    split = literal_split(dataset.dates)
    if split.n_train != N_TRAIN_MONTHS or split.n_eval != N_EVAL_MONTHS:
        raise ValueError(f"load_literal_series: split {split.n_train}/{split.n_eval} != {N_TRAIN_MONTHS}/{N_EVAL_MONTHS}")
    oni = pd.read_csv(default_oni_csv() if oni_csv is None else oni_csv)
    enso = align_enso(oni, dataset.dates)
    return dataset, enso


def literal_config() -> HindcastConfig:
    """Config del hindcast literal: horizontes/paso/bootstrap de VAL-002/003, min_train=228."""
    return HindcastConfig(start=SPLIT_TRAIN_START, end=SPLIT_EVAL_END, min_train_months=N_TRAIN_MONTHS)


def run_literal_hindcast(
    dataset: RealPrecipDataset,
    enso: FloatArray,
    config: HindcastConfig | None = None,
) -> HindcastResult:
    """Hindcast walk-forward con origenes expandentes en el periodo de evaluacion.

    Exige que todos los origenes y objetivos caigan en ``>= 2019-01``: eso es
    lo que convierte el config en el split literal (train 2000-2018) y no en un
    walk-forward generico que empiece a evaluar dentro del periodo de train.
    """
    cfg = literal_config() if config is None else config
    result = run_hindcast(dataset.dates, dataset.precip_by_biome, enso, cfg)
    if dataset.missing_months:
        result = filter_imputed_cases(result, dataset.dates, dataset.imputed_by_biome, cfg)
    eval_start = pd.Timestamp(SPLIT_EVAL_START)
    early_origins = [c for c in result.cases if c.origin_date < eval_start]
    early_targets = [c for c in result.cases if c.target_date < eval_start]
    if early_origins or early_targets:
        raise ValueError(
            f"run_literal_hindcast: {len(early_origins)} casos con origen < {SPLIT_EVAL_START} y {len(early_targets)} con objetivo < {SPLIT_EVAL_START}; "
            f"el split literal exige min_train_months >= {N_TRAIN_MONTHS}"
        )
    return result


def overall_entry(result: HindcastResult, config: HindcastConfig | None = None) -> dict[str, float | int]:
    """Skill global (todos los casos) con IC95 de block bootstrap por anos."""
    cfg = literal_config() if config is None else config
    if not result.cases:
        raise ValueError("overall_entry: sin casos")
    model = [c.crps_model for c in result.cases]
    clim = [c.crps_clim for c in result.cases]
    years = [c.target_year for c in result.cases]
    mean_model = float(np.mean(np.asarray(model, dtype=np.float64)))
    mean_clim = float(np.mean(np.asarray(clim, dtype=np.float64)))
    low, high = block_bootstrap_skill_ci(model, clim, years, seed=cfg.boot_seed, n_boot=cfg.n_boot)
    return {
        "n": len(result.cases),
        "crps_model": mean_model,
        "crps_clim": mean_clim,
        "skill": crps_skill(mean_model, mean_clim),
        "ci_low": low,
        "ci_high": high,
    }


def horizon_entries(result: HindcastResult) -> list[dict[str, float | int]]:
    """Skill agregado por horizonte (pool de bandas), sin IC."""
    entries: list[dict[str, float | int]] = []
    for horizon in sorted({c.horizon for c in result.cases}):
        group = [c for c in result.cases if c.horizon == horizon]
        mean_model = float(np.mean(np.asarray([c.crps_model for c in group], dtype=np.float64)))
        mean_clim = float(np.mean(np.asarray([c.crps_clim for c in group], dtype=np.float64)))
        entries.append(
            {
                "horizon": horizon,
                "n": len(group),
                "crps_model": mean_model,
                "crps_clim": mean_clim,
                "skill": crps_skill(mean_model, mean_clim),
            }
        )
    return entries


def band_context_from_grids(
    elevation: np.ndarray[tuple[int, int], np.dtype[np.float64]],
    water: np.ndarray[tuple[int, int], np.dtype[np.float64]],
    latitudes: FloatArray,
    bands: Sequence[tuple[str, float, float]] = LAT_BANDS,
) -> dict[str, dict[str, float | int]]:
    """Resumen estatico por banda: elevacion (m) y ocurrencia de agua (%).

    Solo celdas finitas cuentan (el mar queda NaN en ambas fuentes). Es
    contexto descriptivo del estrato, no un predictor del hindcast.
    """
    if elevation.shape != water.shape:
        raise ValueError(f"band_context_from_grids: shapes distintas {elevation.shape} != {water.shape}")
    if len(latitudes) != elevation.shape[0]:
        raise ValueError(f"band_context_from_grids: latitudes ({len(latitudes)}) != filas ({elevation.shape[0]})")
    context: dict[str, dict[str, float | int]] = {}
    for name, low, high in bands:
        rows = (latitudes >= low) & (latitudes < high)
        elevation_values = elevation[rows, :].ravel()
        water_values = water[rows, :].ravel()
        elevation_finite = elevation_values[np.isfinite(elevation_values)]
        water_finite = water_values[np.isfinite(water_values)]
        context[name] = {
            "n_rows": int(rows.sum()),
            "n_cells": int(elevation_finite.size),
            "elevation_mean_m": float(elevation_finite.mean()) if elevation_finite.size else float("nan"),
            "elevation_min_m": float(elevation_finite.min()) if elevation_finite.size else float("nan"),
            "elevation_max_m": float(elevation_finite.max()) if elevation_finite.size else float("nan"),
            "water_occurrence_mean_pct": float(water_finite.mean()) if water_finite.size else float("nan"),
            "water_occurrence_max_pct": float(water_finite.max()) if water_finite.size else float("nan"),
        }
    return context


def static_band_context(
    dem_path: Path | str | None = None,
    gsw_path: Path | str | None = None,
    *,
    latitudes: FloatArray | None = None,
) -> dict[str, dict[str, float | int]]:
    """Elevacion media y ocurrencia de agua por banda, leidas de DEM y GSW locales.

    La lectura a la rejilla CHIRPS la hacen ``dem_to_grid``/``gsw_to_grid``
    (por franjas, acotada en memoria). Las importaciones son perezosas para
    que el modulo de evaluacion no dependa de ``data.download`` al importarse.
    """
    from mal_data_climate.data.download.dem import dem_to_grid
    from mal_data_climate.data.download.jrc_gsw import gsw_to_grid

    dem_file = default_dem_path() if dem_path is None else Path(dem_path)
    gsw_file = default_gsw_path() if gsw_path is None else Path(gsw_path)
    if not dem_file.exists():
        raise FileNotFoundError(f"static_band_context: DEM no encontrado: {dem_file}")
    if not gsw_file.exists():
        raise FileNotFoundError(f"static_band_context: GSW no encontrado: {gsw_file}")
    elevation = np.asarray(dem_to_grid(dem_file), dtype=np.float64)
    water = np.asarray(gsw_to_grid(gsw_file), dtype=np.float64)
    if elevation.shape != water.shape:
        raise ValueError(f"static_band_context: DEM {elevation.shape} != GSW {water.shape}")
    lat = grid_latitudes(GHANA_BBOX, int(elevation.shape[0])) if latitudes is None else latitudes
    return band_context_from_grids(elevation, water, lat)


def _sha256_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def _config_sha256(config: HindcastConfig) -> str:
    canonical = json.dumps(config.to_dict(), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_literal_payload(
    dataset: RealPrecipDataset,
    result: HindcastResult,
    *,
    config: HindcastConfig | None = None,
    oni_csv: Path | str | None = None,
    static_context: Mapping[str, Mapping[str, float | int]] | None = None,
) -> dict[str, object]:
    """Payload JSON con procedencia, split, tabla por banda x horizonte y comparacion VAL-003.

    ``result`` debe venir de :func:`run_literal_hindcast` con la misma ``config``
    (por defecto :func:`literal_config`): el bootstrap del resumen usa sus
    semillas.
    """
    cfg = literal_config() if config is None else config
    split = literal_split(dataset.dates)
    overall = overall_entry(result, cfg)
    origins = list(generate_origins(len(dataset.dates), min_train=cfg.min_train_months, max_horizon=max(cfg.horizons), step=cfg.origin_step_months))
    oni_path = default_oni_csv() if oni_csv is None else Path(oni_csv)
    skill = float(overall["skill"])
    bin_edges = [round(i / 10.0, 2) for i in range(11)]
    payload: dict[str, object] = {
        "source": "real",
        "feature": "VAL-004",
        "note": (
            "Serie real CHIRPS v2.0 mensual 2000-01..2024-12 (cache .npy completa tras DATA-011) + ONI CPC. "
            "Split literal de VAL-001: train 2000-2018 (228 meses), eval 2019-2024 (72 meses), origenes expandentes "
            "desde 2019-01 con train < origin. Sin ERA5 (requiere credenciales CDS): es la unica pieza del criterio "
            "VAL-001 pendiente. Bandas de latitud, no mascara ecologica de biomas. DEM/GSW solo como contexto estatico."
        ),
        "n_fechas": int(len(dataset.dates)),
        "date_start": dataset.dates[0].strftime("%Y-%m-%d"),
        "date_end": dataset.dates[-1].strftime("%Y-%m-%d"),
        "split": split.to_dict(),
        "config": cfg.to_dict(),
        "config_sha256": _config_sha256(cfg),
        "provenance": {
            "precip": {
                "product": "CHIRPS v2.0 monthly (Climate Hazards Center, UC Santa Barbara), cache local .npy",
                "source_url": "https://data.chc.ucsb.edu/products/CHIRPS/v2.0/",
                "units": "mm/month (acumulacion mensual del COG mensual CHIRPS v2.0)",
                "bbox": [float(v) for v in dataset.bbox],
                "grid_shape_rows_cols": [int(dataset.grid_shape[0]), int(dataset.grid_shape[1])],
                "lat_centre_first": float(dataset.latitudes[0]),
                "lat_centre_last": float(dataset.latitudes[-1]),
                "n_files": int(len(dataset.file_sha256)),
                "files_sha256": dict(dataset.file_sha256),
            },
            "enso": {
                "product": "NOAA CPC Oceanic Nino Index (oni.ascii.txt), triadas asignadas a su mes central",
                "url": CPC_ONI_URL,
                "csv_path": str(oni_path),
                "csv_sha256": _sha256_file(oni_path) if oni_path.exists() else None,
            },
            "gaps": {
                "missing_months": list(dataset.missing_months),
                "n_imputed_by_biome": {name: int(mask.sum()) for name, mask in dataset.imputed_by_biome.items()},
                "method": "LOCF solo-pasado (ningun hueco usa datos futuros); con la cache completa de DATA-011 no hay huecos que rellenar",
                "scoring_rule": "si hubiese imputados, casos con objetivo o predictor (origin-1) imputado se excluyen del score (filter_imputed_cases)",
            },
            "static_context": dict(static_context) if static_context is not None else {"status": "not_computed"},
        },
        "train_eval": {
            "min_train_months": cfg.min_train_months,
            "n_origins": len(origins),
            "first_origin_date": dataset.dates[origins[0]].strftime("%Y-%m-%d") if origins else None,
            "last_origin_date": dataset.dates[origins[-1]].strftime("%Y-%m-%d") if origins else None,
            "first_target_date": min(c.target_date for c in result.cases).strftime("%Y-%m-%d") if result.cases else None,
            "last_target_date": max(c.target_date for c in result.cases).strftime("%Y-%m-%d") if result.cases else None,
            "rule": "train = fechas < origin; eval = fechas >= origin (estricto, sin fuga); el split literal fija min_train_months=228 (2000-2018)",
        },
        "overall": overall,
        "by_biome_horizon": [entry.to_dict() for entry in result.by_biome_horizon],
        "by_horizon": horizon_entries(result),
        "calibration_pit_histogram_10bins": {
            "bin_edges": bin_edges,
            "counts": list(result.pit_bin_counts),
            "fractions": list(result.pit_bin_fractions),
            "interpretation": "PIT uniforme = calibracion perfecta; U = infra-dispersion, campana = sobre-dispersion",
        },
        "horizons_months": list(cfg.horizons),
        "skill_definition": "S = 1 - CRPS_model / CRPS_clim",
        "val003_comparison": {
            "period": "VAL-003: 2000-01..2018-03 (219 meses) con origenes expandentes desde 2010-01",
            "overall_skill_val003": VAL003_OVERALL_SKILL,
            "overall_skill_literal": skill,
            "delta": skill - VAL003_OVERALL_SKILL,
            "gate_skill": GATE_SKILL,
            "gate_decision": "climatologia" if skill < GATE_SKILL else "modelo",
            "gate_conclusion_changed": (skill >= GATE_SKILL) != (VAL003_OVERALL_SKILL >= GATE_SKILL),
        },
    }
    return payload


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="VAL-004: hindcast con split literal 2000-2018 / 2019-2024 sobre CHIRPS+ONI reales")
    parser.add_argument("--cache-dir", type=Path, default=default_cache_dir())
    parser.add_argument("--oni-csv", type=Path, default=default_oni_csv())
    parser.add_argument("--no-static", action="store_true", help="omitir el contexto estatico DEM/GSW")
    parser.add_argument("--out", type=Path, default=None, help="escribir el payload JSON (por defecto solo imprime)")
    args = parser.parse_args(argv)

    dataset, enso = load_literal_series(args.cache_dir, args.oni_csv)
    cfg = literal_config()
    result = run_literal_hindcast(dataset, enso, cfg)
    static = None if args.no_static else static_band_context()
    payload = build_literal_payload(dataset, result, config=cfg, oni_csv=args.oni_csv, static_context=static)
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")

    split = literal_split(dataset.dates)
    print(f"split: train {split.n_train} meses ({SPLIT_TRAIN_START}..{SPLIT_TRAIN_END}) | eval {split.n_eval} meses ({SPLIT_EVAL_START}..{SPLIT_EVAL_END})")
    print(f"huecos: {list(dataset.missing_months)} | imputados: {sum(int(mask.sum()) for mask in dataset.imputed_by_biome.values())}")
    overall = payload["overall"]
    if isinstance(overall, dict):
        print(
            f"overall: n={overall['n']} crps_model={float(overall['crps_model']):.4f} crps_clim={float(overall['crps_clim']):.4f} "
            f"skill={float(overall['skill']):+.4f} IC95[{float(overall['ci_low']):+.4f},{float(overall['ci_high']):+.4f}]"
        )
    print("| banda | h | n | CRPS modelo | CRPS clim | skill | IC95 |")
    print("|---|---|---|---|---|---|---|")
    for entry in result.by_biome_horizon:
        print(
            f"| {entry.biome} | {entry.horizon} | {entry.n} | {entry.crps_model:.4f} | {entry.crps_clim:.4f} | "
            f"{entry.skill:+.4f} | [{entry.ci_low:+.4f}, {entry.ci_high:+.4f}] |"
        )
    for horizon_entry in horizon_entries(result):
        print(f"horizonte {horizon_entry['horizon']:>2}: n={horizon_entry['n']} skill={float(horizon_entry['skill']):+.4f}")
    comparison = payload["val003_comparison"]
    if isinstance(comparison, dict):
        print(
            f"VAL-003 (2000-2018) skill {float(comparison['overall_skill_val003']):+.4f} -> literal 2019-2024 "
            f"{float(comparison['overall_skill_literal']):+.4f} (delta {float(comparison['delta']):+.4f}); "
            f"gate S<{GATE_SKILL}: {comparison['gate_decision']} (conclusion cambia: {comparison['gate_conclusion_changed']})"
        )
    if static is not None:
        for band, band_entry in static.items():
            print(
                f"estatico {band}: elevacion media {float(band_entry['elevation_mean_m']):.1f} m, "
                f"agua {float(band_entry['water_occurrence_mean_pct']):.2f}% (max {float(band_entry['water_occurrence_max_pct']):.0f}%)"
            )
    if args.out is not None:
        print(f"escrito: {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
