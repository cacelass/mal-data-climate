Feature: Pipeline hindcast walk-forward ejecutable con fixture sintética etiquetada

  Scenario: S1 — Walk-forward sin fuga temporal verificable (perturbar el futuro no cambia la predicción en el origen)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Walk-forward sin fuga temporal verificable (perturbar el futuro no cambia la predicción en el origen)

  Scenario: S2 — CRPS y skill S=1-CRPS_model/CRPS_clim por horizonte (1,3,6,12,24m), bioma y estación
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then CRPS y skill S=1-CRPS_model/CRPS_clim por horizonte (1,3,6,12,24m), bioma y estación

  Scenario: S3 — PIT de calibración y block bootstrap temporal determinista
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then PIT de calibración y block bootstrap temporal determinista

  Scenario: S4 — models/baseline_metrics_real.json generado con source synthetic_fixture etiquetado honestamente (nunca real sin serlo)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then models/baseline_metrics_real.json generado con source synthetic_fixture etiquetado honestamente (nunca real sin serlo)

  Scenario: S5 — run_hindcast acepta arrays reales (fechas, precip por bioma, ENSO) sin cambios de código
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then run_hindcast acepta arrays reales (fechas, precip por bioma, ENSO) sin cambios de código

  Scenario: S6 — Limitaciones escritas: skill sobre fixture no demuestra skill real
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Limitaciones escritas: skill sobre fixture no demuestra skill real
