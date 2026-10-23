"""Serie diaria seco/humedo empaquetada a 1 bit por celda-dia.

Un Markov/HMM sobre lluvia solo necesita saber si un dia cruzo el umbral, no
cuantos milimetros cayeron. Guardar el estado como un bit baja la serie diaria
de 4 bytes a 1/8 de byte por celda-dia (32x) sin perdida para ese modelo.

Se usa el umbral de lluvia del proyecto (15 mm/dia) y el nodata de CHIRPS
(-9999): un dia sin dato no es humedo, es un cero del indicador. El bit
empaquetado no distingue "seco" de "sin dato"; esa distincion se pierde a
proposito y queda documentada en ``references/03-almacenamiento.md``.
"""

from __future__ import annotations

import numpy as np

#: Un dia es humedo si la precipitacion alcanza este umbral (mm/dia).
WET_THRESHOLD_MM = 15.0

#: Valor nodata de CHIRPS (no es lluvia).
NODATA_MM = -9999.0


def wet_mask(
    precip: np.ndarray,
    *,
    threshold: float = WET_THRESHOLD_MM,
    nodata: float = NODATA_MM,
) -> np.ndarray:
    """Mascara booleana de dias humedos: ``precip >= threshold`` y dato valido."""
    values = np.asarray(precip, dtype="float32")
    valid = np.isfinite(values) & (values != nodata)
    mask: np.ndarray = np.asarray(valid & (values >= threshold), dtype=bool)
    return mask


def pack_wet(mask: np.ndarray) -> bytes:
    """Empaqueta una mascara booleana a 1 bit por elemento (``np.packbits``)."""
    return np.packbits(np.asarray(mask, dtype=bool).reshape(-1)).tobytes()


def unpack_wet(payload: bytes, shape: tuple[int, ...] | None = None) -> np.ndarray:
    """Desempaqueta los bits; con ``shape`` recorta el relleno del ultimo byte."""
    bits = np.unpackbits(np.frombuffer(payload, dtype=np.uint8))
    if shape is not None:
        size = int(np.prod(shape))
        bits = bits[:size].reshape(shape)
    return bits.astype(bool)
