"""Tests de escenarios ENSO a 24 meses (ENS-001).

Deterministas (semillas fijas) y rápidos: sin datos reales, todo sintético.
"""

import numpy as np
import pytest

from mal_data_climate.ml.enso_scenarios import (
    DEFAULT_BIOME_FACTORS,
    EnsoPhase,
    EnsoThresholds,
    classify_enso_phase,
    classify_enso_phases,
    empirical_crps,
    estimate_transition_matrix,
    evaluate_by_horizon,
    generate_phase_trajectories,
    main,
    propagate_precipitation,
    scenario_probabilities,
    validate_transition_matrix,
)

PERSISTENT = np.array([[0.85, 0.13, 0.02], [0.08, 0.84, 0.08], [0.02, 0.13, 0.85]])
CELLS = ("savanna", "savanna", "semi_arid", "rainforest")
CLIMATOLOGY = {"savanna": 120.0, "semi_arid": 45.0, "rainforest": 210.0}
CLIM_PER_CELL = np.array([CLIMATOLOGY[b] for b in CELLS])


# --- Clasificación desde ONI -------------------------------------------------


def test_classify_phase_default_thresholds() -> None:
    assert classify_enso_phase(0.5) is EnsoPhase.EL_NINO
    assert classify_enso_phase(1.7) is EnsoPhase.EL_NINO
    assert classify_enso_phase(-0.5) is EnsoPhase.LA_NINA
    assert classify_enso_phase(-1.2) is EnsoPhase.LA_NINA
    assert classify_enso_phase(0.49) is EnsoPhase.NEUTRAL
    assert classify_enso_phase(-0.49) is EnsoPhase.NEUTRAL
    assert classify_enso_phase(0.0) is EnsoPhase.NEUTRAL


def test_classify_phase_configurable_thresholds() -> None:
    thresholds = EnsoThresholds(el_nino_min=1.0, la_nina_max=-1.0)
    assert classify_enso_phase(0.7, thresholds) is EnsoPhase.NEUTRAL
    assert classify_enso_phase(1.0, thresholds) is EnsoPhase.EL_NINO
    assert classify_enso_phase(-0.9, thresholds) is EnsoPhase.NEUTRAL
    assert classify_enso_phase(-1.0, thresholds) is EnsoPhase.LA_NINA


def test_classify_phases_series_and_validation() -> None:
    codes = classify_enso_phases(np.array([2.0, 0.6, 0.0, -0.6, -2.0]))
    assert codes.tolist() == [2, 2, 1, 0, 0]
    with pytest.raises(ValueError):
        classify_enso_phase(float("nan"))
    with pytest.raises(ValueError):
        classify_enso_phases(np.array([[0.0, 1.0]]))
    with pytest.raises(ValueError):
        EnsoThresholds(el_nino_min=-0.5, la_nina_max=0.5)


# --- Matriz de transición ----------------------------------------------------


def test_estimate_transition_matrix_counts_and_dirichlet() -> None:
    # Transiciones: 2→2, 2→1, 1→0, 0→1, 1→1  ⇒  conteos por fila:
    #   desde 0: [0,1,0] · desde 1: [1,1,0] · desde 2: [0,1,1]
    phases = np.array([2, 2, 1, 0, 1, 1])
    matrix = estimate_transition_matrix(phases, alpha=1.0)
    expected = np.array([[1, 2, 1], [2, 2, 1], [1, 2, 2]], dtype=float)
    expected /= expected.sum(axis=1, keepdims=True)
    np.testing.assert_allclose(matrix, expected)
    np.testing.assert_allclose(matrix.sum(axis=1), np.ones(3))


def test_estimate_transition_matrix_unobserved_row_is_uniform() -> None:
    matrix = estimate_transition_matrix(np.array([0, 2, 0, 2, 0]), alpha=0.5)
    np.testing.assert_allclose(matrix[1], [1 / 3, 1 / 3, 1 / 3])


def test_estimate_transition_matrix_is_pure_and_validates() -> None:
    phases = [1, 1, 2, 2, 1, 0]
    first = estimate_transition_matrix(phases)
    second = estimate_transition_matrix(phases)
    np.testing.assert_array_equal(first, second)
    with pytest.raises(ValueError):
        estimate_transition_matrix(phases, alpha=0.0)
    with pytest.raises(ValueError):
        estimate_transition_matrix([1])  # sin transiciones
    with pytest.raises(ValueError):
        estimate_transition_matrix([1, 3])  # código fuera de rango
    with pytest.raises(ValueError):
        estimate_transition_matrix([1, 0.5])  # código no entero


def test_validate_transition_matrix_rejects_bad_rows() -> None:
    validate_transition_matrix(PERSISTENT)
    with pytest.raises(ValueError, match="sumar 1"):
        validate_transition_matrix(np.array([[0.5, 0.5, 0.5], [0, 1, 0], [1, 0, 0]]))
    with pytest.raises(ValueError):
        validate_transition_matrix(np.array([[1.1, -0.1, 0.0], [0, 1, 0], [1, 0, 0]]))
    with pytest.raises(ValueError):
        validate_transition_matrix(np.eye(2))


# --- Trayectorias y escenarios -----------------------------------------------


def test_generate_trajectories_deterministic_shape_and_range() -> None:
    first = generate_phase_trajectories(EnsoPhase.EL_NINO, PERSISTENT, n_trajectories=50, horizon_months=24, seed=42)
    second = generate_phase_trajectories(EnsoPhase.EL_NINO, PERSISTENT, n_trajectories=50, horizon_months=24, seed=42)
    other_seed = generate_phase_trajectories(EnsoPhase.EL_NINO, PERSISTENT, n_trajectories=50, horizon_months=24, seed=43)
    np.testing.assert_array_equal(first, second)
    assert not np.array_equal(first, other_seed)
    assert first.shape == (50, 24)
    assert set(np.unique(first)).issubset({0, 1, 2})


def test_generate_trajectories_identity_and_cycle_matrices() -> None:
    identity = np.eye(3)
    stayed = generate_phase_trajectories(EnsoPhase.LA_NINA, identity, n_trajectories=10, seed=1)
    assert np.all(stayed == int(EnsoPhase.LA_NINA))

    cycle = np.array([[0, 1, 0], [0, 0, 1], [1, 0, 0]], dtype=float)  # 0→1→2→0…
    rotated = generate_phase_trajectories(EnsoPhase.NEUTRAL, cycle, n_trajectories=5, seed=1)[0]
    assert rotated[:3].tolist() == [2, 0, 1]

    with pytest.raises(ValueError):
        generate_phase_trajectories(EnsoPhase.NEUTRAL, np.array([[0.5, 0.5, 0.5]] * 3), n_trajectories=0)


def test_scenario_probabilities_dominant_phase() -> None:
    trajectories = np.array(
        [
            [2, 2, 2, 1, 1],  # dominante El Niño
            [0, 0, 1, 0, 2],  # dominante La Niña
            [1, 1, 1, 1, 0],  # dominante Neutral
            [2, 1, 2, 1, 2],  # dominante El Niño
        ]
    )
    probs = scenario_probabilities(trajectories)
    assert probs[EnsoPhase.EL_NINO] == pytest.approx(0.5)
    assert probs[EnsoPhase.LA_NINA] == pytest.approx(0.25)
    assert probs[EnsoPhase.NEUTRAL] == pytest.approx(0.25)
    assert sum(probs.values()) == pytest.approx(1.0)


def test_scenario_probabilities_from_generated_trajectories() -> None:
    trajectories = generate_phase_trajectories(EnsoPhase.EL_NINO, np.eye(3), n_trajectories=20, seed=3)
    probs = scenario_probabilities(trajectories)
    assert probs[EnsoPhase.EL_NINO] == pytest.approx(1.0)
    assert probs[EnsoPhase.NEUTRAL] == 0.0


# --- Propagación a precipitación --------------------------------------------


def test_propagate_exact_without_noise() -> None:
    # Sin ruido: precip = climatología × factor de fase, exactamente.
    traj = np.array([[2, 1, 0] * 8])  # 24 meses: Niño, Neutral, Niña, …
    ens = propagate_precipitation(
        traj,
        CELLS,
        CLIMATOLOGY,
        DEFAULT_BIOME_FACTORS,
        members_per_trajectory=1,
        common_noise_cv=0.0,
        cell_noise_cv=0.0,
        seed=0,
    )
    assert ens.precipitation.shape == (1, 4, 24)
    assert ens.n_members == 1 and ens.n_cells == 4 and ens.horizon_months == 24
    savanna_factor = {"nino": 1.25, "neutral": 1.0, "nina": 0.75}
    np.testing.assert_allclose(ens.precipitation[0, 0, 0], 120.0 * savanna_factor["nino"])
    np.testing.assert_allclose(ens.precipitation[0, 0, 1], 120.0 * savanna_factor["neutral"])
    np.testing.assert_allclose(ens.precipitation[0, 0, 2], 120.0 * savanna_factor["nina"])
    np.testing.assert_allclose(ens.precipitation[0, 2, 0], 45.0 * 1.4)  # semi_arid en Niño
    assert np.all(ens.precipitation >= 0)


def test_propagate_custom_factor_table_and_validation() -> None:
    factors = {"only": {EnsoPhase.LA_NINA: 0.5, EnsoPhase.NEUTRAL: 1.0, EnsoPhase.EL_NINO: 2.0}}
    ens = propagate_precipitation(
        np.array([[2, 0]]),
        ("only",),
        {"only": 100.0},
        factors,
        members_per_trajectory=1,
        common_noise_cv=0.0,
        cell_noise_cv=0.0,
    )
    np.testing.assert_allclose(ens.precipitation[0, 0], [200.0, 50.0])
    with pytest.raises(ValueError):
        propagate_precipitation(np.array([[1]]), ("missing",), CLIMATOLOGY, DEFAULT_BIOME_FACTORS)
    with pytest.raises(ValueError):
        propagate_precipitation(np.array([[1]]), ("savanna",), {}, DEFAULT_BIOME_FACTORS)
    with pytest.raises(ValueError):
        propagate_precipitation(np.array([[9]]), ("savanna",), CLIMATOLOGY, DEFAULT_BIOME_FACTORS)


def test_spatial_coherence_same_member_vs_between_members() -> None:
    traj = generate_phase_trajectories(
        EnsoPhase.EL_NINO,
        np.array([[0.7, 0.2, 0.1], [0.15, 0.7, 0.15], [0.1, 0.2, 0.7]]),
        n_trajectories=60,
        horizon_months=24,
        seed=11,
    )
    ens = propagate_precipitation(
        traj,
        CELLS,
        CLIMATOLOGY,
        DEFAULT_BIOME_FACTORS,
        members_per_trajectory=2,
        seed=12,
    )
    precip, member_traj = ens.precipitation, ens.member_trajectory

    within, between = [], []
    for m in range(precip.shape[0]):
        a, b = precip[m, 0], precip[m, 1]  # dos celdas savanna del mismo miembro
        within.append(float(np.corrcoef(a, b)[0, 1]))
        partner = next(j for j in range(precip.shape[0]) if member_traj[j] != member_traj[m])
        between.append(float(np.corrcoef(a, precip[partner, 1])[0, 1]))

    assert float(np.mean(within)) > 0.8
    assert float(np.mean(within)) > float(np.mean(between)) + 0.4


def test_spatial_coherence_common_temporal_factor_is_shared() -> None:
    # Sin ruido por celda, el cociente entre dos celdas del mismo bioma es
    # constante en el tiempo y entre miembros: el factor temporal es común.
    traj = generate_phase_trajectories(EnsoPhase.NEUTRAL, PERSISTENT, n_trajectories=10, horizon_months=24, seed=5)
    ens = propagate_precipitation(
        traj,
        CELLS,
        CLIMATOLOGY,
        DEFAULT_BIOME_FACTORS,
        members_per_trajectory=2,
        common_noise_cv=0.2,
        cell_noise_cv=0.0,
        seed=6,
    )
    ratios = ens.precipitation[:, 0, :] / ens.precipitation[:, 1, :]  # ambas savanna, misma climatología
    np.testing.assert_allclose(ratios, 1.0)
    # Entre biomas el ruido común se cancela en el cociente y sólo queda el
    # cociente de factores de fase de la trayectoria del miembro.
    member_phases = ens.phase_trajectories[ens.member_trajectory]
    relative = (ens.precipitation[:, 2, :] / CLIMATOLOGY["semi_arid"]) / (ens.precipitation[:, 0, :] / CLIMATOLOGY["savanna"])
    expected = np.array(
        [[DEFAULT_BIOME_FACTORS["semi_arid"][EnsoPhase(int(p))] / DEFAULT_BIOME_FACTORS["savanna"][EnsoPhase(int(p))] for p in row] for row in member_phases]
    )
    np.testing.assert_allclose(relative, expected)


def test_propagate_deterministic_with_seed() -> None:
    traj = generate_phase_trajectories(EnsoPhase.NEUTRAL, PERSISTENT, n_trajectories=8, seed=1)
    first = propagate_precipitation(traj, CELLS, CLIMATOLOGY, DEFAULT_BIOME_FACTORS, seed=99)
    second = propagate_precipitation(traj, CELLS, CLIMATOLOGY, DEFAULT_BIOME_FACTORS, seed=99)
    np.testing.assert_array_equal(first.precipitation, second.precipitation)
    assert first.member_trajectory.tolist() == np.repeat(np.arange(8), 4).tolist()  # default: 4 miembros/trayectoria


# --- CRPS y skill por horizonte ----------------------------------------------


def test_empirical_crps_known_values() -> None:
    assert float(empirical_crps(np.array([5.0, 5.0]), np.array(5.0))) == 0.0
    # E|X−y|=5, E|X−X'|=5 ⇒ CRPS = 5 − 2.5 = 2.5
    assert float(empirical_crps(np.array([0.0, 10.0]), np.array(5.0))) == pytest.approx(2.5)
    # Miembro único: CRPS = |x−y|
    assert float(empirical_crps(np.array([3.0]), np.array(5.0))) == pytest.approx(2.0)


def test_empirical_crps_matches_brute_force() -> None:
    rng = np.random.default_rng(0)
    members = rng.normal(50, 10, size=(7, 3, 4))
    obs = rng.normal(50, 10, size=(3, 4))
    brute = np.empty((3, 4))
    for idx in np.ndindex(3, 4):
        x = members[(slice(None),) + idx]
        brute[idx] = np.mean(np.abs(x - obs[idx])) - 0.5 * np.mean(np.abs(x[:, None] - x[None, :]))
    np.testing.assert_allclose(empirical_crps(members, obs), brute)


def test_skill_decays_with_horizon_on_synthetic_fixture() -> None:
    # Verdad sintética: El Niño persiste los 24 meses (realización de la
    # misma física de propagación, con su propio ruido/semilla).
    traj = generate_phase_trajectories(EnsoPhase.EL_NINO, PERSISTENT, n_trajectories=400, horizon_months=24, seed=123)
    ens = propagate_precipitation(traj, CELLS, CLIMATOLOGY, DEFAULT_BIOME_FACTORS, members_per_trajectory=2, seed=456)
    truth_traj = np.full((1, 24), int(EnsoPhase.EL_NINO))
    truth = propagate_precipitation(
        truth_traj,
        CELLS,
        CLIMATOLOGY,
        DEFAULT_BIOME_FACTORS,
        members_per_trajectory=1,
        common_noise_cv=0.15,
        seed=789,
    ).precipitation[0]

    skills = evaluate_by_horizon(ens.precipitation, truth, CLIM_PER_CELL)
    assert set(skills) == {"1-3", "3-12", "12-24"}
    mae_skills = [skills[label].skill_mae for label in ("1-3", "3-12", "12-24")]
    assert mae_skills[0] > mae_skills[1] > mae_skills[2]  # el skill decae con el horizonte
    assert mae_skills[0] > 0.0  # a corto plazo bate a la climatología
    assert skills["1-3"].skill_crps > skills["12-24"].skill_crps
    assert skills["1-3"].start_month == 1 and skills["1-3"].end_month == 3
    assert skills["12-24"].start_month == 13 and skills["12-24"].end_month == 24


def test_evaluate_by_horizon_shapes_and_errors() -> None:
    rng = np.random.default_rng(0)
    precip = rng.normal(100, 10, size=(20, 24))  # forma 2D: (miembros, meses)
    obs = rng.normal(100, 10, size=24)
    skills = evaluate_by_horizon(precip, obs, 100.0)
    skill = skills["1-3"]
    assert skill.crps_climatology == pytest.approx(skill.mae_climatology)  # puntual: CRPS = MAE
    assert skill.skill_mae == pytest.approx(1.0 - skill.mae_ensemble_median / skill.mae_climatology)

    with pytest.raises(ValueError):
        evaluate_by_horizon(precip, obs[:-1], 100.0)
    with pytest.raises(ValueError):
        evaluate_by_horizon(precip, obs, 100.0, windows=(("bad", 1, 99),))


def test_demo_main_runs_and_is_labelled_synthetic(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--demo"]) == 0
    out = capsys.readouterr().out
    assert "SINTETICA" in out
    assert "Probabilidades de escenario" in out
    assert "Coherencia espacial" in out
    assert "1-3" in out and "12-24" in out
