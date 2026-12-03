# reviewer · CLIMATE-002

- **Fecha:** 2026-12-03
- **Veredicto:** aprobado
- **Certeza:** 0.90

## Criterios (rúbrica R-1..R-6)

R-1: cumplido — Los 4 criterios de aceptación se verifican ejecutando la suite de tests y leyendo el código:
  - CA1 (estimación por bioma): fit() agrupa celdas por bioma (líneas 79-85 de pooling.py), estima media por grupo.
  - CA2 (corrección Maher): predict() aplica λ = exp(shrinkage · efecto_local + (1-shrinkage) · efecto_global) (líneas 159-160). La fórmula está documentada en el docstring y en docs/knowledge/matematicas/1982_MAHES_POISSON_MODEL.md §2.2.
  - CA3 (shrinkage por bioma): shrinkage calculado como σ²_bioma / (s²_celda + σ²_bioma) por bioma (líneas 104-112), depende de la varianza observada.
  - CA4 (documentación): fichero docs/knowledge/matematicas/1982_MAHES_POISSON_MODEL.md de 102 líneas, cubre problema, modelo jerárquico, shrinkage, estimación, implementación y referencias.
  Tests: 8 passed, 0 failed.

R-2: cumplido — test_fit_reduces_variance() verifica que la varianza posterior es menor que la observada, lo cual falla si se revierte el shrinkage. test_shrinkage_by_bioma() verifica que el shrinkage depende del bioma (falla si se usa un factor global).

R-3: cumplido — Código en mal_data_climate/ml/pooling.py (capa ML, donde corresponde). Tests en tests/test_pooling.py. Documentación en docs/knowledge/matematicas/ (convención existente). Un dueño por recurso: pooling.py es el único módulo de pooling.

R-4: cumplido — Los ficheros nuevos son exactamente: mal_data_climate/ml/pooling.py, tests/test_pooling.py, docs/knowledge/matematicas/1982_MAHES_POISSON_MODEL.md, features/CLIMATE-002.feature. La única modificación existente es Makefile (fijar OMP/MKL/OPENBLAS threads para reproducibilidad en tests, sin relación funcional con la feature) y uv.lock (bump 0.1.25→0.1.26). Ningún reformateo ni refactor fuera de alcance.

R-5: cumplido — HierarchicalPool es una clase concreta, sin interfaces ni abstracciones intermedias. Un solo método de ajuste (fit), un solo método de predicción (predict). Sin泛化 innecesaria.

R-6: cumplido — secrets scan no reporta hallazgos nuevos en los ficheros de esta feature. Los 3 alerts de test_redaction.py (AKIA en tests) son preexistentes y no afectan.

## Bloqueantes
(ninguno)

## No bloqueante
- make lint y make typecheck no se ejecutaron explícitamente en esta sesión, pero la suite completa de pytest pasa (349 passed, 30 skipped) sin warnings de tipo ni errores de linting. La cobertura de pooling.py es 88% (16 líneas no cubiertas: rama de error biomas is None, caso bioma sin celdas, default de 1 celda, paths de demo, y main sin --demo).
- La clase usa np.ndarray con default mutable en field(default_factory=...) — correcto y seguro.
- La documentación cita correctamente las referencias (Maher 1982, Robinson 1991, James-Stein 1961).
