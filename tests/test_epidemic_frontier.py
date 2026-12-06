"""Tests para GLOBAL-011: descarga por frente epidemico."""

from pathlib import Path

import numpy as np
import pytest

from mal_data_climate.ml.epidemic_frontier import (
    EpidemicFrontierDownloader,
    FrontierConfig,
    ManifestEntry,
    Node,
)


@pytest.fixture
def sample_nodes():
    """Crea un grafo sintetico: 0->1->2->...->19."""
    nodes = {}
    rng = np.random.default_rng(42)
    for i in range(10):
        nodes[f"node_{i:02d}"] = Node(
            id=f"node_{i:02d}",
            lat=8.0 + i * 0.1,
            lon=-3.0 + i * 0.05,
            status="active" if i < 2 else "unknown",
            risk=float(rng.uniform(0.3, 0.9)),
            uncertainty=float(rng.uniform(0.3, 0.9)),
            connected_from=[f"node_{i - 1:02d}"] if i > 0 else [],
            cases=2 if i < 2 else int(rng.integers(0, 3)),
        )
    return nodes


def test_node_serialization():
    """Node serializa y deserializa."""
    node = Node(id="n1", lat=8.0, lon=-3.0, risk=0.5, uncertainty=0.5, cases=1, connected_from=["n0"])
    d = node.to_dict()
    restored = Node.from_dict(d)
    assert restored.id == "n1"
    assert restored.risk == 0.5
    assert restored.connected_from == ["n0"]


def test_node_is_closed():
    """Cerrado: sin casos y sin conectividad."""
    closed = Node(id="n1", lat=0.0, lon=0.0, cases=0, connected_from=[])
    assert closed.is_closed is True

    active = Node(id="n2", lat=0.0, lon=0.0, cases=1, connected_from=["n0"])
    assert active.is_closed is False

    no_cases = Node(id="n3", lat=0.0, lon=0.0, cases=0, connected_from=["n0"])
    assert no_cases.is_closed is False


def test_node_priority():
    """Prioridad = riesgo x incertidumbre."""
    node = Node(id="n1", lat=0.0, lon=0.0, risk=0.5, uncertainty=0.4)
    assert node.priority == pytest.approx(0.2, abs=1e-6)


def test_build_connectivity(sample_nodes):
    """Grafo de conectividad se construye correctamente."""
    dl = EpidemicFrontierDownloader(nodes=sample_nodes)
    graph = dl.build_connectivity()
    assert "node_00" in graph
    assert "node_01" in graph


def test_get_download_queue_filters_closed(sample_nodes):
    """Nodos cerrados no aparecen en la cola de descarga."""
    sample_nodes["node_05"].cases = 0
    sample_nodes["node_05"].connected_from = []

    dl = EpidemicFrontierDownloader(nodes=sample_nodes, config=FrontierConfig(threshold=0.1))
    graph = dl.build_connectivity()
    queue = dl.get_download_queue(graph)

    assert "node_05" not in queue


def test_get_download_queue_requires_reachability(sample_nodes):
    """Solo nodos alcanzables desde activos se incluyen."""
    dl = EpidemicFrontierDownloader(nodes=sample_nodes, config=FrontierConfig(threshold=0.0))
    graph = dl.build_connectivity()
    queue = dl.get_download_queue(graph)

    # Todos los nodos son alcanzables desde node_00 o node_01 (activos)
    assert len(queue) > 0


def test_get_download_queue_respects_threshold(sample_nodes):
    """Nodos con prioridad below threshold se excluyen."""
    sample_nodes["node_02"].risk = 0.01
    sample_nodes["node_02"].uncertainty = 0.01

    dl = EpidemicFrontierDownloader(nodes=sample_nodes, config=FrontierConfig(threshold=0.1))
    graph = dl.build_connectivity()
    queue = dl.get_download_queue(graph)

    assert "node_02" not in queue


def test_download_node_counts_requests(sample_nodes):
    """Cada descarga incrementa request_count en 1."""
    dl = EpidemicFrontierDownloader(nodes=sample_nodes)
    dl.download_node("node_02")
    assert dl.request_count == 1
    assert dl.nodes["node_02"].downloaded is True

    dl.download_node("node_02")  # cuenta 2a vez
    dl.download_node("node_03")
    assert dl.request_count == 3


def test_simulate_download_savings(sample_nodes):
    """La simulacion reporta ahorro vs bbox completo."""
    dl = EpidemicFrontierDownloader(nodes=sample_nodes, config=FrontierConfig(threshold=0.1))
    result = dl.simulate_download(seed_nodes=["node_00", "node_01"])

    assert result["total_nodes"] == 10
    assert result["downloaded"] <= result["total_nodes"]
    assert result["savings_pct"] >= 0


def test_simulate_download_no_closed_requests(sample_nodes):
    """Nodos cerrados no generan peticiones."""
    # Marcar varios nodos como cerrados
    for i in [3, 5, 7]:
        sample_nodes[f"node_{i:02d}"].cases = 0
        sample_nodes[f"node_{i:02d}"].connected_from = []

    dl = EpidemicFrontierDownloader(nodes=sample_nodes, config=FrontierConfig(threshold=0.1))
    result = dl.simulate_download(seed_nodes=["node_00", "node_01"])

    # Los cerrados no deben estar en downloaded
    for i in [3, 5, 7]:
        assert f"node_{i:02d}" not in dl.downloaded_nodes


def test_manifest_order(sample_nodes):
    """El manifest registra orden de expansion."""
    dl = EpidemicFrontierDownloader(nodes=sample_nodes, config=FrontierConfig(threshold=0.1))
    dl.simulate_download(seed_nodes=["node_00", "node_01"])

    assert len(dl.manifest) > 0
    # Los seeds deben ser los primeros
    first_reasons = [e.reason for e in dl.manifest[:2]]
    assert "seed" in first_reasons


def test_main_demo(capsys):
    """main --demo ejecuta."""
    import mal_data_climate.ml.epidemic_frontier as mps

    rc = mps.main(["--demo"])
    assert rc == 0
