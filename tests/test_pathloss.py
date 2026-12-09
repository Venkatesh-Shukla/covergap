"""Stage 2: distance-only path-loss models against hand-computed values."""

import numpy as np
import pytest

from covergap.propagation.pathloss import cost231_db, empirical_db, fspl_db, hata_db, hata_validity


def test_fspl_hand_value():
    assert fspl_db(1.0, 900) == pytest.approx(91.5, abs=0.05)
    assert fspl_db(10.0, 900) - fspl_db(1.0, 900) == pytest.approx(20.0)


def test_hata_hand_values():
    assert hata_db(1.0, 900, 30, 1.5, "urban") == pytest.approx(126.4, abs=0.1)
    assert hata_db(10.0, 900, 30, 1.5, "urban") == pytest.approx(161.6, abs=0.1)
    assert hata_db(1.0, 900, 30, 1.5, "rural") == pytest.approx(97.9, abs=0.1)
    sub = hata_db(1.0, 900, 30, 1.5, "suburban")
    assert hata_db(1.0, 900, 30, 1.5, "rural") < sub < 126.4


def test_hata_vectorised_and_clamped():
    d = np.array([0.1, 1.0, 5.0, 50.0])
    out = hata_db(d, 900, 30, 1.5)
    assert out.shape == (4,)
    assert out[0] == pytest.approx(out[1])               # clamped up to 1 km
    assert out[3] == pytest.approx(hata_db(20.0, 900, 30, 1.5))   # clamped down to 20 km
    assert np.all(np.diff(out[1:3]) > 0)


def test_cost231_and_switch():
    assert cost231_db(1.0, 1800, 30, 1.5, "urban") > hata_db(1.0, 1400, 30, 1.5, "urban")
    assert empirical_db(2.0, 1800, 30, 1.5, "urban", warn=False) == pytest.approx(
        cost231_db(2.0, 1800, 30, 1.5, "urban"))
    assert empirical_db(2.0, 900, 30, 1.5, "rural", warn=False) == pytest.approx(
        hata_db(2.0, 900, 30, 1.5, "rural"))


def test_validity_flags():
    assert hata_validity(900, 30, 1.5) == []
    assert len(hata_validity(2600, 20, 15)) == 3
    with pytest.warns(UserWarning):
        empirical_db(1.0, 2600, 30, 1.5)
