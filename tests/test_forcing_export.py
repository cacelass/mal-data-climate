"""Tests del contrato INT-003: forcing_interannual.parquet v1.0.

Cubre export (pyarrow + metadatos), validación de rangos/tipos/nodata,
roundtrip de lectura y el demo sintético. Sin datos reales ni red.
"""

from __future__ import annotations

import json
import math
import uuid
from datetime import datetime
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from mal_data_climate.export import ForcingRecord as PackageForcingRecord
from mal_data_climate.export.forcing import (
    FIELD_NAMES,
    REQUIRED_METADATA_KEYS,
    SCHEMA_VERSION,
    ForcingMetadata,
    ForcingRecord,
    MemberTrajectory,
    compute_config_hash,
    main,
    read_forcing,
    synthetic_records,
    write_forcing,
)


def _record(**overrides):  # noqa: ANN001, ANN202 - tests no estrictos (ver pyproject)
    values = {
        "member_id": 0,
        "cell_id": "875fb4664",  # ejemplo H3-ish; el contrato solo exige str no vacío
        "month": 202601,
        "precip_mm": 85.5,
        "temperature_c": 26.5,
        "soil_moisture": 0.32,
        "water_persistence_days": 9,
        "activation_pred": 0.42,
        "uncertainty": 0.11,
        "source_quality": 0.87,
    }
    values.update(overrides)
    return ForcingRecord(**values)


def _records():
    return [
        _record(),
        _record(month=202602),
        _record(member_id=1, precip_mm=120.0),
        _record(member_id=1, month=202602, precip_mm=95.0),
    ]


def _metadata(**overrides):
    values = {
        "dataset_version": "v2026.12",
        "model_version": "markov-hmm-v3",
        "provenance": "CHIRPS+ERA5+ENSO+DEM+GSW+SoilGrids",
        "forecast_origin": "2026-01-01",
        "forecast_horizon_months": 24,
        "input_hashes": {"chirps_monthly": "sha256:" + "a" * 64},
        "config": {"seed": 7, "n_members": 32},
    }
    values.update(overrides)
    return ForcingMetadata(**values)


def _schema_metadata(path: Path) -> dict[str, str]:
    metadata = pq.ParquetFile(path).schema_arrow.metadata
    assert metadata is not None
    return {key.decode(): value.decode() for key, value in metadata.items()}


# ---------------------------------------------------------------- roundtrip


def test_roundtrip_preserva_records_y_metadatos(tmp_path: Path):
    metadata = _metadata()
    path = write_forcing(_records(), tmp_path, metadata=metadata)  # dir -> default filename
    assert path == tmp_path / "forcing_interannual.parquet"
    assert path.is_file()

    dataset = read_forcing(path)
    assert len(dataset.records) == 4
    first = dataset.records[0]
    assert first.member_id == 0
    assert first.cell_id == "875fb4664"
    assert first.month == 202601
    assert first.precip_mm == pytest.approx(85.5)
    assert first.temperature_c == pytest.approx(26.5)
    assert first.soil_moisture == pytest.approx(0.32)
    assert first.water_persistence_days == 9
    assert first.activation_pred == pytest.approx(0.42)
    assert first.uncertainty == pytest.approx(0.11)
    assert first.source_quality == pytest.approx(0.87)

    read_metadata = dataset.metadata
    assert read_metadata.dataset_version == "v2026.12"
    assert read_metadata.model_version == "markov-hmm-v3"
    assert read_metadata.run_id == metadata.run_id
    assert uuid.UUID(read_metadata.run_id).version == 4
    assert read_metadata.timestamp == metadata.timestamp
    datetime.fromisoformat(read_metadata.timestamp)  # ISO8601 parseable
    assert read_metadata.spatial_reference == "EPSG:4326"
    assert read_metadata.units["precip_mm"] == "mm/month"
    assert read_metadata.provenance == metadata.provenance
    assert read_metadata.input_hashes == metadata.input_hashes
    assert read_metadata.config_hash == metadata.config_hash
    assert read_metadata.forecast_origin == "2026-01-01"
    assert read_metadata.forecast_horizon_months == 24


def test_schema_parquet_tipos_orden_y_metadatos_completos(tmp_path: Path):
    path = write_forcing(_records(), tmp_path / "forcing_interannual.parquet", metadata=_metadata())
    schema = pq.ParquetFile(path).schema_arrow
    assert schema.names == list(FIELD_NAMES)
    expected_types = {
        "member_id": pa.int32(),
        "cell_id": pa.string(),
        "month": pa.int32(),
        "precip_mm": pa.float32(),
        "temperature_c": pa.float32(),
        "soil_moisture": pa.float32(),
        "water_persistence_days": pa.int16(),
        "activation_pred": pa.float32(),
        "uncertainty": pa.float32(),
        "source_quality": pa.float32(),
    }
    for field in schema:
        assert field.type == expected_types[field.name], field.name
    by_name = {field.name: field for field in schema}
    assert by_name["member_id"].nullable is False
    assert by_name["cell_id"].nullable is False
    assert by_name["month"].nullable is False
    assert by_name["activation_pred"].nullable is True  # nodata explícito = null

    raw = _schema_metadata(path)
    for key in REQUIRED_METADATA_KEYS:
        assert raw[key].strip(), key
    assert raw["schema_version"] == SCHEMA_VERSION == "1.0"
    assert raw["forecast_horizon_months"] == "24"
    assert json.loads(raw["units"])["activation_pred"].startswith("1")
    assert raw["config_hash"] == compute_config_hash({"seed": 7, "n_members": 32})


def test_member_trajectory_se_aprana_y_no_mezcla_miembros(tmp_path: Path):
    trajectory = MemberTrajectory(member_id=3, records=(_record(member_id=3), _record(member_id=3, month=202602)))
    path = write_forcing([trajectory, _record(member_id=4)], tmp_path / "f.parquet", metadata=_metadata())
    dataset = read_forcing(path)
    assert {record.member_id for record in dataset.records} == {3, 4}
    assert len(dataset.records) == 3


# -------------------------------------------------------------- validación


@pytest.mark.parametrize(
    "field,value,match",
    [
        ("activation_pred", 1.2, "activation_pred"),
        ("activation_pred", -0.1, "activation_pred"),
        ("source_quality", 1.01, "source_quality"),
        ("soil_moisture", 1.5, "soil_moisture"),
        ("uncertainty", -0.5, "uncertainty"),
        ("precip_mm", -1.0, "precip_mm"),
        ("precip_mm", math.nan, "precip_mm"),
        ("precip_mm", math.inf, "precip_mm"),
        ("temperature_c", 200.0, "temperature_c"),
        ("water_persistence_days", 45, "water_persistence_days"),
        ("month", 202613, "month"),
        ("month", 2026, "month"),
        ("member_id", -1, "member_id"),
    ],
)
def test_record_fuera_de_rango_rechazado(field, value, match):
    with pytest.raises(ValueError, match=match):
        _record(**{field: value})


@pytest.mark.parametrize(
    "field,value,match",
    [
        ("member_id", "0", "member_id"),
        ("member_id", True, "member_id"),
        ("month", 202601.0, "month"),
        ("activation_pred", "0.5", "activation_pred"),
        ("cell_id", 123, "cell_id"),
        ("water_persistence_days", 3.5, "water_persistence_days"),
    ],
)
def test_record_tipo_invalido_rechazado(field, value, match):
    with pytest.raises(TypeError, match=match):
        _record(**{field: value})


def test_cell_id_vacio_rechazado():
    with pytest.raises(ValueError, match="cell_id"):
        _record(cell_id="  ")


def test_nodata_explicito_none_es_valido_y_nan_no(tmp_path: Path):
    record = _record(precip_mm=None, soil_moisture=None, water_persistence_days=None, activation_pred=None)
    path = write_forcing([record], tmp_path / "f.parquet", metadata=_metadata())
    read_record = read_forcing(path).records[0]
    assert read_record.precip_mm is None
    assert read_record.soil_moisture is None
    assert read_record.water_persistence_days is None
    assert read_record.activation_pred is None
    with pytest.raises(ValueError, match="activation_pred"):
        _record(activation_pred=math.nan)


def test_clave_duplicada_y_lista_vacia_rechazadas(tmp_path: Path):
    with pytest.raises(ValueError, match="duplicada"):
        write_forcing([_record(), _record()], tmp_path / "f.parquet", metadata=_metadata())
    with pytest.raises(ValueError, match="vacío"):
        write_forcing([], tmp_path / "f.parquet", metadata=_metadata())


def test_trayectoria_con_otro_miembro_rechazada():
    with pytest.raises(ValueError, match="pertenece"):
        MemberTrajectory(member_id=1, records=(_record(member_id=2),))
    with pytest.raises(ValueError, match="sin records"):
        MemberTrajectory(member_id=1, records=())


def test_metadata_invalida_rechazada():
    with pytest.raises(ValueError, match="dataset_version"):
        _metadata(dataset_version="")
    with pytest.raises(ValueError, match="run_id"):
        _metadata(run_id="not-a-uuid")
    with pytest.raises(ValueError, match="forecast_horizon_months"):
        _metadata(forecast_horizon_months=0)
    with pytest.raises(ValueError, match="forecast_origin"):
        _metadata(forecast_origin="2026-13")
    with pytest.raises(ValueError, match="units"):
        _metadata(units={"precip_mm": "mm/month"})
    with pytest.raises(ValueError, match="config_hash"):
        _metadata(config={"seed": 1}, config_hash="sha256:" + "0" * 64)


def test_run_id_por_defecto_es_uuid4_y_timestamp_iso():
    first, second = _metadata(), _metadata()
    assert uuid.UUID(first.run_id).version == 4
    assert first.run_id != second.run_id
    parsed = datetime.fromisoformat(first.timestamp)
    assert parsed.tzinfo is not None


def test_config_hash_determinista_independiente_del_orden():
    assert compute_config_hash({"b": 1, "a": [1, 2]}) == compute_config_hash({"a": [1, 2], "b": 1})
    assert compute_config_hash({"a": 1}) != compute_config_hash({"a": 2})
    assert compute_config_hash({}).startswith("sha256:")


# ------------------------------------------------------------------- lectura


def _write_table_without_contract(path: Path, *, drop_metadata: bool = False, schema_version: str | None = None):
    table = pq.read_table(write_forcing(_records(), path.with_name("-origen.parquet"), metadata=_metadata()))
    metadata = _metadata().to_schema_metadata()
    if schema_version is not None:
        metadata["schema_version"] = schema_version
    schema = table.schema.with_metadata(None if drop_metadata else metadata)
    pq.write_table(table.cast(schema), path)


def test_read_sin_metadatos_falla(tmp_path: Path):
    bad = tmp_path / "sin-metadata.parquet"
    _write_table_without_contract(bad, drop_metadata=True)
    with pytest.raises(ValueError, match="metadatos"):
        read_forcing(bad)


def test_read_schema_version_no_soportada_falla(tmp_path: Path):
    bad = tmp_path / "v9.parquet"
    _write_table_without_contract(bad, schema_version="9.9")
    with pytest.raises(ValueError, match="schema_version"):
        read_forcing(bad)


def test_read_con_campo_extra_o_faltante_falla(tmp_path: Path):
    table = pq.read_table(write_forcing(_records(), tmp_path / "ok.parquet", metadata=_metadata()))
    sin_uncertainty = table.drop_columns(["uncertainty"])
    schema = sin_uncertainty.schema.with_metadata(_metadata().to_schema_metadata())
    bad = tmp_path / "bad.parquet"
    pq.write_table(sin_uncertainty.cast(schema), bad)
    with pytest.raises(ValueError, match="campos"):
        read_forcing(bad)


def test_read_archivo_inexistente_falla(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        read_forcing(tmp_path / "nope.parquet")


# --------------------------------------------------------------------- demo


def test_paquete_exporta_la_api_publica():
    assert PackageForcingRecord is ForcingRecord


def test_demo_escribe_temporal_sintetico_y_relee(capsys):
    assert main(["--demo"]) == 0
    out = capsys.readouterr().out
    assert "SYNTHETIC" in out
    assert "roundtrip read_forcing: OK" in out
    assert "filas escritas/leídas: 8/8" in out
    assert all("SYNTHETIC" in record.cell_id for record in synthetic_records())
