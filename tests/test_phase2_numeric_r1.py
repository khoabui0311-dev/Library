"""Issue #14 regression tests. Run with unittest or pytest; synthetic inputs only."""
import importlib.util
import math
import sys
import unittest
from pathlib import Path
from decimal import Decimal, localcontext

import numpy as np

spec = importlib.util.spec_from_file_location(
    "kpa_phase2_numeric_core",
    Path(__file__).resolve().parents[1] / "components/electrochemistry/core.py",
)
core = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = core
spec.loader.exec_module(core)


class NumericR1(unittest.TestCase):
    def assertClose(self, actual, expected, *, rel_tol=1e-12):
        self.assertTrue(math.isfinite(actual))
        self.assertTrue(math.isclose(actual, expected, rel_tol=rel_tol, abs_tol=0),
                        (actual, expected))

    def test_boolean_conductivity(self):
        for bad in (True, False, np.bool_(True), np.bool_(False)):
            for name in ("resistance_ohm", "thickness_um", "area_cm2"):
                args = dict(resistance_ohm=50, geometry="through",
                            thickness_um=250, area_cm2=.5)
                args[name] = bad
                with self.subTest(bad=bad, name=name), self.assertRaises(core.ValidationError):
                    core.conductivity(**args)
            for name in ("gap_cm", "width_cm"):
                args = dict(resistance_ohm=50, geometry="in-plane",
                            thickness_um=250, gap_cm=2, width_cm=.4)
                args[name] = bad
                with self.subTest(bad=bad, name=name), self.assertRaises(core.ValidationError):
                    core.conductivity(**args)

    def test_boolean_rc(self):
        for bad in (True, False, np.bool_(True), np.bool_(False)):
            for pos in range(1, 4):
                args = [[1, 2], 5, 100, .0001]
                args[pos] = bad
                with self.subTest(bad=bad, pos=pos), self.assertRaises(core.ValidationError):
                    core.rc_impedance(*args)
            with self.assertRaises(core.ValidationError):
                core.rc_impedance([bad, 2], 5, 100, .0001)

    def test_boolean_hydrogen_shared_guard(self):
        for bad in (True, np.bool_(True)):
            with self.assertRaises(core.ValidationError):
                core.hydrogen_energy(bad, 1)
            with self.assertRaises(core.ValidationError):
                core.hydrogen_energy(2, bad)

    def test_conductivity_underflow(self):
        with self.assertRaises(core.ValidationError):
            core.conductivity(1e308, geometry="through", thickness_um=1, area_cm2=1e308)

    def test_conductivity_overflow(self):
        with self.assertRaises(core.ValidationError):
            core.conductivity(1e-308, geometry="through", thickness_um=1e308, area_cm2=1)

    def test_conductivity_representable_after_intermediate_overflow(self):
        with localcontext() as ctx:
            ctx.prec = 100
            expected = float(Decimal("1e308") * Decimal("1e-4") /
                             (Decimal("1e308") * Decimal("1e308")))
        actual = core.conductivity(1e308, geometry="through", thickness_um=1e308, area_cm2=1e308)
        self.assertGreater(actual, 0)
        self.assertLessEqual(abs(actual - expected), math.ulp(expected))

    def test_conductivity_representable_after_intermediate_underflow(self):
        # 1e-300 um = 1e-304 cm; denominator 1e-400, result 1e96.
        self.assertClose(core.conductivity(1e-200, geometry="through",
                                         thickness_um=1e-300, area_cm2=1e-200), 1e96)
        # 1e-308 um = 1e-312 cm; no rounding at the length-conversion step.
        self.assertClose(core.conductivity(1e308, geometry="in-plane",
                                         thickness_um=1e-308, gap_cm=1, width_cm=1), 1e4)

    def test_conductivity_units_and_invalid_geometry(self):
        self.assertClose(core.conductivity(50, geometry="through", thickness_um=250, area_cm2=.5), .001)
        self.assertClose(core.conductivity(50, geometry="in-plane", thickness_um=250, gap_cm=2, width_cm=.4), 4.)
        for bad in (0, -1, float("inf"), float("nan")):
            with self.assertRaises(core.ValidationError):
                core.conductivity(bad, geometry="through", thickness_um=250, area_cm2=.5)
        for kwargs in (dict(geometry="through"), dict(geometry="in-plane", width_cm=1),
                       dict(geometry="other", area_cm2=1)):
            with self.assertRaises(core.ValidationError):
                core.conductivity(100, thickness_um=100, **kwargs)

    def test_covariance_overflow(self):
        self.assertClose(core.propagate_sum([[1e308, 0], [0, 1e308]]), math.sqrt(2)*1e154)

    def test_covariance_large_exact_cancellation(self):
        # Rank-one covariance, sum of the signed generating vector is zero.
        v = np.array([1., 1., -1., -1.])
        self.assertEqual(core.propagate_sum(1e308*np.outer(v, v)), 0.)
        # A tiny independent variance survives even after large cancelling terms.
        a = np.zeros((5, 5))
        a[:4, :4] = 1e308*np.outer(v, v)
        a[4, 4] = 1e-300
        self.assertClose(core.propagate_sum(a), 1e-150)

    def test_covariance_psd_and_cross_terms(self):
        self.assertClose(core.propagate_sum([[25, -20], [-20, 25]]), math.sqrt(10))
        self.assertClose(core.propagate_sum([[4, 1], [1, 9]]), math.sqrt(15))
        for bad in ([[1, 2], [2, 1]], [[1, .5], [0, 1]], [[1, np.nan], [np.nan, 1]], []):
            with self.assertRaises(core.ValidationError):
                core.propagate_sum(bad)

    def test_integral_representable_large_endpoint_sum(self):
        r = core.integrate([0, 1], [1e308, 1e308])
        self.assertClose(r.value, 1e308)
        self.assertEqual((r.coverage, r.omitted_intervals), (1., 0))
        self.assertClose(core.integrate([0, 1.5], [-1e308, -1e308]).value, -1.5e308)

    def test_integration_coordinate_overflow(self):
        for x in ([-1e308, 1e308], [-1e308, 0, 1e308]):
            with self.assertRaises(core.ValidationError):
                core.integrate(x, [0]*len(x))

    def test_integral_out_of_range(self):
        with self.assertRaises(core.ValidationError):
            core.integrate([0, 2], [1e308, 1e308])
        with self.assertRaises(core.ValidationError):
            core.integrate([0, .25], [math.ulp(0.), 0.])

    def test_integral_recover_subnormal_midpoint(self):
        # An endpoint of 2**-1074 has an unrepresentable midpoint alone,
        # but integrating over width 2 yields 2**-1074.
        self.assertEqual(core.integrate([0, 2], [math.ulp(0.), 0.]).value, math.ulp(0.))

    def test_integral_large_cancelled_intervals(self):
        # Individual signed areas overflow; exact sum is zero.
        r = core.integrate([0, 2, 4, 6], [1e308, 1e308, -1e308, -1e308])
        self.assertEqual((r.value, r.coverage, r.omitted_intervals), (0., 1., 0))

    def test_signed_nonuniform_partial_coverage(self):
        x = [0, 1, 2, 4, 7]
        y = [2, 2, np.nan, -1, -1]
        r = core.integrate(x, y, allow_partial=True)
        self.assertClose(r.value, -1)
        self.assertClose(r.coverage, 4/7)
        self.assertEqual(r.omitted_intervals, 2)
        with self.assertRaises(core.ValidationError):
            core.integrate(x, y)
        with self.assertRaises(core.ValidationError):
            core.integrate(x, [np.nan]*5, allow_partial=True)

    def test_integral_linear_and_invalid_coordinates(self):
        self.assertEqual(core.integrate([0, 3], [-2, 4]).value, 3)
        self.assertEqual(core.integrate([0, 1, 2], [0, 1, 2]).value, 2)
        for x in ([0, 1, 1], [0, 2, 1], [0, np.inf, 2]):
            with self.assertRaises(core.ValidationError):
                core.integrate(x, [1, 2, 3])

    def test_rc_known_complex_sign(self):
        fc = 1/(2*math.pi*100*.0001)
        np.testing.assert_allclose(core.rc_impedance([fc, 2*fc], 5, 100, .0001),
                                   [55-50j, 25-40j], rtol=1e-12)
        np.testing.assert_allclose(core.rc_impedance([fc, 2*fc], 0, 100, .0001),
                                   [50-50j, 20-40j], rtol=1e-12)
        with self.assertRaises(core.ValidationError):
            core.rc_impedance([0, 1], 5, 100, .0001)

    def test_rc_range_guard(self):
        # The old intermediate omega overflow produced nonfinite impedance;
        # use an explicit error for unsupported extreme scales.
        for args in (([1e308, 1.1e308], 5, 100, .0001),
                     ([1, 2], 1e308, 1e308, 1e-310),
                     ([1e-308, 2e-308], 0, 1e-308, 1e-308)):
            with self.subTest(args=args), self.assertRaises(core.ValidationError):
                core.rc_impedance(*args)

    def test_unchanged_shared_power_hydrogen(self):
        self.assertClose(core.integrate_power([0, 1], [1, 3], [2, 1]), 17/6)
        self.assertClose(core.hydrogen_energy(2, 1), 53.1807074054, rel_tol=1e-10)


if __name__ == "__main__":
    unittest.main(verbosity=2)
