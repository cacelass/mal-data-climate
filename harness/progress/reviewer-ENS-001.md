# reviewer · ENS-001

- **Fecha:** 2026-12-14
- **Veredicto:** aprobado
- **Certeza:** 0.85

## Criterios (rubrica R-1..R-6)
R-1: cumplido — (1) estimate_transition_matrix con Dirichlet documentado (formula Pij=(Cij+alpha)/(sum+3alpha), fila no observada uniforme) + validate_transition_matrix (3x3, finitos, >=0, filas suman 1); tests de conteos a mano, fila uniforme y rechazo de matrices malas. (2) generate_phase_trajectories N x 24 determinista + scenario_probabilities (dominante modal, suma 1; fixture independiente: Nina 0.203 / Neutral 0.420 / Nino 0.378). (3) propagate_precipitation ensemble-de-ensembles: member_trajectory por repeticion, fase y ruido comun compartidos por miembro; verificacion independiente por cocientes con cell_noise_cv=0: ratio mismo bioma =1 (maxerr 0.0) y ratio cross-bioma = factor_ratio (maxerr 2.2e-16). (4) evaluate_by_horizon ventanas 1-3 / 3-12 / 12-24 (particion 1-3,4-12,13-24) con skill MAE y CRPS vs climatologia; fixture independiente skillMAE 0.205 -> 0.076 -> -0.069 y skillCRPS 0.441 -> 0.397 -> 0.246 (decaimiento monotono). CRPS independiente vs brute-force (otra semilla/forma): max|impl-brute| = 1.8e-15. (5) docs/references/09-enso-24m.md: >12m = proyeccion condicional, no prediccion (tabla de regimenes y seccion dedicada). Comandos acotados ejecutados por el reviewer: pytest tests/test_enso_scenarios.py -q = 21 passed; ruff check en modulo+tests = All checks passed; mypy --strict en el modulo = Success, no issues. Demo ejecutada: cabecera DEMO SINTETICA / datos inventados etiquetada, coherencia intra 0.955 > inter 0.112, skillMAE 0.185/0.134/0.024.
R-2: cumplido — tests/test_enso_scenarios.py (21) muerde al revertir: determinismo por semilla (igual/distinta), cocientes espaciales con ruido por celda 0 (fallaria si el factor comun no fuera compartido), CRPS vs brute-force, conteos Dirichlet a mano y decaimiento monotono de skill con skill corto >0.
R-3: cumplido — logica en mal_data_climate/ml/enso_scenarios.py, tests en tests/, doc en docs/references/; funciones puras salvo rng local con semilla, sin estado global ni escritura a recursos ajenos.
R-4: cumplido — acotado a los 3 ficheros de la feature: git status --short sobre esas rutas muestra solo esos 3 ficheros nuevos (??), sin diff en otros ficheros de ENS-001; resto de features ignorado por encargo (agentes en paralelo).
R-5: cumplido — sin interfaces/ABC ni abstracciones anticipadas; dataclasses concretas (EnsoThresholds, EnsemblePrecipitation, HorizonSkill) y factores por defecto concretos e ilustrativos.
R-6: cumplido — grep acotado a los 3 ficheros sin rutas absolutas (/home/, /Users/) ni patrones de secreto (password/secret/api_key/token/PRIVATE/AKIA): No matches found en los 3; ruff en verde.

## Bloqueantes
Ninguno dentro de la verificacion acotada encargada (sin suite completa ni gate por agentes en paralelo y feature aun pending).

## No bloqueante
- Honestidad sintetica correcta pero limite real: la verdad de evaluacion se genera con el mismo modelo de propagacion; docs Limitaciones lo declara (demuestra coherencia interna, no skill real; validacion honesta exige hindcast con datos observados). No hay validacion historica con ONI real: queda como trabajo posterior, no oculto.
- La tabla de regimenes de la doc (meteorologico dias-10d, estacional ~1-9m) no calca literal las etiquetas del backlog 1-3/3-12/12-24, aunque el codigo particiona 1-3/4-12/13-24 sin solapes y >12m si queda etiquetado como proyeccion condicional. Mejorable en redaccion, no bloqueante.
- Probabilidad de escenario definida por fase modal dominante con desempate argmax documentado; en uso real conviene mirar tambien la ocupacion media (la propia doc lo advierte). Factores por bioma ilustrativos sin calibrar, tambien declarado.
