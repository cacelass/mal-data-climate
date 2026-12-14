Feature: Corpus de conocimiento al día

  Scenario: S1 — uv run python -m agents --json run rag refresh --dry-run devuelve success=true con un informe: papers nuevos detectados y estado de cada fuente
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then uv run python -m agents --json run rag refresh --dry-run devuelve success=true con un informe: papers nuevos detectados y estado de cada fuente

  Scenario: S2 — Cada fuente de docs/knowledge/sources.json queda marcada como vigente o superada con su motivo escrito (versión más reciente en arXiv, reemplazada por un paper nuevo, o caída)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Cada fuente de docs/knowledge/sources.json queda marcada como vigente o superada con su motivo escrito (versión más reciente en arXiv, reemplazada por un paper nuevo, o caída)

  Scenario: S3 — Todo paper nuevo relevante queda en docs/knowledge/papers/ en markdown (HTML de arXiv o PDF convertido) e indexado en el RAG
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Todo paper nuevo relevante queda en docs/knowledge/papers/ en markdown (HTML de arXiv o PDF convertido) e indexado en el RAG

  Scenario: S4 — uv run python -m agents --json run rag search --query "<tema del corpus>" --file_type knowledge encuentra contenido indexado
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then uv run python -m agents --json run rag search --query "<tema del corpus>" --file_type knowledge encuentra contenido indexado

  Scenario: S5 — Los topics derivados de references/00-objetivo.md quedan reflejados en sources.json (o se documenta por escrito por qué no)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Los topics derivados de references/00-objetivo.md quedan reflejados en sources.json (o se documenta por escrito por qué no)

  Scenario: S6 — docs/knowledge/sources.json tiene actualizada la fecha de última verificación
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then docs/knowledge/sources.json tiene actualizada la fecha de última verificación

  Scenario: S7 — ./init.sh termina con ENTORNO LISTO
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then ./init.sh termina con ENTORNO LISTO
