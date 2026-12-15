"""Balance hídrico diario de depresiones (charcos) — HYDRO-001.

Modelo físico-estadístico por depresión, paso diario:

    ΔW = P − ET − I − Q        (en volumen, m³)

donde ``W`` es el volumen almacenado ``V`` (m³), ``P`` la entrada de lluvia
(directa sobre la depresión + escorrentía de la cuenca contribuyente),
``ET`` la evapotranspiración desde la superficie inundada, ``I`` la
infiltración en el lecho y ``Q`` el desborde cuando ``V`` supera la
capacidad de la depresión.

Componentes (ver ``docs/references/07-hidrologia.md`` para ecuaciones,
supuestos y limitaciones):

* **Geometría**: curva cota-área ``A(h) = Amax·(h/hmax)^n`` y volumen
  ``V(h) = Amax·hmax/(n+1)·(h/hmax)^(n+1)`` (``DepressionGeometry``).
* **ET**: Hargreaves-Samani si hay Tmax/Tmin; Penman-Monteith simplificado
  (FAO-56) si además hay radiación solar Rs; ET explícita si se pasa
  ``et_mm``; constante por defecto en último término.
* **Infiltración**: Green-Ampt en forma acumulativa, paso diario resuelto
  por iteración de punto fijo. ``Ks`` y ``M = ψf·Δθ`` salen de la textura
  del suelo (tabla Carsel-Parrish / Rawls) o de una pedotransferencia
  simplificada desde fracciones arena/arcilla alineables con SoilGrids.
* **Escorrentía**: SCS-CN (AMC II, sin ajuste por humedad antecedente en
  esta versión) o coeficiente según suelo/pendiente, a elegir.

Honestidad de datos (HYDRO-001 ronda 2, 2026-12-15): sí hay datos reales
descargados para Kumasi — SoilGrids 2.0 agregado a la rejilla CHIRPS
(``mal_data_climate/ml/soilgrids_loader.py`` → ``data/processed/``), serie
mensual GSW MonthlyHistory 2020 (fracción de agua por celda) y forcing
diario Open-Meteo/ERA5 con ET0 FAO-56 calculado — con procedencia y hashes
en ``docs/references/07-hidrologia-datos.json``. La calibración contra el
proxy mensual GSW **no** es validación diaria de persistencia (GSW es
mensual; ver la sección «Datos reales» de ``07-hidrologia.md``). El demo
sigue usando fixtures **sintéticas etiquetadas como tales**.

    python -m mal_data_climate.ml.hydrology --demo
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from dataclasses import dataclass, field, replace

import numpy as np

__all__ = [
    "GSW_MONTHLY_BASE_URL",
    "GSW_MONTHLY_WATER_VALUE",
    "CalibrationCandidate",
    "CalibrationResult",
    "DailyFlux",
    "DailyForcing",
    "DepressionGeometry",
    "HydrologyParameters",
    "MonteCarloResult",
    "PersistenceEvent",
    "SimulationResult",
    "SoilParameters",
    "calibrate_infiltration_multiplier",
    "calibrate_persistence",
    "classify_texture",
    "extraterrestrial_radiation_mj",
    "fetch_gsw_monthly_windows",
    "find_persistence_events",
    "green_ampt_daily_increment_mm",
    "gsw_monthly_tile_url",
    "hargreaves_et_mm",
    "longest_wet_run_months",
    "monthly_cell_water_fractions",
    "monte_carlo_persistence",
    "penman_monteith_series",
    "penman_monteith_et_mm",
    "persistence_days_after",
    "run_demo",
    "scs_runoff_mm",
    "simulate",
    "wet_month_runs",
]

# ---------------------------------------------------------------------------
# ET: radiación extraterrestre, Hargreaves, Penman-Monteith simplificado
# ---------------------------------------------------------------------------


def extraterrestrial_radiation_mj(latitude_deg: float, day_of_year: int) -> float:
    """Radiación extraterrestre diaria Ra (MJ/m²/día), FAO-56 ec. 28.

    Args:
        latitude_deg: latitud en grados (negativa al sur).
        day_of_year: día del año, 1..365.
    """
    if not 1 <= day_of_year <= 365:
        raise ValueError(f"day_of_year fuera de 1..365: {day_of_year}")
    phi = np.deg2rad(latitude_deg)
    dr = 1.0 + 0.033 * np.cos(2.0 * np.pi * day_of_year / 365.0)
    decl = 0.409 * np.sin(2.0 * np.pi * day_of_year / 365.0 - 1.39)
    sunset = np.arccos(np.clip(-np.tan(phi) * np.tan(decl), -1.0, 1.0))
    ra = (24.0 * 60.0 / np.pi) * 0.0820 * dr * (sunset * np.sin(decl) * np.sin(phi) + np.cos(decl) * np.cos(phi) * np.sin(sunset))
    return float(max(ra, 0.0))


def hargreaves_et_mm(temp_max_c: float, temp_min_c: float, ra_mj_m2_day: float) -> float:
    """ET0 de Hargreaves-Samani (mm/día): 0.0023·(Tmean+17.8)·√(Tmax−Tmin)·Ra/λ.

    ``ra_mj_m2_day`` es la radiación extraterrestre en MJ/m²/día; el factor
    λ ≈ 2.45 MJ/kg convierte a mm/día equivalentes. Resultado ≥ 0.
    """
    if ra_mj_m2_day < 0:
        raise ValueError(f"ra_mj_m2_day negativa: {ra_mj_m2_day}")
    tmean = 0.5 * (temp_max_c + temp_min_c)
    range_c = max(temp_max_c - temp_min_c, 0.0)
    et = 0.0023 * (tmean + 17.8) * np.sqrt(range_c) * (ra_mj_m2_day / 2.45)
    return float(max(et, 0.0))


def penman_monteith_et_mm(
    temp_mean_c: float,
    solar_radiation_mj: float,
    relative_humidity_frac: float = 0.6,
    wind_mps: float = 2.0,
    net_radiation_mj: float | None = None,
    albedo: float = 0.23,
) -> float:
    """Penman-Monteith FAO-56 simplificado (mm/día), superficie de referencia.

    Simplificaciones documentadas: ``G ≈ 0`` en paso diario; γ = 0.066
    kPa/°C (nivel del mar); si no se da ``net_radiation_mj`` se estima
    ``Rn = (1−albedo)·Rs − 0.2·Rs`` (la segunda término aproxima la
    pérdida neta de onda larga como fracción de la radiación solar
    incidente). Es ET de referencia aplicada a la lámina de agua: en un
    charco real la evaporación de agua libre puede diferir; el
    multiplicador ``et_multiplier`` de ``HydrologyParameters`` absorbe
    parte de ese sesgo en calibración.
    """
    if solar_radiation_mj < 0:
        raise ValueError(f"solar_radiation_mj negativa: {solar_radiation_mj}")
    if not 0.0 <= relative_humidity_frac <= 1.0:
        raise ValueError(f"relative_humidity_frac fuera de [0, 1]: {relative_humidity_frac}")
    if wind_mps < 0:
        raise ValueError(f"wind_mps negativo: {wind_mps}")
    rn = net_radiation_mj if net_radiation_mj is not None else (1.0 - albedo) * solar_radiation_mj - 0.2 * solar_radiation_mj
    t = temp_mean_c
    es = 0.6108 * np.exp(17.27 * t / (t + 237.3))
    delta = 4098.0 * es / (t + 237.3) ** 2
    ea = relative_humidity_frac * es
    gamma = 0.066
    numerator = 0.408 * delta * rn + gamma * (900.0 / (t + 273.0)) * wind_mps * (es - ea)
    denominator = delta + gamma * (1.0 + 0.34 * wind_mps)
    return float(max(numerator / denominator, 0.0))


# ---------------------------------------------------------------------------
# Suelo: textura, Ks (Green-Ampt), CN / coeficiente de escorrentía
# ---------------------------------------------------------------------------

# Ks saturada de referencia (mm/día) y parámetros Green-Ampt por textura.
# Valores de orden de magnitud tipo Carsel-Parrish (1988) / Rawls para las
# texturas más comunes; el resto son indicativos y sustituibles. Son Ks de
# la matriz del suelo: el lecho de un charco suele sellarse, por lo que el
# multiplicador de infiltración calibrado puede ser << 1.
_TEXTURE_KS_MM_DAY: dict[str, float] = {
    "sand": 7128.0,
    "loamy_sand": 3502.0,
    "sandy_loam": 1061.0,
    "loam": 249.6,
    "silt_loam": 108.0,
    "silt": 60.0,
    "sandy_clay_loam": 624.0,
    "clay_loam": 62.4,
    "sandy_clay": 237.6,
    "clay": 48.0,
}
# Frente de humectación ψf (mm) y Δθ = θs − θi por textura (indicativos).
_TEXTURE_SUCTION_MM: dict[str, float] = {
    "sand": 49.0,
    "loamy_sand": 61.0,
    "sandy_loam": 110.0,
    "loam": 89.0,
    "silt_loam": 167.0,
    "silt": 167.0,
    "sandy_clay_loam": 110.0,
    "clay_loam": 208.0,
    "sandy_clay": 152.0,
    "clay": 316.0,
}
_TEXTURE_DELTA_THETA: dict[str, float] = {
    "sand": 0.375,
    "loamy_sand": 0.354,
    "sandy_loam": 0.318,
    "loam": 0.373,
    "silt_loam": 0.369,
    "silt": 0.375,
    "sandy_clay_loam": 0.320,
    "clay_loam": 0.342,
    "sandy_clay": 0.335,
    "clay": 0.288,
}
# Grupo hidrológico de suelo (HSG) aproximado por textura → CN AMC-II.
_TEXTURE_HSG: dict[str, str] = {
    "sand": "A",
    "loamy_sand": "A",
    "sandy_loam": "B",
    "loam": "B",
    "silt_loam": "B",
    "silt": "C",
    "sandy_clay_loam": "C",
    "clay_loam": "C",
    "sandy_clay": "D",
    "clay": "D",
}
_HSG_CN_AMC2: dict[str, float] = {"A": 61.0, "B": 74.0, "C": 83.0, "D": 89.0}
# Coeficiente de escorrentía base por textura (método "coefficient").
_TEXTURE_RUNOFF_COEFF: dict[str, float] = {
    "sand": 0.05,
    "loamy_sand": 0.10,
    "sandy_loam": 0.20,
    "loam": 0.30,
    "silt_loam": 0.35,
    "silt": 0.40,
    "sandy_clay_loam": 0.40,
    "clay_loam": 0.45,
    "sandy_clay": 0.50,
    "clay": 0.55,
}


def classify_texture(sand_frac: float, clay_frac: float) -> str:
    """Clase textural USDA aproximada desde fracciones arena/arcilla.

    Árbol de decisión simplificado (documentado, no el triángulo USDA
    completo): alineable con SoilGrids, que publica fracciones de arena,
    limo y arcilla por capa. Úsese para etiquetar y para asignar Ks/CN
    por defecto; cuando se provean valores calibrados, prevalecen.
    """
    for name, value in (("sand_frac", sand_frac), ("clay_frac", clay_frac)):
        if not 0.0 <= value <= 1.0:
            raise ValueError(f"{name} fuera de [0, 1]: {value}")
    if sand_frac + clay_frac > 1.0:
        raise ValueError(f"sand_frac + clay_frac > 1: {sand_frac} + {clay_frac}")
    silt = 1.0 - sand_frac - clay_frac
    if clay_frac >= 0.60:
        return "clay"
    if clay_frac >= 0.40:
        return "sandy_clay" if sand_frac >= 0.45 else "clay"
    if sand_frac >= 0.85:
        return "sand" if silt < 0.15 and clay_frac < 0.15 else "loamy_sand"
    if sand_frac >= 0.70:
        return "loamy_sand"
    if clay_frac >= 0.30 and sand_frac >= 0.45:
        return "sandy_clay_loam"
    if clay_frac >= 0.27 and sand_frac < 0.20:
        return "clay_loam"
    if silt >= 0.50:
        return "silt_loam" if clay_frac < 0.27 else "clay_loam"
    if sand_frac >= 0.45:
        return "sandy_loam"
    return "loam"


@dataclass(frozen=True)
class SoilParameters:
    """Parámetros de suelo de una depresión, alineables con SoilGrids.

    Precedencia en los valores efectivos: el campo explícito gana; si no,
    se deriva de ``sand_frac``/``clay_frac`` (pedotransferencia simplificada
    por mezcla geométrica de extremos arena/limo/arcilla, inspirada en la
    familia Saxton-Rawls pero **no** las ecuaciones SR06 completas); si
    sólo hay ``texture_class``, se usan las tablas por textura.

    Atributos:
        texture_class: clase USDA (ver ``classify_texture``) o ``None``.
        sand_frac: fracción de arena 0-1 (p. ej. SoilGrids 0-5 cm).
        clay_frac: fracción de arcilla 0-1.
        organic_matter_frac: fracción de materia orgánica 0-1; se guarda
            para la pedotransferencia completa futura (en v1 no entra en
            la Ks simplificada — limitación documentada).
        cn: número de curva SCS-CN explícito (30-100).
        ks_mm_day: conductividad hidráulica saturada explícita (mm/día).
        suction_head_mm: frente de humectación ψf explícito (mm).
        delta_theta: Δθ explícito (adimensional, 0-1).
        runoff_coefficient: coeficiente explícito para el método
            ``"coefficient"`` (0-1).
    """

    texture_class: str | None = None
    sand_frac: float | None = None
    clay_frac: float | None = None
    organic_matter_frac: float | None = None
    cn: float | None = None
    ks_mm_day: float | None = None
    suction_head_mm: float | None = None
    delta_theta: float | None = None
    runoff_coefficient: float | None = None

    def __post_init__(self) -> None:
        if self.texture_class is not None and self.texture_class not in _TEXTURE_KS_MM_DAY:
            valid = ", ".join(sorted(_TEXTURE_KS_MM_DAY))
            raise ValueError(f"textura desconocida {self.texture_class!r}; válidas: {valid}")
        for name, value in (
            ("sand_frac", self.sand_frac),
            ("clay_frac", self.clay_frac),
            ("organic_matter_frac", self.organic_matter_frac),
            ("delta_theta", self.delta_theta),
            ("runoff_coefficient", self.runoff_coefficient),
        ):
            if value is not None and not 0.0 <= value <= 1.0:
                raise ValueError(f"{name} fuera de [0, 1]: {value}")
        if self.sand_frac is not None and self.clay_frac is not None and self.sand_frac + self.clay_frac > 1.0:
            raise ValueError(f"sand_frac + clay_frac > 1: {self.sand_frac} + {self.clay_frac}")
        if self.cn is not None and not 30.0 <= self.cn <= 100.0:
            raise ValueError(f"cn fuera de [30, 100]: {self.cn}")
        if self.ks_mm_day is not None and self.ks_mm_day <= 0:
            raise ValueError(f"ks_mm_day debe ser > 0: {self.ks_mm_day}")
        if self.suction_head_mm is not None and self.suction_head_mm < 0:
            raise ValueError(f"suction_head_mm negativo: {self.suction_head_mm}")

    @classmethod
    def from_fractions(cls, sand_frac: float, clay_frac: float, organic_matter_frac: float | None = None, cn: float | None = None) -> SoilParameters:
        """Construye el suelo desde fracciones tipo SoilGrids."""
        return cls(
            texture_class=classify_texture(sand_frac, clay_frac),
            sand_frac=sand_frac,
            clay_frac=clay_frac,
            organic_matter_frac=organic_matter_frac,
            cn=cn,
        )

    def resolved_texture(self) -> str:
        """Textura efectiva: la explícita o la clasificada desde fracciones."""
        if self.texture_class is not None:
            return self.texture_class
        if self.sand_frac is not None and self.clay_frac is not None:
            return classify_texture(self.sand_frac, self.clay_frac)
        return "loam"

    def effective_ks_mm_day(self) -> float:
        """Ks efectiva (mm/día)."""
        if self.ks_mm_day is not None:
            return float(self.ks_mm_day)
        if self.sand_frac is not None and self.clay_frac is not None:
            silt = max(1.0 - self.sand_frac - self.clay_frac, 0.0)
            log_ks = (
                self.sand_frac * np.log(_TEXTURE_KS_MM_DAY["sand"]) + silt * np.log(_TEXTURE_KS_MM_DAY["silt"]) + self.clay_frac * np.log(_TEXTURE_KS_MM_DAY["clay"])
            )
            return float(np.exp(log_ks))
        return float(_TEXTURE_KS_MM_DAY[self.resolved_texture()])

    def green_ampt_m_mm(self) -> float:
        """M = ψf·Δθ (mm) para Green-Ampt."""
        psi = self.suction_head_mm if self.suction_head_mm is not None else _TEXTURE_SUCTION_MM[self.resolved_texture()]
        dtheta = self.delta_theta if self.delta_theta is not None else _TEXTURE_DELTA_THETA[self.resolved_texture()]
        return float(psi * dtheta)

    def effective_cn(self) -> float:
        """CN efectivo: explícito o por defecto AMC-II según grupo hidrológico."""
        if self.cn is not None:
            return float(self.cn)
        return float(_HSG_CN_AMC2[_TEXTURE_HSG[self.resolved_texture()]])

    def effective_runoff_coefficient(self, slope_pct: float = 0.0) -> float:
        """Coeficiente de escorrentía: explícito o heurística suelo+pendiente.

        Heurística documentada (valores por defecto sustituibles):
        base por textura más incremento por pendiente
        (<2 %: +0; 2-8 %: +0.10; >8 %: +0.20), truncado a [0, 0.95].
        """
        if self.runoff_coefficient is not None:
            return float(self.runoff_coefficient)
        base = _TEXTURE_RUNOFF_COEFF[self.resolved_texture()]
        increment = 0.0 if slope_pct < 2.0 else (0.10 if slope_pct < 8.0 else 0.20)
        return float(np.clip(base + increment, 0.0, 0.95))


def scs_runoff_mm(precip_mm: float, cn: float) -> float:
    """Escorrentía SCS-CN (mm sobre la cuenca) para una lluvia diaria.

    ``S = 25400/CN − 254`` mm, abstracción inicial ``Ia = 0.2·S``;
    si ``P ≤ Ia`` no hay escorrentía. AMC II implícito (sin ajuste en v1).
    """
    if precip_mm < 0:
        raise ValueError(f"precip_mm negativa: {precip_mm}")
    if not 30.0 <= cn <= 100.0:
        raise ValueError(f"cn fuera de [30, 100]: {cn}")
    retention = 25400.0 / cn - 254.0
    ia = 0.2 * retention
    if precip_mm <= ia:
        return 0.0
    excess = precip_mm - ia
    return float(excess * excess / (excess + retention))


def green_ampt_daily_increment_mm(cumulative_mm: float, ks_mm_day: float, m_mm: float, dt_days: float = 1.0) -> float:
    """Incremento diario de infiltración Green-Ampt (mm) dado F acumulado.

    Forma acumulativa ``F = Ks·t + M·ln(1 + F/M)``; para un paso diario con
    F0 al inicio: ``ΔF = Ks·dt + M·ln((M+F0+ΔF)/(M+F0))``, resuelto por
    punto fijo (50 iteraciones deterministas; el factor de contracción es
    < 1). Acotado y finito también con F0 = 0, a diferencia de la tasa
    instantánea. Si ``M = 0`` devuelve ``Ks·dt``.
    """
    if cumulative_mm < 0:
        raise ValueError(f"cumulative_mm negativo: {cumulative_mm}")
    if ks_mm_day <= 0:
        raise ValueError(f"ks_mm_day debe ser > 0: {ks_mm_day}")
    if m_mm < 0 or dt_days <= 0:
        raise ValueError(f"m_mm/dt_days inválidos: {m_mm}, {dt_days}")
    if m_mm == 0.0:
        return float(ks_mm_day * dt_days)
    increment = ks_mm_day * dt_days
    for _ in range(50):
        updated = ks_mm_day * dt_days + m_mm * np.log((m_mm + cumulative_mm + increment) / (m_mm + cumulative_mm))
        if abs(updated - increment) < 1e-10:
            increment = float(updated)
            break
        increment = float(updated)
    return float(increment)


# ---------------------------------------------------------------------------
# Geometría de la depresión
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DepressionGeometry:
    """Geometría de una depresión: curva cota-área simple.

    ``A(h) = area_m2·(h/max_depth_m)^area_exponent``;
    ``V(h) = area_m2·max_depth_m/(n+1)·(h/max_depth_m)^(n+1)``.

    Atributos:
        area_m2: superficie en el nivel de desborde (m²).
        max_depth_m: profundidad máxima, fondo→desborde (m).
        catchment_area_m2: área contribuyente **externa** a la depresión
            (m²) cuya escorrentía entra al charco. ``None`` → igual a
            ``area_m2`` (ratio 1, supuesto documentado).
        area_exponent: exponente ``n`` de la curva cota-área (0 = paredes
            verticales, 1 = cónica). Por defecto 0.5.
        slope_pct: pendiente media de la cuenca (%), sólo para el método
            de coeficiente de escorrentía y como metadato.
    """

    area_m2: float
    max_depth_m: float
    catchment_area_m2: float | None = None
    area_exponent: float = 0.5
    slope_pct: float = 0.0

    def __post_init__(self) -> None:
        if self.area_m2 <= 0:
            raise ValueError(f"area_m2 debe ser > 0: {self.area_m2}")
        if self.max_depth_m <= 0:
            raise ValueError(f"max_depth_m debe ser > 0: {self.max_depth_m}")
        if self.catchment_area_m2 is not None and self.catchment_area_m2 < 0:
            raise ValueError(f"catchment_area_m2 negativa: {self.catchment_area_m2}")
        if self.area_exponent < 0:
            raise ValueError(f"area_exponent negativo: {self.area_exponent}")
        if self.slope_pct < 0:
            raise ValueError(f"slope_pct negativa: {self.slope_pct}")

    @property
    def effective_catchment_area_m2(self) -> float:
        """Área contribuyente externa efectiva (m²)."""
        return float(self.area_m2 if self.catchment_area_m2 is None else self.catchment_area_m2)

    @property
    def max_volume_m3(self) -> float:
        """Volumen al nivel de desborde (m³)."""
        return float(self.volume_at_depth_m(self.max_depth_m))

    def surface_area_at_depth_m(self, depth_m: float) -> float:
        """Superficie de la lámina a una profundidad ``depth_m`` (m²)."""
        h = float(np.clip(depth_m, 0.0, self.max_depth_m))
        if h <= 0.0:
            return 0.0
        return float(self.area_m2 * (h / self.max_depth_m) ** self.area_exponent)

    def volume_at_depth_m(self, depth_m: float) -> float:
        """Volumen almacenado a profundidad ``depth_m`` (m³)."""
        h = float(np.clip(depth_m, 0.0, self.max_depth_m))
        if h <= 0.0:
            return 0.0
        n = self.area_exponent
        return float(self.area_m2 * self.max_depth_m / (n + 1.0) * (h / self.max_depth_m) ** (n + 1.0))

    def depth_at_volume_m3(self, volume_m3: float) -> float:
        """Profundidad (calado) para un volumen dado (m). Inversa de la anterior."""
        v = float(np.clip(volume_m3, 0.0, self.max_volume_m3))
        if v <= 0.0:
            return 0.0
        n = self.area_exponent
        return float(self.max_depth_m * (v * (n + 1.0) / (self.area_m2 * self.max_depth_m)) ** (1.0 / (n + 1.0)))

    def surface_area_at_volume_m3(self, volume_m3: float) -> float:
        """Superficie de la lámina para un volumen dado (m²)."""
        return self.surface_area_at_depth_m(self.depth_at_volume_m3(volume_m3))


# ---------------------------------------------------------------------------
# Forcing diario y parámetros del modelo
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DailyForcing:
    """Forcing diario: precipitación obligatoria, ET por una de varias vías.

    Resolución de ET (en orden): ``et_mm`` explícita → Penman-Monteith si
    hay ``solar_radiation_mj`` y temperaturas → Hargreaves si hay
    ``temp_max_c``/``temp_min_c`` → constante ``default_et_mm``.
    """

    precip_mm: np.ndarray
    et_mm: np.ndarray | None = None
    temp_max_c: np.ndarray | None = None
    temp_min_c: np.ndarray | None = None
    temp_mean_c: np.ndarray | None = None
    solar_radiation_mj: np.ndarray | None = None
    latitude_deg: float = 0.0
    start_day_of_year: int = 1
    relative_humidity_frac: float = 0.6
    wind_mps: float = 2.0
    default_et_mm: float = 4.0

    def __post_init__(self) -> None:
        precip = np.asarray(self.precip_mm, dtype=float)
        if precip.ndim != 1 or precip.size == 0:
            raise ValueError("precip_mm debe ser un array 1-D no vacío")
        if np.any(precip < 0):
            raise ValueError("precip_mm contiene valores negativos")
        object.__setattr__(self, "precip_mm", precip)
        optional: dict[str, np.ndarray | None] = {
            "et_mm": self.et_mm,
            "temp_max_c": self.temp_max_c,
            "temp_min_c": self.temp_min_c,
            "temp_mean_c": self.temp_mean_c,
            "solar_radiation_mj": self.solar_radiation_mj,
        }
        for name, values in optional.items():
            if values is None:
                continue
            arr = np.asarray(values, dtype=float)
            if arr.shape != precip.shape:
                raise ValueError(f"{name} con longitud {arr.shape} distinta de precip_mm {precip.shape}")
            object.__setattr__(self, name, arr)
        if np.any(precip < 0):
            raise ValueError("precip_mm contiene valores negativos")
        et_arr = getattr(self, "et_mm", None)
        if et_arr is not None and np.any(np.asarray(et_arr) < 0):
            raise ValueError("et_mm contiene valores negativos")
        if not 1 <= self.start_day_of_year <= 365:
            raise ValueError(f"start_day_of_year fuera de 1..365: {self.start_day_of_year}")

    @property
    def n_days(self) -> int:
        """Número de días del forcing."""
        return int(self.precip_mm.size)

    def resolve_et_mm(self) -> np.ndarray:
        """ET diaria (mm/día) según la precedencia documentada en la clase."""
        if self.et_mm is not None:
            return np.asarray(self.et_mm, dtype=float)
        has_tmax_tmin = self.temp_max_c is not None and self.temp_min_c is not None
        tmean: np.ndarray | None = None
        if self.temp_mean_c is not None:
            tmean = np.asarray(self.temp_mean_c, dtype=float)
        elif has_tmax_tmin:
            tmean = 0.5 * (np.asarray(self.temp_max_c, dtype=float) + np.asarray(self.temp_min_c, dtype=float))
        if self.solar_radiation_mj is not None and tmean is not None:
            rs = np.asarray(self.solar_radiation_mj, dtype=float)
            return np.array(
                [penman_monteith_et_mm(float(t), float(r), self.relative_humidity_frac, self.wind_mps) for t, r in zip(tmean, rs, strict=True)],
                dtype=float,
            )
        if has_tmax_tmin:
            tmax = np.asarray(self.temp_max_c, dtype=float)
            tmin = np.asarray(self.temp_min_c, dtype=float)
            return np.array(
                [
                    hargreaves_et_mm(
                        float(a),
                        float(b),
                        extraterrestrial_radiation_mj(self.latitude_deg, (self.start_day_of_year + i - 1) % 365 + 1),
                    )
                    for i, (a, b) in enumerate(zip(tmax, tmin, strict=True))
                ],
                dtype=float,
            )
        return np.full(self.n_days, float(self.default_et_mm), dtype=float)


@dataclass(frozen=True)
class HydrologyParameters:
    """Parámetros calibrables del balance.

    Atributos:
        infiltration_multiplier: escala Ks (y el incremento Green-Ampt).
        et_multiplier: escala sobre la ET resuelta del forcing.
        activation_threshold_m: calado (m) sobre el que el charco se
            considera activo (hábitat presente) a efectos de persistencia.
        runoff_method: ``"scs_cn"`` o ``"coefficient"``.
    """

    infiltration_multiplier: float = 1.0
    et_multiplier: float = 1.0
    activation_threshold_m: float = 0.01
    runoff_method: str = "scs_cn"

    def __post_init__(self) -> None:
        if self.infiltration_multiplier <= 0:
            raise ValueError(f"infiltration_multiplier debe ser > 0: {self.infiltration_multiplier}")
        if self.et_multiplier < 0:
            raise ValueError(f"et_multiplier debe ser >= 0: {self.et_multiplier}")
        if self.activation_threshold_m < 0:
            raise ValueError(f"activation_threshold_m negativo: {self.activation_threshold_m}")
        if self.runoff_method not in ("scs_cn", "coefficient"):
            raise ValueError(f"runoff_method desconocido: {self.runoff_method!r} (scs_cn|coefficient)")


# ---------------------------------------------------------------------------
# Simulación diaria
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DailyFlux:
    """Flujos de un día, todos en m³ salvo ``precip_mm`` y las profundidades."""

    day_index: int
    precip_mm: float
    direct_precip_m3: float
    runoff_inflow_m3: float
    et_m3: float
    infiltration_m3: float
    overflow_m3: float
    volume_start_m3: float
    volume_end_m3: float
    cumulative_infiltration_mm_end: float


@dataclass(frozen=True)
class PersistenceEvent:
    """Episodio de charco: días consecutivos con calado > umbral."""

    start_index: int
    end_index_exclusive: int
    duration_days: int
    peak_depth_m: float


@dataclass
class SimulationResult:
    """Resultado de ``simulate``: series diarias y flujos por paso."""

    steps: tuple[DailyFlux, ...]
    volume_m3: np.ndarray
    depth_m: np.ndarray
    surface_area_m2: np.ndarray
    et_mm: np.ndarray
    params: HydrologyParameters = field(default_factory=HydrologyParameters)

    @property
    def n_days(self) -> int:
        """Número de días simulados."""
        return int(self.volume_m3.size)

    def active(self, threshold_m: float | None = None) -> np.ndarray:
        """``True`` los días con calado > umbral (por defecto, el de activación)."""
        thr = self.params.activation_threshold_m if threshold_m is None else threshold_m
        return self.depth_m > thr

    def persistence_events(self, threshold_m: float | None = None) -> list[PersistenceEvent]:
        """Episodios de charco activo en la serie simulada."""
        thr = self.params.activation_threshold_m if threshold_m is None else threshold_m
        return find_persistence_events(self.depth_m, thr)

    def persistence_after(self, event_index: int, threshold_m: float | None = None) -> int:
        """Días de persistencia desde ``event_index`` (ver ``persistence_days_after``)."""
        thr = self.params.activation_threshold_m if threshold_m is None else threshold_m
        return persistence_days_after(self.depth_m, event_index, thr)


def simulate(
    forcing: DailyForcing,
    geometry: DepressionGeometry,
    soil: SoilParameters,
    params: HydrologyParameters | None = None,
) -> SimulationResult:
    """Simula el balance diario ``ΔV = P_directa + escorrentía − ET − I − Q_desborde``.

    Orden operator-splitting dentro del día (documentado, explícito):

    1. Entran la lluvia directa sobre la depresión (``P·Amax``; supuesto:
       toda la lluvia sobre el fondo acaba en la lámina o se infiltra
       después) y la escorrentía de la cuenca externa según el método
       elegido.
    2. ET sobre la superficie a ese volumen (truncada al volumen disponible).
    3. Infiltración Green-Ampt sobre la superficie humedecida restante
       (truncada al volumen disponible; el acumulado F sólo avanza con la
       infiltración real y se reinicia cuando el charco se seca).
    4. Desborde: el exceso sobre ``Vmax`` sale como ``Q``.
    """
    p = params if params is not None else HydrologyParameters()
    et_demand_mm = forcing.resolve_et_mm() * p.et_multiplier
    ks = soil.effective_ks_mm_day() * p.infiltration_multiplier
    m_mm = soil.green_ampt_m_mm()
    cn = soil.effective_cn()
    coeff = soil.effective_runoff_coefficient(geometry.slope_pct)
    catchment = geometry.effective_catchment_area_m2
    vmax = geometry.max_volume_m3

    steps: list[DailyFlux] = []
    volume = 0.0
    cumulative_inf_mm = 0.0
    volumes = np.zeros(forcing.n_days, dtype=float)
    depths = np.zeros(forcing.n_days, dtype=float)
    surfaces = np.zeros(forcing.n_days, dtype=float)

    for day in range(forcing.n_days):
        precip_mm = float(forcing.precip_mm[day])
        v_start = volume
        direct = (precip_mm / 1000.0) * geometry.area_m2
        if p.runoff_method == "scs_cn":
            runoff_depth_mm = scs_runoff_mm(precip_mm, cn)
        else:
            runoff_depth_mm = coeff * precip_mm
        runoff_inflow = (runoff_depth_mm / 1000.0) * catchment
        v_in = v_start + direct + runoff_inflow

        surface_et = geometry.surface_area_at_volume_m3(min(v_in, vmax))
        et_vol = min((float(et_demand_mm[day]) / 1000.0) * surface_et, v_in) if v_in > 0 else 0.0
        v_after_et = v_in - et_vol

        surface_wet = geometry.surface_area_at_volume_m3(min(v_after_et, vmax))
        if v_after_et > 0 and surface_wet > 0:
            increment_mm = green_ampt_daily_increment_mm(cumulative_inf_mm, ks, m_mm)
            infiltration_vol = min((increment_mm / 1000.0) * surface_wet, v_after_et)
        else:
            infiltration_vol = 0.0
        if infiltration_vol > 0 and surface_wet > 0:
            cumulative_inf_mm += (infiltration_vol / surface_wet) * 1000.0
        v_pre_overflow = v_after_et - infiltration_vol
        overflow = max(v_pre_overflow - vmax, 0.0)
        volume = v_pre_overflow - overflow
        if volume <= 0.0:
            volume = 0.0
            cumulative_inf_mm = 0.0

        steps.append(
            DailyFlux(
                day_index=day,
                precip_mm=precip_mm,
                direct_precip_m3=float(direct),
                runoff_inflow_m3=float(runoff_inflow),
                et_m3=float(et_vol),
                infiltration_m3=float(infiltration_vol),
                overflow_m3=float(overflow),
                volume_start_m3=float(v_start),
                volume_end_m3=float(volume),
                cumulative_infiltration_mm_end=float(cumulative_inf_mm),
            )
        )
        volumes[day] = volume
        depths[day] = geometry.depth_at_volume_m3(volume)
        surfaces[day] = geometry.surface_area_at_volume_m3(volume)

    return SimulationResult(
        steps=tuple(steps),
        volume_m3=volumes,
        depth_m=depths,
        surface_area_m2=surfaces,
        et_mm=np.asarray(et_demand_mm, dtype=float),
        params=p,
    )


# ---------------------------------------------------------------------------
# Persistencia
# ---------------------------------------------------------------------------


def persistence_days_after(depths_m: np.ndarray, event_index: int, threshold_m: float = 0.0) -> int:
    """Días consecutivos con calado > ``threshold_m`` desde ``event_index``.

    El día del evento cuenta si ese día ya hay agua sobre el umbral; el
    cómputo se detiene el primer día con calado ≤ umbral. Con
    ``threshold_m = 0`` es «días hasta que W ≤ 0 tras el evento». Devuelve
    0 si el propio día del evento está seco.
    """
    depths = np.asarray(depths_m, dtype=float)
    if not 0 <= event_index < depths.size:
        raise ValueError(f"event_index {event_index} fuera de rango [0, {depths.size})")
    days = 0
    for idx in range(event_index, depths.size):
        if depths[idx] > threshold_m:
            days += 1
        else:
            break
    return int(days)


def find_persistence_events(depths_m: np.ndarray, threshold_m: float = 0.0) -> list[PersistenceEvent]:
    """Episodios máximos de días consecutivos con calado > ``threshold_m``."""
    depths = np.asarray(depths_m, dtype=float)
    events: list[PersistenceEvent] = []
    start: int | None = None
    for idx, depth in enumerate(depths):
        if depth > threshold_m and start is None:
            start = idx
        elif depth <= threshold_m and start is not None:
            events.append(PersistenceEvent(start, idx, idx - start, float(np.max(depths[start:idx]))))
            start = None
    if start is not None:
        events.append(PersistenceEvent(start, int(depths.size), int(depths.size) - start, float(np.max(depths[start:]))))
    return events


# ---------------------------------------------------------------------------
# Calibración por rejilla (determinista) contra persistencia observada
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CalibrationCandidate:
    """Un candidato de la rejilla y su RMSE de persistencia (días)."""

    infiltration_multiplier: float
    et_multiplier: float
    rmse_days: float
    simulated_persistence_days: tuple[int, ...]


@dataclass(frozen=True)
class CalibrationResult:
    """Mejor candidato y tabla completa de la rejilla (auditable)."""

    best_infiltration_multiplier: float
    best_et_multiplier: float
    best_rmse_days: float
    observed_persistence_days: tuple[int, ...]
    event_indices: tuple[int, ...]
    candidates: tuple[CalibrationCandidate, ...]


def _validate_event_indices(event_indices: Sequence[int], n_days: int) -> tuple[int, ...]:
    indices = tuple(int(i) for i in event_indices)
    if not indices:
        raise ValueError("event_indices vacío: se necesita al menos un evento")
    for idx in indices:
        if not 0 <= idx < n_days:
            raise ValueError(f"event_index {idx} fuera de rango [0, {n_days})")
    return indices


def calibrate_persistence(
    forcing: DailyForcing,
    geometry: DepressionGeometry,
    soil: SoilParameters,
    observed_persistence_days: Sequence[int],
    event_indices: Sequence[int],
    infiltration_grid: Sequence[float] | None = None,
    et_grid: Sequence[float] | None = None,
    base_params: HydrologyParameters | None = None,
    threshold_m: float | None = None,
) -> CalibrationResult:
    """Ajusta multiplicadores minimizando el RMSE de persistencia (rejilla).

    Búsqueda determinista en rejilla (sin aleatoriedad): se recorren los
    multiplicadores de infiltración (y opcionalmente de ET) **en el orden
    dado** y el mejor es el primer mínimo estricto; en empate gana el
    primer candidato. ``observed_persistence_days[i]`` es la persistencia
    observada del evento que empieza en ``event_indices[i]`` — con datos
    reales vendrá de observaciones (p. ej. serie GSW / campo); la función
    no genera observaciones por sí misma.

    Por defecto la rejilla de infiltración es ``geomspace(0.05, 3, 25)`` y
    la de ET es ``(1.0,)`` (un solo parámetro).
    """
    base = base_params if base_params is not None else HydrologyParameters()
    thr = base.activation_threshold_m if threshold_m is None else threshold_m
    indices = _validate_event_indices(event_indices, forcing.n_days)
    observed = tuple(int(d) for d in observed_persistence_days)
    if len(observed) != len(indices):
        raise ValueError(f"observed ({len(observed)}) y event_indices ({len(indices)}) deben tener la misma longitud")
    if any(d < 0 for d in observed):
        raise ValueError("observed_persistence_days con valores negativos")
    inf_grid = [float(x) for x in infiltration_grid] if infiltration_grid is not None else [float(x) for x in np.geomspace(0.05, 3.0, 25)]
    et_values = [float(x) for x in et_grid] if et_grid is not None else [1.0]
    if not inf_grid or not et_values:
        raise ValueError("rejillas vacías")

    candidates: list[CalibrationCandidate] = []
    best: CalibrationCandidate | None = None
    for inf_mult in inf_grid:
        for et_mult in et_values:
            trial = replace(base, infiltration_multiplier=inf_mult, et_multiplier=et_mult)
            result = simulate(forcing, geometry, soil, trial)
            simulated = tuple(persistence_days_after(result.depth_m, idx, thr) for idx in indices)
            rmse = float(np.sqrt(np.mean([(s - o) ** 2 for s, o in zip(simulated, observed, strict=True)])))
            candidate = CalibrationCandidate(inf_mult, et_mult, rmse, simulated)
            candidates.append(candidate)
            if best is None or rmse < best.rmse_days:
                best = candidate
    assert best is not None  # rejillas no vacías (validado arriba)
    return CalibrationResult(
        best_infiltration_multiplier=best.infiltration_multiplier,
        best_et_multiplier=best.et_multiplier,
        best_rmse_days=best.rmse_days,
        observed_persistence_days=observed,
        event_indices=indices,
        candidates=tuple(candidates),
    )


def calibrate_infiltration_multiplier(
    forcing: DailyForcing,
    geometry: DepressionGeometry,
    soil: SoilParameters,
    observed_persistence_days: Sequence[int],
    event_indices: Sequence[int],
    infiltration_grid: Sequence[float] | None = None,
    base_params: HydrologyParameters | None = None,
) -> CalibrationResult:
    """Atajo de un parámetro: calibra sólo el multiplicador de infiltración."""
    return calibrate_persistence(
        forcing,
        geometry,
        soil,
        observed_persistence_days,
        event_indices,
        infiltration_grid=infiltration_grid,
        base_params=base_params,
    )


# ---------------------------------------------------------------------------
# Incertidumbre: Monte Carlo sobre parámetros y forcing
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class MonteCarloResult:
    """Persistencias Monte Carlo por evento y percentiles del agregado."""

    persistence_by_event: np.ndarray
    event_indices: tuple[int, ...]
    threshold_m: float
    n_samples: int
    seed: int

    def aggregate_persistence_days(self) -> np.ndarray:
        """Persistencia media por muestra (media sobre eventos), en días."""
        return np.mean(self.persistence_by_event, axis=1)

    def percentiles(self, levels: Sequence[float] = (10.0, 50.0, 90.0)) -> dict[float, float]:
        """Percentiles de la persistencia agregada para los niveles dados."""
        aggregate = self.aggregate_persistence_days()
        return {float(level): float(np.percentile(aggregate, float(level))) for level in levels}


def monte_carlo_persistence(
    forcing: DailyForcing,
    geometry: DepressionGeometry,
    soil: SoilParameters,
    base_params: HydrologyParameters | None = None,
    *,
    n_samples: int = 200,
    seed: int = 0,
    sigma_infiltration_ln: float = 0.5,
    sigma_et_ln: float = 0.2,
    sigma_precip_ln: float = 0.15,
    sigma_cn: float = 0.0,
    event_indices: Sequence[int] | None = None,
    threshold_m: float | None = None,
) -> MonteCarloResult:
    """Monte Carlo determinista (``default_rng(seed)``) sobre persistencia.

    Perturbaciones por muestra (lognormales de mediana 1 salvo CN):

    * multiplicador de infiltración × exp(N(0, ``sigma_infiltration_ln``))
    * multiplicador de ET × exp(N(0, ``sigma_et_ln``))
    * precipitación total × exp(N(0, ``sigma_precip_ln``)) — factor único
      por muestra (sesgo a escala de evento, no ruido diario)
    * CN + N(0, ``sigma_cn``), truncado a [30, 100], si ``sigma_cn > 0``

    Si ``event_indices`` es ``None`` se toman los inicios de episodio del
    run base. Misma semilla → mismos resultados, siempre.
    """
    if n_samples <= 0:
        raise ValueError(f"n_samples debe ser > 0: {n_samples}")
    for name, sigma in (
        ("sigma_infiltration_ln", sigma_infiltration_ln),
        ("sigma_et_ln", sigma_et_ln),
        ("sigma_precip_ln", sigma_precip_ln),
        ("sigma_cn", sigma_cn),
    ):
        if sigma < 0:
            raise ValueError(f"{name} negativo: {sigma}")
    base = base_params if base_params is not None else HydrologyParameters()
    thr = base.activation_threshold_m if threshold_m is None else threshold_m
    if event_indices is None:
        base_run = simulate(forcing, geometry, soil, base)
        indices = tuple(ev.start_index for ev in base_run.persistence_events(thr))
        if not indices:
            raise ValueError("sin episodios en el run base: pasa event_indices explícitos")
    else:
        indices = _validate_event_indices(event_indices, forcing.n_days)

    rng = np.random.default_rng(seed)
    base_cn = soil.effective_cn()
    samples = np.zeros((n_samples, len(indices)), dtype=int)
    for s in range(n_samples):
        inf_factor = float(np.exp(rng.normal(0.0, sigma_infiltration_ln))) if sigma_infiltration_ln > 0 else 1.0
        et_factor = float(np.exp(rng.normal(0.0, sigma_et_ln))) if sigma_et_ln > 0 else 1.0
        precip_factor = float(np.exp(rng.normal(0.0, sigma_precip_ln))) if sigma_precip_ln > 0 else 1.0
        trial_soil = soil
        if sigma_cn > 0:
            jittered_cn = float(np.clip(base_cn + rng.normal(0.0, sigma_cn), 30.0, 100.0))
            trial_soil = replace(soil, cn=jittered_cn)
        trial_forcing = forcing if precip_factor == 1.0 else replace(forcing, precip_mm=forcing.precip_mm * precip_factor)
        trial_params = replace(
            base,
            infiltration_multiplier=base.infiltration_multiplier * inf_factor,
            et_multiplier=base.et_multiplier * et_factor,
        )
        result = simulate(trial_forcing, geometry, trial_soil, trial_params)
        for j, idx in enumerate(indices):
            samples[s, j] = persistence_days_after(result.depth_m, idx, thr)
    return MonteCarloResult(
        persistence_by_event=samples,
        event_indices=indices,
        threshold_m=float(thr),
        n_samples=int(n_samples),
        seed=int(seed),
    )


# ---------------------------------------------------------------------------
# Datos reales (HYDRO-001 ronda 2): serie ET0 y proxy mensual GSW
# ---------------------------------------------------------------------------


def penman_monteith_series(
    temp_mean_c: Sequence[float] | np.ndarray,
    solar_radiation_mj: Sequence[float] | np.ndarray,
    relative_humidity_frac: Sequence[float] | float | np.ndarray = 0.6,
    wind_mps: Sequence[float] | float | np.ndarray = 2.0,
) -> np.ndarray:
    """ET0 diaria (mm/día) Penman-Monteith simplificado, elemento a elemento.

    ``relative_humidity_frac`` y ``wind_mps`` admiten escalares (constantes
    del periodo) o series diarias alineadas. Es el camino para series reales
    (p. ej. ERA5/Open-Meteo con HR/viento diarios observados) sin pasar por
    los valores por defecto de ``DailyForcing``: el resultado se pasa como
    ``et_mm`` explícita y queda etiquetado como ET0 **calculada**, no como
    producto ET satelital.
    """
    tmean = np.asarray(temp_mean_c, dtype=float)
    solar = np.asarray(solar_radiation_mj, dtype=float)
    if tmean.ndim != 1 or solar.shape != tmean.shape:
        raise ValueError(f"temp_mean_c/solar_radiation_mj deben ser series 1-D de igual longitud: {tmean.shape} / {solar.shape}")
    rh = np.broadcast_to(np.asarray(relative_humidity_frac, dtype=float), tmean.shape)
    wind = np.broadcast_to(np.asarray(wind_mps, dtype=float), tmean.shape)
    return np.array(
        [penman_monteith_et_mm(float(t), float(r), float(h), float(w)) for t, r, h, w in zip(tmean, solar, rh, wind, strict=True)],
        dtype=float,
    )


#: Base FTP del MonthlyHistory GSW v1.4 (VER4-0). La ruta histórica
#: ``.../GSW/v1_4/`` responde 404; los tiles viven bajo ``GSWE/``.
GSW_MONTHLY_BASE_URL = "https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/GSWE/MonthlyHistory/VER4-0/tiles"

#: Valor «agua» en los GeoTIFF de MonthlyHistory (1 = sin agua observada,
#: 2 = agua; verificado en la ventana de Kumasi: 99 % de píxeles valen 1).
GSW_MONTHLY_WATER_VALUE = 2


def gsw_monthly_tile_url(year: int, month: int, tile_row_offset: int = 280_000, tile_col_offset: int = 680_000) -> str:
    """URL de un tile mensual GSW (10°×10°, uint8, WGS84).

    Los offsets son el desplazamiento en píxeles del tile dentro del mosaico
    global (40 000 px/tile a 0,00025°/px). Para el tile 10W_10N (lon −10..0,
    lat 0..10, el que contiene Kumasi): fila 280 000, columna 680 000.
    """
    if not 1984 <= year <= 2100:
        raise ValueError(f"año GSW fuera de rango: {year}")
    if not 1 <= month <= 12:
        raise ValueError(f"mes fuera de 1..12: {month}")
    if tile_row_offset < 0 or tile_col_offset < 0:
        raise ValueError("offsets de tile negativos")
    return f"{GSW_MONTHLY_BASE_URL}/{year}/{year}_{month:02d}/{year}_{month:02d}-{tile_row_offset:010d}-{tile_col_offset:010d}.tif"


def monthly_cell_water_fractions(monthly: np.ndarray, pixels_per_cell: int, water_value: int = GSW_MONTHLY_WATER_VALUE) -> np.ndarray:
    """Fracción de píxeles con agua por celda y mes. ``(meses, filas, cols)`` → ``(meses, filas_celda, cols_celda)``.

    Las dimensiones espaciales deben ser múltiplos exactos de
    ``pixels_per_cell`` (para Kumasi: ventana 1400×1800 px con celdas de
    200 px → 7×9 celdas de la rejilla 0,05°); si no, ``ValueError`` — recortar
    la ventana antes de llamar, nunca agregar celdas parciales en silencio.
    """
    arr = np.asarray(monthly)
    if arr.ndim != 3:
        raise ValueError(f"se esperaba (meses, filas, cols); recibido shape {arr.shape}")
    if pixels_per_cell <= 0:
        raise ValueError(f"pixels_per_cell debe ser > 0: {pixels_per_cell}")
    n_months, n_rows, n_cols = (int(s) for s in arr.shape)
    if n_rows % pixels_per_cell != 0 or n_cols % pixels_per_cell != 0:
        raise ValueError(f"dimensiones {(n_rows, n_cols)} no múltiplos de pixels_per_cell={pixels_per_cell}: recorta la ventana a celdas completas")
    blocks = (arr == water_value).reshape(n_months, n_rows // pixels_per_cell, pixels_per_cell, n_cols // pixels_per_cell, pixels_per_cell)
    return np.asarray(blocks.mean(axis=(2, 4)), dtype=float)


def wet_month_runs(fractions: Sequence[float], threshold: float) -> list[int]:
    """Longitudes de las rachas de meses consecutivos con fracción ≥ ``threshold``.

    Lineal (enero→diciembre de un año): sin envoltura diciembre→enero entre
    años. Es la definición del proxy mensual de persistencia: GSW no
    resuelve días dentro del mes.
    """
    if not 0.0 <= threshold <= 1.0:
        raise ValueError(f"threshold fuera de [0, 1]: {threshold}")
    runs: list[int] = []
    current = 0
    for frac in fractions:
        if frac >= threshold:
            current += 1
        elif current > 0:
            runs.append(current)
            current = 0
    if current > 0:
        runs.append(current)
    return runs


def longest_wet_run_months(fractions: Sequence[float], threshold: float) -> int:
    """Meses consecutivos más largos con agua ≥ umbral (0 si nunca)."""
    runs = wet_month_runs(fractions, threshold)
    return max(runs) if runs else 0


def fetch_gsw_monthly_windows(year: int, bbox: tuple[float, float, float, float], months: Sequence[int] = range(1, 13)) -> np.ndarray:
    """Lee las ventanas mensuales GSW del ``bbox`` (red; rasterio perezoso).

    Devuelve el stack ``(meses, filas, cols)`` uint8 con los valores nativos
    del MonthlyHistory (2 = agua). Cada tile es internamente teselado
    (bloques 256×256), así que GDAL baja por rangos sólo los bloques de la
    ventana (~2,5 Mpx para el AOI de Kumasi), sin descargar el tile de 10°.
    """
    import rasterio  # import perezoso: los tests offline no necesitan el extra geo
    from rasterio.windows import from_bounds

    windows: list[np.ndarray] = []
    shape: tuple[int, int] | None = None
    for month in months:
        url = "/vsicurl/" + gsw_monthly_tile_url(year, int(month))
        with rasterio.open(url) as src:
            data = src.read(1, window=from_bounds(*bbox, src.transform))
        if shape is None:
            shape = data.shape
        elif data.shape != shape:
            raise ValueError(f"ventana mensual de forma distinta (mes {month}): {data.shape} != {shape}")
        windows.append(np.asarray(data))
    if not windows:
        raise ValueError("sin meses que leer")
    return np.stack(windows)


# ---------------------------------------------------------------------------
# Demo sintética (etiquetada; NO es validación con datos reales)
# ---------------------------------------------------------------------------


def _synthetic_demo_case() -> tuple[DailyForcing, DepressionGeometry, SoilParameters]:
    """Fixture sintética del demo: 90 días inventados, semilla conceptual fija."""
    n_days = 90
    precip = np.zeros(n_days, dtype=float)
    precip[5] = 35.0
    precip[25] = 20.0
    precip[45] = 50.0
    precip[70] = 15.0
    days = np.arange(n_days, dtype=float)
    temp_max = 33.0 + 2.0 * np.sin(days / 90.0 * 2.0 * np.pi)
    temp_min = 24.0 + 1.5 * np.sin(days / 90.0 * 2.0 * np.pi)
    forcing = DailyForcing(
        precip_mm=precip,
        temp_max_c=temp_max,
        temp_min_c=temp_min,
        latitude_deg=-5.0,
        start_day_of_year=150,
    )
    geometry = DepressionGeometry(area_m2=500.0, max_depth_m=0.4, catchment_area_m2=1500.0, area_exponent=0.5, slope_pct=3.0)
    soil = SoilParameters(texture_class="clay_loam")
    return forcing, geometry, soil


def run_demo() -> str:
    """Informe del demo con fixture sintética, etiquetada como tal en la salida."""
    forcing, geometry, soil = _synthetic_demo_case()
    base_params = HydrologyParameters(infiltration_multiplier=0.05)
    result = simulate(forcing, geometry, soil, base_params)
    events = result.persistence_events()

    lines: list[str] = [
        "DEMO SINTÉTICA — fixture inventada generada en código (90 días, eventos en días 5/25/45/70)",
        "ESTO NO ES VALIDACIÓN: no hay observaciones reales, ni SoilGrids, ni GSW, ni ET reales en esta demo.",
        "El modelo es ejecutable y calibrable; la calibración de abajo recupera un parámetro",
        "sintético conocido (modelo perfecto), lo que sólo verifica que la rejilla funciona.",
        "",
        f"Geometría: Amax={geometry.area_m2:.0f} m², hmax={geometry.max_depth_m:.2f} m, Vmax={geometry.max_volume_m3:.1f} m³",
        f"  cuenca externa={geometry.effective_catchment_area_m2:.0f} m²; suelo={soil.resolved_texture()}, Ks={soil.effective_ks_mm_day():.1f} mm/día",
        f"  CN={soil.effective_cn():.0f}, M={soil.green_ampt_m_mm():.1f} mm (suelo sintético)",
        f"Parámetros base: infiltración×{base_params.infiltration_multiplier}, umbral activación={base_params.activation_threshold_m * 100:.0f} cm",
        "",
        "Persistencia por episodio en la simulación base:",
    ]
    for ev in events:
        lines.append(f"  - inicio día {ev.start_index}: {ev.duration_days} días activo(s), calado máx {ev.peak_depth_m * 100:.1f} cm")
    if not events:
        lines.append("  - (ningún episodio sobre el umbral)")

    # Recuperación sintética: "observaciones" generadas con multiplicador conocido.
    true_inf = 0.35
    truth_run = simulate(forcing, geometry, soil, replace(base_params, infiltration_multiplier=true_inf))
    event_indices = [5, 45]
    synthetic_observed = [truth_run.persistence_after(i) for i in event_indices]
    calibration = calibrate_persistence(
        forcing,
        geometry,
        soil,
        synthetic_observed,
        event_indices,
        infiltration_grid=[0.1, 0.2, 0.35, 0.5, 1.0],
        base_params=base_params,
    )
    lines += [
        "",
        "Calibración sintética (recuperación, NO validación):",
        f"  - persistencias 'observadas' sintéticas (infiltración×{true_inf}): {synthetic_observed} días en eventos {event_indices}",
        f"  - recuperado: infiltración×{calibration.best_infiltration_multiplier}, RMSE={calibration.best_rmse_days:.2f} días",
    ]

    mc = monte_carlo_persistence(
        forcing,
        geometry,
        soil,
        base_params,
        n_samples=200,
        seed=7,
        sigma_infiltration_ln=0.5,
        sigma_et_ln=0.2,
        sigma_precip_ln=0.15,
        event_indices=event_indices,
    )
    pct = mc.percentiles()
    lines += [
        "",
        "Incertidumbre Monte Carlo (200 muestras, semilla 7, sobre la misma fixture sintética):",
        f"  - persistencia agregada p10/p50/p90: {pct[10.0]:.1f} / {pct[50.0]:.1f} / {pct[90.0]:.1f} días",
        "",
        "FIN DEMO SINTÉTICA — pendiente de datos reales: SoilGrids (textura), GSW/observaciones de persistencia y ET real para calibrar y validar.",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# HYDRO-004 (añadido aditivo al final): ET0 FAO-56 desde series NASA POWER
# ---------------------------------------------------------------------------

from collections.abc import Mapping as _NasaPowerMapping  # noqa: E402 - añadido al final sin tocar los imports existentes


def penman_monteith_et0_from_nasa_power_series(
    series: _NasaPowerMapping[str, Sequence[float | None] | np.ndarray],
    dates: Sequence[str],
) -> tuple[tuple[str, ...], np.ndarray]:
    """ET0 diaria FAO-56 desde un dict de series NASA POWER (HYDRO-004).

    Adaptador aditivo: no duplica la física — delega día a día en
    ``penman_monteith_et_mm`` (Penman-Monteith simplificado ya validado en
    HYDRO-001/002/003), con la misma estimación de ``Rn`` por defecto, para
    que la comparación NASA POWER vs Open-Meteo sea entre forcings y no
    entre métodos. ``ALLSKY_SFC_LW_DWN`` y ``PS`` de NASA POWER se
    descargan pero **no** entran aquí: usarlos cambiaría el método
    (``Rn`` con onda larga y ``γ`` con presión) y rompería esa
    comparabilidad; quedan disponibles para una variante futura etiquetada.

    Variables NASA POWER aceptadas (unidades de la API):

    * ``T2M`` (°C) para la media; si falta, ``(T2M_MAX+T2M_MIN)/2``.
    * ``ALLSKY_SFC_SW_DWN`` (MJ/m²/día) — obligatoria: es ``Rs``.
    * ``RH2M`` (%) → fracción; si falta, HR derivada de ``T2MDEW`` con la
      misma forma de Magnus de ``penman_monteith_et_mm``
      (``ea/es(Tmean)``, recortada a [0, 1]).
    * ``WS2M`` (m/s); si falta, el defecto 2,0 m/s de la función escalar.

    ``dates`` se parsea como fecha ISO (``YYYY-MM-DD``; se acepta también el
    formato compacto NASA ``YYYYMMDD``) y se devuelve normalizada a ISO,
    exigiendo orden estrictamente creciente. El fill NASA ``-999`` y los
    ``None`` de un JSON guardado se tratan como NaN: ese día devuelve ET0
    NaN (nunca un número inventado) y el resto de la serie no se contamina.

    Returns:
        ``(fechas_iso, et0_mm_dia)`` alineados, con la longitud de ``dates``.
    """
    from datetime import date as _date
    from datetime import datetime as _datetime

    if len(dates) == 0:
        raise ValueError("dates vacío: se necesita al menos un día")
    parsed_dates: list[_date] = []
    for raw in dates:
        text = str(raw).strip()
        try:
            parsed = _date.fromisoformat(text) if "-" in text else _datetime.strptime(text, "%Y%m%d").date()
        except ValueError as exc:
            raise ValueError(f"fecha inválida (se espera ISO YYYY-MM-DD o YYYYMMDD): {raw!r}") from exc
        parsed_dates.append(parsed)
    if any(b <= a for a, b in zip(parsed_dates, parsed_dates[1:], strict=False)):
        raise ValueError("dates debe ser estrictamente creciente (serie diaria alineada)")
    n_days = len(parsed_dates)
    iso_dates = tuple(d.isoformat() for d in parsed_dates)

    def _series(name: str) -> np.ndarray | None:
        if name not in series:
            return None
        arr = np.array(series[name], dtype=float)  # copia: no mutar al llamante; None -> NaN
        if arr.ndim != 1 or arr.shape != (n_days,):
            raise ValueError(f"serie {name} con longitud {arr.shape} distinta de dates ({n_days},)")
        arr[arr == -999.0] = np.nan  # fill NASA POWER sin pasar por el parser
        return arr

    t2m = _series("T2M")
    if t2m is not None:
        tmean = t2m
    else:
        tmax, tmin = _series("T2M_MAX"), _series("T2M_MIN")
        if tmax is None or tmin is None:
            raise ValueError("se necesita T2M o T2M_MAX+T2M_MIN para la temperatura media")
        tmean = 0.5 * (tmax + tmin)
    solar = _series("ALLSKY_SFC_SW_DWN")
    if solar is None:
        raise ValueError("se necesita ALLSKY_SFC_SW_DWN (radiación solar incidente, MJ/m²/día)")
    rh_pct = _series("RH2M")
    if rh_pct is not None:
        rh_frac = rh_pct / 100.0
    else:
        tdew = _series("T2MDEW")
        if tdew is None:
            raise ValueError("se necesita RH2M o T2MDEW para la humedad relativa")
        es_mean = 0.6108 * np.exp(17.27 * tmean / (tmean + 237.3))
        es_dew = 0.6108 * np.exp(17.27 * tdew / (tdew + 237.3))
        rh_frac = np.clip(es_dew / es_mean, 0.0, 1.0)
    wind = _series("WS2M")
    wind_arr = wind if wind is not None else np.full(n_days, 2.0)

    et0 = np.full(n_days, np.nan, dtype=float)
    for i in range(n_days):
        t_i, rs_i, rh_i, w_i = float(tmean[i]), float(solar[i]), float(rh_frac[i]), float(wind_arr[i])
        if not (np.isfinite(t_i) and np.isfinite(rs_i) and np.isfinite(rh_i) and np.isfinite(w_i)):
            continue  # día con fill/sin dato: ET0 NaN, explícito
        et0[i] = penman_monteith_et_mm(t_i, rs_i, rh_i, w_i)
    return iso_dates, et0


def main(argv: Sequence[str] | None = None) -> int:
    """CLI: ``python -m mal_data_climate.ml.hydrology --demo`` (fixture sintética)."""
    parser = argparse.ArgumentParser(description="Balance hídrico de depresiones (demo sintética etiquetada)")
    parser.add_argument("--demo", action="store_true", help="ejecuta la demo con fixture sintética etiquetada")
    args = parser.parse_args(argv)
    if not args.demo:
        parser.print_help()
        return 0
    print(run_demo())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
