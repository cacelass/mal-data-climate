# 23 — NASA POWER diario para Kumasi y ET0 FAO-56 (HYDRO-004)

Forcing diario **real** desde NASA POWER (sin credenciales) para el AOI de
Kumasi, enchufable en el balance hídrico de `mal_data_climate/ml/hydrology.py`
como `precip_mm` + `et_mm` explícita, y ET0 FAO-56 Penman-Monteith calculada
con la cadena ya validada de HYDRO-001/002/003 — comparada con la ET0
Open-Meteo/ERA5 de HYDRO-003. Código:
`mal_data_climate/ml/nasa_power.py` (cliente) y
`hydrology.penman_monteith_et0_from_nasa_power_series` (adaptador ET0,
añadido aditivo al final de `hydrology.py`; la física no se duplica).

## Método: endpoint por punto, no regional (decisión forzada y literal)

El endpoint regional existe en el cliente
(`download_regional_series`), pero la propia API lo rechaza para este AOI:

```text
GET .../api/temporal/daily/regional?parameters=T2M&community=AG
  &longitude-min=-1.85&longitude-max=-1.4&latitude-min=6.5&latitude-max=6.85
  &start=20200101&end=20200110&format=JSON
→ HTTP 422 {"messages": ["Please provide at least a 2 degree range in
  latitude; otherwise use the point endpoint.", "Please provide at least
  a 2 degree range in longitude; otherwise use the point endpoint."]}
```

El bbox de Kumasi mide 0,45° × 0,35°, así que se usa el endpoint **point**
con una rejilla de centros cada 0,5° (`grid_points`/`kumasi_grid_points`).
Con ese paso cae **un único centro dentro del bbox: (lat 6,75, lon −1,6)**
— el AOI entero cabe en ~una celda nativa MERRA-2 (~0,5° × 0,625°; la
rejilla regional de prueba ≥2° devolvió latitudes cada 0,5° y longitudes
cada 0,625°). Pedir más puntos dentro de la misma celda fingiría detalle
espacial que la fuente no resuelve: hay una serie por punto y, para
Kumasi, un punto representativo único. La respuesta trae elevación,
cabecera de fuentes (`MERRA2`, `SYN1DEG`, `POWER`), `fill_value=-999` y
estándar horario **LST** (hora local), no GMT.

## Variables descargadas

Observadas/modeladas del producto (año 2020 completo, 366 días):

| Variable | Unidades API | Uso |
|---|---|---|
| `PRECTOTCORR` | mm/día | Precipitación diaria corregida → `precip_mm` del balance |
| `T2M`, `T2M_MAX`, `T2M_MIN`, `T2MDEW` | °C | T media (o media de max/min); rocío como fallback de HR |
| `RH2M` | % | Humedad relativa → fracción en Penman-Monteith |
| `WS2M` | m/s | Viento a 2 m (altura de la función simplificada) |
| `ALLSKY_SFC_SW_DWN` | MJ/m²/día | Radiación solar incidente `Rs` |
| `ALLSKY_SFC_LW_DWN` | MJ/m²/día | Descargada; **no** entra en la ET0 (ver abajo) |
| `PS` | kPa | Descargada; **no** entra en la ET0 (ver abajo) |
| `GWETTOP`, `GWETROOT` | 1 (0–1) | **Índices de modelo** MERRA-2, etiquetados como modelo |

`ALLSKY_SFC_LW_DWN` y `PS` se guardan pero no se usan en la ET0 calculada:
la física simplificada de `penman_monteith_et_mm` estima `Rn` desde `Rs`
y fija `γ = 0,066` kPa/°C (nivel del mar). Meter onda larga/presión
cambiaría el método respecto a HYDRO-003 y la comparación dejaría de ser
entre *forcings* para ser entre *métodos*. Quedan disponibles para una
variante futura, etiquetada como tal.

## GWET: modelo, no observación ni target

`GWETTOP`/`GWETROOT` son índices de humedad del suelo de la superficie
terrestre de **MERRA-2** (modelo, condicionado por su propia asimilación).
Se descargan porque la feature los pide como covariable opcional, van
etiquetados `model_variables` en la procedencia del fichero, y **nunca**
deben usarse como observación ni como objetivo de calibración del
balance. En 2020 en el punto: `GWETTOP` media 0,710 (rango 0,480–0,890),
`GWETROOT` media 0,692 (0,500–0,860).

## ET0 FAO-56 desde NASA POWER

`penman_monteith_et0_from_nasa_power_series(series, dates)` en
`hydrology.py` delega día a día en `penman_monteith_et_mm` (FAO-56
simplificado: `G ≈ 0`, `Rn` estimado desde `Rs`, `γ` fijo), con el mapeo:
T media desde `T2M` (o `(T2M_MAX+T2M_MIN)/2`), `Rs =
ALLSKY_SFC_SW_DWN`, HR desde `RH2M` (o derivada de `T2MDEW` por la misma
forma de Magnus de la función escalar), viento `WS2M` (defecto 2,0 m/s si
falta). Acepta fechas ISO (`YYYY-MM-DD`; también `YYYYMMDD` NASA) y las
devuelve normalizadas, exigiendo orden creciente. El fill `−999` (y los
`null` de un JSON guardado) se convierten en NaN **antes** de calcular: un
día sin dato devuelve ET0 NaN, no un número inventado.

Enchufe en el balance (sin romper ninguna firma existente):

```python
from mal_data_climate.ml.hydrology import (
    DailyForcing,
    penman_monteith_et0_from_nasa_power_series,
)

dates, et0 = penman_monteith_et0_from_nasa_power_series(series.variables, list(series.dates))
forcing = DailyForcing(precip_mm=series.variables["PRECTOTCORR"], et_mm=et0)
```

## Descarga real 2020: procedencia literal

- URL: `https://power.larc.nasa.gov/api/temporal/daily/point?parameters=PRECTOTCORR,T2M,T2M_MAX,T2M_MIN,T2MDEW,RH2M,WS2M,ALLSKY_SFC_SW_DWN,ALLSKY_SFC_LW_DWN,PS,GWETTOP,GWETROOT&community=AG&longitude=-1.6&latitude=6.75&start=20200101&end=20201231&format=JSON`
- Fichero: `data/processed/nasa_power_kumasi_2020.json` (fuera de git),
  **59883 bytes**, sha256 del fichero
  `72f3f1f5a324d8430dfd0f54bea61fe4907e33f91257aff1d609c49275054f07`.
- Payload API: sha256 de la respuesta HTTP
  `e43c4896259a96e8389c0b20fb1079a753af2e14fb892768cb9d29cd2b563714`
  (embebido en `provenance.points[0].payload_sha256`, junto a URL y
  fecha UTC de recuperación `2026-12-15T22:36:13+00:00`).
- Punto: lat 6,75, lon −1,6, elevación 283,07 m; 366 días (2020 bisiesto)
  **sin ningún NaN** en ninguna variable.
- Medias 2020: precipitación anual **1790,1 mm** (máx. diario 71,4 mm);
  `T2M` 25,27 °C (`T2M_MAX` 30,00, `T2M_MIN` 21,40); `RH2M` 80,7 %;
  `WS2M` 1,73 m/s; `ALLSKY_SFC_SW_DWN` 17,18 MJ/m²/día.

Reproducir: `python -m mal_data_climate.ml.nasa_power --demo` (reutiliza
la caché si existe; `--force-download` vuelve a descargar).

## Comparación ET0 NASA POWER vs Open-Meteo/ERA5 (HYDRO-003), tal cual

Misma física simplificada en ambos lados; cambian el forcing (MERRA-2/
SYN1DEG vía NASA POWER, punto −1,6/6,75, viento a **2 m** vs ERA5 vía
Open-Meteo, punto 6,675/−1,625 consultado —6,643/−1,588 devuelto—,
viento a **10 m** en km/h ÷3,6, como hizo HYDRO-003):

| Magnitud (366 días comunes, todos finitos) | Valor |
|---|---|
| ET0 NASA POWER: media / anual | **3,2904 mm/d / 1204,3 mm** |
| ET0 Open-Meteo: media / anual | **3,5306 mm/d / 1292,2 mm** (⟨3,53⟩ y 1292 de HYDRO-003) |
| **Sesgo medio (NASA − Open-Meteo)** | **−0,2403 mm/d** |
| **RMSE entre series** | **0,5875 mm/d** |
| Correlación diaria | 0,80 |

El sesgo es negativo casi todo el año (enero −0,76, febrero −0,65,
agosto −0,60 mm/d; marzo ≈0, diciembre +0,16): NASA POWER trae `T2M_MAX`
menor (30,0 vs 31,4 °C en ERA5), HR mayor (80,7 vs 78,2 %) y `Rs` apenas
mayor (17,18 vs 16,95 MJ/m²/día); el viento es comparable una vez
convertido (1,73 m/s a 2 m vs 1,93 m/s a 10 m), pero la función
simplificada lo toma tal cual, sin reducir 10 m → 2 m. Ninguna de las dos
series es «la verdad»: son dos reanálisis distintos, sin estación de
validación en el AOI.

La precipitación discrepa mucho más que la ET0 y se reporta sin
adjudicar (sin pluviómetro en el repo no hay árbitro): anual NASA
`PRECTOTCORR` **1790,1 mm** vs ERA5/Open-Meteo **1273,2 mm**, con
diferencias mensuales NASA−OM de +135,0 (mayo), +102,2 (junio) y
+211,4 mm (octubre), y −65,9 mm en diciembre. Parte del desacuerdo
diario puede venir del estándar horario (LST frente a GMT) y del
píxel distinto; una diferencia anual del 41 % es, sobre todo, producto:
precipitación convectiva de reanálisis corregida frente a la de ERA5.

## Limitaciones

- **Resolución MERRA-2 ~0,5° × 0,625°** (radiación SYN1DEG ~1° según la
  cabecera): el punto representa ~50 km, no una depresión ni una celda
  de 5 km. No es observación por depresión ni por parcela.
- Un solo punto para todo el AOI: dentro del bbox no hay gradiente
  resoluble; cualquier reparto a las 63 celdas sería constante repetida.
- `PRECTOTCORR` es precipitación de modelo corregida, no medida en
  gauge; su sesgo frente a ERA5 (arriba) no está propagado en la
  calibración de HYDRO-003, que sigue usando el forcing Open-Meteo.
- ET0 **calculada** con Penman-Monteith simplificado (la misma
  simplificación de HYDRO-003: `Rn` estimado, `G≈0`, `γ` de nivel del
  mar pese a descargar `PS`); no es un producto ET satelital ni está
  validada contra FLUXNET/tanque.
- `GWETTOP/GWETROOT`: salida del modelo de superficie MERRA-2, no
  target (ver sección anterior).
- Día LST frente a día GMT de Open-Meteo: las comparaciones diarias
  exacta-a-exacta arrastran un posible desplazamiento de frontera de día.

## Tests

`tests/test_nasa_power.py` es offline: fixture JSON pequeña registrada en
el propio test (incluye un fill −999 → NaN), ET0 consistente con la
función escalar existente, descarga mockeada contando llamadas a
`requests.get` (con reintentos acotados), y un test de integración que
lee la descarga real y se salta si el fichero no existe.
