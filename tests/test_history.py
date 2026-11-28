import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import threading
from http.server import ThreadingHTTPServer

from foreai import history, state as state_mod, web


def shot_info(session_id, session_name, when, carry_m=150.0):
    return {
        "data": {
            "ball_speed": 60.0,
            "launch_angle": 13.0,
            "back_spin": 2500.0,
            "side_spin": -100.0,
            "club_speed": 40.0,
            "club_path": -1.0,
            "club_attack_angle": -2.0,
            "carry": carry_m,
        },
        "info": {"shot_guid": f"guid-{when}", "session_id": session_id,
                 "session_name": session_name, "shot_date_time": when},
    }


def write_shot(root: Path, number: str, info: dict, club: str = "DRIVER") -> None:
    folder = root / number
    folder.mkdir()
    (folder / "shotinfo_ai.json").write_text(json.dumps(info), encoding="utf-8")
    (folder / "ProShotInfo.json").write_text(json.dumps({"ClubName": club}), encoding="utf-8")


class HistoryTests(unittest.TestCase):
    def setUp(self):
        history._cache.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        write_shot(self.root, "1310", shot_info("s-old", "Monday", "2026-11-20 17:00:00"))
        write_shot(self.root, "1311", shot_info("s-old", "Monday", "2026-11-20 17:05:00", 160.0))
        write_shot(self.root, "1400", shot_info("s-new", "Thursday", "2026-11-26 17:29:20", 180.0), club="7 IRON")
        (self.root / "1401").mkdir()  # no shot file yet: skipped
        (self.root / "notes").mkdir()  # not a shot number: skipped

    def tearDown(self):
        self.tmp.cleanup()

    def test_loads_only_numbered_shots_with_data(self):
        numbers = [shot["number"] for shot in history.load_shots(self.root)]
        self.assertEqual(numbers, ["1310", "1311", "1400"])

    def test_groups_shots_into_sessions_newest_first(self):
        sessions = history.sessions(self.root)
        self.assertEqual([s["name"] for s in sessions], ["Thursday", "Monday"])
        self.assertEqual([s["count"] for s in sessions], [1, 2])
        self.assertEqual(sessions[1]["started"], "2026-11-20T17:00:00+00:00")

    def test_session_shots_are_oldest_first_and_converted(self):
        shots = history.session_shots(self.root, "s-old")
        self.assertEqual([s["number"] for s in shots], ["1310", "1311"])
        self.assertAlmostEqual(shots[1]["shot"]["carry_distance"], 160.0 * 1.09361, places=3)
        self.assertEqual(shots[0]["club"], "Driver")
        self.assertEqual(history.session_shots(self.root, "missing"), [])

    def test_missing_folder_returns_nothing(self):
        self.assertEqual(history.sessions(self.root / "nope"), [])

    def test_unfinished_file_is_skipped_until_it_parses(self):
        folder = self.root / "1402"
        folder.mkdir()
        (folder / "shotinfo_ai.json").write_text('{"data": {"ball_sp', encoding="utf-8")
        self.assertIsNone(history.read_shot(folder))
        write_shot(self.root, "1403", shot_info("s-new", "Thursday", "2026-11-26 17:40:00"))
        self.assertIsNotNone(history.read_shot(self.root / "1403"))


class HistoryRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        write_shot(cls.root, "2000", shot_info("s-1", "Practice", "2026-11-26 18:00:00"), club="PW")
        cls.state = state_mod.AppState()
        handler = type("HistoryHandler", (web.ForeAIRequestHandler,), {
            "state": cls.state, "watcher": None, "shot_dir": cls.root,
        })
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)
        cls.tmp.cleanup()

    def test_lists_sessions_and_session_shots(self):
        with urlopen(f"{self.base_url}/api/sessions", timeout=3) as response:
            sessions = json.loads(response.read())["sessions"]
        self.assertEqual(sessions[0]["name"], "Practice")
        with urlopen(f"{self.base_url}/api/sessions/s-1/shots", timeout=3) as response:
            shots = json.loads(response.read())["shots"]
        self.assertEqual([s["number"] for s in shots], ["2000"])

    def test_coach_queues_a_saved_shot_into_recent_shots(self):
        with patch("foreai.state.analyze_shot", return_value={
            "fault": "F", "cause": "C", "fix_type": "tempo", "fix": "Fix.", "good_range": False, "next_gain": ""
        }):
            request = Request(f"{self.base_url}/api/history/2000/coach", data=b"{}",
                              headers={"Content-Type": "application/json"}, method="POST")
            with urlopen(request, timeout=3) as response:
                self.assertEqual(response.status, 202)
        shots = self.state.snapshot()
        self.assertEqual(len(shots), 1)
        self.assertIn("saved shot 2000", shots[0]["device"])

    def test_coach_rejects_unknown_shot(self):
        request = Request(f"{self.base_url}/api/history/9999/coach", data=b"{}",
                          headers={"Content-Type": "application/json"}, method="POST")
        with self.assertRaises(HTTPError) as raised:
            urlopen(request, timeout=3)
        self.assertEqual(raised.exception.code, 404)


if __name__ == "__main__":
    unittest.main()
