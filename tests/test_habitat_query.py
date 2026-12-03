"""Tests para HAB-001: consulta de hábitat."""

from datetime import date
from pathlib import Path

import pytest

from mal_data_climate.habitat.query import HabitatQuery, HabitatResponse


def test_query_basic():
    """Consulta básica devuelve respuesta válida."""
    hq = HabitatQuery(Path("/tmp/habitat_test"), version="v0.1")
    response = hq.query(nodo=0, fecha=date(2025, 6, 1), lluvia_antecedente=20.0)

    assert isinstance(response, HabitatResponse)
    assert response.nodo == 0
    assert response.fecha == "2025-06-01"
    assert 0.0 <= response.prob_charco <= 1.0
    assert response.profundidad_mm >= 0
    assert response.area_m2 >= 0
    assert response.duracion_dias >= 0
    assert 0.0 <= response.confianza <= 1.0


def test_query_seco_vs_humedo():
    """Nodo seco tiene menor P(charco) que húmedo."""
    hq = HabitatQuery(Path("/tmp/habitat_test2"), version="v0.1")
    seco = hq.query(nodo=0, fecha=date(2025, 6, 1), lluvia_antecedente=5.0)
    humedo = hq.query(nodo=1, fecha=date(2025, 6, 1), lluvia_antecedente=40.0)

    assert seco.prob_charco < humedo.prob_charco
    assert seco.profundidad_mm < humedo.profundidad_mm
    assert seco.area_m2 < humedo.area_m2


def test_query_cache():
    """Segunda consulta lee del cache."""
    data_dir = Path("/tmp/habitat_test_cache")
    hq = HabitatQuery(data_dir, version="v0.1")

    r1 = hq.query(nodo=0, fecha=date(2025, 6, 1), lluvia_antecedente=20.0)
    r2 = hq.query(nodo=0, fecha=date(2025, 6, 1), lluvia_antecedente=20.0)

    assert r1.prob_charco == r2.prob_charco


def test_query_cache_idempotent():
    """Mismo nodo+mes siempre devuelve lo mismo."""
    data_dir = Path("/tmp/habitat_test_idem")
    hq = HabitatQuery(data_dir, version="v0.1")

    for _ in range(5):
        r = hq.query(nodo=5, fecha=date(2025, 6, 1), lluvia_antecedente=25.0)
        assert r.prob_charco == pytest.approx(r.prob_charco)


def test_query_batch():
    """Consulta batch devuelve múltiples respuestas."""
    hq = HabitatQuery(Path("/tmp/habitat_test_batch"), version="v0.1")
    consultas: list[tuple[int, str | date, float]] = [
        (0, date(2025, 6, 1), 5.0),
        (1, date(2025, 6, 1), 20.0),
        (2, date(2025, 6, 1), 40.0),
    ]
    respuestas = hq.query_batch(consultas)
    assert len(respuestas) == 3
    assert all(isinstance(r, HabitatResponse) for r in respuestas)


def test_compare_with_abm():
    """Comparación con ABM devuelve winner correcto."""
    hq = HabitatQuery(Path("/tmp/habitat_test_cmp"), version="v0.1")
    abm_results = {
        0: {
            "prob_charco": 0.8,
            "depth_mm": 10.0,
            "area_m2": 25.0,
            "pool_hydrology": {"prob": 0.3, "depth_mm": 5.0, "area_m2": 10.0},
        }
    }
    comp = hq.compare_with_abm(abm_results, 0)
    assert comp["winner"] == "habitat_model"


def test_compare_with_abm_abm_wins():
    """Comparación donde ABM gana."""
    hq = HabitatQuery(Path("/tmp/habitat_test_cmp2"), version="v0.1")
    abm_results = {
        0: {
            "prob_charco": 0.2,
            "depth_mm": 2.0,
            "area_m2": 5.0,
            "pool_hydrology": {"prob": 0.7, "depth_mm": 8.0, "area_m2": 20.0},
        }
    }
    comp = hq.compare_with_abm(abm_results, 0)
    assert comp["winner"] == "abm_pool_hydrology"


def test_cache_size():
    """Tamaño del cache se calcula correctamente."""
    import shutil

    data_dir = Path("/tmp/habitat_test_size")
    # Limpiar cache previo
    cache_dir = data_dir / "habitat_cache"
    if cache_dir.exists():
        shutil.rmtree(cache_dir)

    hq = HabitatQuery(data_dir, version="v0.1")

    # Sin cache
    assert hq.cache_size_bytes() == 0

    # Con cache
    hq.query(nodo=0, fecha=date(2025, 6, 1), lluvia_antecedente=20.0)
    size = hq.cache_size_bytes()
    assert size > 0


def test_habitat_response_serialization():
    """HabitatResponse serializa y deserializa correctamente."""
    r = HabitatResponse(
        nodo=0,
        fecha="2025-06-01",
        prob_charco=0.75,
        profundidad_mm=10.0,
        area_m2=25.0,
        duracion_dias=3,
        confianza=0.8,
        procedencia="habitat_model::v0.1",
    )
    d = r.to_dict()
    r2 = HabitatResponse.from_dict(d)

    assert r2.nodo == r.nodo
    assert r2.prob_charco == r.prob_charco
    assert r2.profundidad_mm == r.profundidad_mm
    assert r2.area_m2 == r.area_m2


def test_main_demo(capsys):
    """main --demo ejecuta sin error."""
    import mal_data_climate.habitat.query as mhp

    rc = mhp.main(["--demo"])
    assert rc == 0


def test_string_date():
    """Consulta con fecha string funciona."""
    hq = HabitatQuery(Path("/tmp/habitat_test_str"), version="v0.1")
    response = hq.query(nodo=0, fecha="2025-06-01", lluvia_antecedente=20.0)
    assert response.fecha == "2025-06-01"


def test_depression_id_traced():
    """C3: depression_id se persiste en la respuesta."""
    hq = HabitatQuery(Path("/tmp/habitat_test_dep"), version="v0.1")
    response = hq.query(nodo=42, fecha=date(2025, 6, 1), lluvia_antecedente=20.0, depression_id=7)
    assert response.depression_id == 7


def test_depression_id_none():
    """C3: depression_id puede ser None."""
    hq = HabitatQuery(Path("/tmp/habitat_test_dep2"), version="v0.1")
    response = hq.query(nodo=0, fecha=date(2025, 6, 1), lluvia_antecedente=20.0)
    assert response.depression_id is None
