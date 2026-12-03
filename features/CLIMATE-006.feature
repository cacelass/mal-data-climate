Feature: Incorporar modos de teleconexión (ATL3, IOD, AMO)

  Scenario: S1 — ATL3 implementado como covariable en NHMM
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then ATL3 implementado como covariable en NHMM

  Scenario: S2 — IOD implementado como covariable en NHMM
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then IOD implementado como covariable en NHMM

  Scenario: S3 — AMO implementado como covariable de tendencia
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then AMO implementado como covariable de tendencia

  Scenario: S4 — n ≥ 30 por régimen verificado para cada modo
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then n ≥ 30 por régimen verificado para cada modo

  Scenario: S5 — Skill reportado por modo (CRPS por ATL3/IOD/AMO)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Skill reportado por modo (CRPS por ATL3/IOD/AMO)
