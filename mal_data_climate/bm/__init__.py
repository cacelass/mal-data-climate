"""Frontera Python ↔ BM: contrato, stub determinista y runner único (BM-001)."""

from mal_data_climate.bm.contract import SCHEMA_VERSION, BmInput, BmOutput, build_manifest, inputs_hash
from mal_data_climate.bm.runner import BmEngine, find_bm_binary, run_bm
from mal_data_climate.bm.stub import STUB_ENGINE_NAME, STUB_ENGINE_VERSION, StubBmEngine

__all__ = [
    "SCHEMA_VERSION",
    "STUB_ENGINE_NAME",
    "STUB_ENGINE_VERSION",
    "BmEngine",
    "BmInput",
    "BmOutput",
    "StubBmEngine",
    "build_manifest",
    "find_bm_binary",
    "inputs_hash",
    "run_bm",
]
