import json
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import foreai.coaching as coaching
import foreai.feedback as feedback
import foreai.ollama as ollama_mod
import foreai.shots as shots
import foreai.state as state_mod
import foreai.web as web


class NormalizeShotTests(unittest.TestCase):
    def test_normalizes_user_json_fields(self):
        shot = shots.normalize_shot(
            {
                "ball_speed": 147.5,
                "launch_angle": 14.3,
                "spin_rate": 3250,
                "spin_axis": -3.2,
                "dynamic_loft": 16.8,
                "angle_of_attack": 2.1,
                "face_to_path": 1.4,
                "club_speed": 99.2,
                "carry_distance": 242,
            }
        )
        self.assertEqual(shot["ball_speed"], 147.5)
        self.assertEqual(shot["dynamic_loft"], 16.8)
        self.assertEqual(shot["face_to_path"], 1.4)
        self.assertEqual(shot["carry_distance"], 242)

    def test_maps_gspro_v1_names_and_derives_face_to_path(self):
        shot = shots.normalize_shot(
            {
                "BallData": {
                    "Speed": 147.5,
                    "VLA": 14.3,
                    "TotalSpin": 3250,
                    "SpinAxis": -3.2,
                    "CarryDistance": 242,
                },
                "ClubData": {
                    "Loft": 16.8,
                    "AngleOfAttack": 2.1,
                    "FaceToTarget": 1.4,
                    "Path": -0.6,
                    "Speed": 99.2,
                },
            }
        )
        self.assertEqual(shot["ball_speed"], 147.5)
        self.assertEqual(shot["launch_angle"], 14.3)
        self.assertEqual(shot["dynamic_loft"], 16.8)
        self.assertEqual(shot["face_to_path"], 2.0)

    def test_derives_spin_rate_when_only_back_and_side_spin_are_present(self):
        shot = shots.normalize_shot(
            {
                "BallData": {
                    "Speed": 100,
                    "VLA": 12,
                    "BackSpin": 3000,
                    "SideSpin": 400,
                }
            }
        )
        self.assertAlmostEqual(shot["spin_rate"], 3026.549190084311)

    def test_does_not_accept_boolean_or_non_finite_measurements(self):
        shot = shots.normalize_shot(
            {
                "ball_speed": True,
                "carry_distance": 220,
                "launch_angle": 12,
                "spin_axis": float("nan"),
            }
        )
        self.assertIsNone(shot["ball_speed"])
        self.assertEqual(shot["carry_distance"], 220)
        self.assertEqual(shot["launch_angle"], 12)
        self.assertIsNone(shot["spin_axis"])

    def test_rejects_insufficient_or_non_object_data(self):
        with self.assertRaises(shots.ShotDataError):
            shots.normalize_shot({"ball_speed": 100})
        with self.assertRaises(shots.ShotDataError):
            shots.normalize_shot(["not", "an", "object"])
        with self.assertRaises(shots.ShotDataError):
            shots.normalize_shot({"launch_angle": 12, "spin_rate": 2000})


class CoachingTests(unittest.TestCase):
    def test_strip_thinking_removes_reasoning_only(self):
        self.assertEqual(ollama_mod.strip_thinking("<think>a\nb</think>\nHello."), "Hello.")
        self.assertEqual(ollama_mod.strip_thinking("No thinking here."), "No thinking here.")

    def test_coaching_does_not_need_ollama(self):
        with patch("foreai.ollama._ollama_json", side_effect=AssertionError("called Ollama")):
            result = coaching.analyze_shot({"launch_angle": 14, "spin_rate": 4500, "spin_axis": 0}, "Driver")
        self.assertEqual(result["fault"], "The ball is spinning too much.")

    def test_too_few_numbers_is_an_error(self):
        with self.assertRaises(RuntimeError):
            coaching.analyze_shot({"ball_speed": 100, "carry_distance": 150}, "7 Iron")


class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.state = state_mod.AppState()
        handler = type(
            "TestHandler",
            (web.ForeAIRequestHandler,),
            {
                "state": cls.state,
                "watcher": None,
                "shot_dir": Path(tempfile.mkdtemp()),
            },
        )
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)

    def test_ui_routes_and_settings_api(self):
        with urlopen(self.base_url, timeout=3) as response:
            self.assertEqual(response.status, 200)
            self.assertIn(b"ForeAI", response.read())
        with patch("foreai.web._ollama_json", return_value={"models": []}):
            with urlopen(f"{self.base_url}/api/status", timeout=3) as response:
                status = json.loads(response.read())
        self.assertIn("uneekor", status)
        self.assertNotIn("openconnect", status)
        self.assertEqual(status["ollama"]["models"], [])

        request = Request(
            f"{self.base_url}/api/settings",
            data=json.dumps({"club": "7 Iron"}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=3) as response:
            self.assertEqual(json.loads(response.read())["club"], "7 Iron")
        self.assertEqual(self.state.selected_club, "7 Iron")

        request = Request(
            f"{self.base_url}/api/settings",
            data=json.dumps({"model": " qwen3:8b "}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=3) as response:
            body = json.loads(response.read())
        self.assertEqual(body, {"club": "7 Iron", "model": "qwen3:8b", "ai_enabled": True})
        self.assertEqual(self.state.selected_model, "qwen3:8b")

    def test_turning_ai_off_records_shots_without_coaching(self):
        self._post("/api/settings", {"ai_enabled": False})
        self.assertFalse(self.state.ai_enabled)
        with patch("foreai.state.analyze_shot") as analyze:
            record = self.state.add_shot({"ball_speed": 100.0, "launch_angle": 12.0})
        self.assertEqual(record["status"], "off")
        analyze.assert_not_called()
        response = self._post("/api/analyze", {"shot": {"ball_speed": 100, "launch_angle": 12}})
        self.assertEqual(response.status, 202)
        self._post("/api/settings", {"ai_enabled": True})
        self.assertTrue(self.state.ai_enabled)

    def test_manual_analysis_submission_queues_normalized_shot(self):
        request = Request(
            f"{self.base_url}/api/analyze",
            data=json.dumps(
                {
                    "shot": {"ball_speed": 100, "launch_angle": 12},
                    "model": "test-model",
                    "club": "7 Iron",
                }
            ).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with patch.object(
            self.state,
            "add_shot",
            return_value={"id": "test-id", "status": "analyzing"},
        ) as add_shot:
            with urlopen(request, timeout=3) as response:
                self.assertEqual(response.status, 202)
                self.assertEqual(json.loads(response.read())["id"], "test-id")
        self.assertEqual(add_shot.call_args.args[0]["ball_speed"], 100)
        self.assertEqual(
            add_shot.call_args.kwargs,
            {"model": "test-model", "club": "7 Iron", "impact": None},
        )

    def test_manual_submission_passes_impact_location(self):
        request = Request(
            f"{self.base_url}/api/analyze",
            data=json.dumps(
                {
                    "shot": {"ball_speed": 100, "launch_angle": 12},
                    "impact": {"vertical_mm": 2, "horizontal_mm": -3},
                    "model": "test-model",
                    "club": "7 Iron",
                }
            ).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with patch.object(
            self.state, "add_shot", return_value={"id": "test-id", "status": "analyzing"}
        ) as add_shot:
            with urlopen(request, timeout=3) as response:
                self.assertEqual(response.status, 202)
        self.assertEqual(
            add_shot.call_args.kwargs["impact"], {"vertical_mm": 2.0, "horizontal_mm": -3.0}
        )

    def test_manual_submission_rejects_bad_impact(self):
        body = {
            "shot": {"ball_speed": 100, "launch_angle": 12},
            "impact": {"vertical_mm": "high"},
            "model": "test-model",
            "club": "7 Iron",
        }
        request = Request(
            f"{self.base_url}/api/analyze",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with self.assertRaises(HTTPError) as caught:
            urlopen(request, timeout=3)
        self.assertEqual(caught.exception.code, 400)

    def _post(self, path, body):
        request = Request(
            f"{self.base_url}{path}",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        return urlopen(request, timeout=3)

    def test_feedback_is_saved_on_the_shot_and_logged(self):
        analysis = {
            "fault": "Fault", "cause": "Cause", "fix_type": "tempo",
            "fix": "Fix.", "good_range": False, "next_gain": "",
        }
        with patch("foreai.state.analyze_shot", return_value=analysis):
            record = self.state.add_shot({"ball_speed": 100, "launch_angle": 12}, club="7 Iron")
        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "feedback.jsonl"
            with patch("foreai.feedback.FEEDBACK_LOG", log_path):
                with self._post(
                    f"/api/shots/{record['id']}/feedback",
                    {"helpful": False, "reasons": ["fault_wrong", "fault_wrong"], "note": "  Felt fine  "},
                ) as response:
                    payload = json.loads(response.read())
                log_lines = log_path.read_text(encoding="utf-8").splitlines()

        self.assertEqual(payload["feedback"]["reasons"], ["fault_wrong"])
        self.assertEqual(payload["feedback"]["note"], "Felt fine")
        saved = next(item for item in self.state.snapshot() if item["id"] == record["id"])
        self.assertFalse(saved["feedback"]["helpful"])
        self.assertEqual(len(log_lines), 1)
        self.assertEqual(json.loads(log_lines[0])["analysis"]["fault"], "Fault")

    def test_feedback_rejects_bad_input_and_unknown_shots(self):
        cases = [
            ("/api/shots/" + "0" * 8 + "-0000-0000-0000-000000000000/feedback", {"helpful": True}, 404),
            ("/api/shots/" + "0" * 8 + "-0000-0000-0000-000000000000/feedback", {"helpful": "yes"}, 400),
            ("/api/shots/" + "0" * 8 + "-0000-0000-0000-000000000000/feedback", {"helpful": True, "reasons": ["bogus"]}, 400),
            ("/api/shots/" + "0" * 8 + "-0000-0000-0000-000000000000/feedback", {"helpful": False, "note": "x" * 501}, 400),
        ]
        for path, body, expected in cases:
            with self.subTest(body=body):
                with self.assertRaises(HTTPError) as raised:
                    self._post(path, body)
                self.assertEqual(raised.exception.code, expected)

    def _completed_shot(self, club="7 Iron"):
        analysis = {
            "fault": "Fault", "cause": "Cause", "fix_type": "tempo",
            "fix": "Fix.", "good_range": False, "next_gain": "",
        }
        with patch("foreai.state.analyze_shot", return_value=analysis):
            record = self.state.add_shot({"ball_speed": 100, "launch_angle": 12}, model="test-model", club=club)
            for _ in range(200):
                if record["status"] == "complete":
                    break
                time.sleep(0.01)
        return record

    def test_followup_answers_with_shot_context_and_saves_the_turn(self):
        record = self._completed_shot()
        reply = {"message": {"content": "<think>hidden</think>Likely you aimed left."}}
        with patch("foreai.ollama._ollama_json", return_value=reply) as ollama:
            with self._post(f"/api/shots/{record['id']}/ask", {"question": "What was I trying to do?"}) as response:
                payload = json.loads(response.read())
        self.assertEqual(payload["turn"]["answer"], "Likely you aimed left.")
        sent = ollama.call_args.args[1]
        self.assertEqual(sent["model"], "test-model")
        self.assertIn("What was I trying to do?", sent["messages"][-1]["content"])
        self.assertIn("ball_speed", sent["messages"][1]["content"])
        saved = next(item for item in self.state.snapshot() if item["id"] == record["id"])
        self.assertEqual(len(saved["followups"]), 1)

    def test_followup_rejects_empty_question_and_unknown_shot(self):
        record = self._completed_shot()
        with self.assertRaises(HTTPError) as raised:
            self._post(f"/api/shots/{record['id']}/ask", {"question": "   "})
        self.assertEqual(raised.exception.code, 400)
        with self.assertRaises(HTTPError) as raised:
            self._post("/api/shots/" + "0" * 8 + "-0000-0000-0000-000000000000/ask", {"question": "Hi"})
        self.assertEqual(raised.exception.code, 404)

    def test_followup_reports_ollama_failure_as_bad_gateway(self):
        record = self._completed_shot()
        with patch("foreai.ollama._ollama_json", side_effect=RuntimeError("Could not reach Ollama.")):
            with self.assertRaises(HTTPError) as raised:
                self._post(f"/api/shots/{record['id']}/ask", {"question": "Why?"})
        self.assertEqual(raised.exception.code, 502)
        self.assertIn(b"Could not reach Ollama.", raised.exception.read())
        raised.exception.close()

    def test_followup_works_after_coaching_failed(self):
        with patch("foreai.state.analyze_shot", side_effect=RuntimeError("bad answer")):
            record = self.state.add_shot({"ball_speed": 100, "launch_angle": 12}, club="7 Iron")
            for _ in range(100):
                if self.state.snapshot()[0]["status"] == "error":
                    break
                time.sleep(0.02)
        reply = {"message": {"content": "Your launch is low."}}
        with patch("foreai.ollama._ollama_json", return_value=reply) as ollama:
            self._post(f"/api/shots/{record['id']}/ask", {"question": "Why?"})
        self.assertEqual(self.state.snapshot()[0]["followups"][0]["answer"], "Your launch is low.")
        self.assertIn("No coaching was given", ollama.call_args.args[1]["messages"][1]["content"])

    def test_followup_waits_until_coaching_is_complete(self):
        release = threading.Event()

        def slow_analysis(*args, **kwargs):
            release.wait(5)
            return {"fault": "F", "cause": "C", "fix_type": "tempo", "fix": "Fix.", "good_range": False, "next_gain": ""}

        with patch("foreai.state.analyze_shot", side_effect=slow_analysis):
            record = self.state.add_shot({"ball_speed": 100, "launch_angle": 12}, club="7 Iron")
            try:
                with self.assertRaises(HTTPError) as raised:
                    self._post(f"/api/shots/{record['id']}/ask", {"question": "Why?"})
                self.assertEqual(raised.exception.code, 409)
                raised.exception.close()
            finally:
                release.set()

    def test_answer_followup_strips_reasoning_and_sends_history(self):
        context = {
            "shot": {"ball_speed": 100.0},
            "club": "Driver",
            "analysis": {"fault": "F"},
            "model": "m",
            "followups": [{"question": "Q1", "answer": "A1", "asked_at": "t"}],
        }
        reply = {"message": {"content": "<think>plan</think>\nAnswer two."}}
        with patch("foreai.ollama._ollama_json", return_value=reply) as ollama:
            answer = ollama_mod.answer_followup(context, "Q2")
        self.assertEqual(answer, "Answer two.")
        messages = ollama.call_args.args[1]["messages"]
        self.assertEqual([m["content"] for m in messages[-3:]], ["Q1", "A1", "Q2"])

    def test_answer_followup_rejects_empty_answers(self):
        context = {"shot": {}, "club": "Driver", "analysis": {}, "model": "m", "followups": []}
        with patch("foreai.ollama._ollama_json", return_value={"message": {"content": "<think>x</think>"}}):
            with self.assertRaises(RuntimeError):
                ollama_mod.answer_followup(context, "Q")

    def test_validate_feedback_accepts_good_input_and_rejects_bad_input(self):
        result = feedback.validate_feedback({"helpful": False, "reasons": ["other", "other"], "note": " hi "})
        self.assertEqual(result["reasons"], ["other"])
        self.assertEqual(result["note"], "hi")
        bad_payloads = [
            [],
            {"helpful": "yes"},
            {"helpful": True, "reasons": [["nested"]]},
            {"helpful": True, "note": 5},
        ]
        for payload in bad_payloads:
            with self.subTest(payload=payload):
                with self.assertRaises(shots.ShotDataError):
                    feedback.validate_feedback(payload)

    def test_built_assets_are_served_only_from_the_assets_folder(self):
        with self.assertRaises(HTTPError) as raised:
            urlopen(f"{self.base_url}/assets/../app.py", timeout=3)
        self.assertEqual(raised.exception.code, 404)
        with self.assertRaises(HTTPError) as raised:
            urlopen(f"{self.base_url}/assets/missing.js", timeout=3)
        self.assertEqual(raised.exception.code, 404)


if __name__ == "__main__":
    unittest.main()
