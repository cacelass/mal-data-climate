# 07 — Hidrología de depresiones: balance hídrico, persistencia e incertidumbre

> **Estado (HYDRO-001): modelo implementado y ejecutable, SIN calibrar ni
> validar con datos reales.** No hay SoilGrids, GSW ni ET reales descargados
> en el repo para este modelo (ver «Qué NO hay» abajo). Todo lo que el demo
> y los tests muestran con datos generados en código está **etiquetado como
> sintético** y no es validación.

Código: `mal_data_climate/ml/hydrology.py` · Tests: `tests/test_hydrology.py`
(no modifica ningún otro módulo; autocontenido).

```bash
uv run python -m mal_data_climate.ml.hydrology --demo   # fixture SINTÉTICA etiquetada
OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 uv run pytest tests/test_hydrology.py -q
```

---

## Qué hay y qué NO hay (comprobado en `data/` al implementar)

| Dato | Estado en el repo | Consecuencia |
|---|---|---|
| SoilGrids (textura, MO…) | **No descargado.** Sin ficheros de suelo en `data/`; el PRD lo lista como «❌ loader nuevo pendiente» | `SoilParameters` acepta fracciones arena/arcilla cuando existan; hoy se usan valores por defecto por textura |
| JRC Global Surface Water | El manifest (`data/raw/manifest.json`) declara `jrc_gsw_occurrence`, pero `data/raw/jrc_gsw/ghana_gsw_occurrence.tif` **no existe** en disco | No hay persistencia observada real: la calibración recibe arrays del llamador y los tests usan recuperación sintética |
| ET real (ERA5/SSEBop…) | **No descargado** para este modelo | ET por Hargreaves / Penman-Monteith simplificado desde T/Rs si se dan, o `et_mm` explícita del llamador |
| Precipitación | CHIRPS diario/mensual sí está en `data/raw/` (manifest `chirps_daily`) | El llamador puede pasarla como `DailyForcing.precip_mm`; el módulo no la descarga ni la impone |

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

Hoy **no hay observaciones**, así que el test y el demo hacen lo único
honesto posible: generan persistencias con un multiplicador conocido
(0.35) y verifican que la rejilla lo recupera con RMSE 0. Eso prueba el
código de búsqueda, **no** que 0.35 valga para ningún charco real.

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

- [ ] **Descargar SoilGrids** (nuevo loader, fuera de HYDRO-001): arena/
      limo/arcilla y MO por profundidad (0–5, 5–15 cm son las del lecho),
      remuestreados a cada depresión/cuenca. Convertir g/kg → fracción.
      Sustituir entonces la mezcla geométrica por Saxton-Rawls 2006
      completa o calibrar Ks directamente; `organic_matter_frac` ya se
      guarda en el dataclass pero en v1 **no** entra en la Ks simplificada.
- [ ] **Persistencia observada real**: episodios desde JRC-GSW (descargar
      el raster declarado en el manifest; ojo: la resolución temporal de
      su historia mensual limita la precisión a ~mes — para persistencia
      diaria harán falta visitas de campo / sensores / teledetección de
      alta frecuencia en cuencas piloto). Definir equivalencia de eventos
      (qué día cuenta como inicio en cada fuente) antes de calibrar.
- [ ] **ET real**: ERA5 (o mejor, Rs/RH/viento observados) para alimentar
      Penman-Monteith sin valores por defecto; o `et_mm` de producto
      (p. ej. SSEBop) pasada explícitamente.
- [ ] **Forcing de precipitación**: conectar CHIRPS diario ya presente en
      `data/raw/` por depresión (tarea del llamador/integración, no de
      este módulo autocontenido).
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

## Referencias

- Allen et al. (1998), FAO-56 — Penman-Monteith y Ra (ec. 28/17).
- Hargreaves & Samani (1985) — ET por rango térmico.
- Green & Ampt (1911); Mein & Larson (1973) — infiltración acumulativa.
- USDA-SCS, TR-55 — método CN, abstracción inicial, AMC.
- Saxton & Rawls (2006) — pedotransferencias suelo→parámetros hidráulicos
  (objetivo cuando llegue SoilGrids; v1 usa mezcla simplificada).
- Carsel & Parrish (1988) — Ks de referencia por textura.
- Pekel et al. (2016), Nature — JRC Global Surface Water.
