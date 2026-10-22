"""Descarga de los datasets crudos del pipeline (AOI Ghana).

    from mal_data_climate.data.download import download_chirps_monthly, AOI_GHANA

Los datasets:

- CHIRPS v2.0 (precipitacion: mensual acumulada en mm, diaria en mm/dia) — sin auth, COG global.
- Copernicus DEM GLO-30 (elevacion) — sin auth, COG con firma SAS.
- JRC Global Surface Water v1.3 (agua superficial) — sin auth, COG con firma SAS.
- ONI / Nino 3.4 (indices ENSO) — sin auth, texto plano.
- ERA5 (meteo de reanálisis) — con credenciales del CDS.
"""

from __future__ import annotations

from mal_data_climate.data.download.base import (
    AOI,
    AOI_GHANA,
    BBox,
    DEFAULT_WORKERS,
    GRID_CHIRPS,
    Grid,
    download_file,
    file_record,
    manifest_path,
    pc_sign,
    raster_to_grid,
    retry_call,
    sha256_file,
    sign_all,
    stac_items,
    utc_now,
    write_manifest_entry,
    write_mosaic,
)
from mal_data_climate.data.download.chirps import (
    CHIRPS_DAILY_UNITS,
    CHIRPS_DAILY_URL,
    CHIRPS_LICENSE,
    CHIRPS_MONTHLY_UNITS,
    CHIRPS_MONTHLY_URL,
    CHIRPS_NODATA,
    MonthCache,
    chirps_cell_table,
    chirps_daily_url,
    chirps_monthly_mm_per_day,
    chirps_monthly_url,
    chirps_regional_series,
    default_cache_dir,
    download_chirps_daily,
    download_chirps_monthly,
    read_chirps_monthly,
)
from mal_data_climate.data.download.dem import dem_to_grid, download_dem
from mal_data_climate.data.download.enso import (
    download_enso,
    download_nina34,
    download_oni,
    nina34_anomaly,
    parse_series_text,
    read_nina34,
    read_oni,
)
from mal_data_climate.data.download.era5 import download_era5
from mal_data_climate.data.download.jrc_gsw import GSW_PRODUCTS, download_jrc_gsw, gsw_to_grid

__all__ = [
    "AOI",
    "AOI_GHANA",
    "BBox",
    "CHIRPS_DAILY_UNITS",
    "CHIRPS_DAILY_URL",
    "CHIRPS_LICENSE",
    "CHIRPS_MONTHLY_UNITS",
    "CHIRPS_MONTHLY_URL",
    "CHIRPS_NODATA",
    "DEFAULT_WORKERS",
    "GRID_CHIRPS",
    "GSW_PRODUCTS",
    "Grid",
    "MonthCache",
    "chirps_cell_table",
    "chirps_daily_url",
    "chirps_monthly_mm_per_day",
    "chirps_monthly_url",
    "chirps_regional_series",
    "default_cache_dir",
    "dem_to_grid",
    "download_chirps_daily",
    "download_chirps_monthly",
    "download_dem",
    "download_enso",
    "download_era5",
    "download_file",
    "download_jrc_gsw",
    "download_nina34",
    "download_oni",
    "file_record",
    "gsw_to_grid",
    "manifest_path",
    "nina34_anomaly",
    "parse_series_text",
    "pc_sign",
    "raster_to_grid",
    "read_chirps_monthly",
    "read_nina34",
    "read_oni",
    "retry_call",
    "sha256_file",
    "sign_all",
    "stac_items",
    "utc_now",
    "write_manifest_entry",
    "write_mosaic",
]
