"""CLI de descarga: ``python -m mal_data_climate.data.download``.

    python -m mal_data_climate.data.download --list
    python -m mal_data_climate.data.download --dataset chirps --years 1981-2024
    python -m mal_data_climate.data.download --dataset all --workers 4

Lo que se descarga, y donde:

    chirps  data/raw/chirps/ghana_chirps_monthly_1981_2024.nc   (NetCDF, mm/mes)
    chirps_daily  data/raw/chirps/ghana_chirps_daily_2023_2024.nc (NetCDF, mm/dia)
    enso    data/raw/enso/oni.csv, data/raw/enso/nina34.csv     (CSV)
    dem     data/raw/dem/ghana_dem_glo30.tif                    (GeoTIFF int16)
    gsw     data/raw/jrc_gsw/ghana_gsw_<product>.tif            (GeoTIFF uint8)
    todos   data/raw/manifest.json                              (trazabilidad)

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
from typing import Sequence

from mal_data_climate.data.download import chirps as chirps_module
from mal_data_climate.data.download import dem as dem_module
from mal_data_climate.data.download import enso as enso_module
from mal_data_climate.data.download import jrc_gsw as gsw_module
from mal_data_climate.data.download.base import (
    AOI_GHANA,
    DEFAULT_WORKERS,
)

DATASETS = ("chirps", "enso", "dem", "gsw")

#: El diario de CHIRPS son ~16 000 ficheros COG: no viene en "all" (que baja el
#: mensual) y usa otro rango de anos por defecto.
DEFAULT_DAILY_YEARS = (2023, 2024)

DEFAULT_YEARS = (1981, 2024)
DEFAULT_MONTHS = tuple(range(1, 13))

#: Texto de --years por defecto: si el usuario no lo cambia, el diario usa sus
#: propios anos.
DEFAULT_YEARS_SPAN = f"{DEFAULT_YEARS[0]}-{DEFAULT_YEARS[1]}"

RAW = Path("data/raw")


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
    parser.add_argument("--bbox", default=None, help="oeste,sur,este,norte (por defecto: el AOI de Ghana)")
    parser.add_argument("--out", default=None, help="ruta de salida: fichero en chirps/dem, directorio en enso/gsw")
    parser.add_argument("--workers", type=int, default=DEFAULT_WORKERS, help=f"conexiones en paralelo (por defecto: {DEFAULT_WORKERS})")
    parser.add_argument(
        "--force",
        action="store_true",
        help="re-descargar aunque el fichero ya exista (invalida tambien el cache de CHIRPS)",
    )
    parser.add_argument("--list", action="store_true", help="listar los datasets disponibles y salir")
    return parser


def chirps_output(years: Sequence[int], out: str | None) -> Path:
    if out:
        return Path(out)
    span = f"{min(years)}_{max(years)}" if len(years) > 1 else str(min(years))
    return RAW / "chirps" / f"ghana_chirps_monthly_{span}.nc"


def chirps_daily_output(years: Sequence[int], out: str | None) -> Path:
    if out:
        return Path(out)
    span = f"{min(years)}_{max(years)}" if len(years) > 1 else str(min(years))
    return RAW / "chirps" / f"ghana_chirps_daily_{span}.nc"


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.list:
        print("Datasets disponibles:")
        print(f"  chirps  {chirps_output(DEFAULT_YEARS, None)}   NetCDF (time, lat, lon), mm/mes (acumulacion)")
        print(f"  chirps_daily  {chirps_daily_output(DEFAULT_DAILY_YEARS, None)}   NetCDF (time, lat, lon), mm/dia (no entra en 'all': son ~16.000 ficheros)")
        print(f"  enso    {RAW / 'enso' / 'oni.csv'}, {RAW / 'enso' / 'nina34.csv'}   CSV")
        print(f"  dem     {RAW / 'dem' / 'ghana_dem_glo30.tif'}   GeoTIFF int16, 30 m")
        print(f"  gsw     {RAW / 'jrc_gsw' / 'ghana_gsw_<producto>.tif'}   GeoTIFF uint8, 30 m")
        print(f"  manifest {RAW / 'manifest.json'}")
        return 0

    years = parse_years(args.years)
    daily_years = DEFAULT_DAILY_YEARS if args.years == DEFAULT_YEARS_SPAN else years
    months = parse_months(args.months)
    bbox = parse_bbox(args.bbox) if args.bbox else AOI_GHANA.bbox
    selected = DATASETS if args.dataset == "all" else (args.dataset,)
    shown_years = daily_years if selected == ("chirps_daily",) else years

    print(f"▶ Descargando {', '.join(selected)} · {min(shown_years)}-{max(shown_years)} · bbox {bbox} · {args.workers} workers")
    produced: list[Path] = []

    if "chirps" in selected:
        print("▶ CHIRPS v2.0 mensual")
        path = chirps_module.download_chirps_monthly(
            years,
            bbox,
            chirps_output(years, args.out),
            args.workers,
            months=months,
            force=args.force,
        )
        produced.append(path)

    if "chirps_daily" in selected:
        print(f"▶ CHIRPS v2.0 diario ({min(daily_years)}-{max(daily_years)})")
        path = chirps_module.download_chirps_daily(
            daily_years,
            bbox,
            chirps_daily_output(daily_years, args.out),
            args.workers,
            months=months,
            force=args.force,
        )
        produced.append(path)

    if "enso" in selected:
        print("▶ Indices ENSO (NOAA PSL)")
        directory = Path(args.out) if args.out else RAW / "enso"
        produced.extend(enso_module.download_enso(directory, force=args.force))

    if "dem" in selected:
        print("▶ Copernicus DEM GLO-30")
        path = dem_module.download_dem(
            bbox,
            Path(args.out) if args.out else RAW / "dem" / "ghana_dem_glo30.tif",
            args.workers,
            force=args.force,
        )
        produced.append(path)

    if "gsw" in selected:
        print("▶ JRC Global Surface Water v1.3")
        paths = gsw_module.download_jrc_gsw(
            bbox,
            gsw_module.GSW_PRODUCTS,
            Path(args.out) if args.out else RAW / "jrc_gsw",
            args.workers,
            force=args.force,
        )
        produced.extend(paths)

    print("")
    print("Resumen:")
    for path in produced:
        size = path.stat().st_size if path.exists() else 0
        print(f"  {path}  ({size / 1e6:.1f} MB)")
    print(f"  {RAW / 'manifest.json'}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
