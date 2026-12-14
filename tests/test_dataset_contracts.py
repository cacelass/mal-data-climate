"""CAT-001: catalogo config/datasets.yaml + validador de contratos."""

from pathlib import Path

import pytest

from mal_data_climate.validation import assert_valid, generate_docs, load_catalog, validate_catalog
from mal_data_climate.validation.dataset_contracts import DEFAULT_CATALOG_PATH, main

EXPECTED_NAMES = [
    "CHIRPS v2.0 mensual",
    "CHIRPS v2.0 diario",
    "ERA5",
    "ENSO (ONI)",
    "Copernicus DEM GLO-30",
    "JRC Global Surface Water",
    "SoilGrids",
]


def test_catalogo_real_es_valido() -> None:
    assert DEFAULT_CATALOG_PATH.exists()
    assert validate_catalog() == []

    contracts = assert_valid()
    assert [c.nombre for c in contracts] == EXPECTED_NAMES

    by_name = {c.nombre: c for c in contracts}
    # Estados honestos verificados contra el repo (grep + manifest):
    # loaders reales para CHIRPS/ENSO/DEM/GSW, ERA5 solo stub con
    # credenciales ausentes, SoilGrids sin loader alguno.
    assert by_name["CHIRPS v2.0 mensual"].estado_descarga == "implementado"
    assert by_name["CHIRPS v2.0 diario"].estado_descarga == "implementado"
    assert by_name["ERA5"].estado_descarga == "parcial"
    assert by_name["ERA5"].estado_validacion == "pendiente"
    assert by_name["ENSO (ONI)"].estado_descarga == "implementado"
    assert by_name["Copernicus DEM GLO-30"].estado_descarga == "implementado"
    assert by_name["JRC Global Surface Water"].estado_descarga == "implementado"
    assert by_name["SoilGrids"].estado_descarga == "pendiente"
    assert by_name["SoilGrids"].estado_validacion == "pendiente"
    assert by_name["SoilGrids"].consumidores_internos == ()

    # Cada dataset implementado declara consumidores que son rutas reales.
    for contract in contracts:
        if contract.estado_descarga == "implementado":
            assert contract.consumidores_internos, contract.nombre
            for route in contract.consumidores_internos:
                assert Path(route).exists(), route


def test_catalogo_corrupto_es_detectado(tmp_path: Path) -> None:
    corrupt = tmp_path / "datasets.yaml"
    corrupt.write_text(
        "datasets:\n"
        "  - nombre: 123\n"
        "    proveedor: 'Alguien'\n"
        "    producto: 'Cosa'\n"
        "    version: '1'\n"
        "    resolucion_espacial: '0.05 grados'\n"
        "    resolucion_temporal: '1 mes'\n"
        "    cobertura_geografica: 'global'\n"
        "    cobertura_temporal: '2000-2024'\n"
        "    unidades: 'mm'\n"
        "    crs: 'EPSG:4326'\n"
        "    nodata: -9999.0\n"
        "    url_oficial: 'no-es-una-url'\n"
        "    metodo_adquisicion: 'descarga directa'\n"
        "    estado_descarga: 'inventado'\n"
        "    estado_validacion: 'validado'\n"
        "    consumidores_internos: 'mal_data_climate/data/download/cli.py'\n",
        encoding="utf-8",
    )

    problems = validate_catalog(corrupt)

    # Falta 'licencia' por completo.
    assert any("falta campo obligatorio 'licencia'" in problem for problem in problems)
    # nombre con tipo incorrecto (int, no str).
    assert any("'nombre' debe ser str" in problem for problem in problems)
    # URL que no es http(s).
    assert any("'url_oficial' no es una URL http(s) valida" in problem for problem in problems)
    # Estado fuera del conjunto cerrado.
    assert any("'estado_descarga' no valido" in problem for problem in problems)
    # consumidores_internos debe ser lista, no una ruta suelta.
    assert any("'consumidores_internos' debe ser una lista" in problem for problem in problems)

    # assert_valid falla temprano y enumera todos los problemas.
    with pytest.raises(ValueError) as excinfo:
        assert_valid(corrupt)
    message = str(excinfo.value)
    assert "licencia" in message
    assert "url_oficial" in message
    assert "estado_descarga" in message


def test_catalogo_inexistente_es_un_problema(tmp_path: Path) -> None:
    problems = validate_catalog(tmp_path / "no-existe.yaml")
    assert problems
    assert "no encontrado" in problems[0]


def test_generate_docs_contiene_todos_los_datasets() -> None:
    markdown = generate_docs()

    assert markdown.startswith("# Catalogo de datasets")
    assert "config/datasets.yaml" in markdown
    for name in EXPECTED_NAMES:
        assert name in markdown
    # Los pendientes se declaran como tales, no se ocultan.
    assert "SoilGrids" in markdown
    assert "pendiente" in markdown
    assert "ERA5" in markdown


def test_load_catalog_devuelve_contratos() -> None:
    contracts = load_catalog()
    assert len(contracts) == len(EXPECTED_NAMES)
    chirps = contracts[0]
    assert chirps.nodata == -9999.0
    assert chirps.crs == "EPSG:4326"
    assert chirps.hash_sha256 is not None and len(chirps.hash_sha256) == 64


def test_main_demo_imprime_el_catalogo(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--demo"]) == 0
    out = capsys.readouterr().out
    for name in EXPECTED_NAMES:
        assert name in out
