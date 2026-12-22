"""Small synthetic oracles for the single-file shear sweep tool."""
import math

import pytest

from rheo_sweeps import analyze_amplitude_sweep as amplitude
from rheo_sweeps import analyze_frequency_sweep as frequency
from rheo_sweeps import screen_frequency_points


def test_equivalent_si_results_and_observed_equality():
    hz = frequency([1, 10], [1, 2], [1, 1], modulus_unit="kPa")
    rad = frequency([2*math.pi, 20*math.pi], [1000, 2000], [1000, 1000], frequency_unit="rad/s")
    assert hz == rad
    assert hz["tan_delta"][0] == 1
    assert hz["complex_modulus_pa"][0] == pytest.approx(math.sqrt(2)*1000)
    assert hz["complex_viscosity_pa_s"][0] == pytest.approx(225.079, abs=.001)
    assert hz["crossovers"][0]["source_rows"] == [1]
    assert hz["crossovers"][0]["kind"] == "observed"


def test_interpolate_only_observed_brackets():
    r = frequency([100, 1], [2, 2], [1, 3], source_rows=[91, 92])
    assert r["crossover_frequency_hz"] == pytest.approx([10])
    assert r["crossovers"][0]["source_rows"] == [92, 91]
    assert frequency([1, 10], [5, 6], [1, 4])["crossovers"] == []
    assert frequency([1, 10], [2, 2], [1, 3], source_rows=[1, 3])["masked_brackets"] == [[1, 3]]
    for x, skip in [([1, 2, 3], 2), ([3, 2, 1], 2), ([1, 3, 2], 3)]:
        r = frequency(x, [2]*3, x, excluded_rows=[skip])
        assert r["crossovers"] == []
        assert r["masked_brackets"] == [r["source_rows"]]


@pytest.mark.parametrize("x,g,h,kw", [
    ([0, 1], [1, 2], [1, 1], {}), ([1, 2], [1], [1, 1], {}),
    ([1, 2], [1, 2], [1, 1], {"frequency_unit": "rpm"}),
    ([1, 2], [1, 2], [1, 1], {"modulus_unit": "bar"}),
    ([1, 2], [1, 2], [1, 1], {"source_rows": [2, 2]}),
    ([1, 2], [1, 2], [1, 1], {"excluded_rows": [3]}),
    ([1, 2], [1, 2], [1, math.nan], {}),
    ([1, 2], [1e-300, 2], [1e300, 1], {}),
    ([1e-300, 2], [1e300, 2], [1, 1], {}),
    ([1, 2], [1.5e308, 1], [1.5e308, 1], {}),
    ([1, 1e308], [1, 2], [3, 4], {}),
])
def test_bad_inputs_or_nonfinite_outputs(x, g, h, kw):
    with pytest.raises(ValueError):
        frequency(x, g, h, **kw)


def test_select_reference_and_threshold_in_source_coordinates():
    config = dict(amplitude_unit="fraction", modulus_unit="MPa", source_rows=range(5, 11),
                  plateau_start_row=6, plateau_end_row=8)
    args = ([.0001, .0002, .0003, .0004, .0005, .001], [9, 1, 1, 1, .94, .8], [.1]*6)
    r = amplitude(*args, **config)
    assert r["plateau_source_rows"] == [6, 7, 8]
    assert r["plateau_modulus_pa"] == 1e6 and r["tan_delta"][2] == .1
    assert r["first_departure_strain_percent"] == pytest.approx(.05)
    assert amplitude(*args, **config, departure_fraction=.1)["first_departure_amplitude"] == .1
    for extra in (dict(quality_flags=["slip"]), dict(excluded_rows=[7]), dict(excluded_rows=[9])):
        assert amplitude(*args, **config, **extra)["status"] == "indeterminate"
    assert amplitude([1, 2], [2, 2])["status"] == "indeterminate"
    assert amplitude([1, 2, 3, 4], [1, 2, 1, 1], plateau_points=3)["status"] == "indeterminate"


def test_only_measured_oscillatory_points_qualify():
    f = frequency([1, 2], [1]*2, [1]*2)
    a = amplitude([1, 2, 3, 4], [1]*4, plateau_points=3)
    c = dict(temperature_c=40, geometry_id="pp", specimen_id="s", material_state_id="a")
    def check(report=a, **changes):
        return screen_frequency_points(f, report, frequency_conditions={**c, "strain_percent": 2, **changes},
                                       amplitude_conditions={**c, "frequency_hz": 1})
    r = check()
    assert [row["status"] for row in r["rows"]] == ["verified_oscillatory_lvr", "not_directly_verified"]
    assert not r["step_strain_verified"] and not r["whole_frequency_sweep_verified"]
    for kw in [dict(temperature_c=40.01), dict(temperature_c=100), dict(geometry_id=""),
               dict(experiment_mode="step_shear"), dict(specimen_id="other"), dict(strain_percent=None)]:
        assert check(**kw)["rows"][0]["status"] == "not_directly_verified"
    stress = amplitude([1, 2, 3, 4], [1]*4, plateau_points=3, amplitude_unit="kPa")
    assert check(stress)["rows"][0]["status"] == "not_directly_verified"


def test_reversing_acquisition_cannot_define_one_reference():
    result = amplitude([1, 2, 4, 3], [1]*4, source_rows=[4, 5, 6, 7], plateau_points=3)
    assert result["status"] == "indeterminate"
    assert result["highest_measured_in_range_strain_percent"] is None


def test_legacy_tolerance_cannot_validate_an_unmeasured_condition():
    from rheo_sweeps import assess_lvr_compatibility
    result = amplitude([1, 2, 3, 4], [1]*4, plateau_points=3)
    for t, f in [(40.1, 1), (40, 1.001)]:
        check = assess_lvr_compatibility(
            result, applied_strain_percent=2, experiment_mode="oscillatory_shear",
            temperature_c=t, frequency_hz=f, lvr_temperature_c=40, lvr_frequency_hz=1,
            specimen_id="s", lvr_specimen_id="s", geometry_id="g", lvr_geometry_id="g",
            material_state_id="m", lvr_material_state_id="m",
            temperature_tolerance_c=.5, frequency_relative_tolerance=.01)
        assert check["status"] == "not_directly_verified"
