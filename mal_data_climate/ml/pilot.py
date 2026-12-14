"""Piloto de presupuesto de disco (GLOBAL-012).

Corre el bucle completo de ``ExplorationLoop`` (GLOBAL-004) de punta a
punta sobre tres zonas de Ghana que cubren el gradiente sur-norte del
país, con un presupuesto de disco acotado por zona y total, y al
terminar purga la cache cruda generada en disco temporal verificando
con medición real en disco (``os.walk`` + ``st_blocks``/``st_size``,
sin subprocess ``du``) que el derivado queda bajo presupuesto.

Contexto honesto: en este entorno no hay red ni datos reales masivos,
así que las descargas son las SIMULADAS de GLOBAL-004. El piloto
valida el bucle y la contabilidad de presupuesto; los GB de descarga
se *estiman* con los bytes contados por el ``Budget`` de GLOBAL-004,
no se miden de red. Lo que sí se mide de verdad es el tamaño en disco
de la cache cruda sintética que el piloto escribe en su ``cache_dir``
temporal y purga al terminar, y el del derivado que queda.

    python -m mal_data_climate.ml.pilot --demo
"""

from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mal_data_climate.ml.exploration import Budget, ExplorationLoop, ExplorationPoint, ExplorationState

GB = 1_000_000_000  # GB decimal, como se reportan los volúmenes de descarga

#: Naturaleza de los datos del piloto: todo es simulado, sin red.
DATA_NATURE = "simulated_no_network"

ASSUMPTIONS: tuple[str, ...] = (
    "Descargas simuladas por ExplorationLoop de GLOBAL-004: no hay red ni datos reales masivos en este entorno.",
    "GB estimados = bytes contados por el Budget de GLOBAL-004 (int(pi * radio_km**2) por ventana), convertidos con 1 GB = 1.000.000.000 bytes.",
    "1 ventana (1 petición) por paso del bucle: peticiones = pasos ejecutados x ventanas por paso.",
    "Tiempo en horas = tiempo de pared (perf_counter) del bucle simulado en disco temporal; no incluye latencia ni throughput de red.",
    "La cache cruda sí se escribe en disco temporal por el piloto (un fichero por paso, "
    "tamaño = delta de bytes del Budget) y el `du` post-purga se mide sobre ella con os.walk + st_blocks/st_size.",
    "El derivado que sobrevive a la purga es el estado persistido del bucle (derived/state.json) por zona.",
    "El veredicto go/no-go se emite según la contabilidad simulada del piloto "
    "(estimado por zona <= 6 GB, total <= 20 GB, derivado <= presupuesto por zona), "
    "no según volúmenes reales de producto.",
)

LIMITATIONS: tuple[str, ...] = (
    "GLOBAL-004 cuenta int(pi * radio_km**2 * 1) bytes por ventana: con radio 50 km son ~7.854 bytes/paso, "
    "muy por debajo del volumen real de una ventana ERA5/producto equivalente; "
    "el veredicto no extrapola volúmenes reales de descarga.",
    "El modo demo corre pocos pasos por zona (PilotConfig.demo_steps_per_zone); sus totales son de la corrida reducida, etiquetada como demo en el JSON.",
    "El tiempo de pared medido es el del bucle simulado en CPU local, no el de descarga real.",
    "La cache cruda purgada es sintética (tamaño fijado por la misma contabilidad simulada); "
    "el `du` es real sobre esos ficheros, pero no valida el tamaño de una descarga real.",
)


@dataclass(frozen=True)
class PilotZone:
    """Una zona del piloto: semilla, radio y criterio explícito de elección."""

    zone_id: str
    name: str
    biome: str
    rainfall_regime: str
    transmission: str
    justification: str
    seed_lat: float
    seed_lon: float
    radius_km: float

    def to_exploration_point(self) -> ExplorationPoint:
        return ExplorationPoint(lat=self.seed_lat, lon=self.seed_lon, radius_km=self.radius_km)

    def to_dict(self) -> dict[str, Any]:
        return {
            "zone_id": self.zone_id,
            "name": self.name,
            "biome": self.biome,
            "rainfall_regime": self.rainfall_regime,
            "transmission": self.transmission,
            "justification": self.justification,
            "seed_lat": self.seed_lat,
            "seed_lon": self.seed_lon,
            "radius_km": self.radius_km,
        }


#: Tres zonas a lo largo del gradiente sur-norte de Ghana, mismo radio
#: (50 km) para que la contabilidad por paso sea comparable entre zonas.
ZONES: tuple[PilotZone, ...] = (
    PilotZone(
        zone_id="south_humid",
        name="Zona húmeda sur",
        biome="bosque húmedo meridional (rainforest / bosque semideciduo)",
        rainfall_regime="bimodal, ~1.200-1.500 mm/año (picos may-jun y sep-oct)",
        transmission="perenne y alta durante todo el año",
        justification="Extremo húmedo del gradiente: criaderos permanentes, ventana de transmisión más larga; semilla Kumasi (6,69, -1,62).",
        seed_lat=6.69,
        seed_lon=-1.62,
        radius_km=50.0,
    ),
    PilotZone(
        zone_id="central_transition",
        name="Zona transicional centro",
        biome="transición bosque-sabana (mosaico forestal-sabana)",
        rainfall_regime="transición bimodal->unimodal, ~1.100-1.300 mm/año",
        transmission="estacional mesoendémica, con pico tras las lluvias",
        justification="Punto medio del gradiente, donde el régimen de lluvia cambia de bimodal a unimodal; semilla Techiman (7,59, -1,93).",
        seed_lat=7.59,
        seed_lon=-1.93,
        radius_km=50.0,
    ),
    PilotZone(
        zone_id="north_dry",
        name="Zona seca norte",
        biome="sabana seca guineana/sudanesa",
        rainfall_regime="unimodal, ~900-1.100 mm/año concentrados jun-sep",
        transmission="fuertemente estacional, epidémica tras la estación húmeda corta",
        justification="Extremo seco del gradiente: lluvia corta e irregular y transmisión muy estacional; semilla Tamale (9,41, -0,85).",
        seed_lat=9.41,
        seed_lon=-0.85,
        radius_km=50.0,
    ),
)


@dataclass(frozen=True)
class PilotConfig:
    """Presupuesto de disco y tamaño del piloto (completo y demo)."""

    per_zone_disk_bytes: int = 6 * GB  # <= 6 GB por zona
    total_disk_bytes: int = 20 * GB  # <= 20 GB total (3 zonas x 6 GB = 18 GB, margen 2 GB)
    max_steps_per_zone: int = 30  # piloto completo
    demo_steps_per_zone: int = 5  # piloto reducido (--demo)
    max_seconds_per_zone: float = 3600.0
    windows_per_step: int = 1  # peticiones = pasos x windows_per_step

    def __post_init__(self) -> None:
        if self.per_zone_disk_bytes <= 0 or self.total_disk_bytes <= 0:
            raise ValueError("los presupuestos de disco deben ser positivos")
        if self.max_steps_per_zone <= 0 or self.demo_steps_per_zone <= 0:
            raise ValueError("los pasos por zona deben ser positivos")
        if self.windows_per_step <= 0:
            raise ValueError("windows_per_step debe ser positivo")

    def to_dict(self) -> dict[str, Any]:
        return {
            "per_zone_disk_bytes": self.per_zone_disk_bytes,
            "per_zone_disk_gb": bytes_to_gb(self.per_zone_disk_bytes),
            "total_disk_bytes": self.total_disk_bytes,
            "total_disk_gb": bytes_to_gb(self.total_disk_bytes),
            "max_steps_per_zone": self.max_steps_per_zone,
            "demo_steps_per_zone": self.demo_steps_per_zone,
            "max_seconds_per_zone": self.max_seconds_per_zone,
            "windows_per_step": self.windows_per_step,
        }


def bytes_to_gb(n_bytes: int) -> float:
    return n_bytes / GB


def _file_disk_bytes(path: Path) -> int:
    """Tamaño en disco de un fichero: bloques asignados (como `du`) o st_size."""
    st = path.stat()
    blocks = getattr(st, "st_blocks", 0)
    return blocks * 512 if blocks else st.st_size


def measure_disk_bytes(path: Path) -> int:
    """`du` sin subprocess: suma recursiva del tamaño en disco real de los ficheros."""
    if not path.exists():
        return 0
    if path.is_file():
        return _file_disk_bytes(path)
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            total += _file_disk_bytes(Path(root) / name)
    return total


@dataclass(frozen=True)
class PurgeResult:
    """Resultado de purgar la cache cruda y verificar el derivado."""

    raw_bytes_before_purge: int
    raw_bytes_after_purge: int
    freed_bytes: int
    cache_removed: bool
    derived_bytes_after_purge: int
    budget_bytes: int

    @property
    def derived_under_budget(self) -> bool:
        return self.derived_bytes_after_purge <= self.budget_bytes

    def to_dict(self) -> dict[str, Any]:
        return {
            "raw_bytes_before_purge": self.raw_bytes_before_purge,
            "raw_bytes_after_purge": self.raw_bytes_after_purge,
            "freed_bytes": self.freed_bytes,
            "cache_removed": self.cache_removed,
            "derived_bytes_after_purge": self.derived_bytes_after_purge,
            "derived_bytes_after_purge_gb": bytes_to_gb(self.derived_bytes_after_purge),
            "budget_bytes": self.budget_bytes,
            "derived_under_budget": self.derived_under_budget,
        }


def purge_raw_cache(cache_dir: Path, derived_dir: Path, budget_bytes: int) -> PurgeResult:
    """Purga la cache cruda de ``cache_dir`` y verifica el derivado en disco.

    Borra el árbol ``cache_dir`` completo, mide el derivado
    sobreviviente (``derived_dir``) con :func:`measure_disk_bytes`
    (tamaño real en disco, sin subprocess ``du``) y comprueba que
    queda <= ``budget_bytes``.
    """
    raw_before = measure_disk_bytes(cache_dir)
    if cache_dir.exists():
        shutil.rmtree(cache_dir)
    raw_after = measure_disk_bytes(cache_dir)
    derived_after = measure_disk_bytes(derived_dir)
    return PurgeResult(
        raw_bytes_before_purge=raw_before,
        raw_bytes_after_purge=raw_after,
        freed_bytes=raw_before - raw_after,
        cache_removed=not cache_dir.exists(),
        derived_bytes_after_purge=derived_after,
        budget_bytes=budget_bytes,
    )


@dataclass(frozen=True)
class ZonePilotResult:
    """Contabilidad de la corrida de una zona."""

    zone_id: str
    name: str
    estimated_bytes: int  # bytes contados por el Budget de GLOBAL-004 (descarga simulada)
    wall_seconds: float  # tiempo de pared del bucle simulado
    nodes_visited: int
    steps_executed: int
    windows_per_step: int
    points_above_gate: int  # evaluaciones con CRPS < 1.0
    n_depressions: int
    max_steps_configured: int
    purge: PurgeResult

    @property
    def estimated_gb(self) -> float:
        return bytes_to_gb(self.estimated_bytes)

    @property
    def wall_hours(self) -> float:
        return self.wall_seconds / 3600.0

    @property
    def requests(self) -> int:
        """Peticiones = pasos x ventanas por paso."""
        return self.steps_executed * self.windows_per_step

    def to_dict(self) -> dict[str, Any]:
        return {
            "zone_id": self.zone_id,
            "name": self.name,
            "estimated_bytes": self.estimated_bytes,
            "estimated_gb": self.estimated_gb,
            "wall_seconds": self.wall_seconds,
            "wall_hours": self.wall_hours,
            "nodes_visited": self.nodes_visited,
            "steps_executed": self.steps_executed,
            "windows_per_step": self.windows_per_step,
            "requests": self.requests,
            "points_above_gate": self.points_above_gate,
            "n_depressions": self.n_depressions,
            "max_steps_configured": self.max_steps_configured,
            "purge": self.purge.to_dict(),
        }


@dataclass(frozen=True)
class BudgetVerdict:
    """Veredicto go/no-go según la contabilidad del piloto."""

    status: str  # "go" | "no-go"
    fits_per_zone_budget: bool
    fits_total_budget: bool
    derived_under_budget: bool
    reasons: tuple[str, ...]

    @property
    def fits_in_total_budget(self) -> bool:
        return self.status == "go"

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "verdict": self.status,
            "fits_per_zone_budget": self.fits_per_zone_budget,
            "fits_total_budget": self.fits_total_budget,
            "fits_in_total_budget": self.fits_in_total_budget,
            "derived_under_budget": self.derived_under_budget,
            "reasons": list(self.reasons),
        }


def evaluate_verdict(zone_results: tuple[ZonePilotResult, ...], config: PilotConfig) -> BudgetVerdict:
    """GO si cada zona estimada y su derivado caben por zona y el total estimado cabe en el total."""
    total_estimated = sum(z.estimated_bytes for z in zone_results)
    fits_per_zone = all(z.estimated_bytes <= config.per_zone_disk_bytes for z in zone_results)
    fits_total = total_estimated <= config.total_disk_bytes
    derived_ok = all(z.purge.derived_under_budget for z in zone_results)
    reasons = (
        f"estimado por zona <= {bytes_to_gb(config.per_zone_disk_bytes):g} GB: {fits_per_zone} "
        f"(máx. zona = {max((bytes_to_gb(z.estimated_bytes) for z in zone_results), default=0.0):.6f} GB)",
        f"estimado total {bytes_to_gb(total_estimated):.6f} GB <= {bytes_to_gb(config.total_disk_bytes):g} GB: {fits_total}",
        f"derivado post-purga bajo presupuesto por zona en todas las zonas: {derived_ok}",
        "contabilidad simulada de GLOBAL-004 (sin red): ver supuestos y limitaciones",
    )
    status = "go" if (fits_per_zone and fits_total and derived_ok) else "no-go"
    return BudgetVerdict(
        status=status,
        fits_per_zone_budget=fits_per_zone,
        fits_total_budget=fits_total,
        derived_under_budget=derived_ok,
        reasons=reasons,
    )


@dataclass(frozen=True)
class PilotResult:
    """Resultado agregado del piloto (las 3 zonas)."""

    config: PilotConfig
    zones: tuple[PilotZone, ...]
    zone_results: tuple[ZonePilotResult, ...]
    is_demo: bool
    verdict: BudgetVerdict

    @property
    def total_estimated_bytes(self) -> int:
        return sum(z.estimated_bytes for z in self.zone_results)

    @property
    def total_estimated_gb(self) -> float:
        return bytes_to_gb(self.total_estimated_bytes)

    @property
    def total_wall_hours(self) -> float:
        return sum(z.wall_hours for z in self.zone_results)

    @property
    def total_nodes_visited(self) -> int:
        return sum(z.nodes_visited for z in self.zone_results)

    @property
    def total_requests(self) -> int:
        return sum(z.requests for z in self.zone_results)

    @property
    def total_points_above_gate(self) -> int:
        return sum(z.points_above_gate for z in self.zone_results)

    def to_dict(self) -> dict[str, Any]:
        return {
            "feature": "GLOBAL-012",
            "data_nature": DATA_NATURE,
            "is_demo": self.is_demo,
            "mode": "demo" if self.is_demo else "full",
            "config": self.config.to_dict(),
            "zones": [z.to_dict() for z in self.zones],
            "zone_results": [z.to_dict() for z in self.zone_results],
            "totals": {
                "estimated_bytes": self.total_estimated_bytes,
                "estimated_gb": self.total_estimated_gb,
                "wall_hours": self.total_wall_hours,
                "nodes_visited": self.total_nodes_visited,
                "requests": self.total_requests,
                "points_above_gate": self.total_points_above_gate,
            },
            "verdict": self.verdict.to_dict(),
            "assumptions": list(ASSUMPTIONS),
            "limitations": list(LIMITATIONS),
        }


def _write_simulated_window(path: Path, n_bytes: int, label: str) -> None:
    """Escribe la cache cruda simulada de un paso (contenido determinista)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    chunk = f"GLOBAL-012 raw window simulada {label}\n".encode("utf-8")
    repeats = math.ceil(n_bytes / len(chunk)) if n_bytes else 0
    path.write_bytes((chunk * repeats)[:n_bytes])


def _run_zone_pilot(zone: PilotZone, config: PilotConfig, work_dir: Path, max_steps: int) -> ZonePilotResult:
    zone_dir = work_dir / zone.zone_id
    cache_dir = zone_dir / "cache"
    raw_dir = cache_dir / "raw"
    derived_dir = zone_dir / "derived"
    derived_dir.mkdir(parents=True, exist_ok=True)

    state = ExplorationState(
        seed_point=zone.to_exploration_point(),
        radius_km=zone.radius_km,
        budget=Budget(max_bytes=config.per_zone_disk_bytes, max_seconds=config.max_seconds_per_zone),
    )
    loop = ExplorationLoop(state)

    steps = 0
    start = time.perf_counter()
    while steps < max_steps and not loop.is_done():
        bytes_before = loop.state.budget.used_bytes
        result = loop.explore_step()
        if result is None:
            break
        steps += 1
        # Cache cruda real en disco (simulada): tamaño = delta contado por el Budget.
        _write_simulated_window(raw_dir / f"step_{steps:04d}.bin", loop.state.budget.used_bytes - bytes_before, zone.zone_id)
    wall_seconds = time.perf_counter() - start

    # El derivado que sobrevive a la purga: estado persistido del bucle.
    loop.state.persist(derived_dir / "state.json")

    purge = purge_raw_cache(cache_dir, derived_dir, config.per_zone_disk_bytes)

    return ZonePilotResult(
        zone_id=zone.zone_id,
        name=zone.name,
        estimated_bytes=loop.state.budget.used_bytes,
        wall_seconds=wall_seconds,
        nodes_visited=len(loop.state.visited_points),
        steps_executed=steps,
        windows_per_step=config.windows_per_step,
        points_above_gate=sum(1 for e in loop.state.evaluations if e.is_above_gate),
        n_depressions=len(loop.state.depressions),
        max_steps_configured=max_steps,
        purge=purge,
    )


def run_pilot(
    config: PilotConfig | None = None,
    work_dir: Path | None = None,
    *,
    max_steps_per_zone: int | None = None,
    is_demo: bool = False,
) -> PilotResult:
    """Corre el bucle completo por zona con presupuesto acotado y purga al terminar."""
    cfg = config if config is not None else PilotConfig()
    steps = max_steps_per_zone if max_steps_per_zone is not None else cfg.max_steps_per_zone
    if steps <= 0:
        raise ValueError("max_steps_per_zone debe ser positivo")
    root = work_dir if work_dir is not None else Path(tempfile.mkdtemp(prefix="global012-pilot-"))
    root.mkdir(parents=True, exist_ok=True)

    zone_results = tuple(_run_zone_pilot(zone, cfg, root, steps) for zone in ZONES)
    verdict = evaluate_verdict(zone_results, cfg)
    return PilotResult(
        config=cfg,
        zones=ZONES,
        zone_results=zone_results,
        is_demo=is_demo,
        verdict=verdict,
    )


def main(argv: list[str] | None = None) -> int:
    """``--demo`` corre el piloto reducido (pocos pasos/zona) en tmp y escribe el JSON."""
    parser = argparse.ArgumentParser(
        prog="python -m mal_data_climate.ml.pilot",
        description="Piloto de presupuesto de disco sobre 3 zonas de Ghana (GLOBAL-012, descargas simuladas).",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--demo", action="store_true", help="piloto reducido (demo_steps_per_zone pasos/zona) en tmp")
    mode.add_argument("--full", action="store_true", help="piloto completo (max_steps_per_zone pasos/zona) en tmp")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("docs/references/11-piloto-resultado.json"),
        help="ruta del JSON de resultado (default: docs/references/11-piloto-resultado.json)",
    )
    parser.add_argument("--work-dir", type=Path, default=None, help="directorio de trabajo (default: temporal)")
    args = parser.parse_args(argv)

    config = PilotConfig()
    is_demo = args.demo
    steps = config.demo_steps_per_zone if is_demo else config.max_steps_per_zone

    if args.work_dir is not None:
        result = run_pilot(config, args.work_dir, max_steps_per_zone=steps, is_demo=is_demo)
    else:
        with tempfile.TemporaryDirectory(prefix="global012-pilot-") as tmp:
            result = run_pilot(config, Path(tmp), max_steps_per_zone=steps, is_demo=is_demo)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    payload = result.to_dict()
    args.output.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")

    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
