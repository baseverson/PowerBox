"""
Off-Pi tests for the relay layer, the show runner and the REST API.
Run from venv/src:  python3 -m unittest test_ShowRunner
"""

import json
import os
import tempfile
import threading
import time
import unittest
from datetime import time as dtime

import RelayController
import ShowRunner

PINS = {i: (i + 1 if i <= 8 else 0) for i in range(1, 17)}


def writeFile(directory, name, text):
    with open(os.path.join(directory, name), "w") as f:
        f.write(text)


class RelayControllerTests(unittest.TestCase):
    def setUp(self):
        self.relays = RelayController.RelayController(PINS)

    def test_single_channel(self):
        status = self.relays.setChannel("3", "on")
        self.assertEqual(status[3], "ON")
        self.assertEqual(self.relays.getStatus()[3], "ON")

    def test_star_only_touches_wired_channels(self):
        status = self.relays.setChannel("*", "ON")
        self.assertTrue(all(status[ch] == "ON" for ch in range(1, 9)))
        self.assertTrue(all(status[ch] == "OFF" for ch in range(9, 17)))

    def test_invalid_input(self):
        with self.assertRaises(ValueError):
            self.relays.setChannel("1", "BLINK")
        with self.assertRaises(ValueError):
            self.relays.setChannel("99", "ON")
        with self.assertRaises(ValueError):
            self.relays.setChannel("abc", "ON")

    def test_concurrent_writers(self):
        def hammer(state):
            for _ in range(2000):
                self.relays.setChannel("*", state)
        threads = [threading.Thread(target=hammer, args=(s,)) for s in ("ON", "OFF") * 3]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        status = self.relays.getStatus()
        # Every wired channel must agree: a '*' command is applied atomically.
        self.assertEqual(len({status[ch] for ch in range(1, 9)}), 1)


class ShowRunnerTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.relays = RelayController.RelayController(PINS)
        writeFile(self.dir, "a.script",
                  "# comment\nnone\n\n0 * OFF\n0.1 1 ON\n0.2 2 BLINK\n0.3 3 ON\nbad line\n")
        writeFile(self.dir, "playlist.cfg", "# list\nALL_ON 0.1\na\n")

    def runner(self, start=None, stop=None):
        return ShowRunner.ShowRunner(self.relays, self.dir, "playlist.cfg", start, stop)

    def test_read_script(self):
        actions = self.runner().readScript("a")
        self.assertEqual([(a.time, a.channel, a.action) for a in actions],
                         [(0, "*", "OFF"), (0.1, "1", "ON"), (0.2, "2", "BLINK"), (0.3, "3", "ON")])

    def test_run_script_timing_and_result(self):
        r = self.runner()
        t0 = time.monotonic()
        r.runScript(r.readScript("a"))
        self.assertGreaterEqual(time.monotonic() - t0, 0.29)
        status = self.relays.getStatus()
        self.assertEqual(status[1], "ON")
        self.assertEqual(status[2], "OFF")  # invalid action ignored, show keeps going
        self.assertEqual(status[3], "ON")

    def test_rest_command_mid_script_last_wins(self):
        writeFile(self.dir, "b.script", "none\n0 5 ON\n0.3 5 OFF\n")
        r = self.runner()
        th = threading.Thread(target=r.runScript, args=(r.readScript("b"),))
        th.start()
        time.sleep(0.1)
        self.relays.setChannel("6", "ON")   # untouched by the script: stays ON
        self.relays.setChannel("5", "OFF")  # REST overrides script ...
        self.assertEqual(self.relays.getStatus()[5], "OFF")
        th.join()
        self.assertEqual(self.relays.getStatus()[6], "ON")

    def test_show_hours(self):
        r = self.runner(dtime(17, 0), dtime(23, 0))
        self.assertTrue(r.inShowHours(dtime(18, 0)))
        self.assertFalse(r.inShowHours(dtime(23, 30)))
        wrap = self.runner(dtime(22, 0), dtime(2, 0))
        self.assertTrue(wrap.inShowHours(dtime(23, 0)))
        self.assertTrue(wrap.inShowHours(dtime(1, 0)))
        self.assertFalse(wrap.inShowHours(dtime(12, 0)))
        self.assertTrue(self.runner().inShowHours(dtime(3, 0)))

    def test_background_loop_and_stop(self):
        r = self.runner()
        r.start()
        time.sleep(0.25)
        r.stop(timeout=2)
        self.assertFalse(r.thread.is_alive())
        self.assertEqual(self.relays.getStatus()[1], "ON")


class RestApiTests(unittest.TestCase):
    def setUp(self):
        try:
            import PowerBox
        except ImportError:
            self.skipTest("flask not installed")
        PowerBox.relays = RelayController.RelayController(PINS)
        self.client = PowerBox.app.test_client()

    def test_set_and_get(self):
        r = self.client.post("/PowerBox/setChannelState", json={"channel": "2", "state": "ON"})
        self.assertEqual(r.status_code, 200)
        r = self.client.get("/PowerBox/getChannelStatus")
        self.assertEqual(json.loads(r.data)["2"], "ON")

    def test_bad_state_is_400(self):
        r = self.client.post("/PowerBox/setChannelState", json={"channel": "2", "state": "MAYBE"})
        self.assertEqual(r.status_code, 400)


if __name__ == "__main__":
    unittest.main()
