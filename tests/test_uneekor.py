import json
import tempfile
import time
import unittest
from pathlib import Path

from foreai import state as state_mod
from foreai import uneekor

SAMPLE = {
    "data": {
        "ball_speed": 12.706,
        "launch_angle": 14.2,
        "side_angle": -1.1,
        "back_spin": 2800.0,
        "side_spin": -150.0,
        "club_speed": 9.8,
        "club_path": -2.4,
        "club_attack_angle": 1.3,
        "carry": 12.93,
        "total": 14.2,
        "carry_side": 1.5,
        "apex": 4.0,
        "decent_angle": 38.5,
        "assurance_ball_speed": 95,
        "face_angle": 99999,
        "loft": 99999,
    },
    "user_info": {"club_name": "DRIVER", "speed_unit": "mps", "dist_unit": "m"},
    "info": {"shot_guid": "abc", "shot_date_time": "2026-11-26 17:29:20"},
}


class ParseShotInfoTests(unittest.TestCase):
    def test_converts_metric_values_to_imperial(self):
        shot = uneekor.parse_shot_info(SAMPLE)
        self.assertAlmostEqual(shot["ball_speed"], 12.706 * 2.23694, places=3)
        self.assertAlmostEqual(shot["club_speed"], 9.8 * 2.23694, places=3)
        self.assertAlmostEqual(shot["carry_distance"], 12.93 * 1.09361, places=3)

    def test_maps_fields_and_keeps_club_path(self):
        shot = uneekor.parse_shot_info(SAMPLE)
        self.assertEqual(shot["launch_angle"], 14.2)
        self.assertEqual(shot["angle_of_attack"], 1.3)
        self.assertEqual(shot["club_path"], -2.4)
        self.assertAlmostEqual(shot["spin_rate"], (2800.0**2 + 150.0**2) ** 0.5, places=3)

    def test_total_is_distance_and_direction_fields_are_read(self):
        shot = uneekor.parse_shot_info(SAMPLE)
        self.assertAlmostEqual(shot["total_distance"], 14.2 * 1.09361, places=3)
        self.assertEqual(shot["start_direction"], -1.1)
        self.assertAlmostEqual(shot["carry_side"], 1.5 * 1.09361, places=3)
        self.assertAlmostEqual(shot["apex"], 4.0 * 3.28084, places=3)
        self.assertEqual(shot["descent_angle"], 38.5)
        self.assertIsNotNone(shot["spin_axis"])

    def test_not_measured_values_become_null(self):
        shot = uneekor.parse_shot_info(SAMPLE)
        self.assertIsNone(shot["dynamic_loft"])
        self.assertIsNone(shot["face_to_path"])

    def test_99999_is_treated_as_missing(self):
        info = {"data": {"ball_speed": 99999, "carry": 100.0}}
        shot = uneekor.parse_shot_info(info)
        self.assertIsNone(shot["ball_speed"])
        self.assertIsNotNone(shot["carry_distance"])

    def test_spin_rate_is_derived_when_total_is_missing(self):
        info = {"data": {"back_spin": 3000.0, "side_spin": 400.0}}
        shot = uneekor.parse_shot_info(info)
        self.assertAlmostEqual(shot["spin_rate"], (3000.0**2 + 400.0**2) ** 0.5, places=3)

    def test_rejects_files_without_data(self):
        self.assertIsNone(uneekor.parse_shot_info({"info": {}}))
        self.assertIsNone(uneekor.parse_shot_info({"data": "nope"}))

    def test_usable_needs_speed_or_carry_and_two_values(self):
        self.assertTrue(uneekor.usable(uneekor.parse_shot_info(SAMPLE)))
        self.assertFalse(uneekor.usable(uneekor.parse_shot_info({"data": {"back_spin": 3000.0}})))


class WatcherTests(unittest.TestCase):
    def test_imports_only_shots_saved_after_start(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "1310").mkdir()
            (folder / "1310" / "shotinfo_ai.json").write_text(json.dumps(SAMPLE), encoding="utf-8")

            state = state_mod.AppState()
            watcher = uneekor.ShotFolderWatcher(state, folder, poll_seconds=0.05)
            watcher.start()
            try:
                time.sleep(0.2)
                self.assertEqual(state.snapshot(), [])

                new = folder / "1311"
                new.mkdir()
                (new / "shotinfo_ai.json").write_text('{"data": {"ball_sp', encoding="utf-8")
                time.sleep(0.2)
                self.assertEqual(state.snapshot(), [])  # still being written

                (new / "shotinfo_ai.json").write_text(json.dumps(SAMPLE), encoding="utf-8")
                for _ in range(100):
                    if state.snapshot():
                        break
                    time.sleep(0.05)
            finally:
                watcher.stop()
                watcher.join(timeout=3)

            shots = state.snapshot()
            self.assertEqual(len(shots), 1)
            self.assertEqual(shots[0]["device"], uneekor.DEVICE_NAME)
            self.assertEqual(watcher.last_shot, "1311")
            self.assertEqual(watcher.shots_found, 1)

    def test_missing_folder_does_not_crash(self):
        state = state_mod.AppState()
        watcher = uneekor.ShotFolderWatcher(state, Path("Z:/does/not/exist"), poll_seconds=0.05)
        watcher.start()
        time.sleep(0.15)
        watcher.stop()
        watcher.join(timeout=3)
        self.assertFalse(watcher.is_alive())


if __name__ == "__main__":
    unittest.main()
