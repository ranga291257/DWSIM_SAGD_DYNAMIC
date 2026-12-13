"""Points that repeat a model value (D-69): consistent with the model loops, and the existing loops keep their noise."""
import numpy as np
import pandas as pd

from pf import build_historian as bh


def test_twins_are_extra_points_after_the_model_loops():
    assert not set(bh.MAP) & set(bh.TWINS)
    assert list(bh.COMPUTED)[:len(bh.MAP)] == list(bh.MAP)          # the loop number seeds the noise


def test_second_transmitters_read_the_same_model_signal():
    for i in range(1, 6):
        assert bh.TWINS[f"PT-5{i}87"] == bh.MAP[f"PI-5{i}37"]
        assert bh.TWINS[f"LT-5{i}86"] == bh.MAP[f"LIC-5{i}41"]
    assert bh.TWINS["LT-5781"] == bh.MAP["LIC-5702"]
    assert bh.TWINS["PT-5681"] == bh.MAP["PIC-5601"]


def test_fwko_and_treater_water_add_up_to_the_train():
    df = pd.DataFrame({"oil_wc_pct_A": [10.0, 18.0], "oil_bsw_pct_A": [0.3, 0.5], "oil_oil_out_m3h_A": [115.0, 115.0],
                       "oil_water_out_m3h_A": [310.0, 305.0]})
    trt, fwko = (np.asarray(bh.DERIVED[f"{n}_water_A"][1](df)) for n in ("treater", "fwko"))
    assert np.allclose(trt + fwko, df["oil_water_out_m3h_A"])
    assert np.isclose(trt[0], 115 * (0.1 / 0.9 - 0.003 / 0.997))    # water in the FWKO oil less water in the treated oil
    assert trt[1] > trt[0]


def test_pad3_arrives_later_than_it_is_produced():
    x = np.r_[np.full(100, 40.0), np.full(3000, 30.0)]
    y = bh.pad3_at_cpf(pd.DataFrame({"field_L3_kgs": x}))
    delay_min = (int(np.argmax(y < 35)) - 100) * bh.DT / 60
    assert len(y) == len(x) and 110 < delay_min < 150
