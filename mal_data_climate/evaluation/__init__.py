"""Evaluación temporal sin fuga: walk-forward, CRPS, skill y calibración.

Carga perezosa (PEP 562): importar el paquete no ejecuta los submódulos,
para que ``python -m mal_data_climate.evaluation.hindcast --demo`` no
duplique la ejecución del módulo hindcast.
"""

from __future__ import annotations

import importlib
from collections.abc import Mapping

_LAZY: Mapping[str, str] = {
    "ForecastCase": "mal_data_climate.evaluation.hindcast",
    "HindcastConfig": "mal_data_climate.evaluation.hindcast",
    "HindcastResult": "mal_data_climate.evaluation.hindcast",
    "SkillEntry": "mal_data_climate.evaluation.hindcast",
    "SyntheticDataset": "mal_data_climate.evaluation.hindcast",
    "block_bootstrap_skill_ci": "mal_data_climate.evaluation.hindcast",
    "build_demo_payload": "mal_data_climate.evaluation.hindcast",
    "crps_ensemble": "mal_data_climate.evaluation.hindcast",
    "crps_gaussian": "mal_data_climate.evaluation.hindcast",
    "crps_skill": "mal_data_climate.evaluation.hindcast",
    "make_synthetic_dataset": "mal_data_climate.evaluation.hindcast",
    "pit_gaussian": "mal_data_climate.evaluation.hindcast",
    "pit_histogram_counts": "mal_data_climate.evaluation.hindcast",
    "pit_histogram_fractions": "mal_data_climate.evaluation.hindcast",
    "run_demo": "mal_data_climate.evaluation.hindcast",
    "run_hindcast": "mal_data_climate.evaluation.hindcast",
    "season_for_month": "mal_data_climate.evaluation.hindcast",
    "synthetic_fixture_sha256": "mal_data_climate.evaluation.hindcast",
    "MonthClimatology": "mal_data_climate.evaluation.walk_forward",
    "climatology_forecast": "mal_data_climate.evaluation.walk_forward",
    "generate_origins": "mal_data_climate.evaluation.walk_forward",
    "persistence_forecast": "mal_data_climate.evaluation.walk_forward",
    "temporal_masks": "mal_data_climate.evaluation.walk_forward",
    "train_eval_split": "mal_data_climate.evaluation.walk_forward",
}

__all__ = sorted(_LAZY.keys())


def __getattr__(name: str) -> object:
    module_name = _LAZY.get(name)
    if module_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module = importlib.import_module(module_name)
    value: object = getattr(module, name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(list(globals().keys()) + list(_LAZY.keys()))
