"""Tests del presupuesto de datos y de la regla unica de data/ (GLOBAL-013)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
import requests

from mal_data_climate.data import budget

#: Limite diminuto equivalente a 10 bytes (1e-8 GB).
TEN_BYTES_GB = 1e-8

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_dir_size_suma_ficheros_y_arboles(tmp_path: Path) -> None:
    (tmp_path / "carpeta").mkdir()
    (tmp_path / "carpeta" / "a.bin").write_bytes(b"1234")
    (tmp_path / "b.txt").write_bytes(b"12")

    assert budget.dir_size(tmp_path) == 6
    assert budget.dir_size(tmp_path / "b.txt") == 2
    assert budget.dir_size(tmp_path / "no-existe") == 0


def test_budget_status_mide_limite_y_estado(tmp_path: Path) -> None:
    (tmp_path / "a.bin").write_bytes(b"123456")

    dentro = budget.budget_status([tmp_path], limit_gb=TEN_BYTES_GB)
    fuera = budget.budget_status([tmp_path], limit_gb=1e-9)

    assert dentro["bytes"] == 6
    assert dentro["limit_bytes"] == 10
    assert dentro["ok"] is True
    assert fuera["ok"] is False


def test_require_capacity_cabe(tmp_path: Path) -> None:
    (tmp_path / "a.bin").write_bytes(b"123456")

    status = budget.require_capacity(4, [tmp_path], limit_gb=TEN_BYTES_GB)

    assert status["bytes"] == 6
    assert status["incoming_bytes"] == 4
    assert status["ok"] is True


def test_require_capacity_rechaza_lo_que_no_cabe(tmp_path: Path) -> None:
    (tmp_path / "a.bin").write_bytes(b"123456")

    with pytest.raises(budget.BudgetExceededError):
        budget.require_capacity(5, [tmp_path], limit_gb=TEN_BYTES_GB)


def test_force_salta_el_presupuesto(tmp_path: Path) -> None:
    (tmp_path / "a.bin").write_bytes(b"123456")

    status = budget.require_capacity(5, [tmp_path], limit_gb=TEN_BYTES_GB, force=True)

    assert status["ok"] is False


def test_mensaje_incluye_actual_entrante_y_limite(tmp_path: Path) -> None:
    (tmp_path / "a.bin").write_bytes(b"123456")

    with pytest.raises(budget.BudgetExceededError) as excinfo:
        budget.require_capacity(5, [tmp_path], limit_gb=TEN_BYTES_GB)

    message = str(excinfo.value)
    assert "actual" in message
    assert "entrante" in message
    assert "limite" in message
    assert "6 B" in message
    assert "5 B" in message
    assert "10 B" in message


def test_replace_file_rechaza_sin_escribir_destino(tmp_path: Path) -> None:
    temporary = tmp_path / "descarga.nc.tmp"
    destination = tmp_path / "descarga.nc"
    temporary.write_bytes(b"x" * 50)

    with pytest.raises(budget.BudgetExceededError):
        budget.replace_file(temporary, destination, paths=[tmp_path], limit_gb=TEN_BYTES_GB)

    assert not destination.exists()
    assert not temporary.exists()


def test_purge_conserva_manifest_y_catalogo(tmp_path: Path) -> None:
    data = tmp_path / "data"
    raw = data / "raw"
    manifest = raw / "manifest.json"
    raster = raw / "dem" / "ghana_dem.tif"
    interim = data / "interim" / "features.parquet"
    processed = data / "processed" / "grid.npz"
    catalog = tmp_path / "mal_data_climate" / "data" / "catalog" / "regions.v1.json"
    for path in (manifest, raster, interim, processed, catalog):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x")

    report = budget.purge_data_files(data)

    assert report["files"] == 3
    assert manifest.exists()
    assert catalog.exists()
    assert not raster.exists()
    assert not interim.exists()
    assert not processed.exists()


def _git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=False)


@pytest.fixture
def repo_root() -> Path:
    if shutil.which("git") is None:
        pytest.skip("git no esta instalado")
    if _git(REPO_ROOT, "rev-parse", "--is-inside-work-tree").stdout.strip() != "true":
        pytest.skip("el proyecto no es un repositorio git")
    return REPO_ROOT


def test_data_ignorado_para_bin_zarr_txt_y_tif(repo_root: Path) -> None:
    for name in ("prueba.bin", "prueba.zarr", "prueba.txt", "prueba.tif"):
        result = _git(repo_root, "check-ignore", "-v", "--", f"data/{name}")
        assert result.returncode == 0, result.stderr
        assert result.stdout.strip()


def test_ningun_fichero_de_data_versionado(repo_root: Path) -> None:
    result = _git(repo_root, "ls-files", "--", "data/")

    assert result.returncode == 0
    assert result.stdout.strip() == ""


# ─────────────────────────────────────────────────────────────────────────────
#  Escritura materializada: el temporal se mide y el destino no aparece si no cabe
# ─────────────────────────────────────────────────────────────────────────────
def _materializar(tmp_path: Path, *, limit_gb: float, force: bool) -> Path:
    """Simula el punto de escritura: temporal ya escrito + replace atomico."""
    destino = tmp_path / "destino.nc"
    temporal = destino.with_name(destino.name + ".tmp")
    temporal.write_bytes(b"12345")
    return budget.replace_file(temporal, destino, paths=[tmp_path], limit_gb=limit_gb, force=force)


def test_replace_file_rechaza_si_no_cabe_y_no_deja_destino_ni_temporal(tmp_path: Path) -> None:
    (tmp_path / "existente.bin").write_bytes(b"123456")
    destino = tmp_path / "destino.nc"
    temporal = destino.with_name(destino.name + ".tmp")
    temporal.write_bytes(b"12345")

    with pytest.raises(budget.BudgetExceededError) as excinfo:
        budget.replace_file(temporal, destino, paths=[tmp_path], limit_gb=TEN_BYTES_GB, force=False)

    assert not destino.exists()
    assert not temporal.exists()
    message = str(excinfo.value)
    assert "actual 6 B" in message
    assert "entrante 5 B" in message
    assert "limite 10 B" in message


def test_replace_file_con_force_materializa_aunque_no_quepa(tmp_path: Path) -> None:
    (tmp_path / "existente.bin").write_bytes(b"123456")

    destino = _materializar(tmp_path, limit_gb=TEN_BYTES_GB, force=True)

    assert destino.exists()
    assert destino.read_bytes() == b"12345"
    assert not destino.with_name(destino.name + ".tmp").exists()


def test_replace_file_bajo_el_tope_materializa_igual_que_antes(tmp_path: Path) -> None:
    (tmp_path / "existente.bin").write_bytes(b"123456")

    destino = _materializar(tmp_path, limit_gb=1e-6, force=False)

    assert destino.exists()
    assert destino.read_bytes() == b"12345"


def test_descarga_materializada_de_chirps_respeta_el_tope(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """El NetCDF de CHIRPS no se escribe si el temporal no cabe (y --force lo salta)."""
    import numpy as np

    from mal_data_climate.data.download import chirps as chirps_module
    from mal_data_climate.data.download.base import AOI_GHANA

    def reader(url: str, bbox: tuple[float, float, float, float]) -> np.ndarray:
        return np.full((140, 100), 1.5, dtype="float32")

    monkeypatch.setattr(chirps_module, "read_chirps_window", reader)
    monkeypatch.setattr(chirps_module, "write_manifest_entry", lambda *args, **kwargs: tmp_path / "manifest.json")
    salida = tmp_path / "chirps.nc"
    cache = tmp_path / "cache"
    # El tope real es de 10 GB; el test lo baja sin tocar la firma publica. El
    # limite deja pasar el .npy del cache (56 KB) y rechaza el NetCDF (72 KB).
    monkeypatch.setattr(
        chirps_module,
        "replace_file",
        lambda temporary, destination, *, force=False: budget.replace_file(temporary, destination, force=force, limit_gb=1e-4, paths=[cache, tmp_path / "datos"]),
    )

    with pytest.raises(budget.BudgetExceededError):
        chirps_module.download_chirps_monthly([2023], AOI_GHANA.bbox, salida, workers=1, months=[1], cache_dir=cache)
    assert not salida.exists()
    assert not salida.with_name(salida.name + ".tmp").exists()

    chirps_module.download_chirps_monthly([2023], AOI_GHANA.bbox, salida, workers=1, months=[1], cache_dir=cache, force=True)
    assert salida.exists()
    assert not salida.with_name(salida.name + ".tmp").exists()


# ─────────────────────────────────────────────────────────────────────────────
#  download_file: el .part se mide y el destino no aparece si no cabe
# ─────────────────────────────────────────────────────────────────────────────
class _FakeResponse:
    """Respuesta HTTP minima con el mismo contrato que usa download_file."""

    def __init__(self, payload: bytes) -> None:
        self.payload = payload

    def __enter__(self) -> _FakeResponse:
        return self

    def __exit__(self, *exc_info: object) -> None:
        return None

    def raise_for_status(self) -> None:
        return None

    def iter_content(self, chunk_size: int = 1) -> object:
        for start in range(0, len(self.payload), chunk_size):
            yield self.payload[start : start + chunk_size]


def _fake_get(payload: bytes, calls: list[str]) -> object:
    def get(url: str, *, stream: bool, timeout: int) -> _FakeResponse:
        calls.append(url)
        return _FakeResponse(payload)

    return get


def _presupuesto_pequeno(monkeypatch: pytest.MonkeyPatch, base_module: object) -> None:
    monkeypatch.setattr(
        base_module,
        "replace_file",
        lambda temporary, destination, *, force=False: budget.replace_file(temporary, destination, paths=[destination.parent], limit_gb=TEN_BYTES_GB, force=force),
    )


def test_download_file_rechaza_si_no_cabe_y_no_deja_destino_ni_part(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from mal_data_climate.data.download import base as base_module

    (tmp_path / "existente.bin").write_bytes(b"123456")
    destino = tmp_path / "descarga.bin"
    calls: list[str] = []
    monkeypatch.setattr(requests, "get", _fake_get(b"12345", calls))
    _presupuesto_pequeno(monkeypatch, base_module)

    with pytest.raises(budget.BudgetExceededError) as excinfo:
        base_module.download_file("https://example.test/x", destino)

    assert not destino.exists()
    assert not destino.with_name(destino.name + ".part").exists()
    assert len(calls) == 1, "un presupuesto superado no es un fallo de red: no se reintenta"
    message = str(excinfo.value)
    assert "actual 6 B" in message
    assert "entrante 5 B" in message
    assert "limite 10 B" in message


def test_download_file_con_force_materializa_aunque_no_quepa(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from mal_data_climate.data.download import base as base_module

    (tmp_path / "existente.bin").write_bytes(b"123456")
    destino = tmp_path / "descarga.bin"
    calls: list[str] = []
    monkeypatch.setattr(requests, "get", _fake_get(b"12345", calls))
    _presupuesto_pequeno(monkeypatch, base_module)

    written = base_module.download_file("https://example.test/x", destino, force=True)

    assert written == destino
    assert destino.read_bytes() == b"12345"
    assert not destino.with_name(destino.name + ".part").exists()
    assert len(calls) == 1


def test_download_file_bajo_el_tope_materializa_y_no_redescarga(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from mal_data_climate.data.download import base as base_module

    destino = tmp_path / "descarga.bin"
    calls: list[str] = []
    monkeypatch.setattr(requests, "get", _fake_get(b"12345", calls))
    monkeypatch.setattr(
        base_module,
        "replace_file",
        lambda temporary, destination, *, force=False: budget.replace_file(temporary, destination, paths=[tmp_path], limit_gb=1e-6, force=force),
    )

    base_module.download_file("https://example.test/x", destino)
    assert destino.read_bytes() == b"12345"
    assert len(calls) == 1

    base_module.download_file("https://example.test/x", destino)
    assert destino.read_bytes() == b"12345"
    assert len(calls) == 1, "el destino ya existe: no se vuelve a descargar"
