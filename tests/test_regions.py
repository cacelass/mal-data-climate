"""Tests del catalogo de regiones (GLOBAL-001).

Todo es offline: ni red ni datos reales. El DEM y el NetCDF que se recortan
son sinteticos, y el catalogo es el del repo.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
import rasterio
import xarray as xr
from rasterio.transform import from_origin

from mal_data_climate.data import regions as regions_module
from mal_data_climate.data.download import base
from mal_data_climate.data.download.base import (
    AOI_GHANA,
    GRID_CHIRPS,
    annotate_manifest_region,
    clip_dataset_to_aoi,
    clip_netcdf_to_aoi,
    write_manifest_entry,
)
from mal_data_climate.data.download.cli import (
    chirps_daily_output,
    chirps_output,
    main,
    resolve_area,
)
from mal_data_climate.data.regions import (
    CATALOG_PATH,
    AOI,
    catalog_version,
    get_region,
    geometry_bbox,
    list_regions,
    load_catalog,
)


# ─────────────────────────────────────────────────────────────────────────────
#  Catalogo versionado, listable y consultable
# ─────────────────────────────────────────────────────────────────────────────
def test_el_catalogo_esta_en_el_repo_y_versionado():
    assert CATALOG_PATH.exists(), f"el catalogo no esta en el repo: {CATALOG_PATH}"
    payload = load_catalog()
    assert payload["catalog_version"] >= 1
    assert payload["updated"]
    assert catalog_version() == payload["catalog_version"]
    assert CATALOG_PATH.name == f"regions.v{payload['catalog_version']}.json"


def test_el_catalogo_tiene_pais_y_distrito():
    regions = list_regions()
    levels = {region.level for region in regions}
    assert "country" in levels
    assert "district" in levels
    ids = [region.id for region in regions]
    assert len(ids) == len(set(ids))


def test_toda_region_tiene_bbox_coherente_y_rejilla():
    for region in list_regions():
        west, south, east, north = region.bbox
        assert west < east, f"{region.id}: bbox incoherente en lon"
        assert south < north, f"{region.id}: bbox incoherente en lat"
        assert region.grid_resolution > 0


def test_la_geometria_de_un_distrito_esta_marcada_como_simplificada():
    district = get_region("gh-kumasi")
    assert district.geometry is not None
    assert district.geometry["type"] == "Polygon"
    assert district.geometry_note
    assert "no oficial" in district.geometry_note.lower()


def test_el_bbox_de_un_distrito_es_la_caja_de_su_geometria():
    district = get_region("gh-kumasi")
    assert district.geometry is not None
    assert district.bbox == geometry_bbox(district.geometry)
    entry = next(item for item in load_catalog()["regions"] if item["id"] == "gh-kumasi")
    assert [float(value) for value in entry["bbox"]] == list(district.bbox)


def test_una_region_inexistente_dice_los_ids_que_hay():
    with pytest.raises(KeyError) as error:
        get_region("no-existe")
    assert "ghana" in str(error.value)


def test_el_catalogo_se_puede_listar_desde_la_cli(capsys):
    assert main(["--list-regions"]) == 0
    salida = capsys.readouterr().out
    assert "ghana" in salida
    assert "gh-kumasi" in salida
    assert "district" in salida
    assert "polígono" in salida
    assert "no oficial" in salida


# ─────────────────────────────────────────────────────────────────────────────
#  Ninguna region hardcodeada: todo se construye desde el catalogo
# ─────────────────────────────────────────────────────────────────────────────
def test_el_codigo_no_dibuja_ninguna_region():
    fuente = Path(base.__file__).read_text(encoding="utf-8")
    assert "-3.5" not in fuente, "el bbox de Ghana sigue escrito a mano en base.py"
    assert "AOI(" not in fuente, "base.py construye un AOI a mano"
    assert "Grid(" not in fuente, "base.py construye un Grid a mano"


def test_aoi_y_rejilla_vienen_del_catalogo():
    ghana = get_region("ghana")
    assert AOI_GHANA.bbox == ghana.bbox
    assert AOI_GHANA.slug == ghana.id
    assert GRID_CHIRPS.resolution == ghana.grid_resolution
    assert GRID_CHIRPS.bbox == ghana.bbox


def test_el_catalogo_manda_sobre_el_codigo(tmp_path):
    """Con otro catalogo, el mismo codigo construye otra region."""
    catalogo = {
        "catalog_version": 7,
        "updated": "2026-10-22",
        "regions": [
            {
                "id": "x",
                "name": "X",
                "level": "country",
                "country": "XX",
                "bbox": [0.0, 0.0, 1.0, 1.0],
                "grid_resolution": 0.25,
                "geometry": None,
            }
        ],
    }
    ruta = tmp_path / "regions.v7.json"
    ruta.write_text(json.dumps(catalogo), encoding="utf-8")

    region = get_region("x", path=ruta)
    assert region.catalog_version == 7
    assert region.aoi().bbox == (0.0, 0.0, 1.0, 1.0)
    assert region.grid().n_rows == 4
    assert region.grid().n_cols == 4


# ─────────────────────────────────────────────────────────────────────────────
#  Geometria: el poligono manda sobre la caja
# ─────────────────────────────────────────────────────────────────────────────
def test_el_aoi_con_poligono_toma_el_bbox_de_la_geometria():
    poligono = {
        "type": "Polygon",
        "coordinates": [[[0.0, 0.0], [0.0, 1.0], [1.0, 1.0], [1.0, 0.0], [0.0, 0.0]]],
    }
    aoi = AOI(slug="x", bbox=(-9.0, -9.0, 9.0, 9.0), geometry=poligono)
    assert aoi.bbox == (0.0, 0.0, 1.0, 1.0)


def test_el_aoi_sin_geometria_conserva_su_bbox():
    aoi = AOI(slug="x", bbox=(-3.5, 4.5, 1.5, 11.5))
    assert aoi.bbox == (-3.5, 4.5, 1.5, 11.5)
    assert aoi.geometry is None


# ─────────────────────────────────────────────────────────────────────────────
#  Recorte con geometria
# ─────────────────────────────────────────────────────────────────────────────
def _raster_sintetico(path: Path, bbox: tuple[float, float, float, float], resolution: float = 0.01) -> Path:
    """GeoTIFF en EPSG:4326 que cubre el bbox, con valores distintos en cada pixel."""
    west, south, east, north = bbox
    width = max(1, int(round((east - west) / resolution)))
    height = max(1, int(round((north - south) / resolution)))
    transform = from_origin(west, north, resolution, resolution)
    data = np.arange(width * height, dtype="int16").reshape(height, width)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=width,
        height=height,
        count=1,
        dtype="int16",
        crs="EPSG:4326",
        transform=transform,
        nodata=-32768,
    ) as destino:
        destino.write(data, 1)
    return path


def test_una_region_con_poligono_se_recorta_dejando_nodata_fuera(tmp_path):
    district = get_region("gh-kumasi")
    origen = _raster_sintetico(tmp_path / "dem.tif", district.bbox)
    salida = clip_dataset_to_aoi(origen, district.aoi(), tmp_path / "recortado.tif")

    with rasterio.open(salida) as source:
        datos = source.read(1)
        assert source.crs.to_string() == "EPSG:4326"
        assert (datos == -32768).any(), "fuera del poligono deberia quedar nodata"
        assert (datos != -32768).any(), "dentro del poligono deberia quedar dato"


def test_el_netcdf_se_recorta_con_la_geometria(tmp_path):
    district = get_region("gh-kumasi")
    west, south, east, north = district.bbox
    lat = np.linspace(south, north, 12)
    lon = np.linspace(west, east, 12)
    dataset = xr.Dataset(
        {"precipitation": (("time", "lat", "lon"), np.ones((1, lat.size, lon.size)))},
        coords={"time": [0], "lat": lat, "lon": lon},
    )
    origen = tmp_path / "chirps.nc"
    dataset.to_netcdf(origen)
    dataset.close()

    salida = clip_netcdf_to_aoi(origen, district.aoi(), tmp_path / "recortado.nc")
    with xr.open_dataset(salida) as abierto:
        valores = abierto["precipitation"].values

    assert np.isnan(valores).any(), "fuera del poligono deberia quedar NaN"
    assert np.isfinite(valores).any(), "dentro del poligono deberia quedar dato"


# ─────────────────────────────────────────────────────────────────────────────
#  Manifest: la region (id, version, geometria) queda registrada
# ─────────────────────────────────────────────────────────────────────────────
def test_el_manifest_registra_la_geometria_de_la_region(tmp_path):
    district = get_region("gh-kumasi")
    manifest = tmp_path / "manifest.json"
    write_manifest_entry(
        "dem",
        source_url="fake://dem",
        bbox=list(district.bbox),
        path=manifest,
        region=district,
    )
    entrada = json.loads(manifest.read_text(encoding="utf-8"))["dem"]
    assert entrada["region_id"] == "gh-kumasi"
    assert entrada["catalog_version"] == catalog_version()
    assert entrada["geometry"] == district.geometry


def test_anotar_el_manifest_añade_la_region_a_una_entrada_existente(tmp_path):
    manifest = tmp_path / "manifest.json"
    write_manifest_entry("dem", source_url="fake://dem", path=manifest)
    district = get_region("gh-kumasi")

    annotate_manifest_region(district, ["dem"], path=manifest)
    entrada = json.loads(manifest.read_text(encoding="utf-8"))["dem"]
    assert entrada["region_id"] == "gh-kumasi"
    assert entrada["catalog_version"] == district.catalog_version
    assert entrada["geometry"] == district.geometry


# ─────────────────────────────────────────────────────────────────────────────
#  CLI: precedencia, recorte y manifest
# ─────────────────────────────────────────────────────────────────────────────
def test_sin_region_se_usa_ghana():
    region, bbox, geometry = resolve_area(None, None)
    assert region.id == "ghana"
    assert bbox == (-3.5, 4.5, 1.5, 11.5)
    assert geometry is None


def test_la_region_manda_cuando_no_hay_bbox():
    district = get_region("gh-kumasi")
    region, bbox, geometry = resolve_area("gh-kumasi", None)
    assert region.id == "gh-kumasi"
    assert bbox == district.bbox
    assert geometry == district.geometry


def test_el_bbox_explicito_manda_sobre_la_region():
    region, bbox, geometry = resolve_area("gh-kumasi", "-1.0,6.0,0.0,7.0")
    assert region.id == "gh-kumasi"
    assert bbox == (-1.0, 6.0, 0.0, 7.0)
    assert geometry is None, "con bbox explicito no se aplica el poligono de la region"


def test_una_region_inexistente_falla_diciendo_los_ids(capsys):
    with pytest.raises(SystemExit):
        main(["--dataset", "dem", "--region", "no-existe"])
    assert "ghana" in capsys.readouterr().err


def _fake_download_dem(
    bbox: tuple[float, float, float, float],
    out_path: Path,
    workers: int = 1,
    force: bool = False,
) -> Path:
    """Sustituto de dem.download_dem: escribe un GeoTIFF sintetico y su manifest."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    _raster_sintetico(out_path, bbox)
    write_manifest_entry(
        "dem",
        source_url="fake://dem",
        bbox=list(bbox),
        crs="EPSG:4326",
        files=[out_path],
    )
    return out_path


def test_la_cli_recorta_la_region_y_anota_el_manifest(tmp_path, monkeypatch):
    from mal_data_climate.data.download import dem as dem_module

    monkeypatch.setattr(dem_module, "download_dem", _fake_download_dem)
    salida = tmp_path / "dem.tif"

    assert main(["--materialize", "--dataset", "dem", "--region", "gh-kumasi", "--out", str(salida)]) == 0

    with rasterio.open(salida) as source:
        datos = source.read(1)
    assert (datos == -32768).any(), "la CLI deberia recortar por el poligono de la region"

    manifest = json.loads(base.manifest_path().read_text(encoding="utf-8"))
    assert manifest["dem"]["region_id"] == "gh-kumasi"
    assert manifest["dem"]["catalog_version"] == catalog_version()
    assert manifest["dem"]["geometry"] == get_region("gh-kumasi").geometry


# ─────────────────────────────────────────────────────────────────────────────
#  Sin regresion: Ghana sigue igual que antes del cambio
# ─────────────────────────────────────────────────────────────────────────────
def test_ghana_no_cambia_bbox_ni_rejilla():
    assert AOI_GHANA.bbox == (-3.5, 4.5, 1.5, 11.5)
    assert AOI_GHANA.crs == "EPSG:4326"
    assert AOI_GHANA.as_list() == [-3.5, 4.5, 1.5, 11.5]
    assert GRID_CHIRPS.resolution == 0.05
    assert GRID_CHIRPS.n_rows == 140
    assert GRID_CHIRPS.n_cols == 100
    assert GRID_CHIRPS.bbox == AOI_GHANA.bbox


def test_las_coordenadas_de_la_rejilla_no_cambian():
    lat = GRID_CHIRPS.lat
    lon = GRID_CHIRPS.lon
    assert lat[0] == pytest.approx(11.475)
    assert lat[-1] == pytest.approx(4.525)
    assert lon[0] == pytest.approx(-3.475)
    assert lon[-1] == pytest.approx(1.475)


def test_los_ficheros_de_ghana_siguen_llevando_su_prefijo():
    assert chirps_output("ghana", (1981, 2024), None) == Path("data/raw/chirps/ghana_chirps_monthly_1981_2024.nc")
    assert chirps_daily_output("ghana", (2023, 2024), None) == Path("data/raw/chirps/ghana_chirps_daily_2023_2024.nc")


def test_el_paquete_sigue_exportando_el_aoi_y_la_rejilla():
    from mal_data_climate.data import download

    assert download.AOI_GHANA.bbox == (-3.5, 4.5, 1.5, 11.5)
    assert download.GRID_CHIRPS.n_rows == 140
    assert download.AOI is regions_module.AOI
    assert download.Grid is regions_module.Grid
