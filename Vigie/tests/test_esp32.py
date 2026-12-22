"""Le matériel est facultatif. Le pseudo-terminal exerce la vraie lecture Linux."""
import contextlib
import io
import json
import os
from pathlib import Path
import pty
import select
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from vigie.esp32 import BoardEngine, PREFIX, USB, Watchdog, decode
from vigie.scenarios import CASES, Simulation, check


def frame(seq, heap=150000, **fields):
    data = {"seq": seq, "uptime_ms": seq * 1000, "heap": heap, "reset": 1}
    data.update(fields)
    return PREFIX + json.dumps(data).encode()


class WatchdogTests(unittest.TestCase):
    def setUp(self):
        self.link = Watchdog(0, 32)

    def test_strict_protocol(self):
        self.assertEqual(decode(frame(1, test=5))["test"], 5)
        self.assertEqual(decode(frame(0)+b"\r")["uptime_ms"], 0)
        for msg in (b"rst:0x1", b"VIGIE1 {}", PREFIX+b"\xff", frame(1)+b"x",
                    frame(1, -1), frame(1, True), frame(1, other=5), frame(1, reset=2**16),
                    frame(2**32), frame(1, uptime_ms=2**53), frame(1, test=6), frame(1, test=False),
                    frame(1).replace(b'"seq": 1', b'"seq": 1,"seq": 2'), frame(1)+b" "*256):
            with self.subTest(msg=msg):
                self.assertIsNone(decode(msg))

    def test_silence_persists_until_first_valid_message(self):
        self.assertEqual(self.link.tick([b"boot"], 4.99)[0]["status"], "wait")
        for t in (5, 6, 60, 120):
            self.assertEqual(set(self.link.tick([], t)[1]), {"offline"})
        self.assertEqual(self.link.tick([frame(0)], 121)[0]["status"], "ok")

    def test_stalled_uptime_or_sequence_cannot_keep_board_online(self):
        self.link.tick([frame(1)], 0)
        self.link.tick([frame(1, uptime_ms=5000)], 4)
        b, issues = self.link.tick([frame(2, uptime_ms=1000)], 5)
        self.assertEqual(b["duplicates"], 2)
        self.assertEqual(b["frames"], 1)
        self.assertIn("offline", issues)
        self.assertFalse(self.link.tick([frame(6)], 6)[1])

    def test_restart_and_sequence_wrap(self):
        self.link.tick([frame(2**32 - 1)], 0)
        b, _ = self.link.tick([frame(0, uptime_ms=2**32 * 1000)], 1)
        self.assertEqual(b["restarts"], 0)
        b, _ = self.link.tick([frame(0, uptime_ms=15)], 2)
        self.assertEqual(b["restarts"], 1)

    def test_heap_hysteresis_and_disabled_threshold(self):
        for t in range(3):
            _, issues = self.link.tick([frame(t, 8192)], t)
            self.assertEqual("heap" in issues, t == 2)
        self.assertEqual(set(self.link.tick([], 10)[1]), {"heap", "offline"})
        self.assertEqual(set(self.link.tick([frame(11, 33*1024)], 11)[1]), {"heap"})
        self.assertFalse(self.link.tick([frame(12, 36*1024)], 12)[1])
        self.assertFalse(Watchdog(0, 0).tick([frame(i, 0) for i in range(3)], 3)[1])

    def test_boot_noise_and_corrupt_messages(self):
        self.link.tick([frame(1)], 0)
        self.assertFalse(self.link.tick([b"boot"] * 4, 1)[1])
        b, issues = self.link.tick([PREFIX+b"{"] * 3, 5)
        self.assertEqual(b["invalid"], 3)
        self.assertEqual(set(issues), {"offline", "invalid"})
        self.assertFalse(self.link.tick([frame(8)], 8)[1])

    def test_six_scenarios(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(check(), 0, output.getvalue())
        self.assertEqual(output.getvalue().count("OK "), 6)

    def test_scenario_resumes_at_exact_second_across_float_boundary(self):
        sim = Simulation("coupure")
        sim.start = 500.0000002
        self.assertFalse(sim.lines(sim.start + 17.99))
        self.assertEqual(decode(sim.lines(sim.start + 18)[0])["seq"], 18)

    def test_journal_one_event_per_transition(self):
        source = Simulation("coupure")
        engine = BoardEngine(source)
        self.addCleanup(engine.close)
        for t in (0, 7, 12, 13, 17, 18, 19):
            with patch("vigie.esp32.time.monotonic", return_value=source.start+t):
                engine.sample()
            s = engine.state()
            active = {a["key"] for a in s["alerts"]}
            self.assertEqual("board/offline" in active, 12 <= t < 18)
        kinds = [e["kind"] for e in s["events"] if "ESP32 · aucun" in (e["message"]+e["detail"])]
        self.assertEqual(kinds, ["retour", "alerte"])
        self.assertTrue(s["board"]["simulated"])
        self.assertFalse(s["config"]["command"])
        with self.assertRaises(ValueError):
            engine.action("run")


class SerialTests(unittest.TestCase):
    def test_ordinary_file_refused(self):
        source = USB(__file__)
        self.assertEqual(source.lines(0), [])
        self.assertIsNone(source.fd)
        self.assertIn("ttyUSB", source.note)

    def test_fragmentation_disconnect_and_reopen(self):
        with contextlib.ExitStack() as stack:
            source = USB("/dev/ttyUSB0")
            def make_port():
                master, slave = pty.openpty()
                stack.callback(os.close, slave)
                return master, os.ttyname(slave)

            first, dev = make_port()
            get = stack.enter_context(patch.object(source, "device", return_value=dev))
            stack.callback(source.close)
            self.assertFalse(source.lines(0))

            def send(master, part, now):
                os.write(master, part)
                self.assertTrue(select.select([source.fd], [], [], 1)[0])
                return source.lines(now)

            try:
                self.assertEqual(send(first, frame(1)[:9], 1), [])
                lines = send(first, frame(1)[9:]+b"\r\n"+frame(2)+b"\n", 2)
                self.assertEqual([decode(x)["seq"] for x in lines], [1, 2])
                send(first, PREFIX+b"x"*1000, 3)
                self.assertLessEqual(len(source.partial), 257)
            finally:
                os.close(first)
            self.assertFalse(source.lines(4))
            self.assertIsNone(source.fd)
            self.assertTrue(source.note)
            second, get.return_value = make_port()
            stack.callback(os.close, second)
            self.assertFalse(source.lines(5))
            self.assertIsNone(source.fd)
            self.assertFalse(source.lines(6))
            self.assertFalse(source.note)
            self.assertEqual(send(second, frame(3)+b"\n", 7), [frame(3)])


@unittest.skipUnless(shutil.which("g++"), "g++ absent, contrôle du sketch sur hôte ignoré")
class FirmwareTests(unittest.TestCase):
    def test_sketch_with_stubbed_clock_and_serial(self):
        # Sur l'hôte uniquement. La compilation et le câblage de la cible restent à valider.
        sketch = Path(__file__).resolve().parents[1]/"exemples/esp32/VigieESP32"
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            (folder/"Arduino.h").write_text("""
#include <stdint.h>
#include <stdio.h>
static int64_t us;
void delay(int ms) { us += ms * 1000; }
struct SerialStub {
  void begin(int baud) { if (baud != 115200) puts("bad baud"); }
  void println(const char* line) { printf("%d %s\\n", int(us / 1000000), line); }
} Serial;
""")
            (folder/"esp_timer.h").write_text("int64_t esp_timer_get_time(){return us;}\n")
            (folder/"esp_system.h").write_text("""
uint32_t esp_get_free_heap_size(){return 200000;}
int esp_reset_reason(){return 1;}
""")
            (folder/"main.cpp").write_text("""
#include "VigieESP32.ino"
int main(){ setup(); for(int i = 0; i < 6000; ++i) loop(); }
""")
            for number, name in enumerate(CASES):
                with self.subTest(scenario=name):
                    subprocess.run(["g++", "-std=c++11", "-Wall", "-Wextra", "-Werror",
                                    "-I.", "-I"+str(sketch), "-DVIGIE_SCENARIO="+str(number),
                                    "main.cpp", "-o", "test"], cwd=folder, check=True)
                    output = subprocess.check_output(["./test"], cwd=folder)
                    messages = {}
                    for row in output.splitlines():
                        at, payload = row.split(b" ", 1)
                        self.assertNotIn(int(at), messages)
                        messages[int(at)] = [payload]
                        if decode(payload):
                            self.assertEqual(decode(payload)["test"], number)
                    sim = Simulation(name)
                    reference, actual = Watchdog(0, 32), Watchdog(0, 32)
                    for t in range(60):
                        expected = sim.lines(sim.start + t)
                        frames = messages.get(t, [])
                        self.assertEqual(len(expected), len(frames))
                        a, issues = actual.tick(frames, t)
                        b, predicted = reference.tick(expected, t)
                        self.assertEqual(issues, predicted)
                        for key in ("frames", "duplicates", "restarts", "invalid", "status"):
                            self.assertEqual(a[key], b[key], (key, t))
