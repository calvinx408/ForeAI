import math
import unittest

from foreai.impact_estimate import BALL_MASS_G, DRIVER_CLUB_MASS_G, DRIVER_COR, SPIN_CONSTANT, estimate_impact

DRIVER_SHOT = {"ball_speed": 150.0, "spin_rate": 2500.0, "spin_axis": 0.0}


class EstimateImpactTests(unittest.TestCase):
    def test_zero_spin_axis_gives_no_face_to_path_and_loft_equals_obliqueness(self):
        estimate = estimate_impact(DRIVER_SHOT, "Driver")
        mass_ratio = BALL_MASS_G / DRIVER_CLUB_MASS_G
        expected = math.degrees(
            math.atan(2500.0 * (1 + DRIVER_COR) / (SPIN_CONSTANT * 150.0 * (1 + mass_ratio)))
        )
        self.assertAlmostEqual(estimate["spin_loft"], expected, places=6)
        self.assertAlmostEqual(estimate["face_to_path"], 0.0, places=9)

    def test_estimate_satisfies_the_loft_equation(self):
        shot = {"ball_speed": 140.0, "spin_rate": 3000.0, "spin_axis": 6.0}
        estimate = estimate_impact(shot, "Driver")
        loft = math.radians(estimate["spin_loft"])
        ratio = math.radians(estimate["face_to_path"]) / loft
        mass_ratio = BALL_MASS_G / DRIVER_CLUB_MASS_G
        obliqueness = math.atan(3000.0 * (1 + DRIVER_COR) / (SPIN_CONSTANT * 140.0 * (1 + mass_ratio)))
        self.assertAlmostEqual(math.cos(loft) * math.cos(ratio * loft), math.cos(obliqueness), places=8)

    def test_positive_spin_axis_gives_positive_face_to_path(self):
        estimate = estimate_impact({**DRIVER_SHOT, "spin_axis": 5.0}, "Driver")
        self.assertGreater(estimate["face_to_path"], 0)

    def test_missing_inputs_return_none(self):
        self.assertIsNone(estimate_impact({"ball_speed": None, "spin_rate": 2500.0, "spin_axis": 0.0}, "Driver"))
        self.assertIsNone(estimate_impact({"ball_speed": 150.0, "spin_rate": None, "spin_axis": 0.0}, "Driver"))
        self.assertIsNone(estimate_impact({"ball_speed": 150.0, "spin_rate": 2500.0, "spin_axis": None}, "Driver"))

    def test_pure_sidespin_returns_none(self):
        self.assertIsNone(estimate_impact({**DRIVER_SHOT, "spin_axis": 90.0}, "Driver"))

    def test_zero_speed_or_spin_returns_none(self):
        self.assertIsNone(estimate_impact({**DRIVER_SHOT, "ball_speed": 0.0}, "Driver"))
        self.assertIsNone(estimate_impact({**DRIVER_SHOT, "spin_rate": 0.0}, "Driver"))


if __name__ == "__main__":
    unittest.main()
