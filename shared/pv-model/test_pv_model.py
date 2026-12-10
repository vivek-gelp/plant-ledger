
import pv_model


def test_expected_clips_at_ac_rating():
    out = pv_model.expected_ac_kw([0, 500, 1000, 1200], 25, dc_kwp=1200, ac_kw=1000)
    assert out[0] == 0
    assert out[2] <= 1000 and out[3] == 1000
    assert 400 < out[1] < 600


def test_temperature_lowers_output():
    cool, hot = pv_model.expected_ac_kw(800, [10, 45], dc_kwp=1000, ac_kw=2000)
    assert hot < cool
