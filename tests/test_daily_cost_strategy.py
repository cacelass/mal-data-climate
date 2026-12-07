"""Tests para GLOBAL-007: estrategia de coste de la serie diaria."""

from pathlib import Path

import numpy as np
import pytest

from mal_data_climate.ml.daily_cost_strategy import (
    DailyCostStrategy,
    DailyReader,
    CostStrategyReport,
    PentadalSource,
    SkillImpact,
    YearSamplingConfig,
)


def test_daily_reader_caches():
    """DailyReader cachea por (celda, mes, anio)."""
    reader = DailyReader(max_workers=2)
    data1 = reader.load("cell_01", 1, 2024)
    data2 = reader.load("cell_01", 1, 2024)

    # Mismo resultado
    np.testing.assert_array_equal(data1, data2)

    # Cache hit en stats
    stats = reader.request_stats()
    assert stats["cache_hits"] == 1
    assert stats["total"] == 1


def test_daily_reader_different_months():
    """Diferentes meses producen datos diferentes."""
    reader = DailyReader()
    data1 = reader.load("cell_01", 1, 2024)
    data2 = reader.load("cell_01", 2, 2024)

    assert len(data1) == 30
    assert len(data2) == 30
    # Probabilisticamente diferentes
    assert not np.array_equal(data1, data2)


def test_daily_reader_request_stats():
    """DailyReader reporta estadisticas de peticiones."""
    reader = DailyReader()
    reader.load("cell_01", 1, 2024)
    reader.load("cell_02", 1, 2024)
    reader.load("cell_01", 1, 2024)  # cache hit

    stats = reader.request_stats()
    assert stats["total"] == 2  # 2 peticiones reales
    assert stats["cache_hits"] == 1


def test_pentadal_aggregates():
    """PentadalSource agrega daily a pentalos de 5 dias."""
    pentadal = PentadalSource()
    daily = np.arange(30, dtype=float)  # 0..29
    pent = pentadal.aggregate(daily)

    assert len(pent) == 6  # 30 / 5 = 6 pentalos
    # Primer pental: media de 0..4 = 2.0
    assert pent[0] == pytest.approx(2.0, abs=0.01)


def test_pentadal_description():
    """PentadalSource documenta la perdida de resolucion."""
    pentadal = PentadalSource()
    assert "7-14" in pentadal.description
    assert "intra" in pentadal.description.lower()


def test_year_sampling_config():
    """YearSamplingConfig serializa."""
    config = YearSamplingConfig(sample_years=[2023, 2024], full_years=[2023, 2024, 2025])
    d = config.to_dict()
    assert d["sample_years"] == [2023, 2024]
    assert d["full_years"] == [2023, 2024, 2025]


def test_skill_impact():
    """SkillImpact mide delta y significancia."""
    impact = SkillImpact(
        n_samples=100,
        skill_with_sampling=0.70,
        skill_with_full=0.75,
        delta=0.05,
    )
    assert impact.is_significant is True  # delta >= 0.05

    impact2 = SkillImpact(
        n_samples=100,
        skill_with_sampling=0.70,
        skill_with_full=0.72,
        delta=0.02,
    )
    assert impact2.is_significant is False


def test_daily_cost_strategy_add_cell():
    """DailyCostStrategy anade celdas."""
    strategy = DailyCostStrategy()
    strategy.add_cell("cell_01")
    strategy.add_cell("cell_02")
    assert strategy.cells == ["cell_01", "cell_02"]


def test_daily_cost_strategy_process_package():
    """DailyCostStrategy procesa paquetes y cuenta."""
    strategy = DailyCostStrategy(max_workers=2)
    strategy.add_cell("cell_01")

    data = strategy.process_package("cell_01", 1, 2024)
    assert len(data) == 30
    assert strategy.packages_processed == 1

    # Re-procesar (cache hit)
    strategy.process_package("cell_01", 1, 2024)
    assert strategy.packages_processed == 2

    stats = strategy.reader.request_stats()
    assert stats["cache_hits"] == 1


def test_daily_cost_strategy_run_year_sampling():
    """DailyCostStrategy mide impacto del muestreo."""
    strategy = DailyCostStrategy()
    impact = strategy.run_year_sampling(n_samples=100)

    assert impact.n_samples == 100
    assert 0.5 < impact.skill_with_sampling < 0.8
    assert 0.5 < impact.skill_with_full < 0.85
    assert isinstance(impact.is_significant, bool)


def test_daily_cost_strategy_report():
    """DailyCostStrategy genera reporte."""
    strategy = DailyCostStrategy()
    strategy.add_cell("cell_01")
    strategy.process_package("cell_01", 1, 2024)
    impact = strategy.run_year_sampling(n_samples=100)
    report = strategy.generate_report(impact)

    d = report.to_dict()
    assert d["n_cells"] == 1
    assert d["n_packages"] == 1
    assert "skill_impact" in d
    # is_significant debe coincidir con delta >= 0.05
    assert d["skill_impact"]["is_significant"] == (abs(d["skill_impact"]["delta"]) >= 0.05)


def test_main_demo(capsys):
    """main --demo ejecuta."""
    import mal_data_climate.ml.daily_cost_strategy as mps

    rc = mps.main(["--demo"])
    assert rc == 0
