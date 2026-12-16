Feature: Hindcast con split literal 2000-2018/2019-2024 sobre CHIRPS+ENSO reales completos

  Scenario: S1 — Serie real 2000-2024 desde caché CHIRPS + ONI real sin huecos (0 imputados)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Serie real 2000-2024 desde caché CHIRPS + ONI real sin huecos (0 imputados)

  Scenario: S2 — Split literal 228/72 meses con train < origin estricto y test anti-fuga
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Split literal 228/72 meses con train < origin estricto y test anti-fuga

  Scenario: S3 — Hindcast por bandas con horizontes 1,3,6,12,24: CRPS/skill vs climatología, PIT y block bootstrap por años
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Hindcast por bandas con horizontes 1,3,6,12,24: CRPS/skill vs climatología, PIT y block bootstrap por años

  Scenario: S4 — Skill global 2019-2024 reportado tal cual (-0,1004) y comparado con VAL-003 (-0,0532), conclusion del gate sin cambio (climatologia)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Skill global 2019-2024 reportado tal cual (-0,1004) y comparado con VAL-003 (-0,0532), conclusion del gate sin cambio (climatologia)

  Scenario: S5 — Doc 27 con procedencia, split, tabla, ERA5 como unica pieza pendiente de VAL-001 y limitaciones
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Doc 27 con procedencia, split, tabla, ERA5 como unica pieza pendiente de VAL-001 y limitaciones
