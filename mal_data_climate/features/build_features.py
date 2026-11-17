import pandas as pd
import numpy as np
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler, LabelEncoder
from sklearn.decomposition import PCA
from sklearn.cluster import KMeans
from sklearn.ensemble import IsolationForest
from sklearn.semi_supervised import LabelSpreading
import joblib
from typing import Any
from loguru import logger
from mal_data_climate.utils.paths import PROCESSED_DATA_DIR, ARTIFACTS_DIR


COLS_TO_DROP: list[str] = []
ORDINAL_MAPPINGS: dict[str, Any] = {}
LOGCOLS: list[str] = []


def _impute(
    df: pd.DataFrame,
    num_means: dict[str, float],
    cat_modes: dict[str, object],
) -> pd.DataFrame:
    """Rellena nulos con los valores ajustados en train (no en todo el dataset)."""
    out = df.copy()
    for col, mean in num_means.items():
        if col in out.columns:
            out[col] = out[col].fillna(mean)
    for col, mode in cat_modes.items():
        if col in out.columns:
            out[col] = out[col].fillna(mode)
    return out


def _fit_log_offsets(df: pd.DataFrame, cols: list[str]) -> dict[str, float]:
    """Offset por columna ajustado en train, para soportar valores negativos."""
    offsets: dict[str, float] = {}
    for col in cols:
        if col in df.columns and df[col].min() < 0:
            offsets[col] = float(-df[col].min() + 1)
    return offsets


def _apply_log_offsets(df: pd.DataFrame, cols: list[str], offsets: dict[str, float]) -> pd.DataFrame:
    """Aplica log1p con los offsets ajustados en train."""
    if not cols:
        return df
    out = df.copy()
    for col in cols:
        if col not in out.columns:
            continue
        offset = offsets.get(col, 0.0)
        out[col] = np.log1p(out[col] + offset)
    return out


def _encode_unseen(encoder: Any, values: Any) -> pd.Series:
    """Transforma con un encoder ajustado en train, mapeando lo no visto a la
    primera clase conocida (en vez de lanzar)."""
    series = pd.Series(values)
    known = set(getattr(encoder, "classes_", []))
    if not known:
        return pd.Series(np.zeros(len(series), dtype=int), index=series.index)
    safe = series.astype(str).where(series.astype(str).isin(known), list(known)[0])
    return pd.Series(encoder.transform(safe), index=series.index)


def _transform_with_artifact(strategy: str, X_scaled: np.ndarray) -> np.ndarray:
    """Aplica a X_test la transformacion dimensional ajustada en train."""
    if strategy == "pca_clf":
        model = joblib.load(ARTIFACTS_DIR / "pca.joblib")
        return model.transform(X_scaled)  # type: ignore[no-any-return]
    if strategy == "umap_clf":
        model = joblib.load(ARTIFACTS_DIR / "umap.joblib")
        return model.transform(X_scaled)  # type: ignore[no-any-return]
    if strategy == "kmeans_features":
        model = joblib.load(ARTIFACTS_DIR / "kmeans_feature.joblib")
        return np.hstack([X_scaled, model.transform(X_scaled), model.predict(X_scaled).reshape(-1, 1).astype(float)])
    if strategy == "iso_feature":
        model = joblib.load(ARTIFACTS_DIR / "isolation_forest.joblib")
        return np.hstack([X_scaled, model.decision_function(X_scaled).reshape(-1, 1)])
    return X_scaled


def preprocess_data(
    df: pd.DataFrame,
    target_col: str,
    test_size: float = 0.2,
    random_state: int = 42,
    strategy: str = "pca_clf",
    n_clusters: int = 5,
    labeled_fraction: float = 0.3,
    pca_variance: float = 0.95,
) -> tuple[Any, Any, Any, Any]:
    """
    Pipeline híbrido: preprocesado base + transformación según estrategia.

    El split se hace **antes** de ajustar scaler, encoders, imputación,
    transformación logarítmica y cualquier transformación dimensional, de modo
    que ninguno de esos pasos ve los datos de test.
    """
    print(f"--> Preprocesando datos (estrategia='{strategy}')...")
    df = df.copy()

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

    stratify = y if (y.nunique() > 1 and y.value_counts().min() >= 2) else None
    X_train, X_test, y_train, y_test = train_test_split(
        X,
        y,
        test_size=test_size,
        random_state=random_state,
        stratify=stratify,
    )

    num_cols = X_train.select_dtypes(include=[np.number]).columns
    cat_cols = X_train.select_dtypes(exclude=[np.number]).columns

    num_means = {col: float(X_train[col].mean()) for col in num_cols}
    cat_modes = {col: (X_train[col].mode()[0] if not X_train[col].mode().empty else "desconocido") for col in cat_cols}
    joblib.dump({"num_means": num_means, "cat_modes": cat_modes}, ARTIFACTS_DIR / "imputation.joblib")

    X_train = _impute(X_train, num_means, cat_modes)
    X_test = _impute(X_test, num_means, cat_modes)

    log_offsets = _fit_log_offsets(X_train, LOGCOLS)
    X_train = _apply_log_offsets(X_train, LOGCOLS, log_offsets)
    X_test = _apply_log_offsets(X_test, LOGCOLS, log_offsets)
    joblib.dump(log_offsets, ARTIFACTS_DIR / "log_offsets.joblib")

    X_train = X_train.copy()
    X_test = X_test.copy()
    encoders = {}
    for col in cat_cols:
        le_col = LabelEncoder()
        le_col.fit(X_train[col].astype(str))
        X_train[col] = le_col.transform(X_train[col].astype(str))
        X_test[col] = _encode_unseen(le_col, X_test[col])
        encoders[col] = le_col

    if y_train.dtype == object or str(y_train.dtype) == "category":
        le_target = LabelEncoder().fit(y_train.astype(str))
        y_train = pd.Series(
            le_target.transform(y_train.astype(str)),
            index=y_train.index,
            name=target_col,
        )
        y_test = pd.Series(
            _encode_unseen(le_target, y_test),
            index=y_test.index,
            name=target_col,
        )
        encoders["__target__"] = le_target
        joblib.dump(le_target, ARTIFACTS_DIR / "target_encoder.joblib")

    joblib.dump(encoders, ARTIFACTS_DIR / "encoders.joblib")
    if encoders:
        cols_encoded = [c for c in encoders if c != "__target__"]
        print(f"    Encoders guardados → encoders.joblib  ({cols_encoded})")

    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_test_scaled = scaler.transform(X_test)
    joblib.dump(scaler, ARTIFACTS_DIR / "scaler.joblib")
    print(f"    Scaler guardado → scaler.joblib")

    joblib.dump(list(X.columns), ARTIFACTS_DIR / "feature_names.joblib")
    print(f"    feature_names.joblib guardado ({len(X.columns)} features)")

    if strategy == "semi_supervisado":
        X_all_scaled = np.vstack([X_train_scaled, X_test_scaled])
        y_all = np.concatenate([np.asarray(y_train), np.asarray(y_test)])
        X_all_out, y_all_out = _strategy_semi_supervised(X_all_scaled, y_all, labeled_fraction, random_state)
        X_train_final = X_all_out[: len(X_train)]
        X_test_final = X_all_out[len(X_train) :]
        y_train_final = y_all_out[: len(y_train)]
        y_test_final = y_all_out[len(y_train) :]
    elif strategy == "pca_clf":
        X_train_final, y_train_final = _strategy_pca(X_train_scaled, np.asarray(y_train), pca_variance)
        X_test_final = _transform_with_artifact(strategy, X_test_scaled)
        y_test_final = np.asarray(y_test)
    elif strategy == "umap_clf":
        X_train_final, y_train_final = _strategy_umap(X_train_scaled, np.asarray(y_train))
        X_test_final = _transform_with_artifact(strategy, X_test_scaled)
        y_test_final = np.asarray(y_test)
    elif strategy == "kmeans_features":
        X_train_final, y_train_final = _strategy_kmeans_features(X_train_scaled, np.asarray(y_train), n_clusters, random_state)
        X_test_final = _transform_with_artifact(strategy, X_test_scaled)
        y_test_final = np.asarray(y_test)
    elif strategy == "iso_feature":
        X_train_final, y_train_final = _strategy_iso_feature(X_train_scaled, np.asarray(y_train))
        X_test_final = _transform_with_artifact(strategy, X_test_scaled)
        y_test_final = np.asarray(y_test)
    else:
        raise ValueError(f"Estrategia desconocida: '{strategy}'. Opciones: pca_clf | umap_clf | kmeans_features | iso_feature | semi_supervisado")

    print(f"    Train: {X_train_final.shape} | Test: {X_test_final.shape}")
    pd.DataFrame(X_train_final).to_csv(PROCESSED_DATA_DIR / "X_train.csv", index=False)
    pd.DataFrame(X_test_final).to_csv(PROCESSED_DATA_DIR / "X_test.csv", index=False)
    pd.Series(y_train_final).to_csv(PROCESSED_DATA_DIR / "y_train.csv", index=False)
    pd.Series(y_test_final).to_csv(PROCESSED_DATA_DIR / "y_test.csv", index=False)

    return X_train_final, X_test_final, y_train_final, y_test_final


# ── Estrategias privadas ─────────────────────────────────────────────────────


def _strategy_pca(X_scaled: Any, y: Any, pca_variance: float) -> tuple[Any, Any]:
    """PCA → conserva `pca_variance` de la varianza total."""
    pca = PCA(n_components=pca_variance, random_state=42)
    X_pca = pca.fit_transform(X_scaled)
    joblib.dump(pca, ARTIFACTS_DIR / "pca.joblib")
    n_comp = pca.n_components_
    var_exp = pca.explained_variance_ratio_.sum()
    print(f"    PCA: {X_scaled.shape[1]} → {n_comp} componentes ({var_exp:.1%} varianza) → pca.joblib")
    return X_pca, y


def _strategy_umap(X_scaled: Any, y: Any, n_components: int = 2) -> tuple[Any, Any]:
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


def _strategy_kmeans_features(X_scaled: Any, y: Any, n_clusters: int, random_state: int) -> tuple[Any, Any]:
    km = KMeans(n_clusters=n_clusters, init="k-means++", n_init=10, random_state=random_state)
    km.fit(X_scaled)
    joblib.dump(km, ARTIFACTS_DIR / "kmeans_feature.joblib")

    dists = km.transform(X_scaled)
    labels = km.labels_.reshape(-1, 1).astype(float)
    X_new = np.hstack([X_scaled, dists, labels])

    print(f"    KMeans({n_clusters}) features: {X_scaled.shape[1]} → {X_new.shape[1]} columnas")
    print(f"    Distribución clusters: {dict(zip(*np.unique(km.labels_, return_counts=True)))}")
    return X_new, y


def _strategy_iso_feature(X_scaled: Any, y: Any, contamination: float = 0.05) -> tuple[Any, Any]:
    iso = IsolationForest(contamination=contamination, n_estimators=200, random_state=42, n_jobs=-1)
    iso.fit(X_scaled)
    joblib.dump(iso, ARTIFACTS_DIR / "isolation_forest.joblib")

    scores = iso.decision_function(X_scaled).reshape(-1, 1)
    X_new = np.hstack([X_scaled, scores])

    n_out = (iso.predict(X_scaled) == -1).sum()
    print(f"    IsolationForest: {n_out} outliers ({n_out / len(X_scaled):.1%}) | score añadido como feature → {X_new.shape[1]} columnas")
    return X_new, y


def _strategy_semi_supervised(X_scaled: Any, y: Any, labeled_fraction: float, random_state: int) -> tuple[Any, Any]:
    rng = np.random.default_rng(random_state)
    y_semi = y.copy().astype(int)

    n_unlabeled = int(len(y) * (1 - labeled_fraction))
    unlabeled_idx = rng.choice(len(y), size=n_unlabeled, replace=False)
    y_semi[unlabeled_idx] = -1

    n_labeled = (y_semi != -1).sum()
    print(f"    Semi-supervisado: {n_labeled} etiquetados, {n_unlabeled} sin etiquetar")

    ls = LabelSpreading(kernel="rbf", alpha=0.2, max_iter=100, n_jobs=-1)
    ls.fit(X_scaled, y_semi)
    y_propagated = ls.transduction_.astype(int)
    joblib.dump(ls, ARTIFACTS_DIR / "label_spreading.joblib")

    changed = (y_propagated != y).sum()
    print(f"    LabelSpreading: {changed} etiquetas propagadas/corregidas")
    return X_scaled, y_propagated


def process_input(df_new: pd.DataFrame) -> np.ndarray:
    """Preprocesa un DataFrame nuevo para inferencia, reutilizando artifacts."""
    scaler_path = ARTIFACTS_DIR / "scaler.joblib"
    enc_path = ARTIFACTS_DIR / "encoders.joblib"

    if not scaler_path.exists():
        raise FileNotFoundError(f"scaler.joblib no encontrado en {ARTIFACTS_DIR}. Ejecuta make features primero.")

    scaler = joblib.load(scaler_path)
    encoders = joblib.load(enc_path) if enc_path.exists() else {}
    imputation = joblib.load(ARTIFACTS_DIR / "imputation.joblib") if (ARTIFACTS_DIR / "imputation.joblib").exists() else None
    log_offsets = joblib.load(ARTIFACTS_DIR / "log_offsets.joblib") if (ARTIFACTS_DIR / "log_offsets.joblib").exists() else {}

    df = df_new.copy()

    for col, mapping in ORDINAL_MAPPINGS.items():
        if col in df.columns:
            df[col] = df[col].map(mapping)

    cols_present = [c for c in COLS_TO_DROP if c in df.columns]
    if cols_present:
        df.drop(columns=cols_present, inplace=True)

    num_cols = df.select_dtypes(include=[np.number]).columns
    if imputation is not None:
        df = _impute(df, imputation["num_means"], imputation["cat_modes"])
    else:
        df[num_cols] = df[num_cols].fillna(df[num_cols].mean())

    df = _apply_log_offsets(df, LOGCOLS, log_offsets) if log_offsets else _apply_logcols(df, LOGCOLS)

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
                df[col] = df[col].astype(str).map(lambda x: x if x in le.classes_ else le.classes_[0])
                df[col] = le.transform(df[col].astype(str))

    X_scaled = scaler.transform(df).astype(np.float32)

    for artifact, tfn in [
        ("pca.joblib", lambda m, X: m.transform(X)),
        ("umap.joblib", lambda m, X: m.transform(X)),
        (
            "kmeans_feature.joblib",
            lambda m, X: np.hstack(
                [
                    X,
                    m.transform(X),
                    m.predict(X).reshape(-1, 1).astype(float),
                ]
            ),
        ),
        (
            "isolation_forest.joblib",
            lambda m, X: np.hstack(
                [
                    X,
                    m.decision_function(X).reshape(-1, 1),
                ]
            ),
        ),
    ]:
        path = ARTIFACTS_DIR / artifact
        if path.exists():
            art = joblib.load(path)
            X_scaled = tfn(art, X_scaled)  # type: ignore[no-untyped-call]
            logger.debug(f"process_input: {artifact} → shape {X_scaled.shape}")
            break

    return np.asarray(X_scaled)


def _apply_logcols(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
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
