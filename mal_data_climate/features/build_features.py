

import pandas as pd
import numpy as np
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler, LabelEncoder
from sklearn.decomposition import PCA
from sklearn.cluster import KMeans
from sklearn.ensemble import IsolationForest
from sklearn.semi_supervised import LabelSpreading
import joblib
from loguru import logger
from mal_data_climate.utils.paths import PROCESSED_DATA_DIR, ARTIFACTS_DIR


COLS_TO_DROP: list = []
ORDINAL_MAPPINGS: dict = {}
LOGCOLS: list[str] = []


def preprocess_data(
    df: pd.DataFrame,
    target_col: str,
    test_size: float = 0.2,
    random_state: int = 42,
    strategy: str = "pca_clf",
    n_clusters: int = 5,
    labeled_fraction: float = 0.3,
    pca_variance: float = 0.95,
):
    """
    Pipeline híbrido: preprocesado base + transformación según estrategia.

    Estrategias
    -----------
    'pca_clf'         → Escala → PCA → split → listo para clasificador.
                        Conserva `pca_variance` de la varianza (default 95%).

    'umap_clf'        → Escala → UMAP 2D → split → listo para clasificador.
                        Reducción no lineal; captura estructuras complejas.
                        Requiere: pip install umap-learn

    'kmeans_features' → Escala → KMeans(n_clusters) → añade como nuevas features:
                        · distancia a cada centroide (n_clusters columnas)
                        · etiqueta del cluster asignado (1 columna)
                        → split → listo para clasificador.
                        Útil: el clustering captura grupos latentes del dataset.

    'iso_feature'     → Escala → IsolationForest → añade anomaly_score como
                        feature extra → split → listo para clasificador.
                        Útil: el score de anomalía tiene poder predictivo.

    'semi_supervisado'→ Escala → LabelSpreading sobre fracción sin etiqueta
                        → etiquetas propagadas → split → entrena clasificador.
                        Útil: solo `labeled_fraction` del dataset tiene labels;
                        el resto se etiqueta automáticamente.

    Returns
    -------
    X_train, X_test, y_train, y_test (arrays numpy)
    """
    print(f"--> Preprocesando datos (estrategia='{strategy}')...")
    df = df.copy()

    # ── Preprocesado base ────────────────────────────────────────────────
    n_before = len(df)
    df.drop_duplicates(inplace=True)
    if n_before - len(df):
        print(f"    Duplicados eliminados: {n_before - len(df)}")

    for col, mapping in ORDINAL_MAPPINGS.items():
        if col in df.columns:
            df[col] = df[col].map(mapping)

    cols_present = [c for c in COLS_TO_DROP if c in df.columns]
    if cols_present:
        df.drop(columns=cols_present, inplace=True)

    X = df.drop(columns=[target_col])
    y = df[target_col]

    num_cols = X.select_dtypes(include=[np.number]).columns
    cat_cols = X.select_dtypes(exclude=[np.number]).columns

    X[num_cols] = X[num_cols].fillna(X[num_cols].mean())
    for col in cat_cols:
        X[col] = X[col].fillna(X[col].mode()[0])

    # Transformación logarítmica
    X = _apply_logcols(X, LOGCOLS)

    encoders = {}
    for col in cat_cols:
        le_col = LabelEncoder()
        X[col] = le_col.fit_transform(X[col].astype(str))
        encoders[col] = le_col

    if y.dtype == object or str(y.dtype) == "category":
        le_target = LabelEncoder()
        y = pd.Series(
            le_target.fit_transform(y.astype(str)),
            index=y.index,
            name=target_col,
        )
        encoders["__target__"] = le_target
        joblib.dump(le_target, ARTIFACTS_DIR / "target_encoder.joblib")

    joblib.dump(encoders, ARTIFACTS_DIR / "encoders.joblib")
    if encoders:
        cols_encoded = [c for c in encoders if c != "__target__"]
        print(f"    Encoders guardados → encoders.joblib  ({cols_encoded})")

    # Escalar siempre antes de cualquier transformación
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)
    joblib.dump(scaler, ARTIFACTS_DIR / "scaler.joblib")
    print(f"    Scaler guardado → scaler.joblib")

    # ── Transformación según estrategia ──────────────────────────────────
    if strategy == "pca_clf":
        X_final, y_final = _strategy_pca(X_scaled, y.values, pca_variance)

    elif strategy == "umap_clf":
        X_final, y_final = _strategy_umap(X_scaled, y.values)

    elif strategy == "kmeans_features":
        X_final, y_final = _strategy_kmeans_features(X_scaled, y.values, n_clusters, random_state)

    elif strategy == "iso_feature":
        X_final, y_final = _strategy_iso_feature(X_scaled, y.values)

    elif strategy == "semi_supervisado":
        X_final, y_final = _strategy_semi_supervised(X_scaled, y.values, labeled_fraction, random_state)

    else:
        raise ValueError(f"Estrategia desconocida: '{strategy}'. "
                         f"Opciones: pca_clf | umap_clf | kmeans_features | iso_feature | semi_supervisado")

    # ── Split estratificado ───────────────────────────────────────────────
    # Guardar nombres de features originales (antes de PCA/UMAP) para test_model()
    joblib.dump(list(X.columns), ARTIFACTS_DIR / "feature_names.joblib")
    print(f"    feature_names.joblib guardado ({len(X.columns)} features)")


    X_train, X_test, y_train, y_test = train_test_split(
        X_final, y_final, test_size=test_size, random_state=random_state,
        stratify=y_final,
    )


    print(f"    Train: {X_train.shape} | Test: {X_test.shape}")
    pd.DataFrame(X_train).to_csv(PROCESSED_DATA_DIR / "X_train.csv", index=False)
    pd.DataFrame(X_test).to_csv(PROCESSED_DATA_DIR  / "X_test.csv",  index=False)
    pd.Series(y_train).to_csv(PROCESSED_DATA_DIR / "y_train.csv", index=False)
    pd.Series(y_test).to_csv(PROCESSED_DATA_DIR  / "y_test.csv",  index=False)

    return X_train, X_test, y_train, y_test


# ── Estrategias privadas ─────────────────────────────────────────────────────

def _strategy_pca(X_scaled, y, pca_variance):
    """PCA → conserva `pca_variance` de la varianza total."""
    pca = PCA(n_components=pca_variance, random_state=42)
    X_pca = pca.fit_transform(X_scaled)
    joblib.dump(pca, ARTIFACTS_DIR / "pca.joblib")
    n_comp  = pca.n_components_
    var_exp = pca.explained_variance_ratio_.sum()
    print(f"    PCA: {X_scaled.shape[1]} → {n_comp} componentes ({var_exp:.1%} varianza) → pca.joblib")
    return X_pca, y


def _strategy_umap(X_scaled, y, n_components=2):
    """
    UMAP: reducción no lineal a `n_components` dimensiones.

    Ventajas sobre PCA:
      - Captura estructuras no lineales (manifolds)
      - Mejor separación visual de clusters
      - Más útil cuando PCA pierde información relevante

    Parámetros clave de UMAP:
      n_neighbors (15): más alto → estructura global; más bajo → local
      min_dist (0.1): más alto → puntos más dispersos en el embedding
    """
    try:
        import umap
    except ImportError:
        raise ImportError("Instala umap-learn: uv add umap-learn")

    reducer = umap.UMAP(
        n_components=n_components,
        n_neighbors=15,
        min_dist=0.1,
        random_state=42,
        verbose=True,
    )
    X_umap = reducer.fit_transform(X_scaled)
    joblib.dump(reducer, ARTIFACTS_DIR / "umap.joblib")
    print(f"    UMAP: {X_scaled.shape[1]} → {n_components}D → umap.joblib")
    return X_umap, y


def _strategy_kmeans_features(X_scaled, y, n_clusters, random_state):
    """
    KMeans como extractor de features.

    Añade al dataset original:
      · cluster_0 ... cluster_{k-1}: distancia euclidiana a cada centroide
      · cluster_label: índice del cluster asignado (como feature numérica)

    ¿Por qué funciona?
      El clustering captura la estructura global del espacio de features.
      La distancia a cada centroide codifica "qué tan cerca está cada punto
      de cada grupo", lo que puede ser muy informativo para el clasificador.
    """
    km = KMeans(n_clusters=n_clusters, init="k-means++", n_init=10, random_state=random_state)
    km.fit(X_scaled)
    joblib.dump(km, ARTIFACTS_DIR / "kmeans_feature.joblib")

    dists  = km.transform(X_scaled)                        # (n, k)
    labels = km.labels_.reshape(-1, 1).astype(float)       # (n, 1)
    X_new  = np.hstack([X_scaled, dists, labels])

    print(f"    KMeans({n_clusters}) features: {X_scaled.shape[1]} → {X_new.shape[1]} columnas")
    print(f"    Distribución clusters: {dict(zip(*np.unique(km.labels_, return_counts=True)))}")
    return X_new, y


def _strategy_iso_feature(X_scaled, y, contamination=0.05):
    """
    IsolationForest → añade anomaly_score como feature extra.

    El anomaly score es negativo para outliers (más negativo = más raro).
    Si los outliers tienen un comportamiento diferente para el target,
    este score puede mejorar la predicción del clasificador.
    """
    iso = IsolationForest(
        contamination=contamination, n_estimators=200, random_state=42, n_jobs=-1
    )
    iso.fit(X_scaled)
    joblib.dump(iso, ARTIFACTS_DIR / "isolation_forest.joblib")

    scores = iso.decision_function(X_scaled).reshape(-1, 1)  # (n, 1)
    X_new  = np.hstack([X_scaled, scores])

    n_out  = (iso.predict(X_scaled) == -1).sum()
    print(f"    IsolationForest: {n_out} outliers ({n_out/len(X_scaled):.1%}) | "
          f"score añadido como feature → {X_new.shape[1]} columnas")
    return X_new, y


def _strategy_semi_supervised(X_scaled, y, labeled_fraction, random_state):
    """
    LabelSpreading: propaga etiquetas desde datos etiquetados al resto.

    Simula un escenario real donde solo tienes labels para una fracción
    del dataset. El algoritmo propaga las etiquetas por el grafo de similitud.

    ⚠ Esta estrategia modifica y, ya que el y resultante incluye las
      etiquetas propagadas para las muestras que originalmente eran -1.
    """
    rng = np.random.default_rng(random_state)
    y_semi = y.copy().astype(int)

    # Marcar la fracción no etiquetada con -1 (convención de scikit-learn)
    n_unlabeled = int(len(y) * (1 - labeled_fraction))
    unlabeled_idx = rng.choice(len(y), size=n_unlabeled, replace=False)
    y_semi[unlabeled_idx] = -1

    n_labeled = (y_semi != -1).sum()
    print(f"    Semi-supervisado: {n_labeled} etiquetados, {n_unlabeled} sin etiquetar")

    ls = LabelSpreading(kernel="rbf", alpha=0.2, max_iter=100, n_jobs=-1)
    ls.fit(X_scaled, y_semi)
    y_propagated = ls.transduction_.astype(int)
    joblib.dump(ls, ARTIFACTS_DIR / "label_spreading.joblib")

    # Cuántas etiquetas se han propagado con éxito
    changed = (y_propagated != y).sum()
    print(f"    LabelSpreading: {changed} etiquetas propagadas/corregidas")
    return X_scaled, y_propagated


def process_input(df_new: pd.DataFrame) -> np.ndarray:
    """
    Preprocesa un DataFrame nuevo para inferencia (híbrido).

    Aplica scaler, encoders y la transformación dimensional guardada
    en artifacts/ (PCA, UMAP, KMeans-features o IsolationForest).

    Parameters
    ----------
    df_new : DataFrame con las mismas columnas que el dataset original
             (sin columna objetivo).

    Returns
    -------
    np.ndarray transformado listo para predict().
    """
    scaler_path = ARTIFACTS_DIR / "scaler.joblib"
    enc_path    = ARTIFACTS_DIR / "encoders.joblib"

    if not scaler_path.exists():
        raise FileNotFoundError(
            f"scaler.joblib no encontrado en {ARTIFACTS_DIR}. "
            "Ejecuta make features primero."
        )

    scaler   = joblib.load(scaler_path)
    encoders = joblib.load(enc_path) if enc_path.exists() else {}

    df = df_new.copy()

    # Mismo orden que preprocess_data: ordinal → drop → imputar → log → encode
    for col, mapping in ORDINAL_MAPPINGS.items():
        if col in df.columns:
            df[col] = df[col].map(mapping)

    cols_present = [c for c in COLS_TO_DROP if c in df.columns]
    if cols_present:
        df.drop(columns=cols_present, inplace=True)

    num_cols = df.select_dtypes(include=[np.number]).columns
    df[num_cols] = df[num_cols].fillna(df[num_cols].mean())

    df = _apply_logcols(df, LOGCOLS)

    # Imputar nulos en categóricas antes de codificar
    cat_cols = df.select_dtypes(include=["object", "category"]).columns
    for col in cat_cols:
        df[col] = df[col].fillna(df[col].mode()[0] if not df[col].mode().empty else "desconocido")

    for col, le in encoders.items():
        if col == "__target__":
            continue
        if col in df.columns:
            try:
                df[col] = le.transform(df[col].astype(str))
            except ValueError:
                unseen = set(df[col].astype(str)) - set(le.classes_)
                print(f"  ⚠ Categorías no vistas en '{col}': {unseen}. Asignando '{le.classes_[0]}'.")
                df[col] = df[col].astype(str).map(
                    lambda x: x if x in le.classes_ else le.classes_[0]
                )
                df[col] = le.transform(df[col].astype(str))

    X_scaled = scaler.transform(df).astype(np.float32)

    # Aplicar la misma transformación dimensional usada en el entrenamiento
    for artifact, tfn in [
        ("pca.joblib",              lambda m, X: m.transform(X)),
        ("umap.joblib",             lambda m, X: m.transform(X)),
        ("kmeans_feature.joblib",   lambda m, X: np.hstack([
                                        X, m.transform(X),
                                        m.predict(X).reshape(-1, 1).astype(float)
                                    ])),
        ("isolation_forest.joblib", lambda m, X: np.hstack([
                                        X, m.decision_function(X).reshape(-1, 1)
                                    ])),
    ]:
        path = ARTIFACTS_DIR / artifact
        if path.exists():
            art    = joblib.load(path)
            X_scaled = tfn(art, X_scaled)
            logger.debug(f"process_input: {artifact} → shape {X_scaled.shape}")
            break

    return np.asarray(X_scaled)



def _apply_logcols(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    """
    Aplica transformación logarítmica np.log1p() a las columnas indicadas.
    Configura LOGCOLS en la sección de constantes de este fichero.
    """
    if not cols:
        return df
    df = df.copy()
    applied, skipped = [], []
    for col in cols:
        if col not in df.columns:
            skipped.append(col)
            continue
        if df[col].min() < 0:
            offset = -df[col].min() + 1
            df[col] = np.log1p(df[col] + offset)
            logger.warning(f"logcols | '{col}' tiene valores negativos → offset {offset:.4f} aplicado")
        else:
            df[col] = np.log1p(df[col])
        applied.append(col)
    if applied:
        logger.info(f"logcols | log1p aplicado → {applied}")
    if skipped:
        logger.warning(f"logcols | columnas no encontradas (ignoradas) → {skipped}")
    return df


