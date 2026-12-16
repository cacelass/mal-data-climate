# 28 — SST observada ampliada a 2024: re-evaluación de CLIMATE-018/019/020

Re-ejecución de las **mismas** evaluaciones `--real` de
`eani_cani` (CLIMATE-018), `atlantic_gradient` (CLIMATE-019) y
`enso_flavors` (CLIMATE-020) con la SST observada extendida a 2024-12.
Es la condición de reapertura que fijaron sus reviewers («ampliar periodo
con SST observado» / «datos >2020 o ridge pre-registrado»). **No se ha
tocado ningún gate, umbral, modelo pre-registrado ni criterio de
clasificación**: solo cambia la ventana de datos disponible.

Los docs [16](16-eani-cani.md), [24](24-gradiente-invernal.md) y
[25](25-enso-flavors.md) siguen siendo el registro literal de las corridas
originales (test hasta 2020 / 2018); este documento es el registro de la
repetición con la ventana ampliada y se lee aparte, no los reescribe.

## Procedencia de la SST extendida

Mismo producto y misma URL NCSS que el subset original, solo cambia
`time_end` de 2020-12 a 2024-12. Descargada el 2026-12-16 a
`data/raw/sst/` (fuera de git), conservando **intacto** el fichero
1982-2020 y su `oisst_provenance.json`.

| Campo | Valor |
|---|---|
| Producto | NOAA OISST v2.1 highres (1/4°), media mensual `sst.mon.mean.nc` (PSL THREDDS NCSS) |
| URL de descarga | `https://psl.noaa.gov/thredds/ncss/grid/Datasets/noaa.oisst.v2.highres/sst.mon.mean.nc?var=sst&north=10&west=-40&east=20&south=-10&horizStride=1&time_start=1982-01-01T00:00:00Z&time_end=2024-12-01T00:00:00Z&accept=netcdf` |
| Página del dataset | `https://psl.noaa.gov/data/gridded/data.noaa.oisst.v2.highres.html` |
| Fichero local | `data/raw/sst/oisst_v21_monthly_atlantic_40W20E_10S10N_1982-2024.nc` |
| Descarga | 2026-12-16T18:28:44Z, **40 299 796 bytes** |
| sha256 | `24d963cb4293ec324aef6c10eea7b044ef373789c3c08b9da3d36306be463f50` |
| Cobertura | 516 meses (1982-01…2024-12) × 81 lat (−9.875…10.125) × 241 lon (320…380 °E), `horizStride=1` |
| Sidecar | `oisst_v21_monthly_atlantic_40W20E_10S10N_1982-2024.provenance.json` (URL, fecha, sha256, bytes, subset, rejilla) |
| Subset previo | 1982-2020: 36 551 380 bytes, sha256 `ae7ef929…848a3` — sin cambios |

El único cambio de código es de **carga**, no de método:
`latest_oistt_file`/`default_oistt_path` (`eani_cani`) eligen el subset de
año final mayor de `data/raw/sst/`; `load_oistt_monthly(path=None)` lo
usa por defecto; `default_sst_path` (`atlantic_gradient`) hace lo mismo y
`load_sst_provenance` prefiere el sidecar específico del fichero; y
`enso_flavors._run_real` comparte el mismo defecto. Si solo existe el
fichero antiguo, todo se comporta como antes (tests de compatibilidad
incluidos).

## Re-ejecución 1 — CLIMATE-018 (EANI/CANI vs ATL3+ONI)

Protocolo idéntico (walk-forward MJ→JJAS por banda, `min_train=8`,
climatología SST expansiva, ΔCRPSS contra `atl3_nino34`). El periodo de
test crece de **7 a 17 años** (2008-2013 y 2017 → 2008-2024) porque la
caché CHIRPS 1981-2024 está completa y la SST llega a 2024-12.

| Banda | ΔCRPSS EANI+Niño3.4 | Δ CANI+Niño3.4 | Δ EANI+CANI+Niño3.4 |
|---|---|---|---|
| coastal | **−0.2536 → −0.0744** | +0.0203 → −0.0106 | −0.2466 → −0.1206 |
| forest | **−0.1887 → −0.0721** | +0.0784 → −0.0055 | −0.4289 → −0.2090 |
| savanna | **+0.0209 → −0.0238** | −0.0635 → −0.0256 | −0.3490 → −0.2011 |

(viejo = doc 16, n_test=7; nuevo = n_test=17. CRPS de climatología nuevo:
19.451 / 17.980 / 11.206; CRPSS del incumbente ATL3 nuevo: +0.0782 /
+0.1778 / +0.0410.)

**¿Cambia la conclusión? NO.** CLIMATE-018 concluyó «no adoptar EANI»: en
la ventana ampliada el Δ de EANI sigue siendo negativo en las tres bandas
(el único positivo antiguo, savanna +0.0209, pasa a −0.0238) y el modelo
conjunto sigue por debajo del incumbente. CANI deja de mejorar en el sur.
Sigue sin haber «sin degradar el norte» que afirmar.

## Re-ejecución 2 — CLIMATE-019 (gradiente atlántico invernal)

Los cinco modelos pre-registrados y el gate idénticos
(Δ≥+0.02 en coastal Y forest, savanna no por debajo de −0.02). El test
pasa de **20 a 24 años** (2001-2020 → 2001-2024).

| ΔCRPSS vs `atl3_oni` | coastal (viejo → nuevo) | forest (viejo → nuevo) | savanna (viejo → nuevo) |
|---|---|---|---|
| `atl3_oni_g_djf` | −0.0245 → **−0.0200** | +0.0306 → **+0.0142** | +0.0703 → **+0.0366** |
| `atl3_oni_g_mam` | −0.0021 → **+0.0149** | −0.0570 → **−0.0777** | +0.0696 → **+0.0028** |
| `atl3_oni_posneg` | −0.0188 → **−0.0038** | +0.0217 → **+0.0159** | −0.0263 → **−0.0233** |
| `atl3_oni_interaction` | +0.0485 → **+0.0267** | −0.0257 → **−0.0229** | −0.0193 → **−0.0238** |

Veredictos del gate (los escribe el propio programa):

- `atl3_oni_g_djf`: coastal −0.0200 y forest +0.0142, ambos < +0.02 →
  **NO adoptado** (antes: forest sí pasaba y coastal no).
- `atl3_oni_g_mam`: coastal +0.0149 y forest −0.0777 < +0.02 →
  **NO adoptado**.
- `atl3_oni_posneg`: coastal −0.0038 y forest +0.0159 < +0.02; además
  savanna −0.0233 < −0.02 (degrada) → **NO adoptado**.
- `atl3_oni_interaction`: coastal +0.0267 ≥ +0.02 pero forest −0.0229 <
  +0.02 y savanna −0.0238 < −0.02 (degrada) → **NO adoptado**.

**¿Cambia la conclusión? NO.** CLIMATE-019 concluyó «ninguno adoptado».
Se mantiene el incumbente `atl3_oni`; ningún candidato cumple el gate en
la ventana ampliada.

## Re-ejecución 3 — CLIMATE-020 (sabores ENSO EP/CP)

Mismos modelos, `min_train=8`, `shrink_k=5`, mínimo de 3 eventos por sabor
y criterio EP/CP del DJF previo. Test de **13 a 17 años** (2008-2020 →
2008-2024).

| Banda | CRPSS incumbente | Δ ONI×ATL3 | Δ ONI×CANI | Δ EP/CP encogido |
|---|---|---|---|---|
| coastal | +0.0229 → **+0.0782** | +0.0421 → **−0.0055** | −0.4258 → **−0.3229** | −0.1908 → **−0.1059** |
| forest | +0.1704 → **+0.1778** | −0.1065 → **−0.0921** | −0.6941 → **−0.5340** | +0.0399 → **+0.0477** |
| savanna | −0.0111 → **+0.0410** | −0.0221 → **−0.0168** | −0.3599 → **−0.3013** | −1.0009 → **−0.8139** |

Eventos y estratos del test (DJF previo): **EP sigue n=2** (2016 y 2019;
2024 clasifica **El Niño CP**, ONI_DJF +1.84, gradiente Niño1+2−Niño4
−0.09: Niño4 +1.43 supera a Niño1+2 +1.34), CP 3 → 4 (2010, 2015, 2020,
2024), La Niña 5 → 8, neutral 3 → 3. Por eso:

- El estrato EP **sigue sin estimarse** (n=2 < 3) en las tres bandas.
- El coeficiente EP **nunca se aplica en test**: los años con `ep_cp`
  aplicado son CP (antes 2010/2015/2020; ahora también 2024). El número
  de eventos EP de El Niño en entrenamiento no llega a 3 en ningún split
  (máximo 2), así que la condición «si n EP en test sube a ≥3, estímalo
  por primera vez» **no se ha cumplido** y no hay estimación EP nueva que
  reportar. La única novedad es un año CP más de test.

Tabla por estrato del test (nuevo, n<3 sin estimar; entre paréntesis los n
previos):

| Banda | Estrato | n | ATL3+ONI | +ONI×ATL3 | +ONI×CANI | EP/CP |
|---|---|---|---|---|---|---|
| coastal | El Niño EP | 2 (2) | sin estimar | sin estimar | sin estimar | sin estimar |
| coastal | El Niño CP | 4 (3) | −0.4732 | −0.3797 | −0.3724 | −0.9489 |
| coastal | La Niña | 8 (5) | +0.3277 | +0.2514 | −0.3300 | +0.3295 |
| coastal | Neutral | 3 (3) | +0.0997 | +0.1068 | +0.0881 | +0.0986 |
| forest | El Niño EP | 2 (2) | sin estimar | sin estimar | sin estimar | sin estimar |
| forest | El Niño CP | 4 (3) | +0.2060 | +0.2693 | +0.0598 | +0.3594 |
| forest | La Niña | 8 (5) | +0.3505 | +0.1206 | −0.7274 | +0.3546 |
| forest | Neutral | 3 (3) | −0.0913 | −0.0851 | −0.1211 | −0.0938 |
| savanna | El Niño EP | 2 (2) | sin estimar | sin estimar | sin estimar | sin estimar |
| savanna | El Niño CP | 4 (3) | +0.0727 | +0.0337 | +0.1438 | −4.9325 |
| savanna | La Niña | 8 (5) | +0.1083 | +0.0784 | −0.5869 | +0.1125 |
| savanna | Neutral | 3 (3) | −0.0375 | −0.0239 | −0.0693 | −0.0644 |

El −4.9325 de savanna/CP sigue siendo la extrapolación del OLS de sabor CP
ya documentada en el doc 25 (ahora con un evento CP más): el encogimiento
`n/(n+5)` no penaliza la colinealidad.

**¿Cambia la conclusión? NO.** CLIMATE-020 concluyó «ninguno adoptado».
ONI×ATL3 ya no mejora ninguna banda (coastal pasa de +0.0421 a −0.0055);
ONI×CANI sigue degradando las tres; EP/CP encogido mejora forest
(+0.0477) pero se hunde en savanna (−0.8139) y coastal (−0.1059), y su
estrato EP sigue sin ser estimable. No hay base para adoptar nada ni para
reabrir con «más eventos EP»: la serie ampliada no ha añadido ninguno.

## Resumen: ¿cambia alguna conclusión?

| Experimento | Conclusión previa | Con la SST 1982-2024 | ¿Cambia? |
|---|---|---|---|
| CLIMATE-018 (`eani_cani`) | No adoptar EANI | Δ EANI negativo en las 3 bandas; conjunto peor que incumbente | **NO** |
| CLIMATE-019 (`atlantic_gradient`) | Ningún candidato adoptado | Los 4 candidatos siguen sin pasar el gate | **NO** |
| CLIMATE-020 (`enso_flavors`) | Ningún modelo adoptado; EP no estimable | Ningún Δ favorable consistente; EP sigue n=2 sin estimar | **NO** |

## Limitaciones

- **La ventana de datos no es la única diferencia con los números viejos.**
  En CLIMATE-018 el test antiguo (7 años) además excluía 2014-2016 por
  meses JJAS imputados de la caché CHIRPS de entonces; ahora la caché
  está completa y entran todos los años. Los Δ viejos y nuevos comparten
  protocolo, no la lista exacta de años.
- **CHIRPS/ONI/CPC cubren 2024** (caché CHIRPS 1981-2024 sin meses
  ausentes; ONI con 2024 completo; CPC ERSSTv5 hasta 2026-06), pero la SST
  es la que manda el fin: 2024-12.
- **n pequeño:** 17 años de test por banda en CLIMATE-018/020 y 24 en
  CLIMATE-019; EP sigue con 2 eventos. ΔCRPSS es un estimador puntual
  sin intervalo; el gate no usa bootstrap.
- **Bandas de latitud de Ghana** (<6° / 6-8.5° / ≥8.5°): no son las
  regiones del Sahel/costa guineana de los papers de origen; estos
  resultados no confirman ni refutan sus magnitudes.
- **Proxy truncado del gradiente:** la caja OISST 40W-20E/10S-10N corta la
  TNA a 5-10N; `G` no es el AMM/SSTID canónico (etiqueta obligatoria del
  doc 24).
- **No-estacionariedad:** un año más de El Niño (2023-24, clasificado CP
  por el criterio fijado) no es una muestra nueva del régimen EP; los
  coeficientes con 2-6 eventos por sabor no son trasladables sin
  reestimación.
- **El bloque de correlaciones proxy-EOF del doc 16** conserva a propósito
  su periodo de análisis 1982-2018 (baseline 1991-2020): esta re-ejecución
  solo amplía la ventana del walk-forward.

## Reproducir

```bash
uv run python -m mal_data_climate.ml.eani_cani --real
uv run python -m mal_data_climate.ml.atlantic_gradient --real
uv run python -m mal_data_climate.ml.enso_flavors --real
# o con un subset concreto, sin tocar el defecto:
#   ... --real --sst-path data/raw/sst/oisst_v21_monthly_atlantic_40W20E_10S10N_1982-2020.nc
```
