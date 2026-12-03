# reviewer · CLIMATE-008

- **Fecha:** 2026-12-03
- **Veredicto:** aprobado
- **Certeza:** 0.90

## Criterios (rúbrica R-1..R-6)

R-1: cumplido — evidencia: pytest muestra 9 passed para `tests/test_particle_filter.py`. Cada criterio de aceptación tiene test asociado:
  - C1 (miembros completos): `test_simulate_initial` verifica `pf.particles.shape == (20, 100)` con valores en `[0, K)`. La trayectoria completa se guarda, no solo percentiles.
  - C2 (re-weighting mensual): `test_update_weights` llama `pf.update_weights(observations, emission_fn)` con observaciones simuladas; `test_multiple_monthly_updates` hace bucle mensual `range(30, 365, 30)`.
  - C3 (peso proporcional a log-likelihood): `emission_fn` devuelve `-0.5 * ((obs - mu[state]) / sigma)^2` (log-likelihood gaussiano); `update_weights` suma `log(weights) += emission_fn(...)` (línea 78 del source).
  - C4 (corrección 12-18 meses): `test_correct_with_observation` aplica `pf.correct_with_observation(observed, step=10)` y verifica que pesos se normalizan. `main --demo` aplica actualización mensual en pasos 30, 60, 90...
  - C5 (PDF dinámico): `test_predict_pdf` verifica `pdf["pdf"].sum() == 1.0` y `predict_pdf` devuelve dict con PDF por estado, invocable en cualquier paso.

R-2: cumplido — 9 tests unitarios cubren cada método público. Si se revierte `particle_filter.py`, todos fallan. Tests: simulate_initial, update_weights, resample, predict_pdf, correct_with_observation, accuracy, from_to_dict, main_demo, multiple_monthly_updates.

R-3: cumplido — `mal_data_climate/ml/particle_filter.py` (nuevo, dentro del paquete ML), `tests/test_particle_filter.py` (tests junto a otros tests). No toca módulos ajenos.

R-4: cumplido — diff solo contiene los dos ficheros nuevos. Sin reformateos ni cambios en código preexistente. Los cambios de `featureslist.json`, `current.md`, `uv.lock` son infraestructura del arnés, no código de producto.

R-5: cumplido — `ParticleFilter` es una sola clase concreta. No hay interfaces, ABCs, ni factory functions. `to_dict`/`from_dict` son serialización, no abstracción anticipada (caso de uso real de persistencia).

R-6: cumplido — `secrets scan` devuelve hallazgos en `agents/tests/test_redaction.py` (preexistente, claves de test de la suite de redacción), NO en `particle_filter.py` ni `test_particle_filter.py`. Ambos ficheros nuevos pasan limpio.

## Bloqueantes
(ninguno)

## No bloqueante
- `main --demo` usa un bucle `for i in range(self.n_particles)` anidado dentro de `for t in range(self.n_steps - 1)` en `simulate_initial` — O(N*T) que escala cuadráticamente. Para 100 partículas × 365 pasos son ~36k iteraciones de Python puro. No es bloqueante (CLIMATE-008 no requiere rendimiento en tiempo real), pero es un candidato a optimización si en el futuro se necesitan >500 partículas.
- `correct_with_observation` usa un `likelihood_fn` por defecto con ponderación fija (1.0 si acierta, 0.1 si no). En producción se sustituirá por un likelihood gaussiano basado en CHIRPS. El comportamiento por defecto es razonable como fallback.
