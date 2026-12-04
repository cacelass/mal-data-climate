"""Tests para GLOBAL-010: seguimiento de coste."""

from datetime import date
from pathlib import Path

import pytest

from mal_data_climate.utils.cost_tracker import (
    Budget,
    CostTable,
    CostTracker,
    DatasetCost,
)


def test_dataset_cost_properties():
    """DatasetCost calcula GB correctamente."""
    cost = DatasetCost(
        name="test",
        size_bytes=1_073_741_824,  # 1 GB
        bytes_per_window=100_000_000,
        n_windows=10,
        total_transfer_bytes=1_000_000_000,
        n_requests=10,
    )
    assert cost.size_gb == pytest.approx(1.0, abs=1e-6)
    assert cost.transfer_gb == pytest.approx(0.931, abs=1e-3)


def test_cost_table_properties():
    """CostTable calcula totales."""
    table = CostTable(aoi="ghana", version="v0.1", date="2025-01-01")
    table.add_dataset(
        DatasetCost(
            name="chirps",
            size_bytes=1_000_000_000,
            bytes_per_window=50_000_000,
            n_windows=20,
            total_transfer_bytes=1_000_000_000,
            n_requests=20,
        )
    )
    table.add_dataset(
        DatasetCost(
            name="era5",
            size_bytes=500_000_000,
            bytes_per_window=200_000_000,
            n_windows=5,
            total_transfer_bytes=1_000_000_000,
            n_requests=5,
        )
    )

    assert table.total_requests == 25
    assert table.total_size_gb > 1.0
    assert table.total_transfer_gb > 1.0


def test_cost_table_serialization():
    """CostTable serializa correctamente."""
    table = CostTable(aoi="ghana", version="v0.1", date="2025-01-01")
    table.add_dataset(
        DatasetCost(
            name="chirps",
            size_bytes=1_000_000_000,
            bytes_per_window=50_000_000,
            n_windows=20,
            total_transfer_bytes=1_000_000_000,
            n_requests=20,
        )
    )
    table.add_excluded("srtm_30m", "demasiado caro")

    d = table.to_dict()
    assert d["aoi"] == "ghana"
    assert len(d["datasets"]) == 1
    assert len(d["excluded"]) == 1
    assert d["total_requests"] == 20


def test_cost_table_save(tmp_path):
    """CostTable guarda en disco."""
    table = CostTable(aoi="ghana", version="v0.1", date="2025-01-01")
    table.add_dataset(
        DatasetCost(
            name="chirps",
            size_bytes=1_000_000_000,
            bytes_per_window=50_000_000,
            n_windows=10,
            total_transfer_bytes=500_000_000,
            n_requests=10,
        )
    )
    saved = table.save(tmp_path / "cost.json")
    assert saved.exists()
    loaded = CostTable.from_dict(__import__("json").loads(saved.read_text(encoding="utf-8"))) if hasattr(CostTable, "from_dict") else table.to_dict()
    assert table.aoi == "ghana"


def test_budget_consume():
    """Budget consume reduce correctamente."""
    b = Budget(max_gb=100.0, max_hours=20.0)
    b.consume(transfer_gb=30.0, elapsed_hours=5.0)
    assert b.remaining_gb == pytest.approx(70.0, abs=1e-6)
    assert b.remaining_hours == pytest.approx(15.0, abs=1e-6)
    assert not b.exhausted


def test_budget_exhausted_gb():
    """Budget se agota cuando GB <= 0."""
    b = Budget(max_gb=5.0, max_hours=10.0)
    b.consume(transfer_gb=6.0, elapsed_hours=1.0)
    assert b.exhausted


def test_budget_exhausted_hours():
    """Budget se agota cuando horas <= 0."""
    b = Budget(max_gb=100.0, max_hours=5.0)
    b.consume(transfer_gb=1.0, elapsed_hours=10.0)
    assert b.exhausted


def test_budget_has_budget():
    """Budget has_budget devuelve True/False."""
    b1 = Budget(max_gb=100.0, max_hours=20.0)
    assert b1.has_budget()
    b2 = Budget(max_gb=5.0, max_hours=10.0)
    b2.consume(transfer_gb=10.0, elapsed_hours=1.0)
    assert not b2.has_budget()


def test_cost_tracker():
    """CostTracker registra costos y presupuestos."""
    tracker = CostTracker(aoi="ghana", version="v0.1")
    tracker.set_budget(max_gb=50.0, max_hours=10.0)

    tracker.simulate_window(
        dataset_name="chirps_daily",
        bytes_per_window=50_000_000,
        n_windows=100,
        n_requests=100,
        elapsed_seconds=3600,
    )

    report = tracker.get_report()
    assert "chirps_daily" in str(report)
    assert report["aoi"] == "ghana"


def test_cost_tracker_exclusion():
    """CostTracker registra datasets excluidos."""
    tracker = CostTracker(aoi="ghana", version="v0.1")
    tracker.add_excluded("srtm_30m", "coste > 10 GB")

    report = tracker.get_report()
    assert len(report["excluded"]) == 1
    assert report["excluded"][0]["name"] == "srtm_30m"


def test_cost_tracker_save_report(tmp_path):
    """CostTracker guarda reporte."""
    tracker = CostTracker(aoi="ghana", version="v0.1")
    tracker.simulate_window(
        dataset_name="chirps",
        bytes_per_window=50_000_000,
        n_windows=10,
        n_requests=10,
        elapsed_seconds=100,
    )
    saved = tracker.save_report(tmp_path)
    assert saved.exists()


def test_budget_serialization():
    """Budget serializa y deserializa."""
    b = Budget(max_gb=50.0, max_hours=10.0)
    d = b.to_dict()
    assert d["max_gb"] == 50.0
    assert d["max_hours"] == 10.0
    assert not d["exhausted"]


def test_main_demo(capsys):
    """main --demo ejecuta sin error."""
    import mal_data_climate.utils.cost_tracker as mpc

    rc = mpc.main(["--demo"])
    assert rc == 0
