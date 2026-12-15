"""Tests para CLIMATE-016: QM-BC por bioma×mes antes que particle filter."""

from dataclasses import replace

import numpy as np
import pytest

from mal_data_climate.ml.qm_bc import (
    MIN_PARTICLES_PF,
    QuantileMappingBiasCorrector,
    bernoulli_crps,
    crpss,
    delta_crpSS,
    evaluate_pf_kill_criterion,
    evaluate_walk_forward,
    generate_synthetic_fixture,
    particle_filter_probabilities,
    run_synthetic_evaluation,
)


def _fitted_corrector() -> QuantileMappingBiasCorrector:
    """Train: forecast inflado (x1.5) frente a referencia, un solo estrato."""
    reference = np.linspace(0.05, 0.85, 41)
    forecast = np.clip(reference * 1.1 + 0.15, 0.0, 1.0)
    return QuantileMappingBiasCorrector.fit(
        ["sahel"] * 41,
        [6] * 41,
        forecast,
        reference,
    )


def test_qm_is_monotonic_bounded_and_deflates_inflation():
    corrector = _fitted_corrector()
    values = np.array([0.0, 0.2, 0.35, 0.6, 0.9, 1.0])
    corrected = corrector.transform(values, ["sahel"] * len(values), [6] * len(values))

    assert np.all(np.diff(corrected) >= 0.0)  # monotónico no decreciente
    assert np.all((corrected >= 0.0) & (corrected <= 1.0))
    # El forecast inflado se corrige hacia abajo en el cuerpo de la distribución.
    assert corrected[2] < values[2]
    assert corrected[3] < values[3]
    # Cola: fuera del rango train satura dentro del rango ref train (deflación
    # acotada), nunca fuera de [min_ref, max_ref]. El extremo superior no llega
    # exactamente a max_ref porque el forecast train está clipado en 1.0 con
    # empates y su rango medio queda por debajo del cuantil 1.
    mapping = corrector.mappings[("sahel", 6)]
    assert corrected[-1] <= float(mapping.reference_sorted.max())
    assert corrected[-1] >= corrected[-2]
    assert corrected[0] >= float(mapping.reference_sorted.min())


def test_qm_identity_when_reference_equals_forecast():
    reference = np.linspace(0.1, 0.9, 21)
    corrector = QuantileMappingBiasCorrector.fit(["sudan"] * 21, [3] * 21, reference.copy(), reference)
    corrected = corrector.transform(reference, ["sudan"] * 21, [3] * 21)
    np.testing.assert_allclose(corrected, reference, atol=0.03)


def test_qm_handles_zero_abundance_with_mid_rank():
    # 60 % de ceros en forecast, 25 % en referencia: los ceros colapsan a un
    # único valor corregido (determinista) y el resto es monotónico.
    forecast = np.array([0.0] * 30 + list(np.linspace(0.1, 0.9, 20)))
    reference = np.array([0.0] * 12 + list(np.linspace(0.05, 0.95, 38)))
    corrector = QuantileMappingBiasCorrector.fit(["sahel"] * 50, [1] * 50, forecast, reference)

    mapping = corrector.mappings[("sahel", 1)]
    assert mapping.zero_fraction_forecast == pytest.approx(0.6)
    assert mapping.zero_fraction_reference == pytest.approx(0.24)

    corrected = corrector.transform(forecast, ["sahel"] * 50, [1] * 50)
    assert np.all(corrected[:30] == corrected[0])  # empates -> mismo valor
    assert np.all(np.diff(corrected) >= 0.0)
    assert np.all((corrected >= 0.0) & (corrected <= 1.0))
    # Exceso de ceros forecast frente a referencia: el cero se desinfla a >0 pequeño.
    assert 0.0 < corrected[0] < corrected[30]


def test_qm_unseen_stratum_falls_back_to_global_train_pool():
    corrector = _fitted_corrector()
    unseen = corrector.transform_one(0.5, "rainforest", 12)
    expected = float(corrector.global_map.apply(np.array([0.5]))[0])  # type: ignore[union-attr]
    assert unseen == pytest.approx(expected)
    assert ("rainforest", 12) not in corrector.mappings


def test_qm_fit_uses_only_the_train_arrays_passed():
    # Mutar la validación después del fit no cambia el mapeo: fit solo vio train.
    biomes = ["sudan"] * 10
    months = [4] * 10
    forecast_train = np.linspace(0.1, 0.8, 10)
    reference_train = np.linspace(0.05, 0.7, 10)
    corrector = QuantileMappingBiasCorrector.fit(biomes, months, forecast_train, reference_train)
    before = corrector.transform(np.array([0.3, 0.6]), ["sudan", "sudan"], [4, 4])

    forecast_train[:] = 0.99  # mutación posterior de los arrays de entrada
    reference_train[:] = 0.01
    after = corrector.transform(np.array([0.3, 0.6]), ["sudan", "sudan"], [4, 4])
    np.testing.assert_array_equal(before, after)


@pytest.mark.parametrize(
    ("biomes", "months", "forecast", "reference"),
    [
        (["a"], [1], np.array([1.2]), np.array([0.5])),  # prob > 1
        (["a"], [13], np.array([0.5]), np.array([0.5])),  # mes fuera de rango
        (["a", "b"], [1, 1], np.array([0.5]), np.array([0.5])),  # longitudes
        (["a"], [1], np.array([np.nan]), np.array([0.5])),  # no finito
    ],
)
def test_qm_rejects_invalid_train(biomes, months, forecast, reference):
    with pytest.raises(ValueError):
        QuantileMappingBiasCorrector.fit(biomes, months, forecast, reference)


def test_qm_transform_rejects_out_of_range_probabilities():
    corrector = _fitted_corrector()
    with pytest.raises(ValueError):
        corrector.transform(np.array([1.5]), ["sahel"], [6])
    with pytest.raises(ValueError):
        corrector.transform_one(0.5, "sahel", 13)


def test_bernoulli_crps_equals_brier_and_crpSS_climatology_is_zero():
    probs = np.array([0.2, 0.8, 0.5])
    obs = np.array([0.0, 1.0, 1.0])
    np.testing.assert_allclose(bernoulli_crps(probs, obs), (probs - obs) ** 2)
    assert crpss(probs, obs, probs) == pytest.approx(0.0)


def test_synthetic_fixture_is_deterministic_and_biased_by_stratum():
    fixture_a = generate_synthetic_fixture(seed=99, n_train_per_stratum=5, n_valid_per_stratum=4)
    fixture_b = generate_synthetic_fixture(seed=99, n_train_per_stratum=5, n_valid_per_stratum=4)
    np.testing.assert_array_equal(fixture_a.forecast_raw, fixture_b.forecast_raw)
    np.testing.assert_array_equal(fixture_a.observations, fixture_b.observations)

    # Sesgo conocido: sahel sobre-forecast (raw >> p_true) y sudan infra (raw << p_true).
    for biome, sign in (("sahel", 1.0), ("sudan", -1.0)):
        mask = fixture_a.biomes == biome
        assert sign * float(np.mean(fixture_a.forecast_raw[mask] - fixture_a.p_true[mask])) > 0.05


def test_walk_forward_bc_recovers_constructed_bias_oos():
    fixture = generate_synthetic_fixture(seed=7, n_train_per_stratum=18, n_valid_per_stratum=14)
    result = evaluate_walk_forward(fixture)

    # BC recupera bajo el sesgo construido: ΔCRPSS positivo y amplio OOS.
    assert result.delta_crpSS_global > 0.10
    for lead in (1, 2, 3):
        assert result.delta_crpSS_by_lead[lead] > 0.10
        assert result.crpSS_bc_by_lead[lead] > result.crpSS_raw_by_lead[lead]
    # Por bioma×mes (agregado) y por bioma×mes×lead existen y mayoritariamente mejoran.
    assert len(result.delta_crpSS_by_biome_month) == 36
    assert len(result.delta_crpSS_by_biome_month_lead) == 36 * 3
    positive = sum(1 for delta in result.delta_crpSS_by_biome_month.values() if delta > 0.0)
    assert positive >= 30
    assert result.corrected_valid.shape == fixture.observations[~fixture.is_train].shape
    assert np.all((result.corrected_valid >= 0.0) & (result.corrected_valid <= 1.0))


def test_walk_forward_never_fits_on_validation_reference():
    fixture = generate_synthetic_fixture(seed=5, n_train_per_stratum=10, n_valid_per_stratum=8)
    baseline = evaluate_walk_forward(fixture)

    mutated_reference = fixture.reference_prob.copy()
    mutated_reference[~fixture.is_train] = 0.99  # veneno solo en validación
    mutated_fixture = replace(fixture, reference_prob=mutated_reference)
    after = evaluate_walk_forward(mutated_fixture)

    # La referencia de validación no entra en fit ni en climatología: resultado idéntico.
    np.testing.assert_array_equal(baseline.corrected_valid, after.corrected_valid)
    assert after.delta_crpSS_global == pytest.approx(baseline.delta_crpSS_global)


def test_pf_kill_criterion_verdict_logic():
    rng = np.random.default_rng(0)
    obs = rng.integers(0, 2, size=(60, 3)).astype(float)
    clim = np.full(obs.shape, 0.4)
    bc = np.full(obs.shape, 0.4)  # BC == climatología

    perfect_pf = obs.copy()
    verdict_ok = evaluate_pf_kill_criterion(perfect_pf, bc, obs, clim)
    assert verdict_ok.pf_justified is True
    assert verdict_ok.delta_crpSS_pf_vs_bc_global >= 0.02

    identical_pf = bc.copy()
    verdict_no = evaluate_pf_kill_criterion(identical_pf, bc, obs, clim)
    assert verdict_no.pf_justified is False
    assert verdict_no.delta_crpSS_pf_vs_bc_global == pytest.approx(0.0)

    # El veredicto es exactamente el umbral documentado sobre el Δ computado.
    expected = delta_crpSS(perfect_pf, bc, obs, clim)
    assert verdict_ok.pf_justified == bool(expected >= 0.02)


def test_particle_filter_probabilities_guard_and_shape():
    bc = np.full((6, 3), 0.4)
    obs = np.array([[0, 1, 0], [1, 1, 0], [0, 0, 1], [1, 0, 0], [0, 1, 1], [1, 1, 1]], dtype=float)
    clim = np.full(obs.shape, 0.4)

    guarded = particle_filter_probabilities(bc, obs, clim, n_particles=MIN_PARTICLES_PF - 1)
    assert guarded.fallback_fraction == 1.0  # por debajo del mínimo: fallback BC
    np.testing.assert_array_equal(guarded.probs, bc)

    pf = particle_filter_probabilities(bc, obs, clim, n_particles=25, seed=3)
    assert pf.probs.shape == bc.shape
    assert pf.fallback_fraction == 0.0
    assert np.all((pf.probs >= 0.0) & (pf.probs <= 1.0))
    assert 0.0 <= pf.ess_shrinkage_fraction <= 1.0
    assert 0.0 < pf.mean_ess_fraction <= 1.0


def test_synthetic_evaluation_pf_not_justified_against_bc():
    evaluation = run_synthetic_evaluation(seed=11, n_train_per_stratum=10, n_valid_per_stratum=6, pf_n_particles=25)
    verdict = evaluation.pf_verdict

    assert evaluation.walk_forward.delta_crpSS_global > 0.10  # BC sí recupera
    assert verdict.pf_justified == bool(verdict.delta_crpSS_pf_vs_bc_global >= 0.02)
    # Tanguy 2025 en esta fixture: el PF secuencial no bate a BC (con ventaja
    # secuencial incluida), luego el kill-criterion lo descarta.
    assert verdict.pf_justified is False
    assert verdict.delta_crpSS_pf_vs_bc_global < 0.0
    assert set(verdict.delta_crpSS_by_lead) == {1, 2, 3}


def test_main_demo(capsys):
    import mal_data_climate.ml.qm_bc as qm_bc

    assert qm_bc.main(["--demo"]) == 0
    out = capsys.readouterr().out
    assert "SINTÉTICO ETIQUETADO" in out
    assert "ΔCRPSS global BC vs crudo" in out
    assert "pf_justified=" in out
