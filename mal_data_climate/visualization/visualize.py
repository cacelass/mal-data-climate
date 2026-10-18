
from typing import Any
import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns
from sklearn.decomposition import PCA
from sklearn.metrics import ConfusionMatrixDisplay, confusion_matrix
from mal_data_climate.utils.paths import FIGURES_DIR

plt.style.use("ggplot")


def plot_distributions(df: pd.DataFrame, target_col: str = None) -> None:
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    num_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    if target_col in num_cols:
        num_cols.remove(target_col)
    if not num_cols:
        return
    n_cols = min(3, len(num_cols))
    n_rows = int(np.ceil(len(num_cols) / n_cols))
    fig, axes = plt.subplots(n_rows, n_cols, figsize=(6 * n_cols, 4 * n_rows))
    axes = np.array(axes).ravel()
    for i, col in enumerate(num_cols):
        if target_col and target_col in df.columns:
            for label, grp in df.groupby(target_col):
                axes[i].hist(grp[col].dropna(), bins=25, alpha=0.6, label=str(label))
            axes[i].legend(fontsize=7)
        else:
            axes[i].hist(df[col].dropna(), bins=25, alpha=0.7)
        axes[i].set_title(col, fontsize=10)
    for j in range(i + 1, len(axes)):
        axes[j].set_visible(False)
    fig.suptitle("Distribución de variables", fontsize=13)
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "distributions.png", dpi=150)
    plt.close(fig)


def plot_correlation_matrix(df: pd.DataFrame) -> None:
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    corr = df.select_dtypes(include=[np.number]).corr()
    fig, ax = plt.subplots(figsize=(max(8, len(corr) * 0.8), max(6, len(corr) * 0.7)))
    sns.heatmap(corr, annot=True, fmt=".2f", cmap="coolwarm", linewidths=0.5, ax=ax)
    ax.set_title("Matriz de correlación")
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "correlation_matrix.png", dpi=150)
    plt.close(fig)


def plot_class_balance(df: pd.DataFrame, target_col: str) -> None:
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    counts = df[target_col].value_counts()
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    counts.plot(kind="bar", ax=axes[0], color="steelblue", edgecolor="black")
    axes[0].set_title(f"Conteo por clase — {target_col}")
    axes[0].tick_params(axis="x", rotation=0)
    axes[1].pie(counts, labels=counts.index, autopct="%1.1f%%", startangle=90)
    axes[1].set_title(f"Proporción de clases — {target_col}")
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "class_balance.png", dpi=150)
    plt.close(fig)


def plot_pca_variance(pca_or_X, n_components: int = None) -> None:
    """
    Curva de varianza explicada acumulada por PCA.
    Acepta objeto PCA ya ajustado (desde artifacts/pca.joblib) o array escalado.
    """
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    from sklearn.decomposition import PCA as _PCA
    if hasattr(pca_or_X, "explained_variance_ratio_"):
        evr = pca_or_X.explained_variance_ratio_
    else:
        pca = _PCA(n_components=n_components)
        pca.fit(pca_or_X)
        evr = pca.explained_variance_ratio_
    cumvar = np.cumsum(evr)
    n = len(evr)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))
    ax1.bar(range(1, n + 1), evr * 100, color="steelblue", edgecolor="white")
    ax1.set_xlabel("Componente")
    ax1.set_ylabel("Varianza (%)")
    ax1.set_title("Varianza por componente")
    ax2.plot(range(1, n + 1), cumvar * 100, "b-o", lw=2, markersize=4)
    ax2.axhline(95, color="red",    linestyle="--", lw=1.5, label="95%")
    ax2.axhline(99, color="orange", linestyle="--", lw=1.5, label="99%")
    has_95 = np.any(cumvar >= 0.95)
    if has_95:
        idx_95 = int(np.argmax(cumvar >= 0.95))
        ax2.axvline(idx_95 + 1, color="red", lw=1, linestyle=":")
        ax2.annotate(f"d={idx_95+1}", xy=(idx_95+1, cumvar[idx_95]*100),
                     xytext=(idx_95+2, cumvar[idx_95]*100 - 5), fontsize=9, color="red")
    ax2.set_xlabel("Componentes")
    ax2.set_ylabel("Varianza acumulada (%)")
    ax2.set_title("Varianza acumulada")
    ax2.legend()
    ax2.grid(True)
    fig.suptitle("PCA — análisis de varianza", fontsize=14)
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "pca_variance.png", dpi=150)
    plt.close(fig)
    if has_95:
        print(f"    pca_variance.png guardado  (95% con d={idx_95+1})")
    else:
        print(f"    pca_variance.png guardado  (no se alcanza 95% de varianza)")


def plot_umap(X: Any, labels: Any = None, model_name: str = "UMAP") -> None:
    """
    Proyección UMAP 2D. Si se pasan labels, colorea por clase/cluster.
    Ideal para visualizar el espacio reducido antes del clasificador.
    """
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    try:
        import umap
    except ImportError:
        print("    ⚠ umap-learn no instalado. Ejecuta: uv add umap-learn")
        return
    reducer = umap.UMAP(n_components=2, n_neighbors=15, min_dist=0.1, random_state=42)
    X_2d    = reducer.fit_transform(X)
    fig, ax = plt.subplots(figsize=(9, 7))
    sc = ax.scatter(
        X_2d[:, 0], X_2d[:, 1],
        c=labels if labels is not None else "steelblue",
        cmap="tab10" if labels is not None else None,
        s=10, alpha=0.7,
    )
    if labels is not None:
        plt.colorbar(sc, ax=ax, label="Clase / Cluster")
    ax.set_title(f"{model_name} — Proyección 2D no lineal", fontsize=12)
    ax.set_xlabel("UMAP 1")
    ax.set_ylabel("UMAP 2")
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / f"umap_{model_name}.png", dpi=150)
    plt.close(fig)
    print(f"    umap_{model_name}.png guardado")


def plot_feature_importance(models: dict, feature_names: list) -> None:
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    supported = {}
    for name, model in models.items():
        est = list(model.named_steps.values())[-1] if hasattr(model, "named_steps") else model
        if hasattr(est, "feature_importances_"):
            supported[name] = (est.feature_importances_, "Importancia (Gini)")
        elif hasattr(est, "coef_"):
            coef = np.abs(est.coef_)
            supported[name] = (coef[0] if coef.ndim > 1 else coef, "Magnitud coeficiente")
    if not supported:
        return
    fig, axes = plt.subplots(1, len(supported), figsize=(8 * len(supported), 7))
    if len(supported) == 1:
        axes = [axes]
    for ax, (name, (importances, xlabel)) in zip(axes, supported.items()):
        n_imp = len(importances)
        names = feature_names[:n_imp] if len(feature_names) >= n_imp \
                else [f"feature_{i}" for i in range(n_imp)]
        df_imp = pd.DataFrame({"Feature": names, "Importance": importances}) \
                   .sort_values("Importance", ascending=False)
        sns.barplot(x="Importance", y="Feature", data=df_imp, ax=ax, orient="h")
        ax.set_title(f"Importancia — {name}")
        ax.set_xlabel(xlabel)
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "feature_importance.png", dpi=150)
    plt.close(fig)
    print("    feature_importance.png guardado")

