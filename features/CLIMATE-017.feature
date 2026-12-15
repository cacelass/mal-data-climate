Feature: Pipeline SEAS5-BCSD + fusión por bioma con sonda WDCC (fixture etiquetada)

  Scenario: S1 — Fusión BCSD (leads 0-6) + Markov×ENSO ENS-001 (7-24) con pesos lambda por bioma estimados OOS
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Fusión BCSD (leads 0-6) + Markov×ENSO ENS-001 (7-24) con pesos lambda por bioma estimados OOS

  Scenario: S2 — CRPSS de precipitación por bioma×lead 0-6 publicado en docs con valores literales de la fixture etiquetada
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then CRPSS de precipitación por bioma×lead 0-6 publicado en docs con valores literales de la fixture etiquetada

  Scenario: S3 — CRPSS de activación (probabilidad Bernoulli vs climatología de activación) por bioma×lead con el mismo gate de degradación
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then CRPSS de activación (probabilidad Bernoulli vs climatología de activación) por bioma×lead con el mismo gate de degradación

  Scenario: S4 — Gate por bioma×lead en código: CRPSS<=0 degrada a climatología y queda registrado por bioma
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Gate por bioma×lead en código: CRPSS<=0 degrada a climatología y queda registrado por bioma

  Scenario: S5 — Sonda WDCC reproducible en el módulo que documenta el login requerido (sin credenciales no hay descarga real y se dice tal cual)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Sonda WDCC reproducible en el módulo que documenta el login requerido (sin credenciales no hay descarga real y se dice tal cual)

  Scenario: S6 — Interfaz acepta arrays BCSD reales (miembros×leads×celdas) sin cambios de código cuando haya acceso
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Interfaz acepta arrays BCSD reales (miembros×leads×celdas) sin cambios de código cuando haya acceso
