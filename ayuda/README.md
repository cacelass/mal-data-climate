# Ayuda

Carpeta para recursos de referencia del proyecto. Papers, cheatsheets, notas
metodológicas o cualquier documentación de apoyo que no forme parte del código.

---

## Comandos esenciales

```bash
# Entorno
uv sync --extra dev --extra hibrido
source .venv/bin/activate

# Pipeline
make run          # main.py completo
make data         # solo carga/preproceso de datos
make train        # solo entrenamiento
make predict      # solo predicciones → reports/

# Calidad
make test         # pytest completo
make smoke        # tests de humo (rápidos)
make lint         # ruff check
make format       # ruff format

# Debug de rendimiento
make profile      # cProfile → reports/profile.prof
                  # luego: snakeviz reports/profile.prof

# Limpieza
make clean        # __pycache__ y cachés
make clean-models # borra .joblib / .pt
make clean-all    # todo

```

---

## Tipo de ML: `hibrido` · Tarea: `clasificacion`













### Estrategias híbridas

| Estrategia | Descripción |
|---|---|
| `pca_clf` | PCA → reduce dimensiones → clasificador |
| `umap_clf` | UMAP (no lineal) → clasificador |
| `kmeans_features` | Distancias a centroides → features adicionales → clasificador |
| `iso_feature` | Anomaly score (IsolationForest) → feature → clasificador |
| `semi_supervisado` | LabelPropagation/LabelSpreading con datos parcialmente etiquetados |

Edita `STRATEGY` en `main.py` para cambiar la estrategia.


---

## Estructura de outputs

```
reports/
├── figures/
│   ├── cm_<modelo>.png        # matriz de confusión
│   └── proba_dist_*.png     # distribución de probabilidades (binario)
└── resultados.csv            # métricas comparativas
```

---

> Esta carpeta no se publica ni se incluye en el paquete. Es solo un espacio de trabajo local.