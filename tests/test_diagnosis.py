import json
import unittest
from pathlib import Path

from foreai import diagnosis
from foreai.config import CLUB_CODES
from foreai.history import app_club_name

GOOD_7_IRON = {
    "ball_speed": 115, "club_speed": 84, "launch_angle": 18, "spin_rate": 6000, "spin_axis": 0,
    "angle_of_attack": -4, "club_path": 0, "carry_distance": 155, "carry_side": 0, "start_direction": 0,
}


def coach(club="7 Iron", **changes):
    return diagnosis.diagnose({**GOOD_7_IRON, **changes}, club)


class DiagnosisTests(unittest.TestCase):
    def test_every_club_has_ranges(self):
        self.assertEqual(set(diagnosis.CLUB_RANGES), set(CLUB_CODES))

    def test_good_shot(self):
        result = coach()
        self.assertTrue(result["good_range"])
        self.assertIn("finished on line", result["cause"])

    def test_left_curve_is_a_closed_face_not_an_open_one(self):
        result = coach(carry_side=-20, start_direction=-1, spin_axis=-15, club_path=2)
        self.assertIn("curving too far left", result["fault"])
        self.assertIn("closed to the swing path", result["cause"])
        self.assertEqual(result["fix"], diagnosis.WEAKER_GRIP)

    def test_right_curve_is_an_open_face(self):
        result = coach(carry_side=20, start_direction=1, spin_axis=15, club_path=0)
        self.assertIn("open to the swing path", result["cause"])
        self.assertEqual(result["fix"], diagnosis.STRONGER_GRIP)

    def test_path_is_fixed_only_when_it_widens_the_curve(self):
        self.assertEqual(coach(carry_side=20, start_direction=-2, club_path=-7)["fix"], diagnosis.PATH_LESS_LEFT)
        self.assertEqual(coach(carry_side=20, start_direction=1, club_path=7)["fix_type"], "grip")

    def test_high_spin_never_adds_loft(self):
        result = coach(spin_rate=10500)
        self.assertEqual(result["fault"], "The ball is spinning too much.")
        self.assertIn("Lower the loft", result["fix"])

    def test_normal_wedge_spin_is_not_a_fault(self):
        result = coach("Sand Wedge", ball_speed=65, club_speed=60, launch_angle=29, spin_rate=8800)
        self.assertTrue(result["good_range"])

    def test_impossible_smash_is_ignored(self):
        self.assertTrue(coach(ball_speed=115, club_speed=60)["good_range"])

    def test_too_few_numbers(self):
        self.assertIsNone(diagnosis.diagnose({"ball_speed": 100, "carry_distance": 150}, "7 Iron"))

    def test_shared_cases(self):
        cases = json.loads((Path(__file__).parent / "diagnosis_cases.json").read_text(encoding="utf-8"))
        for case in cases:
            self.assertEqual(diagnosis.diagnose(case["shot"], case["club"]), case["expected"])
            self.assertEqual(diagnosis.shot_facts(case["shot"], case["club"]), case["facts"])


class ClubNameTests(unittest.TestCase):
    def test_view_names(self):
        names = {
            "DRIVER": "Driver", "IRON7": "7 Iron", "WOOD3": "3 Wood", "HYBRID4": "4 Hybrid",
            "WEDGE_PITCHING": "Pitching Wedge", "WEDGE_52": "Gap Wedge", "WEDGE_56": "Sand Wedge",
            "WEDGE_60": "Lob Wedge", "WOOD9": "Wood9",
        }
        self.assertEqual({name: app_club_name(name) for name in names}, names)


if __name__ == "__main__":
    unittest.main()
