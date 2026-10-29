# mal-data-climate

![Python](https://img.shields.io/badge/Python-3.12+-blue?logo=python&logoColor=white)
![ML Type](https://img.shields.io/badge/ML-Hybrid-orange)
![Version](https://img.shields.io/badge/Version-0.1.14-green)
![Author](https://img.shields.io/badge/Author-Alejandro%20Cancelas%20Chapela-blueviolet)
![Template](https://img.shields.io/badge/Generado%20con-dskit-58a6ff?logo=github)

> Pipeline de datos climáticos para la eliminación de la malaria en Ghana:
> proyecta, mes a mes durante 24 meses, la probabilidad de activación
> (agua ≥ 7–14 días) de cada depresión del DEM como capa de hábitat del SDSS.

**Tipo de ML:** `hibrido`
**Autor:** Alejandro Cancelas Chapela
**Versión:** 0.1.14 · XGBoost ✓ · LightGBM ✓

---

## Tabla de contenidos

- [Estructura del proyecto](#estructura-del-proyecto)
- [Inicio rápido](#inicio-rápido)
- [Descarga de datos crudos](#descarga-de-datos-crudos)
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
│   ├── data/           make_dataset.py · download/ (CHIRPS, ENSO, DEM, GSW)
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

**Notebooks sin rutas absolutas:** `init.sh` lee las salidas de
`notebooks/*.ipynb` y falla si alguna contiene una ruta del disco de quien
lo ejecutó (`/home/…`, `/root/…`, `/Users/…`, `C:\…`): el informe tiene que
ser reproducible en otra máquina.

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

## Descarga de datos crudos

Los datos climáticos y de contexto del proyecto (AOI de Ghana) se bajan con
un único comando. Todo queda en `data/raw/` y la trazabilidad de cada
descarga (URL, fecha, sha256, licencia) en `data/raw/manifest.json`.

```bash
# Todo: CHIRPS (1981-2024), ONI + Niño 3.4, DEM y JRC Global Surface Water
make data-download

# Solo un dataset, con AOI y año concretos
make data-download DATASET=chirps YEARS=1981-2024 BBOX="-3.5,4.5,1.5,11.5"

# Equivalente sin make
uv run python -m mal_data_climate.data.download --dataset all
uv run python -m mal_data_climate.data.download --list
```

| Dataset | Qué es | Salida |
|---------|--------|--------|
| `chirps` | Precipitación mensual acumulada, CHIRPS v2.0 (mm/mes) | `data/raw/chirps/ghana_chirps_monthly_1981_2024.nc` (NetCDF CF-1.8) |
| `chirps_daily` | Precipitación diaria, CHIRPS v2.0 (mm/día) | `data/raw/chirps/ghana_chirps_daily_2023_2024.nc` (NetCDF) |
| `enso` | ONI y SST/anomalía de Niño 3.4 (NOAA PSL) | `data/raw/enso/oni.csv`, `data/raw/enso/nina34.csv` |
| `dem` | Copernicus DEM GLO-30 (30 m) | `data/raw/dem/ghana_dem_glo30.tif` (GeoTIFF int16) |
| `gsw` | JRC Global Surface Water v1.3 (ocurrencia, 30 m) | `data/raw/jrc_gsw/ghana_gsw_<producto>.tif` (GeoTIFF uint8) |

El **diario** de CHIRPS son ~16.000 ficheros COG: no entra en `all` (que baja el
mensual) y usa 2023-2024 por defecto. Se pide a mano:

```bash
uv run python -m mal_data_climate.data.download --dataset chirps_daily
# otro rango: --years 2020-2021
```

Si el NetCDF diario ya está en disco, la CLI **no lo vuelve a bajar**: solo
regenera su entrada en `data/raw/manifest.json` (sha256, licencia CC-BY-4.0,
atribución y fecha), calculados sobre el fichero local.

Las descargas son **idempotentes**: si el fichero ya existe no se vuelve a
bajar (usa `--force` para rehacerlo). CHIRPS se lee por ventana (GDAL) en vez
de bajarse entero, así que un mes del AOI son ~6 s.

**Tope de 10 GB y datos fuera de git.** `data/` y la caché de ventanas tienen
un presupuesto de 10 GB por defecto; una escritura que lo supere se rechaza
con el tamaño actual, el entrante y el límite, y solo se permite con `--force`.
`./init.sh` comprueba el presupuesto y falla si `data/` o la caché lo pasan.
`make data-purge` vacía `data/raw`, `data/interim`, `data/processed` y la caché,
pero conserva `data/raw/manifest.json` y el catálogo de regiones; todo `data/`
está ignorado por git (solo se versionan los `.gitkeep`).

```bash
uv run python -m mal_data_climate.data.budget   # tamaño actual y tope
make data-purge                                  # libera espacio sin perder el manifest
```

**Caché reanudable de CHIRPS.** Cada mes recortado se guarda en
`data/raw/chirps/.cache/chirps_monthly_<año>_<mes>.npy` (float32, 140×100 →
~56 KB por mes; los 528 meses ocupan ~30 MB). Si la descarga se corta, al
reejecutarla continúa donde lo dejó sin volver a pedir los meses ya bajados.
`--force` invalida el caché y vuelve a bajarlo todo.

**Robustez de red.** Las URLs de Planetary Computer se firman **en serie**
(firmarlas en paralelo devolvía 429 del endpoint de SAS y tumbaba la
descarga); ante un 429 se espera el `Retry-After` que dice el servidor. La
consulta al STAC se pagina por el enlace `next` y se reintenta ante 429, 5xx
o timeout. Por defecto van 4 conexiones: con 8 el servidor de CHC se cuelga.

**Una descarga incompleta es un error, no un mosaico con huecos.** Antes un
STAC que devolvía HTTP 200 con 2 de los 44 tiles del DEM producía un GeoTIFF
con el 92,8% de nodata sin avisar. Ahora:

- la consulta al STAC comprueba que los tiles cubren el bbox pedido (±0,05° y
  ≥90% del área) y, si no, reintenta hasta 3 veces y falla diciendo cuántos
  items recibió y cuántos tiles hacían falta;
- un trozo del mosaico que no se puede leer **no** se rellena con nodata: el
  mosaico no se escribe y el error dice cuántos trozos fallaron y dónde;
- el mosaico se comprueba antes de dejarlo en disco: más del 1% de nodata
  avisa, más del 5% es un error y el fichero se borra;
- una rejilla cuyo origen tiene menos del 50% de píxeles con dato no se
  calcula: saldría una rejilla de ceros sin decir nada.

Los ficheros incompletos se escriben en un temporal y solo se renombran al
sitio definitivo cuando han pasado las comprobaciones.

ERA5 queda preparado pero no se descarga: requiere credenciales de Copernicus
CDS (`~/.cdsapirc`).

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
