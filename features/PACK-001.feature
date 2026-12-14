Feature: Empaquetado correcto: setuptools find_packages y wheel verificable

  Scenario: S1 — pyproject.toml usa [tool.setuptools.packages.find] con include=[mal_data_climate*]
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then pyproject.toml usa [tool.setuptools.packages.find] con include=[mal_data_climate*]

  Scenario: S2 — pip wheel . genera wheel con TODOS los submódulos (download, ml, data, utils, etc.)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then pip wheel . genera wheel con TODOS los submódulos (download, ml, data, utils, etc.)

  Scenario: S3 — pip install dist/*.whl instala limpio en venv aislado
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then pip install dist/*.whl instala limpio en venv aislado

  Scenario: S4 — Tests pasan ejecutando desde paquete instalado (no desde repo)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Tests pasan ejecutando desde paquete instalado (no desde repo)

  Scenario: S5 — Dependencias opcionales definidas ([dev], [ml], [geo])
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Dependencias opcionales definidas ([dev], [ml], [geo])

  Scenario: S6 — pip check sin errores
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then pip check sin errores
