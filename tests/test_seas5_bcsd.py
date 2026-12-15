"""Tests para CLIMATE-015: fusión SEAS5-BCSD (0-6) + Markov×ENSO ENS-001 (7-24).

Sin red: la sonda del WDCC se mockea y todo lo demás usa arrays/fixture
sintética etiquetada.
"""

import urllib.error

import numpy as np
import pytest

from mal_data_climate.ml import seas5_bcsd as sb


@pytest.fixture(scope="module")
def fixture():
    return sb.make_synthetic_bcsd_fixture()


def _all_pass_gate(biomes):
    return sb.BiomeLeadGate({b: {lead: 1.0 for lead in range(25)} for b in biomes})


# ---------------------------------------------------------------------------
# Fixture sintética etiquetada
# ---------------------------------------------------------------------------


def test_fixture_shapes_label_and_determinism(fixture):
    assert fixture.is_synthetic
    assert "SYNTHETIC" in fixture.label
    assert fixture.bcsd_cases.shape == (24, 25, 7, 6)  # 25 miembros hindcast, leads 0-6
    assert fixture.markov_cases.shape == (24, 20, 24, 6)
    assert fixture.observations.shape == (24, 25, 6)
    assert fixture.bcsd_observations.shape == (24, 7, 6)
    assert fixture.markov_observations.shape == (24, 24, 6)
    again = sb.make_synthetic_bcsd_fixture()
    np.testing.assert_array_equal(again.bcsd_cases, fixture.bcsd_cases)
    np.testing.assert_array_equal(again.observations, fixture.observations)


# ---------------------------------------------------------------------------
# CRPSS
# ---------------------------------------------------------------------------


def test_crpss_perfect_ensemble_is_one():
    obs = np.array([10.0, 20.0, 30.0])
    ens = np.tile(obs, (5, 1))
    assert sb.crpss(ens, obs, np.array([15.0, 15.0, 15.0])) == pytest.approx(1.0)


def test_crpss_worse_than_climatology_is_negative():
    obs = np.array([10.0, 20.0, 30.0])
    ens = np.full((5, 3), 1000.0)
    assert sb.crpss(ens, obs, np.array([15.0, 15.0, 15.0])) < 0.0


def test_crpss_by_biome_lead_on_fixture_decays(fixture):
    table = sb.crpss_by_biome_lead(fixture.bcsd_cases, fixture.bcsd_observations, fixture.climatology_per_cell, fixture.cell_biomes)
    assert set(table) == {"savanna", "semi_arid", "rainforest"}
    for values in table.values():
        assert set(values) == set(range(7))  # leads 0-6
        assert all(np.isfinite(v) for v in values.values())
    # El skill sintético decae con el lead en todos los biomas…
    for values in table.values():
        assert values[6] < values[0]
    # …y semi_arid (σ creciente más rápido) cruza a ≤0 en el lead 6; tal cual.
    assert table["semi_arid"][6] <= 0.0


# ---------------------------------------------------------------------------
# λ por bioma OOS (grid simple)
# ---------------------------------------------------------------------------


def test_estimate_lambda_on_fixture_in_grid(fixture):
    lambdas = sb.estimate_lambda_by_biome(fixture.bcsd_cases, fixture.markov_cases, fixture.bcsd_observations, fixture.cell_biomes)
    assert set(lambdas) == {"savanna", "semi_arid", "rainforest"}
    for lam in lambdas.values():
        assert 0.0 <= lam <= 1.0
        assert lam == pytest.approx(round(lam * 10) / 10)


def _offset_cases(seed, offset):
    rng = np.random.default_rng(seed)
    return rng.normal(offset, 0.1, size=(3, 4, 7, 2))


def test_estimate_lambda_picks_perfect_component():
    biomes = ("savanna", "savanna")
    obs = np.tile(np.arange(7, dtype=float)[None, :, None], (3, 1, 2))  # (3, 7, 2)
    perfect = np.repeat(obs[:, None], 4, axis=1)
    terrible = _offset_cases(1, 100.0)[:, :, :7]

    # BCSD perfecto, Markov terrible → λ=1 (todo el peso al dinámico).
    lam = sb.estimate_lambda_by_biome(perfect, terrible[:, :, :], obs, biomes)
    assert lam["savanna"] == 1.0

    # BCSD terrible, Markov perfecto en leads 1-6 → λ=0.
    markov_perfect = np.repeat(obs[:, None, 1:], 4, axis=1)  # leads 1..6 como primeros leads Markov
    lam = sb.estimate_lambda_by_biome(terrible, markov_perfect, obs, biomes, markov_first_lead=1)
    assert lam["savanna"] == 0.0


# ---------------------------------------------------------------------------
# Gate por bioma×lead y fusión
# ---------------------------------------------------------------------------


def test_gate_allows_only_positive_crpss():
    gate = sb.BiomeLeadGate({"savanna": {0: 0.5, 1: 0.0, 2: -0.1, 3: float("nan")}})
    assert gate.allows("savanna", 0)
    assert not gate.allows("savanna", 1)  # ≤ 0 degrada
    assert not gate.allows("savanna", 2)
    assert not gate.allows("savanna", 3)  # NaN degrada
    assert not gate.allows("savanna", 9)  # sin estimación degrada
    assert not gate.allows("rainforest", 0)  # bioma sin estimación degrada


def test_fuse_shapes_and_sources_with_all_pass_gate():
    rng = np.random.default_rng(3)
    bcsd = rng.normal(100, 5, size=(51, 7, 2))  # 51 miembros operativos reales: la interfaz no cambia
    markov = rng.normal(90, 5, size=(10, 24, 2))
    biomes = ("savanna", "savanna")
    clim = np.array([95.0, 96.0])
    fused = sb.fuse_bcsd_markov(bcsd, markov, biomes, clim, {"savanna": 0.3}, _all_pass_gate(biomes))

    assert fused.ensemble.shape == (51, 25, 2)
    assert fused.leads == tuple(range(25))
    assert fused.degraded_leads_by_biome == {}
    # Lead 0: BCSD puro (ENS-001 empieza en el mes 1).
    np.testing.assert_allclose(fused.ensemble[:, 0, 0], bcsd[:, 0, 0])
    # Lead 3: mezcla λ=0,3 con el miembro Markov emparejado m mod 10.
    expected = 0.3 * bcsd[:, 3, 1] + 0.7 * markov[np.arange(51) % 10, 2, 1]
    np.testing.assert_allclose(fused.ensemble[:, 3, 1], expected)
    # Lead 12 (≥7): Markov×ENSO puro.
    np.testing.assert_allclose(fused.ensemble[:, 12, 0], markov[np.arange(51) % 10, 11, 0])


def test_fuse_gate_degrades_biome_lead_to_climatology():
    rng = np.random.default_rng(5)
    bcsd = rng.normal(100, 5, size=(5, 7, 3))
    markov = rng.normal(90, 5, size=(4, 24, 3))
    biomes = ("savanna", "semi_arid", "savanna")
    clim = np.array([95.0, 40.0, 96.0])
    table = {
        "savanna": {lead: 0.4 for lead in range(25)},
        "semi_arid": {lead: (0.4 if lead < 6 else -0.2) for lead in range(25)},
    }
    fused = sb.fuse_bcsd_markov(bcsd, markov, biomes, clim, {"savanna": 0.5, "semi_arid": 0.5}, sb.BiomeLeadGate(table))

    # semi_arid degrada desde el lead 6: ensemble constante = climatología de su celda.
    np.testing.assert_allclose(fused.ensemble[:, 6, 1], clim[1])
    np.testing.assert_allclose(fused.ensemble[:, 24, 1], clim[1])
    assert fused.degraded_leads_by_biome["semi_arid"] == tuple(range(6, 25))
    assert "savanna" not in fused.degraded_leads_by_biome
    # Y antes del corte, el valor es la mezcla, no climatología.
    assert not np.allclose(fused.ensemble[:, 5, 1], clim[1])


def test_fuse_missing_gate_entry_also_degrades():
    rng = np.random.default_rng(6)
    bcsd = rng.normal(100, 5, size=(3, 7, 1))
    markov = rng.normal(90, 5, size=(3, 24, 1))
    gate = sb.BiomeLeadGate({"savanna": {0: 1.0}})  # resto de leads sin estimación
    fused = sb.fuse_bcsd_markov(bcsd, markov, ("savanna",), np.array([95.0]), {"savanna": 0.5}, gate)
    np.testing.assert_allclose(fused.ensemble[:, 0, 0], bcsd[:, 0, 0])
    np.testing.assert_allclose(fused.ensemble[:, 1, 0], 95.0)
    assert fused.degraded_leads_by_biome["savanna"] == tuple(range(1, 25))


def test_fused_hindcast_crpss_covers_leads_0_to_24(fixture):
    lambdas, table, fused_cases = sb.fused_hindcast_crpss(
        fixture.bcsd_cases, fixture.markov_cases, fixture.observations, fixture.climatology_per_cell, fixture.cell_biomes
    )
    assert fused_cases.shape == (24, 25, 25, 6)
    for values in table.values():
        assert set(values) == set(range(25))
    assert set(lambdas) == {"savanna", "semi_arid", "rainforest"}


def test_fuse_validation_errors():
    rng = np.random.default_rng(0)
    bcsd = rng.normal(0, 1, size=(3, 7, 2))
    markov = rng.normal(0, 1, size=(3, 24, 2))
    biomes = ("savanna", "savanna")
    gate = _all_pass_gate(biomes)
    clim = np.array([1.0, 1.0])

    with pytest.raises(ValueError, match="leads 0..6"):
        sb.fuse_bcsd_markov(rng.normal(0, 1, size=(3, 8, 2)), markov, biomes, clim, {"savanna": 0.5}, gate)
    with pytest.raises(ValueError, match="24 meses"):
        sb.fuse_bcsd_markov(bcsd, rng.normal(0, 1, size=(3, 23, 2)), biomes, clim, {"savanna": 0.5}, gate)
    with pytest.raises(ValueError, match="no finitos"):
        bad = bcsd.copy()
        bad[0, 0, 0] = np.nan
        sb.fuse_bcsd_markov(bad, markov, biomes, clim, {"savanna": 0.5}, gate)
    with pytest.raises(ValueError, match="λ"):
        sb.fuse_bcsd_markov(bcsd, markov, biomes, clim, {"rainforest": 0.5}, gate)
    with pytest.raises(ValueError, match="climatología"):
        sb.fuse_bcsd_markov(bcsd, markov, biomes, np.array([1.0]), {"savanna": 0.5}, gate)


# ---------------------------------------------------------------------------
# Markov×ENSO operativo vía ENS-001
# ---------------------------------------------------------------------------


def test_markov_wrapper_shape_determinism_and_nonnegative(fixture):
    transition = np.array([[0.8, 0.15, 0.05], [0.1, 0.8, 0.1], [0.05, 0.15, 0.8]])
    ens1 = sb.markov_enso_precipitation(1, transition, fixture.cell_biomes, sb.SYNTHETIC_BIOME_CLIMATOLOGY, n_trajectories=20, seed=11)
    ens2 = sb.markov_enso_precipitation(1, transition, fixture.cell_biomes, sb.SYNTHETIC_BIOME_CLIMATOLOGY, n_trajectories=20, seed=11)
    assert ens1.shape == (20, 24, 6)  # (miembros, leads 1..24, celdas)
    assert np.all(np.isfinite(ens1)) and np.all(ens1 >= 0)
    np.testing.assert_array_equal(ens1, ens2)


# ---------------------------------------------------------------------------
# Sonda WDCC (mock, sin red) y demo
# ---------------------------------------------------------------------------


class _FakeResponse:
    def __init__(self, body: bytes):
        self._body = body
        self.status = 200

    def read(self, _n: int = -1) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_probe_wdcc_reports_login_requirement(monkeypatch):
    def fake_urlopen(request, timeout=None):  # noqa: ANN001 - firma mínima de urllib
        return _FakeResponse(b'{"downloadInfo":null,"permission":"Please login to check permission and download options"}')

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    msg = sb.probe_wdcc_access()
    assert "Please login to check permission" in msg


def test_probe_wdcc_reports_network_error(monkeypatch):
    def failing_urlopen(request, timeout=None):  # noqa: ANN001
        raise urllib.error.URLError("sin red en tests")

    monkeypatch.setattr(urllib.request, "urlopen", failing_urlopen)
    msg = sb.probe_wdcc_access()
    assert "URLError" in msg and "sin red en tests" in msg


def test_main_demo_labelled_and_reports_crpss(capsys):
    assert sb.main(["--demo"]) == 0
    out = capsys.readouterr().out
    assert "DEMO SINTETICA" in out
    assert "NO demuestra skill real" in out
    assert "CRPSS BCSD sintético" in out
    assert "semi_arid" in out
    assert "degradados a climatología" in out


def test_main_no_args_prints_usage(capsys):
    assert sb.main([]) == 0
    assert "uso:" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# ACTIVACIÓN (activation): probabilidad, CRPSS Bernoulli/Brier y gate
# ---------------------------------------------------------------------------


def test_activation_probability_exact_threshold():
    # savanna, umbral 100 mm/mes: el valor exactamente en el umbral SÍ activa (>=).
    members = np.array([[[90.0], [200.0]], [[100.0], [200.0]], [[110.0], [10.0]], [[50.0], [10.0]]])  # (4, 2, 1)
    probs = sb.activation_probability(members, ("savanna",))
    assert probs.shape == (2, 1)
    assert probs[0, 0] == pytest.approx(0.5)  # 100 y 110 activan; 90 y 50 no
    assert probs[1, 0] == pytest.approx(0.5)  # 200, 200 activan; 10, 10 no

    obs_act = sb.observed_activation(np.array([[100.0], [99.9]]), ("savanna",))
    np.testing.assert_array_equal(obs_act, np.array([[True], [False]]))


def test_activation_crpss_known_cases():
    observed = np.array([1.0, 0.0, 1.0, 0.0])
    # Perfecto: Brier 0 → CRPSS 1.
    assert sb.activation_crpss(observed.copy(), observed, 0.5) == pytest.approx(1.0)
    # Constante = climatología (0.5): Brier igual al de referencia → CRPSS 0.
    assert sb.activation_crpss(np.full(4, 0.5), observed, 0.5) == pytest.approx(0.0)
    # Invertido: Brier 1 frente a 0.25 de la climatología → 1 - 4 = -3.
    assert sb.activation_crpss(1.0 - observed, observed, 0.5) == pytest.approx(-3.0)
    # Sin variabilidad de referencia (BS_clim=0): 0.0 por convención.
    assert sb.activation_crpss(np.ones(2), np.ones(2), 1.0) == 0.0


def test_activation_crpss_by_biome_lead_on_fixture(fixture):
    table = sb.activation_crpss_by_biome_lead(fixture.bcsd_cases, fixture.bcsd_observations, fixture.cell_biomes)
    assert set(table) == {"savanna", "semi_arid", "rainforest"}
    for values in table.values():
        assert set(values) == set(range(7))  # leads 0-6
        assert all(np.isfinite(v) and v <= 1.0 for v in values.values())
    # La activación sintética también decae con el lead en semi_arid.
    assert table["semi_arid"][6] < table["semi_arid"][0]

    clim = sb.activation_climatology_by_biome_lead(fixture.bcsd_observations, fixture.cell_biomes)
    for values in clim.values():
        assert set(values) == set(range(7))
        assert all(0.0 <= p <= 1.0 for p in values.values())


def test_activation_gate_degrades_to_climatology_probability():
    # Precipitación conocida: probs crudas por lead = [1.0, 0.25, 0.0].
    members = np.array([[[150.0], [150.0], [10.0]], [[150.0], [10.0], [10.0]], [[150.0], [10.0], [10.0]], [[150.0], [10.0], [10.0]]])
    gate = sb.BiomeLeadGate({"savanna": {0: 0.5, 1: -0.1, 2: 0.3}})  # lead 1: CRPSS activación ≤ 0
    clim_act = {"savanna": {0: 0.4, 1: 0.4, 2: 0.4}}
    fc = sb.activation_forecast(members, ("savanna",), gate=gate, climatology_activation=clim_act)
    assert fc.probabilities[:, 0] == pytest.approx([1.0, 0.4, 0.0])  # lead 1 degradado a la climatología de activación
    assert fc.degraded_leads_by_biome == {"savanna": (1,)}

    # Sin gate: probabilidad cruda, nada degradado.
    raw = sb.activation_forecast(members, ("savanna",))
    assert raw.probabilities[:, 0] == pytest.approx([1.0, 0.25, 0.0])
    assert raw.degraded_leads_by_biome == {}

    # Con gate pero sin climatología de activación para degradar: error explícito.
    with pytest.raises(ValueError, match="climatology_activation"):
        sb.activation_forecast(members, ("savanna",), gate=gate)
    with pytest.raises(ValueError, match="sin climatología de activación"):
        sb.activation_forecast(members, ("savanna",), gate=gate, climatology_activation={"savanna": {0: 0.4}})


def test_fused_activation_crpss_covers_leads_0_to_24(fixture):
    lambdas, act_table, clim_act, fused_cases = sb.fused_activation_crpss(
        fixture.bcsd_cases, fixture.markov_cases, fixture.observations, fixture.climatology_per_cell, fixture.cell_biomes
    )
    assert fused_cases.shape == (24, 25, 25, 6)
    assert set(lambdas) == {"savanna", "semi_arid", "rainforest"}
    for values in act_table.values():
        assert set(values) == set(range(25))
        assert all(np.isfinite(v) for v in values.values())
    for values in clim_act.values():
        assert set(values) == set(range(25))
        assert all(0.0 <= p <= 1.0 for p in values.values())
    # El CRPSS de activación fusionado cae por debajo de cero a plazo (L24 ≤ 0 en los 3 biomas).
    for biome in ("savanna", "semi_arid", "rainforest"):
        assert act_table[biome][24] <= 0.0


def test_activation_validation_errors():
    members = np.full((3, 2, 1), 150.0)
    with pytest.raises(ValueError, match="umbral de activación"):
        sb.activation_probability(members, ("rainforest",), {"savanna": 100.0})  # falta el bioma
    with pytest.raises(ValueError, match="\\[0, 1\\]"):
        sb.activation_crpss(np.array([1.5]), np.array([1.0]), 0.5)
    with pytest.raises(ValueError, match="0/1"):
        sb.activation_crpss(np.array([0.5]), np.array([0.7]), 0.5)


def test_main_demo_reports_activation_crpss(capsys):
    assert sb.main(["--demo"]) == 0
    out = capsys.readouterr().out
    assert "CRPSS de ACTIVACIÓN BCSD sintético" in out
    assert "CRPSS de ACTIVACIÓN del fusionado sintético" in out
    assert "ACTIVATION (activación)" in out
    assert "degradados a climatología de activación" in out
