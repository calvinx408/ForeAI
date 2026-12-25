import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from foreai import strike


def reading(offset, angle=22.0):
    return {"offset_mm": offset, "angle": angle}


OTHERS = [reading(value) for value in range(-6, 7)]


class CompareTests(unittest.TestCase):
    def test_labels_follow_the_offset(self):
        self.assertEqual(strike.compare(reading(9), OTHERS)["label"], "higher")
        self.assertEqual(strike.compare(reading(0), OTHERS)["label"], "usual")
        self.assertEqual(strike.compare(reading(-9), OTHERS)["label"], "lower")

    def test_position_stays_on_the_scale(self):
        self.assertEqual(strike.compare(reading(500), OTHERS)["position"], 1.0)

    def test_needs_enough_shots(self):
        self.assertEqual(strike.compare(reading(0), OTHERS[:5])["status"], "few_shots")

    def test_odd_club_angle_is_rejected(self):
        self.assertEqual(strike.compare(reading(0, angle=45), OTHERS)["status"], "unclear")


class ReadStrikeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def save(self, number, club):
        folder = self.root / number
        folder.mkdir()
        (folder / strike.SHOT_FILE).write_text(json.dumps({"user_info": {"club_name": club}}), encoding="utf-8")
        return folder

    def test_woods_and_missing_shots_are_unsupported(self):
        self.save("1", "driver")
        self.assertEqual(strike.read_strike(self.root, "1"), {"status": "unsupported"})
        self.assertEqual(strike.read_strike(self.root, "2"), {"status": "unsupported"})

    def test_counts_frames_without_gaps(self):
        folder = self.save("1", "iron7")
        for index in (0, 1, 3):
            (folder / strike.FRAME_PATTERN.format(index)).write_bytes(b"x")
        self.assertEqual(strike.frame_count(folder), 2)

    def test_missing_libraries_are_reported(self):
        self.save("1", "iron7")
        with mock.patch.object(strike, "np", None):
            self.assertEqual(strike.read_strike(self.root, "1")["status"], "unavailable")

    @unittest.skipIf(strike.np is None, "needs numpy and Pillow")
    def test_missing_photo_is_reported(self):
        self.save("1", "iron7")
        self.assertEqual(strike.read_strike(self.root, "1")["status"], "no_photo")

    @unittest.skipIf(strike.np is None, "needs numpy and Pillow")
    def test_measures_a_drawn_impact(self):
        from PIL import Image, ImageDraw

        image = Image.new("L", (240, 180), 20)
        draw = ImageDraw.Draw(image)
        draw.ellipse((120 - 32, 90 - 32, 120 + 32, 90 + 32), fill=190)
        a = math.radians(25)
        x, y = 72, 95
        draw.line((x - 12 * math.sin(a), y - 12 * math.cos(a), x + 12 * math.sin(a), y + 12 * math.cos(a)), fill=250, width=4)
        path = self.save("1", "iron7") / strike.PHOTO_FILE
        image.rotate(180).save(path, quality=95)
        found = strike.measure(path)
        self.assertAlmostEqual(found["ball_x"], 120, delta=1)
        self.assertAlmostEqual(found["ball_r"], 32, delta=1.5)
        self.assertAlmostEqual(found["angle"], 25, delta=3)
        along = -(120 - x) * math.sin(a) - (90 - y) * math.cos(a)
        self.assertAlmostEqual(found["offset_mm"], along * strike.BALL_RADIUS_MM / 32, delta=2)


if __name__ == "__main__":
    unittest.main()
