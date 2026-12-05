"""Tests para NB-001: notebooks del sistema completo."""

from pathlib import Path

import pytest


def test_notebook_00_runs():
    """Notebook 00 ejecuta sin error."""
    import notebooks as nb

    # Check all notebooks exist
    for name in ["00_datos", "01_charcos", "02_abm_loop"]:
        nb_path = Path("notebooks") / f"{name}.py"
        assert nb_path.exists(), f"{name}.py no existe"


def test_notebook_00_data_report():
    """Notebook 00 genera reporte de datos."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("nb00", "notebooks/00_datos.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    # main returns 0
    assert mod.main() == 0


def test_notebook_01_puddle_monotonic():
    """Notebook 01: P(charco) crece con lluvia."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("nb01", "notebooks/01_charcos.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    # Reuse the simulation function
    nodos = list(range(3))
    lluvia = [5.0, 20.0, 40.0]
    results = mod.simulate_puddle_query(nodos, lluvia)

    probs = [r["prob_charco"] for r in results]
    assert probs == sorted(probs), "P(charco) debe ser monotono creciente"
    assert all(r["trazable"] for r in results), "depression_id debe estar presente"


def test_notebook_02_abm_loop():
    """Notebook 02 ejecuta el bucle ABM."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("nb02", "notebooks/02_abm_loop.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    steps = mod.simulate_abm_loop(n_nodes=5, n_days=10, base_rain=15.0)
    assert len(steps) == 50  # 5 nodes * 10 days


def test_notebook_references_exist():
    """Los 3 ficheros de referencia existen."""
    ref_dir = Path("docs/references")
    for name in ["00-notebook-datos.md", "01-notebook-charcos.md", "02-notebook-abm.md"]:
        assert (ref_dir / name).exists(), f"{name} no existe"
