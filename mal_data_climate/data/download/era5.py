"""ERA5 (Copernicus CDS) — requiere credenciales, asi que falla de forma ruidosa.

No hay token de CDS en esta maquina, y anadadir `cdsapi` al proyecto no
compensa mientras no se use. La funcion esta implementada y comprueba las
credenciales ANTES de tocar la red: si falta ~/.cdsapirc lanza un
EnvironmentError con los pasos exactos para configurarlo.

Para usarla:

    1. Registrarse en https://cds.climate.copernicus.eu/
    2. Copiar el token de la API a ~/.cdsapirc::

           url: https://cds.climate.copernicus.eu/api/retrieve-eu-v1
           key: <tu-token>

    3. Instalar el cliente:  uv add cdsapi
    4. Llamar a download_era5(years, bbox, out_path)
"""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

from mal_data_climate.data.download.base import BBox

ERA5_LICENSE = "Copernicus licence (ERA5) — free, full and open"
ERA5_ATTRIBUTION = "Copernicus Climate Change Service (C3S) / ECMWF — ERA5"

#: Donde el cliente de CDS busca la configuracion.
CDS_CONFIG = Path.home() / ".cdsapirc"

_MISSING_CONFIG = (
    "ERA5 necesita credenciales del Copernicus CDS y no las encuentra.\n"
    "  1. Registrate en https://cds.climate.copernicus.eu/\n"
    "  2. Copia el token de la API en {config}:\n"
    "         url: https://cds.climate.copernicus.eu/api/retrieve-eu-v1\n"
    "         key: <tu-token>\n"
    "  3. Instala el cliente:  uv add cdsapi\n"
    "  4. Reintenta:  python -m mal_data_climate.data.download --dataset chirps"
)


def download_era5(years: Sequence[int], bbox: BBox, out_path: Path | str) -> Path:
    """Descarga ERA5 del AOI a un NetCDF (meteo por hora, nivel de superficie).

    Falla con EnvironmentError si no hay ~/.cdsapirc o si el cliente
    `cdsapi` no esta instalado.
    """
    config = CDS_CONFIG
    if not config.exists():
        raise EnvironmentError(_MISSING_CONFIG.format(config=config))

    try:
        import cdsapi
    except ImportError as error:
        raise EnvironmentError(f"El cliente de CDS no esta instalado.\n  Instálalo con:  uv add cdsapi\n  (error original: {error})") from error

    destination = Path(out_path)
    destination.parent.mkdir(parents=True, exist_ok=True)

    client = cdsapi.Client()
    result = client.retrieve(
        "reanalysis-era5-single-levels",
        {
            "product_type": "reanalysis",
            "variable": ["total_precipitation", "temperature_2m"],
            "year": [str(int(year)) for year in years],
            "month": [f"{month:02d}" for month in range(1, 13)],
            "day": [f"{day:02d}" for day in range(1, 32)],
            "time": "00:00",
            "format": "netcdf",
            "area": [bbox[1], bbox[0], bbox[3], bbox[2]],  # N, W, E, S
        },
    )
    result.download(str(destination))
    return destination
