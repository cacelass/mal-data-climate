Feature: Unificación del pipeline principal: deprecando main.py genérico

  Scenario: S1 — Inventario completo de módulos en docs/inventory_modules.md
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Inventario completo de módulos en docs/inventory_modules.md

  Scenario: S2 — Estructura objetivo creada (download/, ingest/, features/, models/, evaluation/, export/)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Estructura objetivo creada (download/, ingest/, features/, models/, evaluation/, export/)

  Scenario: S3 — Pipeline único funcional: python -m mal_data_climate.pipeline --help
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Pipeline único funcional: python -m mal_data_climate.pipeline --help

  Scenario: S4 — main.py genérico deprecado (movido a examples/ o eliminado)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then main.py genérico deprecado (movido a examples/ o eliminado)

  Scenario: S5 — Tests de regresión pasando para cada componente migrado
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Tests de regresión pasando para cada componente migrado

  Scenario: S6 — Documentación de API pública actualizada
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Documentación de API pública actualizada
