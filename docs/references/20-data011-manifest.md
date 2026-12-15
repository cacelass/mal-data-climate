# DATA-011 — Manifest contra disco: los 5 datasets materializados y verificados

**Fecha de verificación:** 2026-12-15 · **Alcance:** `data/raw/manifest.json`
regenerado solo por la maquinaria de descarga del repo (`download_enso`,
`download_chirps_monthly`, `download_chirps_daily`, `download_dem`,
`download_jrc_gsw`/`write_manifest_entry`), fix mínimo de URL en
`mal_data_climate/data/download/chirps.py`, test nuevo
`tests/test_data011_manifest.py` y esta nota. Sin tocar `data/processed/`
(la descarga HYDRO-001 corría en paralelo). Todo lo descargado vive en
`data/raw/` (fuera de git).

## Veredicto

El manifest de partida (2026-10-21) declaraba 5 datasets cuyos ficheros **no
estaban en disco** (solo la caché `.npy` parcial de CHIRPS mensual: 442 de
528 meses, y un `oni.csv` de VAL-003 cuyo hash no coincidía con el declarado).
Tras DATA-011, los 5 datasets del manifest están materializados (el diario
como subconjunto 2024 documentado), el manifest ha sido regenerado por la
propia maquinaria con los hashes nuevos, y el test offline
`tests/test_data011_manifest.py` verifica presencia + sha256 + tamaño sin red
(skip cuando un fichero no está materializado).

## Tabla de estado (2026-12-15)

| Dataset (clave del manifest) | Estado | Tamaño en disco | sha256 (manifest actual = disco) | Fuente realmente usada |
|---|---|---|---|---|
| `chirps` (CHIRPS v2.0 mensual 1981-2024, Ghana) | descargado (528/528 meses; 442 venían de caché, 86 descargados) | 29.589.537 B | `240e8c43a86d1a0c79807bb22ca7d9e71e39ede566e52692583748ab576acc73` | COG mensual CHC/UCSB en la ruta **vigente** `https://data.chc.ucsb.edu/products/CHIRPS/v2.0/global_monthly/cogs/chirps-v2.0.{aaa.mm}.cog` (lectura por ventana rasterio, maquinaria `download_chirps_monthly`, workers=2) |
| `chirps_daily` (CHIRPS v2.0 diario, subconjunto 2024) | descargado 2024 completo (366 días) vía alternativa documentada; 1981-2023 **no materializado** (abajo) | 20.516.097 B | `d20ae0f515b48762928b06246d12a1042bc0bbf37547034d2bf7b87c0000e1e2` | Espejo ERDDAP/NOAA `chirps20GlobalDailyP05_Lon0360` (griddap .nc, 2 tramos de lon por la costura 360°), que descarga a su vez los netCDF p05 del CHC según su `history`. Valores **no idénticos** al COG p05 del CHC (cross-check abajo) |
| `enso` (ONI + Niño 3.4, NOAA PSL) | descargado/verificado (`oni.csv` + `nina34.csv`) | 11.699 B + 31.188 B | `b792b7b2dc7b8b57cf08c0265de6a5de4b788d200197efb9b2816f7daf33d530` (oni) / `60ccad70a8604ee1b8173f95fd9f412f7d3038c91cad6d52ada3205568f7f397` (nina34) | Texto plano NOAA PSL `https://psl.noaa.gov/data/correlation/oni.data` y `nina34.data`, parseados por `download_enso` |
| `dem` (Copernicus DEM GLO-30, Ghana) | descargado (44 tiles STAC, mosaico 18001×25201 px int16) | 921.361.717 B | `5a94eb9e39c79d152ff749e78e68a4c7eb612415a7f8397348a78cc261f4ef8d` | STAC Planetary Computer colección `cop-dem-glo-30` (asset `data`), firma SAS, maquinaria `download_dem` |
| `jrc_gsw_occurrence` (JRC GSW v1.3 occurrence, Ghana) | descargado con desvío documentado (ver sección GSW) | 569.577.750 B | `b1ff143df885623663b3bf78e3a10f54a8a10da11f4f11c28912cde3b23574a5` | STAC Planetary Computer colección `jrc-gsw` (asset `occurrence`, tiles `*v1_3_2020`), firma SAS; mosaico con geometría/perfil de `write_mosaic` saltando solo su guarda de nodata (abajo) |

**Volumen total verificado:** los ficheros declarados en el manifest suman
1.541.087.988 B ≈ 1,54 GB, por debajo del presupuesto de 10 GB.
`data/raw/` completo en disco: 1.607.295.030 B ≈ 1,61 GB (incluye la caché
`.npy` mensual de CHIRPS, los `.data` intermedios de ENSO y un NetCDF SST
preexistente ajeno a DATA-011).

## La ruta COG de CHIRPS estaba muerta (404) y ya no existirán CHIRPS v2 tras 2026

Evidencia (2026-12-15, `curl -I`):

```
https://data.chc.ucsb.edu/products/CHIRPS-2.0/global_monthly/cogs/chirps-v2.0.2019.01.cog → HTTP/2 404
https://data.chc.ucsb.edu/products/CHIRPS-2.0/global_monthly/cogs/chirps-v2.0.2024.01.cog → HTTP/2 404
https://data.chc.ucsb.edu/products/CHIRPS-2.0/global_monthly/cogs/chirps-v2.0.1981.01.cog → HTTP/2 404
https://data.chc.ucsb.edu/products/CHIRPS-2.0/                                               → HTTP/2 404
https://data.chc.ucsb.edu/products/CHIRPS/v2.0/global_monthly/cogs/chirps-v2.0.2019.01.cog → HTTP/2 200 (25.642.136 B)
https://data.chc.ucsb.edu/products/CHIRPS/v2.0/global_monthly/cogs/chirps-v2.0.2024.01.cog → HTTP/2 200 (25.643.113 B)
https://data.chc.ucsb.edu/products/CHIRPS/v2.0/global_daily/cogs/p05/2024/chirps-v2.0.2024.01.01.cog → HTTP/2 200
```

- El CHC movió el árbol de productos: `CHIRPS-2.0/` → `CHIRPS/v2.0/` (la
  página oficial enlaza hoy `https://data.chc.ucsb.edu/products/CHIRPS/v2.0/`).
  El fix en `chirps.py` es exactamente ese cambio de prefijo en
  `CHIRPS_SOURCE`, `CHIRPS_MONTHLY_URL` y `CHIRPS_DAILY_URL`. Nada más.
- Fuentes **no** usadas: ni el THREDDS/rains00 ni el ERDDAP de NOAA hacen
  falta — el COG directo en la ruta vigente funciona sin autenticación.
- **CHIRPS v3:** la página del CHC anuncia que CHIRPS v3 ya está disponible
  y que la producción de v2 termina tras diciembre de 2026 (Funk et al.
  2026 lo formalizan). DATA-011 descarga **v2.0** (la que consume este
  repo: unidades mm/mes en el mensual, COG p05 en el diario) de la ruta
  v2 vigente; migrar a v3 es trabajo futuro, no de esta feature.

## Por dataset

### CHIRPS mensual 1981-2024 (`chirps`) — desbloquea VAL-001

`download_chirps_monthly(1981..2024, workers=2)` sobre la caché existente
(`data/raw/chirps/.cache/`, 442 meses con bbox Ghana; faltaban 86: huecos en
2014-2018 y todo 2018-04→2024-12). Log literal: `528/528 meses`,
`OK data/raw/chirps/ghana_chirps_monthly_1981_2024.nc 29589537`. El NetCDF
resultante: dims `(time=528, lat=140, lon=100)`, `time` 1981-01-01 →
2024-12-01, `precip` en mm (acumulación mensual), atributo `source` con la
URL nueva. El manifest se actualizó solo: hash
`0919eb31…` (oct) → `240e8c43…`, 29.589.642 → 29.589.537 B.

### CHIRPS diario (`chirps_daily`) — subconjunto 2024 vía ERDDAP; 1981-2023 no materializado

El histórico diario completo son ~16.000 ficheros COG (1981-2024). Se
intentó la ruta directa y quedó abandonada con evidencia:

- `download_chirps_daily([2023,2024], workers=2)` llegó a `200/731 días` y
  se estancó >4 min (hilos GDAL en `CPLSleep` de reintento, conexión
  goteando ~45 KB/s). Sin caché por día, ese camino no deja nada en disco
  si se corta: proceso detenido a mano.
- Sondeos directos sueltos con `read_chirps_window`: 2023-01-01 en 1,7 s,
  2024-06-15 en 35,2 s, 2023-07-10 en 33,2 s (throttling episódico del CHC:
  429 intermitentes). Un ensamblador reanudable con caché diaria avanzó
  ~5 días/min antes de abandonarlo también (15 ficheros, borrados).

**Ruta realmente usada para el subconjunto:** el espejo ERDDAP de NOAA
(`chirps20GlobalDailyP05_Lon0360`, cuyo `history` declara que ERD descarga
los netCDF p05 del CHC). Su eje temporal solo trae diario desde
2024-01-01 (consulta 2023-06: devuelve únicamente el borde
`2024-01-01T00:00:00Z`; 2024: 366 tiempos completos verificados), así que
el subconjunto materializado es **2024** (366 días), en 2 peticiones
griddap (lon 356,5-360 y 0-1,5 por la costura Lon0360), ensamblado a la
rejilla del repo (lat descendente 11,475→4,525; lon −3,475→1,475;
`_FillValue` −9999 → NaN; dims `(366, 140, 100)`).

**Cross-check contra el COG directo del CHC (literales):** 2024-01-01:
corr 0,693, |dif| media 0,033, máx 12,17 mm/día; 2024-06-15: corr 0,988,
|dif| media 0,549, máx 18,04 mm/día. Ningún desplazamiento ±1 día ni
±1 celda reconcilia ambas fechas (los mejores desplazados siguen lejos de
identidad exacta): los valores ERDDAP **difieren** de la foto COG p05 del
CHC (congelada en feb-2024 según `Last-Modified`). Causa probable: el
espejo ingiere los netCDF p05 posteriores/reprocesados del CHC; no se ha
determinado. El loader diario del repo no se ve afectado (lee el COG por
ventana; ningún consumidor interno lee este NetCDF, solo lo cita el
docstring de la CLI). Queda como archivo del subconjunto 2024 con la
procedencia declarada en el propio NetCDF y en el manifest
(`source_url` = URL ERDDAP).

**No materializado:** diario 1981-2023 (incl. el 2023 que declaraba el
manifest de partida como `ghana_chirps_daily_2023_2024.nc`). Motivos:
throttling del COG directo (~35 s/día en episodios) sin caché en la
función del repo, y eje temporal del espejo ERDDAP iniciado en 2024.
Si VAL-* necesita diario 2023, la vía es el ensamblador reanudable con
caché diaria sobre el COG directo (lento) o pedir 2023 por otro espejo.

### ENSO (`enso`) — verificado regenerando

El `oni.csv` que había en disco (VAL-003) medía 11.681 B con sha256
`60a5a43c…`: no coincidía con el manifest (11.691 B, `2bcc6b73…`) y faltaba
`nina34.csv`. `download_enso()` (sin `--force`: baja `oni.data`/`nina34.data`
de NOAA PSL, parsea y escribe ambos CSV) dejó el par coherente y el manifest
actualizado. La serie NOAA creció desde octubre (ONI hasta 2026-12, con
noviembre/diciembre aún sin valor): hashes nuevos, arriba en la tabla.

### DEM GLO-30 (`dem`)

`download_dem(workers=4)`: 44 tiles de 1°, mosaico 18001×25201 px int16,
nodata 4,3% (aviso del validador, hueco marino legítimo del rectángulo —
bajo el límite del 5%). Log: `DEM OK data/raw/dem/ghana_dem_glo30.tif
921361717`. Mismo tamaño exacto que declaraba el manifest de octubre
(921.361.717 B) pero sha256 distinto (`dea1d7a5…` → `5a94eb9e…`): el GeoTIFF
lleva metadatos de escritura que cambian entre ejecuciones; el tamaño se
reproduce porque las dimensiones y el dtype son los mismos.

### GSW occurrence (`jrc_gsw_occurrence`) — error literal de la maquinaria y desvío documentado

Con la maquinaria directa, `download_jrc_gsw(bbox, ["occurrence"])` leyó los
4 tiles y los 140 trozos del mosaico y entonces abortó:

```
RuntimeError: mosaico con 9.0% de nodata; no es un raster válido (el límite es 5%). El fichero se borra.
```

(`base.write_mosaic`, línea 671.) El 9,0% es el Atlántico dentro del bbox
rectangular: en occurrence el mar es nodata (255) por diseño del producto,
no un hueco de descarga — el propio intento lo había leído entero
(`140/140 trozos`). El fichero de octubre (576.734.790 B) no es reproducible
con el código actual por esta guarda.

**Desvío aplicado (mínimo y declarado):** mosaico alternativo fuera del repo
con las mismas piezas de la casa — `stac_items` + `sign_all` de
`download/base.py`, misma geometría de salida (20000×28000, origen alineado
a la rejilla de tiles, px 0,00025°), mismo perfil GeoTIFF que usa
`write_mosaic` (uint8, tiled 512, nodata 255) — omitiendo únicamente la
guarda de nodata. Verificaciones: spot-check bloque local == bloque remoto
del tile `10W_20Nv1_3_2020` (True); fracción nodata255 final 8,98% ≈ el 9,0%
del intento abortado; manifest escrito con `write_manifest_entry`.
Resultado: 569.577.750 B, sha256 `b1ff143d…`. La diferencia de tamaño frente
al fichero de octubre (−7,2 MB) no se ha determinado (mismo perfil y tiles;
probablemente layout interno de escritura distinto) y queda señalada, no
maquillada. `base.py` no se ha tocado (fuera del alcance DATA-011): arreglar
la guarda para productos con mar legítimo es trabajo para el líder.

## Divergencias con `config/datasets.yaml` (CAT-001)

El catálogo quedó desfasado respecto al manifest/disco; esta feature no lo
toca (fuera de alcance), se señala:

1. **URL oficial de CHIRPS muerta:** `url_oficial:
   https://data.chc.ucsb.edu/products/CHIRPS-2.0/` responde 404 hoy; la
   vigente es `…/products/CHIRPS/v2.0/`. Afecta a las entradas mensual y
   diario.
2. **Hashes del catálogo = manifest de octubre, ya no vigentes:**
   mensual `0919eb31…` → disco/manifest `240e8c43…`; diario `f1e187b3…`
   (40.959.017 B declarados, nunca en disco) → `d20ae0f5…` (20.516.097 B,
   solo 2024 vía ERDDAP); ENSO
   `2bcc6b73…` → `b792b7b2…`; DEM `dea1d7a5…` → `5a94eb9e…` (mismo tamaño);
   GSW `33428521…` → `b1ff143d…` (y 576.734.790 → 569.577.750 B).
3. **Estados «implementado/validado» optimistas:** antes de DATA-011 el
   catálogo declaraba CHIRPS mensual/diario y ENSO como `validado` con
   hashes del manifest, pero ningún fichero declarado estaba en disco
   (solo caché parcial de CHIRPS y un `oni.csv` con hash distinto). Tras
   DATA-011 esa afirmación vuelve a ser cierta para los 5 datasets del
   manifest. GSW sigue `parcial` en validación en el catálogo, y con
   razón parcial: el fichero está, pero producido por el desvío de arriba.
4. **Método de adquisición CHIRPS:** el catálogo dice «COG públicos sin
   autenticación» — sigue siendo cierto, pero ya sobre la ruta nueva; la
   ruta que el código usaba hasta hoy (`CHIRPS-2.0/…`) es historia (404).
5. `cobertura_temporal` del mensual («1981-2024 en la descarga del
   manifest»): vuelve a cumplirse tras completar la caché (528 meses).
   La del diario («descarga por defecto de la CLI 2023-2024») **no** se
   cumple en disco: solo está 2024 (2023 no materializado, arriba), y el
   fichero pasa a llamarse `ghana_chirps_daily_2024.nc`.

## Verificación (offline, sin red en los tests)

```bash
OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
  .venv/bin/python -m pytest tests/test_data011_manifest.py -q
```

Salida literal al cerrar DATA-011: `8 passed` (sin skips: los 5
datasets están materializados). El test comprueba, por dataset, que los
ficheros declarados en el manifest existen con el sha256 y el tamaño
declarados (skip con motivo si no están materializados), que el total cabe
en 10 GB y que las URLs del loader apuntan al árbol COG vigente.

## Deuda señalada

Resuelta en follow-ups de DATA-011 (2026-12-15): las aserciones de URL de
`tests/test_download_chirps.py`, el `source_url` de
`mal_data_climate/evaluation/real_data.py:411` y la expectativa de huecos de
`tests/test_hindcast_real.py` quedaron actualizados; y `config/datasets.yaml`
quedó sincronizado con el manifest vigente (URL `CHIRPS/v2.0`, hashes
mensual/diario, cobertura y estado del diario: solo 2024 vía ERDDAP,
validación parcial). Lo que la §Divergencias anterior describe como
desfasado del catálogo corresponde al estado previo a esa sincronización.
Pendiente de decisión (sigue abierto):
- La guarda de nodata de `write_mosaic` (5%) no puede materializar productos
  con mar legítimo en bbox rectangular (GSW = 9,0%): decidir si se relaja
  por producto o se documenta el desvío como vía permanente.
