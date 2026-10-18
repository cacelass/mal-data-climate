# mal-data-climate

![Python](https://img.shields.io/badge/Python-3.12+-blue?logo=python&logoColor=white)
![ML Type](https://img.shields.io/badge/ML-Hybrid-orange)
![Version](https://img.shields.io/badge/Version-0.1.0-green)
![Author](https://img.shields.io/badge/Author-David%20Fierrez%20Mazuera-blueviolet)
![Template](https://img.shields.io/badge/Generado%20con-dskit-58a6ff?logo=github)

> Pipeline de datos climáticos para la eliminación de la malaria en Ghana:
> proyecta, mes a mes durante 24 meses, la probabilidad de activación
> (agua ≥ 7–14 días) de cada depresión del DEM como capa de hábitat del SDSS.

**Tipo de ML:** `hibrido`
**Autor:** David Fierrez Mazuera
**Versión:** 0.1.0 · XGBoost ✓ · LightGBM ✓

---

## Tabla de contenidos

- [Estructura del proyecto](#estructura-del-proyecto)
- [Inicio rápido](#inicio-rápido)
- [Arnés de IA](#arnés-de-ia)
- [Sistema de agentes](#sistema-de-agentes)

---

## Estructura del proyecto

```
mal_data_climate/
├── data/
│   ├── raw/            ← datos originales (nunca modificar)
│   ├── interim/        ← datos en proceso
│   └── processed/      ← datos listos para modelar
├── models/             ← modelos entrenados (.joblib / .pt)
│   └── artifacts/      ← encoders, scalers, etc.
├── notebooks/
│   ├── 0-0-...-Descargadatos.ipynb
│   ├── 0-1-...-ProcesamientoDatos.ipynb
│   └── 0-2-...-Ejecucion.ipynb
├── reports/figures/    ← gráficos generados
├── mal_data_climate/
│   ├── data/           make_dataset.py
│   ├── features/       build_features.py
│   ├── models/         train_model.py · predict_model.py
│   ├── visualization/  visualize.py
│   └── utils/          paths.py
├── tests/
├── harness/progress/           ← memoria del arnés (tarea actual + histórico)
├── docs/                       ← documentación unificada (source/ de Sphinx, vault y corpus)
│   ├── knowledge/              ← corpus de conocimiento profundo (consulta con rag search)
│   └── vault/                  ← bóveda Obsidian del proyecto (opcional)
├── .rag-index/                 ← índice vectorial ChromaDB (generado, no se versiona)
├── AGENTS.md           ← protocolo del arnés: punto de entrada de la IA
├── init.sh             ← la puerta: ¿se puede trabajar?
├── harness/featureslist.json   ← backlog con criterios de aceptación
├── main.py             ← pipeline completo
├── Makefile
└── pyproject.toml
```

---

## Arnés de IA

El proyecto trae un **arnés** (*harness*): un entorno dentro del propio
repositorio que gobierna cómo trabaja un agente de IA sobre él. No es un
chatbot — es un ciclo con puerta de entrada, backlog y verificación.

```
./init.sh → harness/progress/ → harness/featureslist.json → implementar → revisar → done → commit_feature
    │
    └── si falla: el agente PARA. No se trabaja sobre un proyecto roto.
```

Funciona con **cualquier asistente**: `AGENTS.md` es la fuente única de reglas y
`CLAUDE.md` solo apunta a él, sin duplicar nada. Los cuatro subagentes se
escriben una vez en `.opencode/agents/` y `make assistants-sync` los espeja a
`.claude/agents/` con el formato que espera Claude Code.

| Pieza | Qué hace |
|-------|----------|
| `AGENTS.md` | Punto de entrada. Lo primero que lee cualquier agente |
| `init.sh` | Verifica entorno, ficheros del arnés y que los tests pasan |
| `harness/featureslist.json` | Qué hay que hacer, con criterios de aceptación explícitos |
| `harness/progress/` | Memoria fuera de la ventana de contexto: tarea actual e histórico |
| `.opencode/agents/` | `lider`, `explorer`, `implementer`, `reviewer` |

```bash
make init            # ¿se puede trabajar?
make harness-check   # solo estructura, sin tests
make backlog         # estado de las features
```

Y para arrancar el ciclo en tu asistente:

> Lee `AGENTS.md` y sigue el protocolo: ejecuta `./init.sh`, lee `harness/progress/` y
> elige la primera feature pendiente.

**La regla que no se salta:** ninguna feature se marca `done` sin que
`./init.sh` pase en verde. El agente demuestra su trabajo, no lo declara.

**Cierre de feature:** al terminar, `git commit_feature` sube el patch de la
versión, actualiza el CHANGELOG y propone el commit (`--dry-run` primero, con
confirmación tuya antes de ejecutarlo). El push siempre es decisión tuya.

El protocolo completo está en [`AGENTS.md`](AGENTS.md).

## Corpus de conocimiento profundo

El RAG indexa también `docs/knowledge/`: teoría profunda de matemáticas,
estadística, probabilidad, matrices, algoritmos y su aplicación, e ingeniería
del código — lo que el `lider` consulta antes de aconsejar. Búscalo en
lenguaje natural y mantenlo al día con `rag refresh` (puedes acotar los temas
a la pregunta del proyecto con `--topics` o `--from-objective`):

```bash
make index-rag                                       # construir el índice
uv run python -m agents --json run rag search --query "regularización L1 vs L2" --file_type knowledge
uv run python -m agents --json run rag refresh --dry-run   # papers nuevos + fuentes superadas
uv run python -m agents --json run rag refresh             # descarga y reindexa
```







## Inicio rápido

```bash
# 1. Instalar dependencias
make setup

# 2. Activar entorno
source .venv/bin/activate

# 3. Colocar datos en data/raw/ y editar DATA_FILE / TARGET_COL en main.py

# 4. Explorar con notebooks
invoke lab

# 5. Pipeline completo
python main.py
```

Consulta el archivo `ayuda` para más detalles.

## Sistema de agentes

Este proyecto incluye un sistema de **agentes autónomos** que automatizan
tareas de desarrollo: git, tests, documentación, CI/CD, dependencias, revisión
de código, secretos y más. Todos los agentes son agnósticos de proveedor de IA
y se ejecutan vía comandos de shell.

```bash
# Listar agentes disponibles
uv run python -m agents list

# Ejecutar un agente (ej: análisis de dependencias)
uv run python -m agents run dependency check_outdated
```

Ver `AGENTS.md` para la documentación completa del sistema.



---

Template generado con https://github.com/cacelass/dskit
