Feature: Híbrido estadístico-dinámico con SEAS5 para el año 1

  Scenario: S1 — SEAS5 integrado vía CDS (misma auth que ERA5)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then SEAS5 integrado vía CDS (misma auth que ERA5)

  Scenario: S2 — SEAS5 usado para meses 1-12, Markov×ENSO para meses 13-24
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then SEAS5 usado para meses 1-12, Markov×ENSO para meses 13-24

  Scenario: S3 — SEAS5 como tercer miembro del ensemble (λ_fusion con w OOS)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then SEAS5 como tercer miembro del ensemble (λ_fusion con w OOS)

  Scenario: S4 — Skill del año 1 mejorado vs Markov solo
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Skill del año 1 mejorado vs Markov solo

  Scenario: S5 — Referencia en docs/knowledge/references/2021_COPERNICUS_SEAS5.md
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Referencia en docs/knowledge/references/2021_COPERNICUS_SEAS5.md
