"""Tests para INT-002: CHIRPS diario COG por ventana."""

import numpy as np
import pytest

from mal_data_climate.data.chirps_cog import ChirpsCogReader


@pytest.fixture
def reader(tmp_path):
    return ChirpsCogReader(cache_dir=str(tmp_path / "chirps_cache"))


def test_read_window_shape(reader):
    data = reader.read_window("cell_01", 1, 2024, 0, 0)
    assert data.shape == (256, 256)
    assert data.dtype == np.float32


def test_read_window_cached(reader):
    reader.read_window("cell_01", 1, 2024, 0, 0)
    requests_before = reader.stats()["requests"]
    reader.read_window("cell_01", 1, 2024, 0, 0)
    requests_after = reader.stats()["requests"]
    assert requests_after == requests_before


def test_read_window_different_cells(reader):
    data1 = reader.read_window("cell_01", 1, 2024, 0, 0)
    data2 = reader.read_window("cell_02", 1, 2024, 0, 0)
    assert not np.array_equal(data1, data2)


def test_read_window_different_months(reader):
    data1 = reader.read_window("cell_01", 1, 2024, 0, 0)
    data2 = reader.read_window("cell_01", 2, 2024, 0, 0)
    assert not np.array_equal(data1, data2)


def test_read_full_month(reader):
    full = reader.read_full_month("cell_01", 1, 2024)
    assert full.shape == (512, 512)


def test_verify_against_full(reader):
    full = reader.read_full_month("cell_01", 1, 2024)
    tile1 = reader.read_window("cell_01", 1, 2024, 0, 0)
    assert reader.verify_against_full(full, tile1, 0, 0) is True


def test_cache_idempotent(reader):
    data1 = reader.read_window("cell_01", 1, 2024, 0, 0)
    data2 = reader.read_window("cell_01", 1, 2024, 0, 0)
    np.testing.assert_array_equal(data1, data2)


def test_stats_range_requests(reader):
    reader.read_window("cell_01", 1, 2024, 0, 0)
    stats = reader.stats()
    assert stats["range_requests"] == 1
    assert stats["bytes_total"] == 256 * 256 * 4


def test_bytes_ratio_small(reader):
    reader.read_window("cell_01", 1, 2024, 0, 0, xsize=32, ysize=32)
    full_size = 256 * 256 * 4
    ratio = reader.bytes_ratio(full_size)
    assert ratio < 0.10


def test_clear_cache(reader):
    reader.read_window("cell_01", 1, 2024, 0, 0)
    reader.cache.clear()
    requests_before = reader.stats()["requests"]
    reader.read_window("cell_01", 1, 2024, 0, 0)
    assert reader.stats()["requests"] == requests_before + 1


def test_main_demo(capsys):
    import mal_data_climate.data.chirps_cog as mps

    rc = mps.main(["--demo"])
    assert rc == 0
