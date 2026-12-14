"""PACK-001: el wheel debe incluir todos los subpaquetes y las deps,
separadas por uso real. Tests ligeros: sin subprocess ni pip."""

import re
import tomllib
from pathlib import Path

from setuptools import find_namespace_packages, find_packages

REPO_ROOT = Path(__file__).resolve().parent.parent
PYPROJECT = REPO_ROOT / "pyproject.toml"
PACKAGE_DIR = REPO_ROOT / "mal_data_climate"


def _load_pyproject() -> dict:
    with PYPROJECT.open("rb") as fh:
        return tomllib.load(fh)


def _dep_names(deps: list[str]) -> set[str]:
    names = set()
    for dep in deps:
        name = re.split(r"[<>=!~\[\s;]", dep, maxsplit=1)[0]
        names.add(name.lower().replace("_", "-"))
    return names


def test_setuptools_find_config() -> None:
    """[tool.setuptools.packages.find] con include mal_data_climate*."""
    setuptools_cfg = _load_pyproject()["tool"]["setuptools"]
    find_cfg = setuptools_cfg["packages"]["find"]
    assert find_cfg["include"] == ["mal_data_climate*"]
    # Ya no vale la declaración legacy `packages = ["mal_data_climate"]`.
    assert not isinstance(setuptools_cfg["packages"], list)


def test_find_packages_discovers_real_submodules() -> None:
    """find_packages descubre los subpaquetes reales del repo en disco."""
    discovered = set(find_packages(include=["mal_data_climate*"]))

    # Derivado del filesystem: cada dir con __init__.py (sin __pycache__).
    expected = {"mal_data_climate"}
    for init_file in PACKAGE_DIR.rglob("__init__.py"):
        if "__pycache__" in init_file.parts:
            continue
        rel = init_file.parent.relative_to(REPO_ROOT)
        expected.add(".".join(rel.parts))

    assert expected <= discovered
    # Los que motivaron la feature: antes el wheel solo llevaba el top-level.
    assert {"mal_data_climate.ml", "mal_data_climate.data.download", "mal_data_climate.utils"} <= discovered


def test_namespace_packages_include_habitat_and_integration() -> None:
    """habitat/ e integration/ no tienen __init__.py pero se importan como
    paquetes; requieren namespaces=true para entrar en el wheel."""
    discovered = set(find_namespace_packages(include=["mal_data_climate*"]))
    assert {"mal_data_climate.habitat", "mal_data_climate.integration"} <= discovered


def test_dependencies_split_by_real_use() -> None:
    """Core = uso en el pipeline de datos; ml/geo = extras opcionales."""
    data = _load_pyproject()
    core = _dep_names(data["project"]["dependencies"])
    optional = data["project"]["optional-dependencies"]

    # requests: import top-level en data/download/base, chirps y make_dataset.
    # pyarrow: import top-level en data/forcing y engine en data/parquet.
    # pyyaml: import yaml en validation/dataset_contracts.py.
    assert {"numpy", "pandas", "requests", "pyarrow", "pyyaml"} <= core

    ml = _dep_names(optional["ml"])
    assert {"scikit-learn", "scipy"} <= ml
    assert not ({"scikit-learn", "scipy"} & core)

    geo = _dep_names(optional["geo"])
    assert {"rasterio", "xarray"} <= geo
    assert not ({"rasterio", "xarray"} & core)

    # duckdb: un solo módulo (data/make_dataset.load_data_duckdb); su extra.
    assert "duckdb" not in core
    assert "duckdb" in _dep_names(optional["duckdb"])

    assert optional["dev"]
