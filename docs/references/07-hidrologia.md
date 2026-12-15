# 07 — Hidrología de depresiones: balance hídrico, persistencia e incertidumbre

> **Estado (HYDRO-001 ronda 2): modelo calibrado contra un proxy mensual
> GSW con SoilGrids y forcing/ET0 reales de Kumasi — SIN validación diaria.**
> SoilGrids 2.0, GSW MonthlyHistory 2020 y ERA5/Open-Meteo 2020 están
> descargados y agregados a la rejilla CHIRPS (procedencia y hashes en
> `07-hidrologia-datos.json`; sección «Datos reales» abajo). El resultado
> honesto es que el proxy mensual de celda no calibra la persistencia
> diaria de un charco (RMSE 65,7 d; el criterio de <3 d **no** es
> demostrable con GSW). El demo y los tests siguen usando fixtures
> **sintéticas etiquetadas** para verificar ecuaciones y búsqueda.

Código: `mal_data_climate/ml/hydrology.py` ·
`mal_data_climate/ml/soilgrids_loader.py` · Tests:
`tests/test_hydrology.py`, `tests/test_hydrology_real.py`.

```bash
uv run python -m mal_data_climate.ml.hydrology --demo   # fixture SINTÉTICA etiquetada
OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 uv run pytest tests/test_hydrology.py tests/test_hydrology_real.py -q
```

---

## Qué hay y qué NO hay (comprobado en `data/` al implementar)

| Dato | Estado en el repo | Consecuencia |
|---|---|---|
| SoilGrids (textura, MO…) | **Descargado (ronda 2):** `data/processed/soilgrids_kumasi.parquet` (63 celdas 0,05°, clay/silt/sand/soc/bdod 0–5 y 5–15 cm desde los VRT de `files.isric.org`; ver `07-hidrologia-datos.json`) | Alimenta `SoilParameters.from_fractions` por celda (textura, Ks por mezcla geométrica, CN); la calibración usa la celda representante |
| JRC Global Surface Water | **Descargado (ronda 2):** MonthlyHistory VER4-0 2020 por ventana FTP → `data/processed/gsw_kumasi_2020_monthly_fractions.parquet` (fracción de agua por celda/mes). El `ghana_gsw_occurrence.tif` del manifest sigue sin existir en `data/raw/` (no se bajó el mosaico nacional: inútil para el AOI) | Hay proxy **mensual** real de persistencia (meses consecutivos con fracción ≥1 %), no persistencia diaria: calibrar contra él no valida días |
| ET real (ERA5/SSEBop…) | **Sin producto ET satelital:** TerraClimate/THREDDS 404; sin credenciales CDS (`~/.cdsapirc` inexistente); GLEAM/SSEBop no descargados. **ET0 FAO-56 calculada** desde ERA5/Open-Meteo 2020 real (T, Rs, HR, viento diarios) | Se pasa como `et_mm` explícita etiquetada como calculada; nunca presentada como MOD16/GLEAM/SSEBop |
| Precipitación | CHIRPS **mensual** cacheado (1981-01…2018-03, sin 2018-02; `data/raw/chirps/.cache/`, rejilla 140×100 a 0,05°) — no cubre 2020 ni es diario. Forcing diario usado: ERA5/Open-Meteo 2020 | CHIRPS define la rejilla de alineación y da contraste climatológico mensual; el `DailyForcing` diario sale de Open-Meteo |

---

## Ecuaciones

Balance diario por depresión, en volumen (m³). `W ≡ V` es el volumen
almacenado; ΔW = P − ET − I − Q se realiza como:

```
ΔV = P_directa + Escorrentía_entrante − ET − I − Q_desborde
```

### Geometría (curva cota-área simple)

Con `Amax` = superficie al nivel de desborde, `hmax` = profundidad máxima
y exponente `n` (`area_exponent`, 0 = paredes verticales, 1 = cónica):

```
A(h) = Amax · (h/hmax)^n
V(h) = Amax · hmax/(n+1) · (h/hmax)^(n+1)
h(V) = hmax · ( V·(n+1) / (Amax·hmax) )^(1/(n+1))
```

`DepressionGeometry(area_m2, max_depth_m, catchment_area_m2, area_exponent=0.5, slope_pct)`.
`catchment_area_m2` es el área **externa** que drena al charco; `None` ⇒
ratio 1 sobre `area_m2` (supuesto por defecto, documentado en el código).

### ET (precedencia: `et_mm` explícita → Penman-Monteith → Hargreaves → constante)

1. **Hargreaves-Samani** (mm/día), con `Ra` extraterrestre FAO-56 ec. 28
   desde latitud y día del año (Gsc = 0.0820 MJ m⁻² min⁻¹):

   ```
   ET0 = 0.0023 · (Tmean + 17.8) · √(Tmax − Tmin) · Ra/2.45,   ≥ 0
   ```

2. **Penman-Monteith FAO-56 simplificado** (`penman_monteith_et_mm`):
   ec. 17 con `G ≈ 0`, `γ = 0.066` kPa/°C (nivel del mar). Si no se pasa
   radiación neta se estima `Rn = (1−albedo)·Rs − 0.2·Rs` (albedo 0.23;
   el segundo término aproxima la pérdida neta de onda larga). Requiere
   Rs y temperatura media; HR y viento tienen valores por defecto
   (0.6 y 2 m/s) — son parámetros del llamador, no observaciones.

Es ET0 de referencia aplicada a la lámina: la evaporación de agua libre de
un charco real puede diferir (resguardo, turbidez, advección); el
multiplicador `et_multiplier` absorbe parte del sesgo en calibración.

### Infiltración (Green-Ampt acumulativo, paso diario)

```
F = Ks·t + M·ln(1 + F/M),     M = ψf · Δθ
ΔF = Ks·Δt + M·ln((M + F0 + ΔF)/(M + F0))     (paso con F0 al inicio)
```

resuelto por punto fijo (50 iteraciones deterministas). Ventaja sobre la
tasa instantánea: finito también con F0 = 0. El acumulado `F` sólo avanza
con la infiltración **real** (tras truncar al agua disponible) y se
reinicia cuando el charco se seca.

`Ks` y `M` salen de `SoilParameters` con esta precedencia:

1. Valores explícitos (`ks_mm_day`, `suction_head_mm`, `delta_theta`).
2. Fracciones arena/limo/arcilla (formato SoilGrids): **pedotransferencia
   simplificada por mezcla geométrica** de extremos
   `Ks = exp(s·ln Ks_arena + limo·ln Ks_limo + c·ln Ks_arcilla)`,
   inspirada en la familia Saxton-Rawls pero **no** son las ecuaciones
   SR06 completas (ver limitaciones).
3. Tabla por clase textural USDA (Ks tipo Carsel-Parrish 1988 / Rawls;
   ψf y Δθ indicativos por textura). `classify_texture()` deriva la clase
   desde fracciones con un árbol simplificado.

⚠️ Esas Ks son de la **matriz** del suelo. El lecho de un charco suele
sellarse (finos, algas, pisoteo): el multiplicador de infiltración
calibrado puede ser ≪ 1. Ese multiplicador es, en la práctica, el
parámetro que calibra la persistencia.

### Escorrentía de la cuenca (método a elegir en `HydrologyParameters.runoff_method`)

- **`scs_cn`** (por defecto): `S = 25400/CN − 254` mm, `Ia = 0.2·S`;
  `Q = (P−Ia)²/(P−Ia+S)` si `P > Ia`, 0 en caso contrario. CN por defecto
  AMC-II según grupo hidrológico de la textura (A 61 / B 74 / C 83 / D 89);
  CN explícito siempre que se tenga.
- **`coefficient`**: `Q = C·P` con `C` explícito o heurística
  suelo+pendiente (base por textura + 0/0.10/0.20 según pendiente
  <2 % / 2–8 % / >8 %, truncado a 0.95).

### Orden dentro del día (operator splitting explícito)

1. Entran lluvia directa sobre la depresión (`P·Amax` — supuesto: toda la
   lluvia sobre el fondo acaba en la lámina o se infiltra después) y la
   escorrentía de la cuenca externa.
2. ET sobre la superficie a ese volumen (truncada al volumen disponible).
3. Infiltración Green-Ampt sobre la superficie restante (truncada igual).
4. Desborde `Q`: el exceso sobre `Vmax` sale del sistema.

Cada `DailyFlux` guarda los flujos en m³: el cierre
`V_fin − V_ini = directa + escorrentía − ET − I − desborde` es exacto por
construcción y hay un test que lo verifica paso a paso.

---

## Persistencia y activación

- **Activación**: calado `h > activation_threshold_m` (defecto 1 cm).
- **Persistencia tras un evento** (`persistence_days_after(depths, i, umbral)`):
  nº de días consecutivos, **contando el día del evento si ya supera el
  umbral**, hasta el primer día con `h ≤ umbral`. Con umbral 0 es «días
  hasta W ≤ 0». `find_persistence_events()` devuelve los episodios
  máximos (inicio, fin exclusivo, duración, calado máx.).

## Calibración (precisa en qué sentido)

`calibrate_persistence(forcing, geometry, soil, observed, event_indices, …)`
busca en rejilla el multiplicador de infiltración (y opcionalmente el de
ET) que minimiza el **RMSE en días** de persistencia por evento frente a
persistencias observadas que **aporta el llamador**. Determinista: rejilla
en el orden dado, primer mínimo estricto en empates, sin aleatoriedad.
Por defecto `geomspace(0.05, 3, 25)` × ET = 1.

El test y el demo siguen generando persistencias con un multiplicador
conocido (0.35) y verificando que la rejilla lo recupera con RMSE 0: eso
prueba el código de búsqueda, **no** que 0.35 valga para ningún charco
real. Con datos reales ya existe una calibración contra proxy mensual
(ronda 2, abajo): suelo SoilGrids real + forcing ERA5 2020 + rachas
mensuales GSW de la celda estacional de Kumasi. Su RMSE (65,7 d) mide la
incompatibilidad de escalas entre el proxy mensual de celda y la
persistencia diaria de un charco — no es un RMSE de validación diaria.

## Incertidumbre (Monte Carlo)

`monte_carlo_persistence(..., n_samples, seed, sigma_*)`: por muestra,
factores lognormales de mediana 1 sobre infiltración y ET, factor único
de precipitación por muestra (sesgo a escala de evento, no ruido diario)
y jitter opcional de CN. Devuelve la persistencia por evento de cada
muestra y percentiles (p10/p50/p90 por defecto) del agregado. Misma
semilla ⇒ mismos resultados (test). Con todos los `sigma = 0` reproduce
exactamente el run base.

---

## Supuestos (resumen)

1. Depresión lumped y estática: geometría fija, sin sedimentación ni
   cambios de cauce; sin conectividad entre depresiones.
2. Sin flujo subterráneo: no hay nivel freático que pare la infiltración
   ni aporte capilar que la prolongue. En charcos sobre freático somero
   esto puede ser el error dominante.
3. Sin intercepción ni humedad antecedente: CN AMC-II fijo; Green-Ampt
   homogéneo con F reiniciable al secar.
4. Lluvia directa sobre `Amax` aunque la lámina sea menor; infiltración
   del fondo englobada tras la entrada (secuencial, no simultánea).
5. ET0 de referencia ≈ evaporación de la lámina (corregible ×multiplicador).
6. Escorrentía de la cuenca sin retardo temporal dentro del día.

## Limitaciones y qué falta para calibrar con datos reales (checklist honesto)

- [x] **SoilGrids descargado (ronda 2):** `soilgrids_loader.py` baja los VRT
      de `files.isric.org` (clay/silt/sand/soc/bdod, 0–5 y 5–15 cm) y los
      agrega por media a las 63 celdas 0,05° del AOI (rejilla CHIRPS) →
      `data/processed/soilgrids_kumasi.parquet`. Pendiente aún: sustituir la
      mezcla geométrica por Saxton-Rawls 2006 completa o calibrar Ks
      directamente; `organic_matter_frac` se guarda pero en v1 **no** entra
      en la Ks simplificada. La REST puntual de ISRIC quedó descartada con
      evidencia (45–51 s/punto, `null` en todo; ver datos.json).
- [~] **Persistencia con proxy mensual real, SIN diaria:** MonthlyHistory
      GSW 2020 por ventana FTP (la ruta `/GSW/v1_4/` del encargo da 404; la
      real es `GSWE/MonthlyHistory/VER4-0/tiles/...`) → fracciones por
      celda/mes. Hay rachas en meses consecutivos, pero GSW es **mensual**:
      la persistencia diaria de un charco no es observable ahí. Para días
      harán falta visitas de campo / sensores / teledetección de alta
      frecuencia en cuencas piloto, con equivalencia de eventos definida.
- [~] **ET sin producto satelital:** TerraClimate/THREDDS devolvió 404 en
      dos rutas; sin credenciales CDS no se intentó ERA5-Land; GLEAM/SSEBop
      no descargados. Se usa **ET0 FAO-56 calculada** desde variables
      diarias reales ERA5/Open-Meteo (T/Rs/HR/viento), etiquetada como tal.
- [~] **Forcing diario real (no CHIRPS):** la caché CHIRPS es mensual y
      termina en 2018-03 (sin 2020); el forcing diario calibrado es
      precipitación ERA5/Open-Meteo 2020 a un punto del AOI, con contraste
      climatológico mensual frente a CHIRPS (ver datos.json).
- [ ] **Geometrías reales**: curvas cota-área desde DEM de alta resolución
      por depresión (hoy un exponente `n` único parametrizable).
- [ ] **Validación fuera de muestra**: partir por cuenca/temporada,
      reportar RMSE de persistencia **y** detección de episodios
      (falsos positivos/negativos), y cobertura de los intervalos Monte
      Carlo. Nada de esto puede hacerse con la fixture sintética.
- [ ] **Identificabilidad**: infiltración× y ET× pueden compensarse;
      considerar calibrar 1 parámetro primero y añadir el segundo sólo si
      mejora fuera de muestra. RMSE=0 en modelo perfecto no dice nada
      de equifinalidad con datos reales.

## Datos reales descargados (ronda 2, 2026-12-15)

Procedencia completa (URLs, tamaños, sha256, fallos literales):
`docs/references/07-hidrologia-datos.json`. Productos en `data/processed/`
(fuera de git). AOI: Kumasi bbox (−1,85, 6,5, −1,4, 6,85), 63 celdas de la
rejilla de Ghana/CHIRPS (0,05°).

| Fuente | Qué se descargó de verdad | Naturaleza |
|---|---|---|
| SoilGrids 2.0 (VRT `files.isric.org`) | clay/silt/sand/soc/bdod 0–5 y 5–15 cm, ventana 250 m agregada por media a 63 celdas. Medias AOI 0–5 cm: arcilla 22,4 %, limo 23,7 %, arena 53,9 %, SOC 44,7 g/kg, bdod 1391 kg/m³ (sandy_loam dominante) | **Real** |
| GSW MonthlyHistory VER4-0 (FTP JRC, tile 10W_10N) | 12 ventanas mensuales 2020 (1400×1800 px c/u); fracción de agua (valor 2) por celda/mes. Valores: 0 = sin dato, 1 = tierra, 2 = agua (Jul 100 % y Sep 99,5 % sin dato en el AOI) | **Real mensual** |
| GSW Planetary Computer (v1.3) | Ventanas *seasonality*/*occurrence* como contraste: lago Bosomtwe (celda (99,41) 54 % permanente) y única celda estacional (93,35) | **Real** (respaldo) |
| Open-Meteo/ERA5 + ET0 FAO-56 | Serie diaria 2020 completa (366 d, 1273 mm); ET0 PM diaria calculada con T/Rs/HR/viento reales (media 3,53 mm/d, 1292 mm/año) | Precipitación real; **ET0 calculada** (sin producto satelital) |
| CHIRPS mensual (caché) | 1981-01…2018-03 (442 meses, sin 2018-02); define la rejilla y el contraste climatológico | **Real mensual** (no cubre 2020) |

**Calibración ejecutada** (`calibrate_persistence`, 1 parámetro,
`geomspace(0.05, 3, 25)`, geometría demo **supuesta** — sin DEM de
depresiones): celda estacional (93,35) centro (6,825, −1,725), suelo
SoilGrids real de la celda (sandy_loam, Ks 567 mm/d, CN 74), umbral mensual
1 % → rachas [3, 1, 1, 1] meses → observados [91, 30] días ×365,25/12
(eventos: picos de lluvia 2020-06-10 y 2020-10-06). Resultado: mejor
multiplicador **0,05 (borde de la rejilla)**, RMSE **65,7 d**, bias
**−59 d**, simulado (3, 0) d; Monte Carlo (200, semilla 7) p10/p50/p90 =
0/1,5/10 d. Extendiendo la rejilla a ×0,001 el mejor RMSE baja a 23,5 d
(×0,012) — igualmente ≫3 d.

**Lectura honesta:** el criterio «RMSE <3 d y bias <1 d» **no se cumple ni
es demostrable con GSW**: el proxy es agua mensual en píxeles de 30 m
dentro de una celda de ~5 km (red fluvial/lago, rachas de meses), mientras
que el modelo predice días de una depresión de 500 m² con ET0 de 3,5 mm/d.
Son objetos y resoluciones distintos; el RMSE grande mide esa
incompatibilidad, no un ajuste fino pendiente. Validar persistencia diaria
exige observaciones diarias/subdiarias de charcos (campo, sensores o
teledetección de alta frecuencia), que no están en el repo.

**Fallos literales (resumen; detalle en datos.json):** REST SoilGrids
45–51 s/punto con `null` en todo; FTP `/GSW/v1_4/` 404 (ruta real
`GSWE/...VER4-0`); descarga GSW secuencial en un proceso: timeout 900 s;
TerraClimate/THREDDS 404 en dos rutas; `~/.cdsapirc` inexistente (sin
credenciales CDS, verificado sin leer secretos).

## Referencias

- Allen et al. (1998), FAO-56 — Penman-Monteith y Ra (ec. 28/17).
- Hargreaves & Samani (1985) — ET por rango térmico.
- Green & Ampt (1911); Mein & Larson (1973) — infiltración acumulativa.
- USDA-SCS, TR-55 — método CN, abstracción inicial, AMC.
- Saxton & Rawls (2006) — pedotransferencias suelo→parámetros hidráulicos
  (objetivo cuando llegue SoilGrids; v1 usa mezcla simplificada).
- Carsel & Parrish (1988) — Ks de referencia por textura.
- Pekel et al. (2016), Nature — JRC Global Surface Water.
- ISRIC — SoilGrids 2.0 (files.isric.org, VRT por capa; REST puntual descartada, ver datos.json).
- Open-Meteo / ERA5 (archive-api.open-meteo.com) — forcing diario y variables para la ET0 calculada (ronda 2).
