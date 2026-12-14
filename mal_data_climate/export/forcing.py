"""Contrato de exportación ``forcing_interannual.parquet`` v1.0 (INT-003).

Este módulo es la **frontera** entre mal-data-climate (productor) y
MalariaSentinel/mal-core (consumidor). Solo usa la stdlib y pyarrow: no
importa ``mal_core`` ni lógica epidemiológica — eso pertenece a mal-core.
La descripción completa del contrato vive en ``docs/integration_contract.md``.

    from mal_data_climate.export.forcing import (
        ForcingMetadata,
        ForcingRecord,
        read_forcing,
        write_forcing,
    )

    records = [ForcingRecord(member_id=0, cell_id="cell-1", month=202601, ...)]
    metadata = ForcingMetadata(
        dataset_version="v2026.12",
        model_version="markov-hmm-v3",
        provenance="CHIRPS+ERA5+ENSO+DEM+GSW+SoilGrids",
        forecast_origin="2026-01-01",
        forecast_horizon_months=24,
        config={"seed": 7},
    )
    path = write_forcing(records, "forcing_interannual.parquet", metadata=metadata)
    dataset = read_forcing(path)  # relee y valida campos + metadatos

    python -m mal_data_climate.export.forcing --demo   # sintético, temporal
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
import tempfile
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from numbers import Integral, Real
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

SCHEMA_VERSION = "1.0"
DEFAULT_FILENAME = "forcing_interannual.parquet"

#: Campos del contrato, en el orden exacto del Parquet.
FIELD_NAMES = (
    "member_id",
    "cell_id",
    "month",
    "precip_mm",
    "temperature_c",
    "soil_moisture",
    "water_persistence_days",
    "activation_pred",
    "uncertainty",
    "source_quality",
)

#: Claves obligatorias del schema metadata del Parquet.
REQUIRED_METADATA_KEYS = (
    "schema_version",
    "dataset_version",
    "model_version",
    "run_id",
    "timestamp",
    "spatial_reference",
    "units",
    "provenance",
    "input_hashes",
    "config_hash",
    "forecast_origin",
    "forecast_horizon_months",
)

#: Unidades por defecto (las claves son obligatorias en `units`).
DEFAULT_UNITS = {
    "precip_mm": "mm/month",
    "temperature_c": "degC",
    "soil_moisture": "m3/m3",
    "water_persistence_days": "days",
    "activation_pred": "1 (probability)",
    "uncertainty": "1 (probability std-dev)",
    "source_quality": "1 (dimensionless score)",
}

_INT32_MAX = 2_147_483_647


def compute_config_hash(config: Mapping[str, Any]) -> str:
    """SHA-256 (prefijo ``sha256:``) de la config serializada canónicamente.

    JSON con claves ordenadas y separadores fijos: el mismo dict produce
    siempre el mismo hash, contenga lo que contenga (``default=str``).
    """
    canonical = json.dumps(dict(config), sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _check_int(name: str, value: Any, *, minimum: int | None = None, maximum: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, Integral):
        raise TypeError(f"{name} debe ser int (recibido {type(value).__name__}: {value!r})")
    number = int(value)
    if minimum is not None and number < minimum:
        raise ValueError(f"{name}={number} fuera de rango: debe ser >= {minimum}")
    if maximum is not None and number > maximum:
        raise ValueError(f"{name}={number} fuera de rango: debe ser <= {maximum}")
    return number


def _check_opt_float(name: str, value: Any, *, minimum: float | None = None, maximum: float | None = None) -> float | None:
    if value is None:  # nodata explícito: null en Parquet, nunca NaN
        return None
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError(f"{name} debe ser float o None (recibido {type(value).__name__}: {value!r})")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{name} debe ser finito (recibido {value!r}); usa None como nodata explícito, no NaN/inf")
    if minimum is not None and number < minimum:
        raise ValueError(f"{name}={number} fuera de rango: debe ser >= {minimum}")
    if maximum is not None and number > maximum:
        raise ValueError(f"{name}={number} fuera de rango: debe ser <= {maximum}")
    return number


def _check_nonempty_str(name: str, value: Any) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{name} debe ser str (recibido {type(value).__name__}: {value!r})")
    if not value.strip():
        raise ValueError(f"{name} no puede estar vacío")
    return value


@dataclass(frozen=True)
class ForcingRecord:
    """Una fila del contrato: un miembro × celda × mes (YYYYMM).

    Los campos de medida admiten ``None`` como nodata explícito (null en
    Parquet). ``NaN``/``inf`` se rechazan siempre. Los identificadores
    (``member_id``, ``cell_id``, ``month``) nunca pueden ser nodata.
    """

    member_id: int
    cell_id: str
    month: int  # YYYYMM, p. ej. 202601
    precip_mm: float | None
    temperature_c: float | None
    soil_moisture: float | None  # fracción volumétrica m3/m3, [0, 1]
    water_persistence_days: int | None  # días dentro del mes, [0, 31]
    activation_pred: float | None  # probabilidad [0, 1]
    uncertainty: float | None  # std-dev de la probabilidad, [0, 1]
    source_quality: float | None  # [0, 1]

    def __post_init__(self) -> None:
        # Normaliza enteros/reales (p. ej. np.int64) a tipos Python puros
        # antes de validar; lo demás lo rechaza validate() con mensaje claro.
        int_fields = ("member_id", "month", "water_persistence_days")
        for name in int_fields:
            value = getattr(self, name)
            if isinstance(value, Integral) and not isinstance(value, bool):
                object.__setattr__(self, name, int(value))
        for name in ("precip_mm", "temperature_c", "soil_moisture", "activation_pred", "uncertainty", "source_quality"):
            value = getattr(self, name)
            if isinstance(value, Real) and not isinstance(value, bool):
                object.__setattr__(self, name, float(value))
        self.validate()

    def validate(self) -> None:
        """Valida tipos y rangos; llamada al construir y antes de escribir."""
        _check_int("member_id", self.member_id, minimum=0, maximum=_INT32_MAX)
        _check_nonempty_str("cell_id", self.cell_id)
        month = _check_int("month", self.month)
        year, month_of_year = divmod(month, 100)
        if not (1000 <= year <= 9999 and 1 <= month_of_year <= 12):
            raise ValueError(f"month={month} no es un YYYYMM válido (año 1000-9999, mes 01-12)")
        _check_opt_float("precip_mm", self.precip_mm, minimum=0.0)
        _check_opt_float("temperature_c", self.temperature_c, minimum=-80.0, maximum=70.0)
        _check_opt_float("soil_moisture", self.soil_moisture, minimum=0.0, maximum=1.0)
        if self.water_persistence_days is not None:
            _check_int("water_persistence_days", self.water_persistence_days, minimum=0, maximum=31)
        _check_opt_float("activation_pred", self.activation_pred, minimum=0.0, maximum=1.0)
        _check_opt_float("uncertainty", self.uncertainty, minimum=0.0, maximum=1.0)
        _check_opt_float("source_quality", self.source_quality, minimum=0.0, maximum=1.0)

    @property
    def key(self) -> tuple[int, str, int]:
        return (self.member_id, self.cell_id, self.month)


@dataclass(frozen=True)
class MemberTrajectory:
    """Trayectoria completa y coherente de un miembro (sin mezclar miembros).

    Permite al consumidor reconstruir un escenario eligiendo un ``member_id``
    (ver GLOBAL-009): el exportador conserva la dimensión miembro fila a fila.
    """

    member_id: int
    records: tuple[ForcingRecord, ...]

    def __post_init__(self) -> None:
        if isinstance(self.member_id, Integral) and not isinstance(self.member_id, bool):
            object.__setattr__(self, "member_id", int(self.member_id))
        _check_int("member_id", self.member_id, minimum=0, maximum=_INT32_MAX)
        if isinstance(self.records, (str, bytes)) or not isinstance(self.records, Sequence):
            raise TypeError(f"records debe ser una secuencia de ForcingRecord (recibido {type(self.records).__name__})")
        records = tuple(self.records)
        object.__setattr__(self, "records", records)
        if not records:
            raise ValueError("MemberTrajectory sin records: una trayectoria vacía no es exportable")
        for record in records:
            if not isinstance(record, ForcingRecord):
                raise TypeError(f"records debe contener solo ForcingRecord (recibido {type(record).__name__})")
            if record.member_id != self.member_id:
                raise ValueError(f"el record {record.key} no pertenece al member_id={self.member_id} de la trayectoria")


@dataclass(frozen=True, kw_only=True)
class ForcingMetadata:
    """Metadatos que viajan en el schema metadata del Parquet.

    ``config_hash`` se calcula del ``config`` canónico si no se pasa; si se
    pasa (p. ej. al releer un fichero, donde la config original no viaja),
    se conserva y se verifica contra ``config`` cuando ambos están presentes.
    """

    dataset_version: str
    model_version: str
    provenance: str
    forecast_origin: str
    forecast_horizon_months: int
    run_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    spatial_reference: str = "EPSG:4326"
    units: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_UNITS))
    input_hashes: dict[str, str] = field(default_factory=dict)
    config: dict[str, Any] = field(default_factory=dict)
    config_hash: str = ""

    def __post_init__(self) -> None:
        for name in ("dataset_version", "model_version", "provenance", "spatial_reference"):
            _check_nonempty_str(name, getattr(self, name))
        run_id = _check_nonempty_str("run_id", self.run_id)
        try:
            uuid.UUID(run_id)
        except ValueError as exc:
            raise ValueError(f"run_id debe ser un UUID válido (recibido {run_id!r})") from exc
        timestamp = _check_nonempty_str("timestamp", self.timestamp)
        try:
            datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(f"timestamp debe ser ISO8601 (recibido {timestamp!r})") from exc
        object.__setattr__(self, "forecast_horizon_months", _check_int("forecast_horizon_months", self.forecast_horizon_months, minimum=1))
        self._check_forecast_origin()
        units = self._check_str_dict("units", self.units)
        missing_units = [name for name in DEFAULT_UNITS if name not in units]
        if missing_units:
            raise ValueError(f"units debe definir la unidad de {missing_units} (contrato v{SCHEMA_VERSION})")
        object.__setattr__(self, "units", units)
        object.__setattr__(self, "input_hashes", self._check_str_dict("input_hashes", self.input_hashes))
        config = self._check_config()
        object.__setattr__(self, "config", config)
        if self.config_hash:
            _check_nonempty_str("config_hash", self.config_hash)
            digest = self.config_hash.removeprefix("sha256:")
            if not self.config_hash.startswith("sha256:") or len(digest) != 64 or any(c not in "0123456789abcdefABCDEF" for c in digest):
                raise ValueError(f"config_hash debe ser 'sha256:<64 hex>' (recibido {self.config_hash!r})")
            if config and compute_config_hash(config) != self.config_hash:
                raise ValueError("config_hash no coincide con el sha256 de config serializada")
        else:
            object.__setattr__(self, "config_hash", compute_config_hash(config))

    def _check_forecast_origin(self) -> None:
        origin = _check_nonempty_str("forecast_origin", self.forecast_origin)
        if len(origin) == 8 and origin.isdigit():
            year, month = divmod(int(origin), 100)
            if not (1000 <= year <= 9999 and 1 <= month <= 12):
                raise ValueError(f"forecast_origin={origin!r} no es un YYYYMM válido")
            return
        try:
            date.fromisoformat(origin)
        except ValueError as exc:
            raise ValueError(f"forecast_origin debe ser YYYYMM o fecha ISO (YYYY-MM-DD), recibido {origin!r}") from exc

    @staticmethod
    def _check_str_dict(name: str, value: Any) -> dict[str, str]:
        if not isinstance(value, Mapping):
            raise TypeError(f"{name} debe ser un dict str->str (recibido {type(value).__name__})")
        result: dict[str, str] = {}
        for key, item in value.items():
            result[_check_nonempty_str(f"{name} key", key)] = _check_nonempty_str(f"{name}[{key!r}]", item)
        return result

    def _check_config(self) -> dict[str, Any]:
        if not isinstance(self.config, Mapping):
            raise TypeError(f"config debe ser un dict (recibido {type(self.config).__name__})")
        for key in self.config:
            if not isinstance(key, str):
                raise TypeError(f"config debe tener claves str (recibida {key!r})")
        return dict(self.config)

    def to_schema_metadata(self) -> dict[str, str]:
        """Las claves/valores del schema metadata (todo str; JSON donde aplica)."""
        return {
            "schema_version": SCHEMA_VERSION,
            "dataset_version": self.dataset_version,
            "model_version": self.model_version,
            "run_id": self.run_id,
            "timestamp": self.timestamp,
            "spatial_reference": self.spatial_reference,
            "units": json.dumps(self.units, sort_keys=True),
            "provenance": self.provenance,
            "input_hashes": json.dumps(self.input_hashes, sort_keys=True),
            "config_hash": self.config_hash,
            "forecast_origin": self.forecast_origin,
            "forecast_horizon_months": str(self.forecast_horizon_months),
        }

    @classmethod
    def from_schema_metadata(cls, metadata: Mapping[str, str]) -> ForcingMetadata:
        """Reconstruye (y valida) los metadatos desde el schema metadata leído."""
        missing = [key for key in REQUIRED_METADATA_KEYS if not metadata.get(key, "").strip()]
        if missing:
            raise ValueError(f"faltan metadatos obligatorios en el Parquet: {missing}")
        if metadata["schema_version"] != SCHEMA_VERSION:
            raise ValueError(f"schema_version={metadata['schema_version']!r} no soportado: este lector habla v{SCHEMA_VERSION}")
        try:
            units = json.loads(metadata["units"])
            input_hashes = json.loads(metadata["input_hashes"])
        except json.JSONDecodeError as exc:
            raise ValueError(f"units/input_hashes deben ser JSON (dict): {exc}") from exc
        if not isinstance(units, dict) or not isinstance(input_hashes, dict):
            raise ValueError("units e input_hashes deben ser objetos JSON str->str")
        try:
            horizon = int(metadata["forecast_horizon_months"])
        except ValueError as exc:
            raise ValueError(f"forecast_horizon_months debe ser int (recibido {metadata['forecast_horizon_months']!r})") from exc
        return cls(
            dataset_version=metadata["dataset_version"],
            model_version=metadata["model_version"],
            provenance=metadata["provenance"],
            forecast_origin=metadata["forecast_origin"],
            forecast_horizon_months=horizon,
            run_id=metadata["run_id"],
            timestamp=metadata["timestamp"],
            spatial_reference=metadata["spatial_reference"],
            units=units,
            input_hashes=input_hashes,
            config={},
            config_hash=metadata["config_hash"],
        )


@dataclass(frozen=True)
class ForcingDataset:
    """Resultado de ``read_forcing``: records validados + metadatos del fichero."""

    records: tuple[ForcingRecord, ...]
    metadata: ForcingMetadata

    @property
    def schema_version(self) -> str:
        return SCHEMA_VERSION


def _arrow_schema(metadata: Mapping[str, str] | None = None) -> pa.Schema:
    fields = [
        pa.field("member_id", pa.int32(), nullable=False),
        pa.field("cell_id", pa.string(), nullable=False),
        pa.field("month", pa.int32(), nullable=False),
        pa.field("precip_mm", pa.float32()),
        pa.field("temperature_c", pa.float32()),
        pa.field("soil_moisture", pa.float32()),
        pa.field("water_persistence_days", pa.int16()),
        pa.field("activation_pred", pa.float32()),
        pa.field("uncertainty", pa.float32()),
        pa.field("source_quality", pa.float32()),
    ]
    return pa.schema(fields, metadata=dict(metadata) if metadata is not None else None)


def _flatten(records: Sequence[ForcingRecord | MemberTrajectory]) -> list[ForcingRecord]:
    if isinstance(records, (str, bytes)) or not isinstance(records, Sequence):
        raise TypeError(f"records debe ser una secuencia de ForcingRecord/MemberTrajectory (recibido {type(records).__name__})")
    flat: list[ForcingRecord] = []
    for item in records:
        if isinstance(item, MemberTrajectory):
            flat.extend(item.records)
        elif isinstance(item, ForcingRecord):
            flat.append(item)
        else:
            raise TypeError(f"records debe contener solo ForcingRecord/MemberTrajectory (recibido {type(item).__name__})")
    return flat


def _validate_records(records: Sequence[ForcingRecord]) -> None:
    if not records:
        raise ValueError("records está vacío: un forcing sin filas no es un artefacto válido")
    seen: set[tuple[int, str, int]] = set()
    for record in records:
        record.validate()
        if record.key in seen:
            raise ValueError(f"clave duplicada (member_id, cell_id, month)={record.key}: una fila por clave en el contrato v{SCHEMA_VERSION}")
        seen.add(record.key)


def write_forcing(records: Sequence[ForcingRecord | MemberTrajectory], path: Path | str, *, metadata: ForcingMetadata) -> Path:
    """Escribe ``forcing_interannual.parquet`` (validado, atómico) y devuelve la ruta.

    Si ``path`` no termina en ``.parquet`` se trata como directorio de salida
    y se escribe dentro ``forcing_interannual.parquet``.
    """
    if not isinstance(metadata, ForcingMetadata):
        raise TypeError(f"metadata debe ser ForcingMetadata (recibido {type(metadata).__name__})")
    flat = _flatten(records)
    _validate_records(flat)
    raw = Path(path)
    target = raw if raw.suffix == ".parquet" else raw / DEFAULT_FILENAME
    schema = _arrow_schema(metadata.to_schema_metadata())
    columns: list[tuple[str, list[Any], pa.DataType]] = [
        ("member_id", [r.member_id for r in flat], pa.int32()),
        ("cell_id", [r.cell_id for r in flat], pa.string()),
        ("month", [r.month for r in flat], pa.int32()),
        ("precip_mm", [r.precip_mm for r in flat], pa.float32()),
        ("temperature_c", [r.temperature_c for r in flat], pa.float32()),
        ("soil_moisture", [r.soil_moisture for r in flat], pa.float32()),
        ("water_persistence_days", [r.water_persistence_days for r in flat], pa.int16()),
        ("activation_pred", [r.activation_pred for r in flat], pa.float32()),
        ("uncertainty", [r.uncertainty for r in flat], pa.float32()),
        ("source_quality", [r.source_quality for r in flat], pa.float32()),
    ]
    table = pa.Table.from_arrays([pa.array(values, type=data_type) for _, values, data_type in columns], schema=schema)
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    pq.write_table(table, partial, compression="zstd")
    os.replace(partial, target)
    return target


def read_forcing(path: Path | str) -> ForcingDataset:
    """Relee un Parquet del contrato verificando campos, tipos y metadatos.

    Falla con ``ValueError`` claro si falta una clave de metadatos, si
    ``schema_version`` no es v1.0, si el schema no es exactamente el del
    contrato, o si alguna fila incumple los rangos (incl. NaN no-nodata).
    """
    target = Path(path)
    if not target.is_file():
        raise FileNotFoundError(f"no existe el parquet de forcing: {target}")
    try:
        parquet_file = pq.ParquetFile(target)
    except Exception as exc:
        raise ValueError(f"no se puede leer {target} como Parquet: {exc}") from exc
    schema = parquet_file.schema_arrow
    expected = _arrow_schema()
    if schema.names != list(FIELD_NAMES):
        raise ValueError(f"campos del Parquet {schema.names} != contrato v{SCHEMA_VERSION} {list(FIELD_NAMES)}")
    for actual, wanted in zip(schema, expected, strict=True):
        if actual.type != wanted.type or actual.nullable != wanted.nullable:
            raise ValueError(f"campo {actual.name!r}: esperado {wanted.type} nullable={wanted.nullable}, leído {actual.type} nullable={actual.nullable}")
    if schema.metadata is None:
        raise ValueError("el Parquet no tiene schema metadata: faltan los metadatos obligatorios del contrato v1.0")
    try:
        raw_metadata = {key.decode("utf-8"): value.decode("utf-8") for key, value in schema.metadata.items()}
    except UnicodeDecodeError as exc:
        raise ValueError(f"schema metadata no es UTF-8: {exc}") from exc
    metadata = ForcingMetadata.from_schema_metadata(raw_metadata)
    table = parquet_file.read()
    if table.num_rows == 0:
        raise ValueError(f"el Parquet {target} no tiene filas")
    records: list[ForcingRecord] = []
    for index, row in enumerate(table.to_pylist()):
        try:
            records.append(
                ForcingRecord(
                    member_id=row["member_id"],
                    cell_id=row["cell_id"],
                    month=row["month"],
                    precip_mm=row["precip_mm"],
                    temperature_c=row["temperature_c"],
                    soil_moisture=row["soil_moisture"],
                    water_persistence_days=row["water_persistence_days"],
                    activation_pred=row["activation_pred"],
                    uncertainty=row["uncertainty"],
                    source_quality=row["source_quality"],
                )
            )
        except (TypeError, ValueError) as exc:
            raise ValueError(f"fila {index} inválida en {target}: {exc}") from exc
    _validate_records(records)
    return ForcingDataset(records=tuple(records), metadata=metadata)


def synthetic_records() -> tuple[ForcingRecord, ...]:
    """Forcing **sintético y etiquetado**: determinista, sin datos reales."""
    records: list[ForcingRecord] = []
    for member_id in (0, 1):
        for cell_index, cell_id in enumerate(("SYNTHETIC-CELL-001", "SYNTHETIC-CELL-002")):
            for month in (202601, 202602):
                month_index = month % 100
                records.append(
                    ForcingRecord(
                        member_id=member_id,
                        cell_id=cell_id,
                        month=month,
                        precip_mm=40.0 + 10.0 * member_id + 5.0 * cell_index + 3.0 * month_index,
                        temperature_c=24.0 + cell_index - 0.5 * member_id,
                        soil_moisture=0.20 + 0.02 * member_id + 0.01 * (month_index - 1),
                        water_persistence_days=3 + member_id + cell_index,
                        activation_pred=0.30 + 0.05 * member_id + 0.02 * cell_index,
                        uncertainty=0.10,
                        source_quality=0.90,
                    )
                )
    return tuple(records)


def _synthetic_metadata() -> ForcingMetadata:
    return ForcingMetadata(
        dataset_version="synthetic-v1",
        model_version="synthetic-demo-v1",
        provenance="SYNTHETIC demo (deterministic formula; not observational data)",
        forecast_origin="2026-01-01",
        forecast_horizon_months=2,
        spatial_reference="EPSG:4326 (synthetic cells, no real geometry)",
        input_hashes={"synthetic_inputs": "sha256:" + hashlib.sha256(b"mal-data-climate INT-003 synthetic demo inputs").hexdigest()},
        config={"demo": True, "generator": "synthetic_records", "seed": 0},
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m mal_data_climate.export.forcing", description="Exportador forcing_interannual.parquet v1.0 (INT-003).")
    parser.add_argument("--demo", action="store_true", help="escribe un forcing sintético etiquetado en un Parquet temporal y lo relee validándolo")
    args = parser.parse_args(argv)
    if not args.demo:
        parser.print_help()
        return 2
    records = synthetic_records()
    metadata = _synthetic_metadata()
    with tempfile.TemporaryDirectory(prefix="forcing-demo-") as tmp:
        path = write_forcing(records, Path(tmp), metadata=metadata)
        dataset = read_forcing(path)
        print("SYNTHETIC DEMO — forcing sintético etiquetado, NO usar operacionalmente")
        print(f"parquet temporal: {path}")
        print(f"filas escritas/leídas: {len(records)}/{len(dataset.records)}")
        print(f"schema_version: {SCHEMA_VERSION}")
        print(f"dataset_version: {metadata.dataset_version}")
        print(f"run_id: {metadata.run_id}")
        print(f"config_hash: {metadata.config_hash}")
        print("roundtrip read_forcing: OK")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())


__all__ = [
    "DEFAULT_FILENAME",
    "DEFAULT_UNITS",
    "FIELD_NAMES",
    "REQUIRED_METADATA_KEYS",
    "SCHEMA_VERSION",
    "ForcingDataset",
    "ForcingMetadata",
    "ForcingRecord",
    "MemberTrajectory",
    "compute_config_hash",
    "read_forcing",
    "synthetic_records",
    "write_forcing",
]
