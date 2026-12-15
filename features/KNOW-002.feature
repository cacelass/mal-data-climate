Feature: Refresh de topics de dominio del corpus y fuentes fundacionales superadas

  Scenario: S1 — Los 9 topics de dominio con fuentes candidatas evaluadas (descargadas o descartadas con motivo escrito) en sources.json
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Los 9 topics de dominio con fuentes candidatas evaluadas (descargadas o descartadas con motivo escrito) en sources.json

  Scenario: S2 — Fuentes superadas actualizadas a su versión vigente con motivo
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Fuentes superadas actualizadas a su versión vigente con motivo

  Scenario: S3 — rag refresh --dry-run y búsqueda --file_type knowledge verificadas tras el refresh
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then rag refresh --dry-run y búsqueda --file_type knowledge verificadas tras el refresh

  Scenario: S4 — Fecha de última verificación actualizada en sources.json
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Fecha de última verificación actualizada en sources.json
