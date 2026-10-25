"""CLI de descarga: ``python -m mal_data_climate.data.download``.

    python -m mal_data_climate.data.download --list
    python -m mal_data_climate.data.download --list-regions
    python -m mal_data_climate.data.download --dataset chirps --years 1981-2024
    python -m mal_data_climate.data.download --dataset all --workers 4 --materialize
    python -m mal_data_climate.data.download --region gh-kumasi --dataset dem

Por defecto **no se materializa ningun raster**: se lee la ventana del COG y
solo se escribe el derivado pequeno (``.npz``). Para bajar y escribir los
ficheros completos hay que pasar ``--materialize``. `make data-download` lo
pasa porque su trabajo es dejar los crudos en disco.

Lo que se descarga, y donde (con ``--materialize``):

    chirps  data/raw/chirps/ghana_chirps_monthly_1981_2024.nc   (NetCDF, mm/mes)
    chirps_daily  data/raw/chirps/ghana_chirps_daily_2023_2024.nc (NetCDF, mm/dia)
    enso    data/raw/enso/oni.csv, data/raw/enso/nina34.csv     (CSV)
    dem     data/raw/dem/ghana_dem_glo30.tif                    (GeoTIFF int16)
    gsw     data/raw/jrc_gsw/ghana_gsw_<product>.tif            (GeoTIFF uint8)
    todos   data/raw/manifest.json                              (trazabilidad)

El area de descarga sale del catalogo de regiones (``--region <id>``); el
prefijo de los ficheros es el id de la region. Sin ``--region`` se usa Ghana.
Un ``--bbox`` explicito manda sobre la region: entonces no se aplica el
poligono de la region (el area es la ventana que pidio el usuario).

El diario son ~16.000 ficheros COG: no entra en "all" y se pide a mano
(`--dataset chirps_daily`). Si el NetCDF ya esta en disco, la CLI no lo vuelve
a bajar: solo regenera su entrada del manifiesto.

La descarga de CHIRPS deja cada mes recortado en data/raw/chirps/.cache: si
se corta, al reejecutarla continua donde lo dejo. `--force` invalida ese
cache.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any, Sequence

import numpy as np

from mal_data_climate.data.budget import BudgetExceededError, replace_file, require_capacity
from mal_data_climate.data.download import chirps as chirps_module
from mal_data_climate.data.download import dem as dem_module
from mal_data_climate.data.download import enso as enso_module
from mal_data_climate.data.download import jrc_gsw as gsw_module
from mal_data_climate.data.download.base import (
    AOI_GHANA,
    DEFAULT_WORKERS,
    annotate_manifest_region,
    clip_dataset_to_aoi,
    clip_netcdf_to_aoi,
    write_manifest_entry,
)
from mal_data_climate.data.regions import (
    AOI,
    BBox,
    Region,
    catalog_version,
    get_region,
    list_regions,
)
from mal_data_climate.data.window import evict

DATASETS = ("chirps", "enso", "dem", "gsw")

#: Region por defecto cuando no se pide ninguna: la de Ghana.
DEFAULT_REGION_ID = AOI_GHANA.slug

#: El diario de CHIRPS son ~16 000 ficheros COG: no viene en "all" (que baja el
#: mensual) y usa otro rango de anos por defecto.
DEFAULT_DAILY_YEARS = (2023, 2024)

DEFAULT_YEARS = (1981, 2024)
DEFAULT_MONTHS = tuple(range(1, 13))

#: Texto de --years por defecto: si el usuario no lo cambia, el diario usa sus
#: propios anos.
DEFAULT_YEARS_SPAN = f"{DEFAULT_YEARS[0]}-{DEFAULT_YEARS[1]}"

RAW = Path("data/raw")
PROCESSED = Path("data/processed")


def parse_years(text: str) -> list[int]:
    """'1981-2024', '2000' o '1990,1991,1992' -> lista de anos."""
    years: list[int] = []
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            start, end = part.split("-", 1)
            years.extend(range(int(start), int(end) + 1))
        else:
            years.append(int(part))
    if not years:
        raise argparse.ArgumentTypeError(f"no se han entendido los años: {text!r}")
    return sorted(set(years))


def parse_months(text: str) -> list[int]:
    """'1-12', '6' o '1,2,3' -> lista de meses."""
    months: list[int] = []
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            start, end = part.split("-", 1)
            months.extend(range(int(start), int(end) + 1))
        else:
            months.append(int(part))
    if not months:
        raise argparse.ArgumentTypeError(f"no se han entendido los meses: {text!r}")
    return sorted(set(months))


def parse_bbox(text: str) -> tuple[float, float, float, float]:
    """'oeste,sur,este,norte' -> bbox."""
    parts = [part.strip() for part in text.split(",")]
    if len(parts) != 4:
        raise argparse.ArgumentTypeError("el bbox necesita 4 valores: oeste,sur,este,norte")
    west, south, east, north = (float(part) for part in parts)
    if not (west < east and south < north):
        raise argparse.ArgumentTypeError(f"bbox incoherente: {text!r}")
    return (west, south, east, north)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m mal_data_climate.data.download",
        description="Descarga los datasets crudos del pipeline (AOI Ghana).",
    )
    parser.add_argument("--dataset", choices=(*DATASETS, "chirps_daily", "all"), default="all", help="que descargar (por defecto: all)")
    parser.add_argument("--years", default=f"{DEFAULT_YEARS[0]}-{DEFAULT_YEARS[1]}", help="años a descargar (por defecto: 1981-2024)")
    parser.add_argument("--months", default="1-12", help="meses a descargar (por defecto: 1-12)")
    parser.add_argument("--bbox", default=None, help="oeste,sur,este,norte (por defecto: el AOI de la región)")
    parser.add_argument("--region", default=None, help=f"id de la región del catálogo (por defecto: {DEFAULT_REGION_ID})")
    parser.add_argument("--out", default=None, help="ruta de salida: fichero en chirps/dem, directorio en enso/gsw")
    parser.add_argument("--workers", type=int, default=DEFAULT_WORKERS, help=f"conexiones en paralelo (por defecto: {DEFAULT_WORKERS})")
    parser.add_argument(
        "--force",
        action="store_true",
        help="re-descargar aunque el fichero ya exista (invalida tambien el cache de CHIRPS)",
    )
    parser.add_argument(
        "--materialize",
        action="store_true",
        help="bajar y escribir los rasters completos (por defecto se lee por ventana y solo se guarda lo derivado)",
    )
    parser.add_argument(
        "--max-gb",
        type=float,
        default=None,
        help="tope de la cache de ventanas en GB (por defecto: MCLIMATE_CACHE_MAX_GB o 10)",
    )
    parser.add_argument("--list", action="store_true", help="listar los datasets disponibles y salir")
    parser.add_argument("--list-regions", action="store_true", help="listar las regiones del catálogo y salir")
    return parser


def print_regions() -> None:
    """Lista las regiones del catálogo: id, nombre, nivel, país, bbox y nota."""
    regions = list_regions()
    print(f"Regiones del catálogo (v{catalog_version()}):")
    for region in regions:
        west, south, east, north = region.bbox
        geometry = "polígono" if region.geometry else "bbox"
        print(f"  {region.id:<14} {region.name:<32} {region.level:<9} {region.country}  {geometry}")
        print(f"  {'':<14} bbox {west}, {south}, {east}, {north} (rejilla {region.grid_resolution}°)")
        if region.geometry_note:
            print(f"  {'':<14} {region.geometry_note}")


def resolve_area(region_id: str | None, bbox_text: str | None) -> tuple[Region, BBox, dict[str, Any] | None]:
    """Región, bbox y geometría de la descarga.

    Precedencia: ``--bbox`` explícito > ``--region`` > Ghana por defecto. Con
    un bbox explícito manda la ventana del usuario: no se aplica el polígono
    de la región (el área ya no es la de la región).
    """
    region = get_region(region_id) if region_id else get_region(DEFAULT_REGION_ID)
    if bbox_text:
        return region, parse_bbox(bbox_text), None
    return region, region.bbox, region.geometry


def chirps_output(region_id: str, years: Sequence[int], out: str | None) -> Path:
    if out:
        return Path(out)
    span = f"{min(years)}_{max(years)}" if len(years) > 1 else str(min(years))
    return RAW / "chirps" / f"{region_id}_chirps_monthly_{span}.nc"


def chirps_daily_output(region_id: str, years: Sequence[int], out: str | None) -> Path:
    if out:
        return Path(out)
    span = f"{min(years)}_{max(years)}" if len(years) > 1 else str(min(years))
    return RAW / "chirps" / f"{region_id}_chirps_daily_{span}.nc"


def _window_output(region_id: str, dataset: str, out: str | None) -> Path:
    """Ruta del `.npz` con la rejilla derivada en modo ventana."""
    return Path(out) if out else PROCESSED / f"{region_id}_{dataset}_window.npz"


def _save_npz(path: Path, *, force: bool, **arrays: Any) -> None:
    """Escribe un ``.npz`` atomico, solo si cabe en el presupuesto de datos."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    try:
        np.savez_compressed(temporary, **arrays)
        replace_file(temporary, path, paths=[RAW.parent], force=force)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def _save_grid(path: Path, *, grid: np.ndarray, bbox: BBox, resolution: float, force: bool) -> None:
    """Guarda una rejilla 2D con su georreferencia (fichero pequeño)."""
    _save_npz(
        path,
        force=force,
        grid=grid,
        bbox=np.asarray(bbox, dtype="float64"),
        resolution=np.asarray(resolution, dtype="float64"),
    )


def _aoi_paths(region: Region, dataset: str, years: Sequence[int], *, product: str | None = None) -> list[Path]:
    """Ficheros crudos del AOI entero con los que se compara el paquete."""
    if dataset == "dem":
        return [RAW / "dem" / f"{region.id}_dem_glo30.tif"]
    if dataset == "gsw":
        return [RAW / "jrc_gsw" / f"{region.id}_gsw_{product}.tif"]
    return [chirps_output(region.id, years, None)]


def _storage_metrics(package: Path, aoi: Sequence[Path]) -> dict[str, int]:
    """Bytes del paquete derivado frente a los del AOI entero en crudo."""
    package_bytes = package.stat().st_size if package.exists() else 0
    aoi_bytes = sum(path.stat().st_size for path in aoi if path.exists())
    return {"package_bytes": package_bytes, "aoi_bytes": aoi_bytes}


def _print_storage(metrics: dict[str, int]) -> None:
    """Enseña el tamaño del paquete y cuanto se ahorra frente al AOI entero."""
    package_bytes = metrics["package_bytes"]
    aoi_bytes = metrics["aoi_bytes"]
    ratio = f"{aoi_bytes / package_bytes:.0f}x" if package_bytes else "sin paquete"
    print(f"  paquete: {package_bytes:,} B · AOI entero: {aoi_bytes:,} B ({ratio} menor)")


def _run_no_materialize(
    args: argparse.Namespace,
    region: Region,
    bbox: BBox,
    years: Sequence[int],
    months: Sequence[int],
) -> int:
    """Lee los COG por ventana y escribe solo la rejilla derivada."""
    aoi = region.aoi() if args.bbox is None else AOI(slug=region.id, bbox=bbox)
    dataset = args.dataset
    output = _window_output(region.id, dataset, args.out)
    manifest_region = region if args.bbox is None else None

    print(f"▶ Leyendo {dataset} por ventana · región {region.id} · bbox {bbox}")

    if dataset == "dem":
        provenance: dict[str, Any] = {}
        grid = dem_module.load_dem_grid(aoi, provenance=provenance)
        _save_grid(output, grid=grid, bbox=bbox, resolution=region.grid_resolution, force=args.force)
        metrics = _storage_metrics(output, _aoi_paths(region, "dem", years))
        write_manifest_entry(
            "dem",
            source_url=dem_module.DEM_SOURCE,
            bbox=bbox,
            crs="EPSG:4326",
            license_=dem_module.DEM_LICENSE,
            attribution=dem_module.DEM_ATTRIBUTION,
            files=[output],
            region=manifest_region,
            extra={"mode": "window", **provenance, **metrics},
        )
    elif dataset == "gsw":
        provenance = {}
        product = "occurrence"
        grid = gsw_module.load_gsw_grid(aoi, product, provenance=provenance)
        _save_grid(output, grid=grid, bbox=bbox, resolution=region.grid_resolution, force=args.force)
        metrics = _storage_metrics(output, _aoi_paths(region, "gsw", years, product=product))
        write_manifest_entry(
            f"jrc_gsw_{product}",
            source_url=gsw_module.GSW_SOURCE,
            bbox=bbox,
            crs="EPSG:4326",
            license_=gsw_module.GSW_LICENSE,
            attribution=gsw_module.GSW_ATTRIBUTION,
            files=[output],
            region=manifest_region,
            extra={"mode": "window", **provenance, **metrics},
        )
    else:  # chirps
        values = chirps_module.load_chirps_monthly_window(aoi, years, months)
        _save_npz(
            output,
            force=args.force,
            precip=values["precip"].values,
            time=values["time"].values,
            lat=values["lat"].values,
            lon=values["lon"].values,
            bbox=np.asarray(bbox, dtype="float64"),
        )
        metrics = _storage_metrics(output, _aoi_paths(region, "chirps", years))
        write_manifest_entry(
            "chirps",
            source_url=chirps_module.CHIRPS_SOURCE,
            bbox=bbox,
            crs="EPSG:4326",
            license_=chirps_module.CHIRPS_LICENSE,
            attribution=chirps_module.CHIRPS_ATTRIBUTION,
            files=[output],
            region=manifest_region,
            extra={
                "mode": "window",
                "hrefs": values.attrs["hrefs"],
                "window": values.attrs["window"],
                "array_bytes": values.attrs["array_bytes"],
                "cache_hit": values.attrs["cache_hit"],
                **metrics,
            },
        )

    print(f"  rejilla derivada: {output} ({output.stat().st_size / 1e6:.1f} MB)")
    _print_storage(metrics)
    print(f"  {RAW / 'manifest.json'}")
    return 0


def _evict_cache(max_gb: float | None) -> None:
    """Aplica el tope de la cache de ventanas y cuenta lo que ha salido."""
    report = evict(max_gb=max_gb)
    if report["evicted_files"]:
        print(f"  cache: {report['evicted_files']} entradas antiguas borradas, {report['after_bytes']:,} B en disco")


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.list_regions:
        print_regions()
        return 0

    if args.list:
        dem_name = f"{DEFAULT_REGION_ID}_dem_glo30.tif"
        chirps_path = chirps_output(DEFAULT_REGION_ID, DEFAULT_YEARS, None)
        daily_path = chirps_daily_output(DEFAULT_REGION_ID, DEFAULT_DAILY_YEARS, None)
        print("Datasets disponibles:")
        print(f"  chirps  {chirps_path}   NetCDF (time, lat, lon), mm/mes (acumulacion)")
        print(f"  chirps_daily  {daily_path}   NetCDF (time, lat, lon), mm/dia (no entra en 'all': son ~16.000 ficheros)")
        print(f"  enso    {RAW / 'enso' / 'oni.csv'}, {RAW / 'enso' / 'nina34.csv'}   CSV")
        print(f"  dem     {RAW / 'dem' / dem_name}   GeoTIFF int16, 30 m")
        print(f"  gsw     {RAW / 'jrc_gsw' / f'{DEFAULT_REGION_ID}_gsw_<producto>.tif'}   GeoTIFF uint8, 30 m")
        print(f"  manifest {RAW / 'manifest.json'}")
        return 0

    try:
        region, bbox, geometry = resolve_area(args.region, args.bbox)
    except KeyError as error:
        parser.error(str(error).strip("'"))

    years = parse_years(args.years)
    daily_years = DEFAULT_DAILY_YEARS if args.years == DEFAULT_YEARS_SPAN else years
    months = parse_months(args.months)
    if not args.materialize:
        if args.dataset not in ("dem", "gsw", "chirps"):
            parser.error("sin --materialize solo se puede leer --dataset dem, gsw o chirps")
        status = _run_no_materialize(args, region, bbox, years, months)
        _evict_cache(args.max_gb)
        return status
    selected = DATASETS if args.dataset == "all" else (args.dataset,)
    shown_years = daily_years if selected == ("chirps_daily",) else years

    try:
        require_capacity(0, [RAW.parent], force=args.force)
    except BudgetExceededError as error:
        print(f"✘ {error}", file=sys.stderr)
        return 1

    print(f"▶ Descargando {', '.join(selected)} · {min(shown_years)}-{max(shown_years)} · región {region.id} · bbox {bbox} · {args.workers} workers")
    produced: list[Path] = []
    manifest_datasets: list[str] = []

    if "chirps" in selected:
        print("▶ CHIRPS v2.0 mensual")
        path = chirps_module.download_chirps_monthly(
            years,
            bbox,
            chirps_output(region.id, years, args.out),
            args.workers,
            months=months,
            force=args.force,
        )
        if geometry is not None:
            path = clip_netcdf_to_aoi(path, region.aoi(), force=args.force)
        produced.append(path)
        manifest_datasets.append("chirps")

    if "chirps_daily" in selected:
        print(f"▶ CHIRPS v2.0 diario ({min(daily_years)}-{max(daily_years)})")
        path = chirps_module.download_chirps_daily(
            daily_years,
            bbox,
            chirps_daily_output(region.id, daily_years, args.out),
            args.workers,
            months=months,
            force=args.force,
        )
        if geometry is not None:
            path = clip_netcdf_to_aoi(path, region.aoi(), force=args.force)
        produced.append(path)
        manifest_datasets.append("chirps_daily")

    if "enso" in selected:
        print("▶ Indices ENSO (NOAA PSL)")
        directory = Path(args.out) if args.out else RAW / "enso"
        produced.extend(enso_module.download_enso(directory, force=args.force))

    if "dem" in selected:
        print("▶ Copernicus DEM GLO-30")
        path = dem_module.download_dem(
            bbox,
            Path(args.out) if args.out else RAW / "dem" / f"{region.id}_dem_glo30.tif",
            args.workers,
            force=args.force,
        )
        if geometry is not None:
            path = clip_dataset_to_aoi(path, region.aoi())
        produced.append(path)
        manifest_datasets.append("dem")

    if "gsw" in selected:
        print("▶ JRC Global Surface Water v1.3")
        gsw_paths = gsw_module.download_jrc_gsw(
            bbox,
            gsw_module.GSW_PRODUCTS,
            Path(args.out) if args.out else RAW / "jrc_gsw",
            args.workers,
            force=args.force,
        )
        for product, path in zip(gsw_module.GSW_PRODUCTS, gsw_paths):
            if geometry is not None:
                path = clip_dataset_to_aoi(path, region.aoi())
            produced.append(path)
            manifest_datasets.append(f"jrc_gsw_{product}")

    if args.bbox is None and manifest_datasets:
        annotate_manifest_region(region, manifest_datasets)

    print("")
    print("Resumen:")
    for path in produced:
        size = path.stat().st_size if path.exists() else 0
        print(f"  {path}  ({size / 1e6:.1f} MB)")
    print(f"  {RAW / 'manifest.json'}")
    _evict_cache(args.max_gb)
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
