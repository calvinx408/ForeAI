import json
import unittest
from unittest.mock import patch

from foreai import coaching


def answer(**changes):
    body = {
        "fault": "Fault", "cause": "Cause.", "fix_type": "tempo", "fix": "Slow your swing down.",
        "good_range": False, "next_gain": "", **changes,
    }
    return {"message": {"content": json.dumps(body)}}


def coach(reply):
    with patch("foreai.coaching._ollama_json", return_value=reply) as ollama:
        return coaching.analyze_with_ollama({"ball_speed": 65}, "m", "Sand Wedge"), ollama.call_count


class SalvageTests(unittest.TestCase):
    def test_missing_label_word_keeps_the_advice_after_retries(self):
        result, calls = coach(answer())
        self.assertEqual(calls, 3)
        self.assertEqual((result["fix"], result["fix_type"]), ("Slow your swing down.", "tempo"))

    def test_advice_naming_another_category_is_relabeled(self):
        self.assertEqual(coach(answer(fix="Hold the grip lightly."))[0]["fix_type"], "grip")

    def test_good_shot_missing_the_word_gets_the_safe_tip(self):
        result, _ = coach(answer(good_range=True, next_gain="More control."))
        self.assertEqual(result["fix"], coaching.GOOD_RANGE_TEMPO_GAIN["fix"])
        self.assertEqual(result["cause"], "Cause.")

    def test_extra_alternatives_are_dropped(self):
        fix = "Slow your tempo. Hum a tune or count to two. Hold your finish."
        self.assertEqual(coach(answer(fix=fix))[0]["fix"], "Slow your tempo. Hold your finish.")

    def test_long_fix_is_shortened(self):
        self.assertEqual(coach(answer(fix="Slow the tempo. B. C. D. E. F."))[0]["fix"], "Slow the tempo. B. C. D.")

    def test_alternatives_still_fail(self):
        with self.assertRaises(RuntimeError):
            coach(answer(fix="Slow the tempo or change your grip."))


if __name__ == "__main__":
    unittest.main()
