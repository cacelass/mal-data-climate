"""Tests del estado seco/humedo empaquetado a 1 bit (GLOBAL-008)."""

from __future__ import annotations

import numpy as np

from mal_data_climate.data import bits as bits_module


def test_roundtrip_bits_reproduce_la_secuencia_original() -> None:
    rng = np.random.RandomState(15)
    precip = rng.rand(3, 5, 7).astype("float32") * 40.0
    # Nodata en dos posiciones: ni lluvia ni un valor que promediar.
    precip[0, 1, 2] = np.nan
    precip[2, 4, 6] = bits_module.NODATA_MM

    mask = bits_module.wet_mask(precip)
    packed = bits_module.pack_wet(mask)
    restored = bits_module.unpack_wet(packed, mask.shape)

    np.testing.assert_array_equal(restored, mask)
    assert len(packed) == int(np.ceil(mask.size / 8))
    assert not restored[0, 1, 2]
    assert not restored[2, 4, 6]


def test_umbral_y_nodata_de_chirps() -> None:
    precip = np.array([[14.9, 15.0, 30.0, np.nan, bits_module.NODATA_MM]], dtype="float32")

    mask = bits_module.wet_mask(precip)

    np.testing.assert_array_equal(mask, [[False, True, True, False, False]])


def test_dias_no_multiplos_de_ocho_no_dejan_bits_utiles() -> None:
    mask = np.zeros((2, 9), dtype=bool)
    mask[:, 0] = True
    mask[1, 8] = True

    packed = bits_module.pack_wet(mask)
    restored = bits_module.unpack_wet(packed, mask.shape)

    assert len(packed) == 3
    np.testing.assert_array_equal(restored, mask)
    # Sin forma se devuelven los 24 bits del relleno: los 6 ultimos son cero.
    sin_forma = bits_module.unpack_wet(packed)
    assert sin_forma.size == 24
    assert not sin_forma[18:].any()
