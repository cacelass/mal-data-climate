# 17 — QM-BC por bioma×mes antes que particle filter (CLIMATE-016)

**Fecha:** 2026-12-15
**Módulo:** `mal_data_climate/ml/qm_bc.py` · **Tests:** `tests/test_qm_bc.py`
**Base:** Tanguy et al. (2025), *Hydrology and Earth System Sciences* 29:1587,
DOI 10.5194/hess-29-1587-2025; El Gharamti et al. (2024), *HESS* 28:3133,
DOI 10.5194/hess-28-3133-2024. Contexto: §2.3 de
`docs/references/15-papers-2026-y-roadmap.md`.

---

## 1. Resumen y veredicto literal (fixture sintética)

Sobre la fixture **sintética etiquetada** del módulo (sesgo conocido por
bioma×mes, semilla 42, 1080 casos train / 720 de validación, leads 1-3):

- **ΔCRPSS global BC vs crudo = +0.1844** (agregado leads 1-3; CRPSS crudo
  −0.0663 → CRPSS BC +0.1180). Por lead: lead 1 **+0.1733**, lead 2 **+0.2033**,
  lead 3 **+0.1759**. Los 36 estratos bioma×mes mejoran (mínimo +0.0105).
  BC **sí recupera** bajo el sesgo construido.
- **ΔCRPSS PF vs BC = −0.2729** (lead 1 −0.0385; lead 2 −0.4155; lead 3 −0.3682),
  luego `pf_justified = ΔCRPSS(PF vs BC) >= 0.02` es **`False`**: el particle
  filter **no se activa**; se queda BC. Esto es coherente con Tanguy et al.
  (2025): QM-BC mejora de forma generalizada a todos los leads; el PF solo
  mejora sutilmente a lead corto y colapsa con pocos miembros.

Todo lo anterior es sintético: **no demuestra skill real** sobre datos
observados (ver §6).

## 2. Método QM-BC para probabilidades de activación

Para cada estrato (bioma×mes) se estima un mapeo cuantil-cuantil empírico

```
p_corregida = F_ref⁻¹(F_fcst(p))
```

con `QuantileMappingBiasCorrector.fit(biomes, months, forecast, reference)`:

- **Solo train (OOS estricto).** `fit` recibe exclusivamente casos train:
  el forecast sesgado y la **referencia train** de probabilidades de
  activación observadas/no sesgadas (p. ej. la distribución del ensemble de
  reanálisis o la frecuencia empírica suavizada del periodo train; no el
  binario crudo por caso, cuya CDF es degenerada 0/1). `transform` aplica el
  mapeo a validación sin tocarlo: mutar la validación no cambia el mapeo
  (hay test de ello, incluida la referencia de validación envenenada). La
  climatología CRPSS también es train (frecuencia observada por estrato).
- **Empates y abundancia de ceros.** Cada valor forecast único train recibe
  su posición **media** en la CDF empírica, `u_mid = (#{<v} + #{<=v}) / 2n`.
  Todos los forecasts iguales —en particular la masa en 0, frecuente en
  activación— reciben la misma corrección, de forma determinista. Si hay
  exceso de ceros en forecast frente a referencia, el cero se «desinfla» a un
  valor pequeño positivo (y al revés: se infla hacia 0). En la fixture el
  estrato sudan×enero tiene 40 % de forecasts MC exactamente 0 (deflación
  del sesgo + clip) y el QM lo maneja así. Límite honesto: casos con forecast
  0 son indistinguibles entre sí tras la corrección; no hay discriminación
  intra-cero posible con un mapeo determinista.
- **Colas/extremos acotados ∈ [0, 1].** Fuera del rango forecast train,
  `np.interp` satura al cuantil de referencia más cercano: la salida queda en
  `[min_ref, max_ref] ⊆ [0, 1]` sin extrapolación. Es una **deflación
  deliberada** de extremos fuera de rango (un forecast más extremo que todo
  el train no puede producir una probabilidad más extrema que la referencia
  train), a cambio de mapeo siempre válido y monotónico no decreciente.
- **Estrato no visto en train** → pool global train (`global_map`), nunca
  identidad silenciosa.

Métrica: para probabilidad Bernoulli `p` y observación `y ∈ {0,1}`, el CRPS
es `(p − y)²` (Brier) y `CRPSS = 1 − CRPS/CRPS_clim` con climatología train
por estrato. ΔCRPSS se calcula pooled sobre los mismos casos.

## 3. Orden obligatorio: BC primero, PF después

```
forecast crudo ──► QM-BC (bioma×mes, fit train) ──► [kill-criterion] ──► PF ──► activación
                        ▲ Tanguy 2025: BC primero        ▲ solo si ΔCRPSS(PF vs BC) ≥ 0.02
```

Ningún filtro de partículas se pone antes de corregir el sesgo marginal: sin
BC, el PF asimila sobre una distribución sesgada y su «mejora» es cosmética.
El kill-criterion vive en código (`evaluate_pf_kill_criterion`):

```python
# pf_justified = ΔCRPSS(PF vs BC) >= 0.02   (pooled leads 1-3)
pf_justified = bool(delta_global >= PF_JUSTIFICATION_THRESHOLD)  # 0.02
```

Si es `False`, la cadena se queda en BC (en la fixture: −0.2729, lejos del umbral).

### Guarda anti-colapso del PF (El Gharamti 2024, adaptada)

El `ParticleFilter` existente (CLIMATE-008) es categórico (3 estados:
seco/transitorio/húmedo; activación = estado húmedo), sin matriz de
covarianza que inflar. El análogo aplicado en
`particle_filter_probabilities` (sin modificar `particle_filter.py`) es:

- **Nº mínimo de partículas:** `n_particles < MIN_PARTICLES_PF = 20` → no se
  ejecuta el PF; fallback directo a la probabilidad BC
  (`fallback_fraction = 1`). Tanguy et al.: con pocos miembros el PF colapsa.
- **ESS bajo → encogimiento a climatología:** tras corregir con la
  observación del lead anterior (`correct_with_observation`), si
  `ESS < 0.5·N` (umbral de resampling ya presente en `ParticleFilter`),
  la probabilidad PF se encoge hacia la climatología del estrato,
  `p ← blend·p_PF + (1−blend)·p_clim` con `blend = 0.5 + 0.5·ESS/(0.5·N)`,
  y después se resamplea. Es el espíritu del fallback de covarianza
  climatológica de El Gharamti et al. (2024) —inflar hacia climatología
  cuando el ensemble colapsa— traducido a probabilidades categóricas;
  **no** es un EnKF-OI ni una covarianza de flujo.

Nota de equidad: el PF de la evaluación es **secuencial** (recibe la
observación `y` del lead anterior antes del siguiente) y BC es estático
desde el origen. El PF juega con ventaja informativa y aun así pierde
(−0.2729); el veredicto no es un artefacto de esa asimetría.

## 4. Fixture sintética y sesgo conocido

`generate_synthetic_fixture(seed=42)`: 3 biomas × 12 meses, 30 casos train +
20 de validación por estrato, leads 1-3. Por caso, `p_true` sigue un
logit-AR(1) entre leads (ρ=0.6, σ=0.85) sobre la media estacional del
estrato. El forecast es una frecuencia Monte Carlo (40 miembros) de

```
raw_latent = clip(escala_bioma×mes · p_true + desplazamiento_bioma×mes, 0, 1)
```

con sesgos base por bioma — guinean (1.30, +0.07) sobre-forecast, sudan
(0.62, −0.04) infra-forecast/deflación con ceros, sahel (1.65, +0.10)
sobre-forecast fuerte — modulados estacionalmente
(`escala · (1 + 0.12·cos(2π(m−1)/12))`, `despl. + 0.02·sin(2π(m−1)/12)`; la
tabla completa queda en `fixture.bias_table`). La referencia QM es la
frecuencia MC no sesgada Bern(`p_true`) del **train**. Medias resultantes:
guinean raw 0.641 vs true 0.454; sudan 0.154 vs 0.323; sahel 0.402 vs 0.194.

Walk-forward: fit QM y climatología solo con train
(`evaluate_walk_forward`), ΔCRPSS OOS en validación por bioma×mes×lead, por
lead y global.

## 5. Resultados literales (`--demo`, semilla 42)

ΔCRPSS BC vs crudo por lead (CRPSS crudo → BC):

| Lead | ΔCRPSS | Crudo → BC |
|---|---|---|
| 1 | +0.1733 | −0.0376 → +0.1356 |
| 2 | +0.2033 | −0.0343 → +0.1690 |
| 3 | +0.1759 | −0.1304 → +0.0455 |
| **Agregado 1-3** | **+0.1844** | −0.0663 → +0.1180 |

ΔCRPSS PF vs BC por lead: lead 1 −0.0385, lead 2 −0.4155, lead 3 −0.3682,
**agregado −0.2729** → `pf_justified=False`. PF: 30 partículas, fallback
0.00, fracción de encogimiento ESS 0.31, ESS medio 0.73.

ΔCRPSS BC vs crudo por bioma×mes (agregado leads 1-3; 36/36 positivos):

| Mes | guinean | sahel | sudan |
|---|---|---|---|
| 01 | +0.1576 | +0.2847 | +0.0830 |
| 02 | +0.0105 | +1.0764 | +0.0704 |
| 03 | +0.2276 | +0.0410 | +0.0196 |
| 04 | +0.0985 | +0.4428 | +0.0543 |
| 05 | +0.2932 | +0.5156 | +0.0837 |
| 06 | +0.0855 | +0.2978 | +0.3235 |
| 07 | +0.1544 | +0.1616 | +0.3102 |
| 08 | +0.1577 | +0.2549 | +0.1926 |
| 09 | +0.1374 | +0.3447 | +0.1417 |
| 10 | +0.0237 | +0.2437 | +0.0358 |
| 11 | +0.1185 | +0.7106 | +0.1001 |
| 12 | +0.1835 | +0.2782 | +0.1052 |

## 6. Limitaciones

1. **Sintético, no skill real.** La fixture construye el sesgo (afín por
   estrato) que el QM puede invertir por construcción. Demuestra que el
   pipeline recupera ΔCRPSS bajo sesgo conocido y que el kill-criterion
   descarta el PF; no dice nada sobre SEAS5/CHIRPS reales. Con datos reales
   el sesgo no será afín ni estacionario.
2. **La referencia importa.** El QM necesita una distribución train de
   probabilidad de activación observada/no sesgada. Con solo binarios por
   caso hay que construirla (frecuencia suavizada por estrato/ventana) y esa
   construcción es otra decisión a validar; pasar el binario crudo como
   referencia degenera el mapeo a {0, 1}.
3. **Ceros colapsados.** La masa en 0 (y cualquier empate masivo) se mapea a
   un único valor por rango medio: correcto y determinista, pero sin
   discriminación intra-grupo. Un QM aleatorizado por empate rompería la
   reproducibilidad.
4. **Colas sin extrapolación.** Fuera del rango train, saturación a
   `[min_ref, max_ref]`: deflación de extremos documentada en §2. Si el
   clima de validación excede al train, el QM-BC no puede seguirlo.
5. **CRPSS por estrato inestable con climatología casi perfecta.** Cuando
   `CRPS_clim` del estrato es minúsculo, ΔCRPSS por estrato se dispara
   (sahel×febrero +1.0764 no es «mejora del 108 %»: es un denominador
   pequeño). Leer los Δ por estrato junto al agregado (+0.1844), no solos.
6. **Mes fijo por caso.** En la fixture el estrato (bioma×mes) es el mismo
   para leads 1-3 (simplificación); en uso real el mes objetivo cambia con
   el lead y el mapeo debería indexar mes destino × lead si el sesgo depende
   del lead (Tanguy et al. corrigen por lead). Aquí el fit poola leads.
7. **PF categórico y secuencial.** El PF reutilizado parte de la
   probabilidad BC del primer lead y recibe `y` del lead anterior; su
   derrota (−0.2729) se da pese a esa ventaja, pero tampoco es el PF de
   Tanguy et al. sobre estados hidrológicos reales. La guarda ESS→climatología
   es un análogo categórico del fallback de El Gharamti, no covarianza EnKF.
8. **Sin gate por estrato todavía.** El Δ por bioma×mes se reporta, pero la
   activación en producción debería exigir ΔCRPSS ≥ 0.02 por estrato×lead
   (mismo umbral que el kill-criterion), en la línea de `skill_gate.py`
   (CLIMATE-009); eso queda fuera de esta feature.

## 7. Uso

```bash
OMP_NUM_THREADS=1 uv run pytest tests/test_qm_bc.py -q
uv run ruff check mal_data_climate/ml/qm_bc.py tests/test_qm_bc.py
OMP_NUM_THREADS=1 uv run mypy --strict mal_data_climate/ml/qm_bc.py
uv run python -m mal_data_climate.ml.qm_bc --demo   # sintético etiquetado
```

```python
from mal_data_climate.ml.qm_bc import QuantileMappingBiasCorrector

corrector = QuantileMappingBiasCorrector.fit(
    biomes_train, months_train, forecast_train, reference_train  # ¡solo train!
)
p_bc = corrector.transform(p_raw_valid, biomes_valid, months_valid)
```
