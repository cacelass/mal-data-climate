"""Seguimiento de coste de ejecucion (GLOBAL-010).

Mide bytes en reposo, bytes transferidos por ventana, peticiones y horas
con N workers para un AOI. Genera una tabla de coste reproducible y
versionada.

    python -m mal_data_climate.utils.cost_tracker
"""

from __future__ import annotations

import argparse
import json
import time
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any


@dataclass
class DatasetCost:
    """Coste de un dataset individual."""

    name: str
    size_bytes: int
    bytes_per_window: int
    n_windows: int
    total_transfer_bytes: int
    n_requests: int

    @property
    def size_gb(self) -> float:
        return self.size_bytes / (1024**3)

    @property
    def transfer_gb(self) -> float:
        return self.total_transfer_bytes / (1024**3)


@dataclass
class CostTable:
    """Tabla de coste por dataset para un AOI."""

    aoi: str
    version: str
    date: str
    datasets: list[DatasetCost] = field(default_factory=list)
    excluded_datasets: list[DatasetCost] = field(default_factory=list)

    @property
    def total_size_gb(self) -> float:
        return sum(d.size_gb for d in self.datasets)

    @property
    def total_transfer_gb(self) -> float:
        return sum(d.transfer_gb for d in self.datasets)

    @property
    def total_requests(self) -> int:
        return sum(d.n_requests for d in self.datasets)

    def add_dataset(self, cost: DatasetCost) -> CostTable:
        self.datasets.append(cost)
        return self

    def add_excluded(self, name: str, reason: str) -> CostTable:
        self.excluded_datasets.append({"name": name, "reason": reason})  # type: ignore[arg-type]
        return self

    def to_dict(self) -> dict[str, Any]:
        return {
            "aoi": self.aoi,
            "version": self.version,
            "date": self.date,
            "datasets": [
                {
                    "name": d.name,
                    "size_gb": round(d.size_gb, 2),
                    "transfer_gb": round(d.transfer_gb, 2),
                    "n_windows": d.n_windows,
                    "requests": d.n_requests,
                }
                for d in self.datasets
            ],
            "total_size_gb": round(self.total_size_gb, 2),
            "total_transfer_gb": round(self.total_transfer_gb, 2),
            "total_requests": self.total_requests,
            "excluded": self.excluded_datasets,
        }

    def save(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(self.to_dict(), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        return path

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> CostTable:
        ct = cls(aoi=d["aoi"], version=d["version"], date=d["date"])
        for ds in d.get("datasets", []):
            ct.add_dataset(
                DatasetCost(
                    name=ds["name"],
                    size_bytes=int(ds.get("size_gb", 0) * 1024**3),
                    bytes_per_window=0,
                    n_windows=ds.get("n_windows", 0),
                    total_transfer_bytes=int(ds.get("transfer_gb", 0) * 1024**3),
                    n_requests=ds.get("requests", 0),
                )
            )
        ct.excluded_datasets = d.get("excluded", [])
        return ct


@dataclass
class Budget:
    """Presupuesto de exploracion en GB y horas."""

    max_gb: float
    max_hours: float
    remaining_gb: float = 0.0
    remaining_hours: float = 0.0
    exhausted: bool = False

    def __post_init__(self) -> None:
        self.remaining_gb = self.max_gb
        self.remaining_hours = self.max_hours

    def consume(self, transfer_gb: float, elapsed_hours: float) -> Budget:
        self.remaining_gb = max(0.0, self.remaining_gb - transfer_gb)
        self.remaining_hours = max(0.0, self.remaining_hours - elapsed_hours)
        if self.remaining_gb <= 0 or self.remaining_hours <= 0:
            self.exhausted = True
        return self

    def has_budget(self) -> bool:
        return not self.exhausted and self.remaining_gb > 0 and self.remaining_hours > 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "max_gb": self.max_gb,
            "max_hours": self.max_hours,
            "remaining_gb": round(self.remaining_gb, 2),
            "remaining_hours": round(self.remaining_hours, 2),
            "exhausted": self.exhausted,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Budget:
        b = cls(max_gb=d["max_gb"], max_hours=d["max_hours"])
        b.remaining_gb = d.get("remaining_gb", b.max_gb)
        b.remaining_hours = d.get("remaining_hours", b.max_hours)
        b.exhausted = d.get("exhausted", False)
        return b


class CostTracker:
    """Rastreador de coste para medicion de presupuesto."""

    def __init__(self, aoi: str, version: str = "v0.1") -> None:
        self.aoi = aoi
        self.version = version
        self.cost_table = CostTable(aoi=aoi, version=version, date=date.today().isoformat())
        self.budget: Budget | None = None

    def add_dataset_cost(self, cost: DatasetCost) -> CostTracker:
        self.cost_table.add_dataset(cost)
        return self

    def add_excluded(self, name: str, reason: str) -> CostTracker:
        self.cost_table.add_excluded(name, reason)
        return self

    def set_budget(self, max_gb: float, max_hours: float) -> CostTracker:
        self.budget = Budget(max_gb=max_gb, max_hours=max_hours)
        return self

    def simulate_window(
        self,
        dataset_name: str,
        bytes_per_window: int,
        n_windows: int,
        n_requests: int,
        elapsed_seconds: float,
        budget_check: bool = True,
    ) -> CostTracker:
        """Simula las transferencias de un dataset.

        Si hay presupuesto y se agota, marca exhausted y registra
        las ventanas procesadas.
        """
        if self.budget is not None:
            transfer_gb = bytes_per_window * n_windows / (1024**3)
            elapsed_hours = elapsed_seconds / 3600.0
            before_gb = self.budget.remaining_gb

            self.budget.consume(transfer_gb, elapsed_hours)

            if self.budget.exhausted and before_gb < transfer_gb:
                actual_windows = int(n_windows * (before_gb / transfer_gb))
            else:
                actual_windows = n_windows
        else:
            actual_windows = n_windows

        size_bytes = bytes_per_window * max(n_windows, 1)
        cost = DatasetCost(
            name=dataset_name,
            size_bytes=size_bytes,
            bytes_per_window=bytes_per_window,
            n_windows=actual_windows,
            total_transfer_bytes=bytes_per_window * actual_windows,
            n_requests=n_requests * actual_windows,
        )
        self.cost_table.add_dataset(cost)
        return self

    def get_report(self) -> dict[str, Any]:
        return self.cost_table.to_dict()

    def save_report(self, output_dir: str | Path) -> Path:
        path = Path(output_dir) / f"cost-{self.aoi}-{self.version}.json"
        return self.cost_table.save(path)

    def __repr__(self) -> str:
        return f"CostTracker(aoi={self.aoi}, datasets={len(self.cost_table.datasets)}, excluded={len(self.cost_table.excluded_datasets)})"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m mal_data_climate.utils.cost_tracker",
        description="Medicion de coste de ejecucion (GLOBAL-010).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("docs/knowledge/references"),
        help="directorio de salida",
    )
    parser.add_argument("--demo", action="store_true", help="datos sinteticos")
    args = parser.parse_args(argv)

    if args.demo:
        tracker = CostTracker(aoi="ghana", version="v0.1")
        tracker.set_budget(max_gb=50.0, max_hours=10.0)

        tracker.simulate_window(
            dataset_name="chirps_daily",
            bytes_per_window=50_000_000,
            n_windows=120,
            n_requests=120,
            elapsed_seconds=3600,
        )
        tracker.simulate_window(
            dataset_name="era5_wind",
            bytes_per_window=200_000_000,
            n_windows=80,
            n_requests=80,
            elapsed_seconds=7200,
        )
        tracker.simulate_window(
            dataset_name="srtm_30m",
            bytes_per_window=500_000_000,
            n_windows=10,
            n_requests=10,
            elapsed_seconds=1800,
        )

        tracker.add_excluded(
            name="srtm_30m",
            reason="coste > 10 GB por pais; valor anadido insustancial",
        )

        report = tracker.get_report()
        print(json.dumps(report, indent=2))

        if tracker.budget:
            print(f"\nPresupuesto: {tracker.budget.to_dict()}")

        saved = tracker.save_report(args.output)
        print(f"\nGuardado en {saved}")
        return 0
    else:
        print("uso: --demo para datos sinteticos")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
