"""Descarga por frente epidemico (GLOBAL-011).

Un nodo solo se descarga si:
- Es alcanzable desde un nodo activo por la red de conectividad
- Su prioridad (riesgo x incertidumbre) supera un umbral configurable

Los nodos cerrados (sin casos y sin conectividad) no generan peticiones.
El orden de expansion queda en el manifest.

    python -m mal_data_climate.ml.epidemic_frontier
"""

from __future__ import annotations

import argparse
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np


@dataclass
class Node:
    """Nodo en la red de conectividad."""

    id: str
    lat: float
    lon: float
    status: str = "unknown"
    risk: float = 0.0
    uncertainty: float = 0.0
    connected_from: list[str] = field(default_factory=list)
    cases: int = 0
    downloaded: bool = False

    @property
    def priority(self) -> float:
        return self.risk * self.uncertainty

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "lat": self.lat,
            "lon": self.lon,
            "status": self.status,
            "risk": self.risk,
            "uncertainty": self.uncertainty,
            "connected_from": self.connected_from,
            "cases": self.cases,
            "downloaded": self.downloaded,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Node:
        return cls(
            id=d["id"],
            lat=d["lat"],
            lon=d["lon"],
            status=d.get("status", "unknown"),
            risk=d.get("risk", 0.0),
            uncertainty=d.get("uncertainty", 0.0),
            connected_from=d.get("connected_from", []),
            cases=d.get("cases", 0),
            downloaded=d.get("downloaded", False),
        )

    @property
    def is_closed(self) -> bool:
        return self.cases == 0 and len(self.connected_from) == 0


@dataclass
class FrontierConfig:
    threshold: float = 0.1
    max_requests: int = 1000
    seed: int = 42


@dataclass
class ManifestEntry:
    node_id: str
    reason: str
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return {"node_id": self.node_id, "reason": self.reason, "timestamp": self.timestamp}


@dataclass
class EpidemicFrontierDownloader:
    nodes: dict[str, Node] = field(default_factory=dict)
    config: FrontierConfig = field(default_factory=FrontierConfig)
    manifest: list[ManifestEntry] = field(default_factory=list)
    request_count: int = 0
    downloaded_nodes: list[str] = field(default_factory=list)

    def add_node(self, node: Node) -> EpidemicFrontierDownloader:
        self.nodes[node.id] = node
        return self

    def build_connectivity(self) -> dict[str, set[str]]:
        graph: dict[str, set[str]] = {nid: set() for nid in self.nodes}
        for node in self.nodes.values():
            for neighbor_id in node.connected_from:
                if neighbor_id in graph:
                    graph[neighbor_id].add(node.id)
        return graph

    def is_reachable_from_active(
        self,
        node_id: str,
        graph: dict[str, set[str]],
        active_ids: set[str],
    ) -> bool:
        if node_id in active_ids:
            return True
        visited: set[str] = set()
        queue = list(active_ids)
        visited.update(active_ids)
        while queue:
            current = queue.pop(0)
            for neighbor in graph.get(current, set()):
                if neighbor == node_id:
                    return True
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append(neighbor)
        return False

    def get_download_queue(
        self,
        graph: dict[str, set[str]],
    ) -> list[str]:
        active_ids = {nid for nid, n in self.nodes.items() if n.status == "active"}
        queue = []
        for nid, node in self.nodes.items():
            if node.is_closed:
                continue
            if node.downloaded:
                continue
            if not self.is_reachable_from_active(nid, graph, active_ids):
                continue
            if node.priority >= self.config.threshold:
                queue.append(nid)
        return queue

    def download_node(self, node_id: str) -> bool:
        if node_id not in self.nodes:
            return False
        if self.nodes[node_id].is_closed:
            return False
        self.request_count += 1
        self.nodes[node_id].downloaded = True
        self.downloaded_nodes.append(node_id)
        return True

    def simulate_download(
        self,
        seed_nodes: list[str],
    ) -> dict[str, Any]:
        graph = self.build_connectivity()
        active_ids = set(seed_nodes)
        total_nodes = len(self.nodes)
        manifest_entries: list[ManifestEntry] = []

        for sid in seed_nodes:
            if sid in self.nodes:
                manifest_entries.append(ManifestEntry(node_id=sid, reason="seed"))
                self.nodes[sid].status = "active"
                active_ids.add(sid)

        processed: set[str] = set(seed_nodes)
        queue = list(self.get_download_queue(graph))

        while queue and self.request_count < self.config.max_requests:
            nid = queue.pop(0)
            if nid in processed:
                continue
            if self.nodes[nid].is_closed:
                continue
            processed.add(nid)

            if nid in seed_nodes:
                reason = "seed"
            elif any(nid in graph.get(nid2, set()) for nid2 in processed):
                reason = "connected"
            else:
                reason = "high_priority"
            manifest_entries.append(ManifestEntry(node_id=nid, reason=reason))
            self.download_node(nid)
            for neighbor in graph.get(nid, set()):
                if neighbor not in processed and not self.nodes[neighbor].is_closed:
                    queue.append(neighbor)

        self.manifest = manifest_entries
        total_bbox_requests = total_nodes
        savings_pct = ((total_bbox_requests - self.request_count) / total_bbox_requests * 100) if total_bbox_requests > 0 else 0

        return {
            "total_nodes": total_nodes,
            "downloaded": self.request_count,
            "total_bbox_requests": total_bbox_requests,
            "savings_pct": round(savings_pct, 1),
            "manifest_entries": len(manifest_entries),
        }

    def save_manifest(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        data = [e.to_dict() for e in self.manifest]
        path.write_text(json.dumps(data, indent=2))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m mal_data_climate.ml.epidemic_frontier",
        description="Descarga por frente epidemico (GLOBAL-011).",
    )
    parser.add_argument("--demo", action="store_true", help="datos sinteticos")
    args = parser.parse_args(argv)

    if args.demo:
        rng = np.random.default_rng(42)
        downloader = EpidemicFrontierDownloader(config=FrontierConfig(threshold=0.1, seed=42))

        for i in range(20):
            node = Node(
                id=f"node_{i:02d}",
                lat=8.0 + i * 0.1,
                lon=-3.0 + i * 0.05,
                status="active" if i < 3 else "unknown",
                risk=float(rng.uniform(0.1, 0.9)),
                uncertainty=float(rng.uniform(0.1, 0.9)),
                connected_from=[f"node_{i - 1:02d}"] if i > 0 else [],
                cases=3 if i < 3 else int(rng.integers(0, 5)),
            )
            downloader.add_node(node)

        result = downloader.simulate_download(seed_nodes=["node_00", "node_01", "node_02"])
        print("=== Simulacion frente epidemico ===")
        print(json.dumps(result, indent=2))

        if downloader.manifest:
            print(f"\nManifest ({len(downloader.manifest)} entradas):")
            for entry in downloader.manifest[:10]:
                print(f"  {entry.node_id}: {entry.reason}")

        return 0
    else:
        print("uso: --demo para datos sinteticos")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
