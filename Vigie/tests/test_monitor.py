from pathlib import Path
import tempfile
import unittest

from vigie.config import load
from vigie.monitor import Detector, Sampler, Tail, cpu_usage, forecast, processes


def point(k, **fields):
    d = dict(cpu=11, ram=36, disk=54, errors=0, rss=None, processes=None, t=k*3)
    d.update(fields)
    return d


class Sensors(unittest.TestCase):
    def test_cpu(self):
        self.assertAlmostEqual(cpu_usage((100, 10), (200, 80)), 30)
        self.assertEqual(cpu_usage((100, 10), (100, 10)), 0)

    def test_linux(self):
        r = Sampler(load(None)).read()
        for k in ("cpu", "ram", "disk"):
            self.assertTrue(0 <= r[k] <= 100)
        self.assertGreater(r["ram_mb"], 0)

    def test_process(self):
        name = Path("/proc/self/comm").read_text().strip()
        n, rss, thr = processes(name)
        self.assertTrue(n >= 1 and rss > 0 and thr >= 1)
        self.assertEqual(processes("this-is-not-a-process-in-this-test"), (0,0,0))

    def test_tail_rotation_and_partial_line(self):
        with tempfile.TemporaryDirectory() as root:
            p = Path(root)/"trace.log"
            p.write_text("ERROR historique\n")
            t = Tail(p)
            self.assertEqual(t.read(), (0,""))
            with p.open("a") as f:
                f.write("INFO\nER")
            self.assertEqual(t.read(), (0,""))
            with p.open("a") as f:
                f.write("ROR panne\n")
            self.assertEqual(t.read(), (1,""))
            self.assertEqual(t.read(), (0,""))
            p.rename(p.with_suffix(".old"))
            p.write_text("fatal\npanic\n")
            self.assertEqual(t.read(), (2,""))
            p.unlink()
            self.assertTrue(t.read()[1])


class Learning(unittest.TestCase):
    def test_durable_threshold(self):
        d = Detector(load(None))
        self.assertNotIn("cpu", d.inspect(point(1,cpu=92))[0])
        self.assertIn("cpu", d.inspect(point(2,cpu=91))[0])
        self.assertNotIn("cpu", d.inspect(point(3,cpu=40))[0])

    def test_down_and_errors_clear(self):
        d = Detector(load(None))
        issues = d.inspect(point(1,processes=0,errors=2))[0]
        self.assertEqual(set(issues), {"down","errors"})
        for i in range(2,12):
            issues=d.inspect(point(i,processes=1))[0]
        self.assertFalse(issues)

    def test_neighbors(self):
        d = Detector(load(None))
        for i in range(22):
            self.assertFalse(d.inspect(point(i))[0])
        self.assertNotIn("knn", d.inspect(point(22,cpu=63))[0])
        self.assertIn("knn", d.inspect(point(23,cpu=64))[0])
        self.assertNotIn("knn", d.inspect(point(24,cpu=11))[0])

    def test_projection(self):
        rows = [point(i,ram=70+i*.2) for i in range(20)]
        pred = forecast(rows, "ram", 88)
        self.assertEqual(pred["minutes"], 4)
        self.assertEqual(pred["r2"], 1.)
        self.assertIsNone(forecast(rows[:4], "ram", 88))
        self.assertIsNone(forecast([point(i,ram=80+i%3) for i in range(24)],"ram",88))
        self.assertIsNone(forecast([point(i,ram=80-i) for i in range(20)],"ram",88))
        self.assertIsNone(forecast([point(i,disk=30+i*.001) for i in range(60)],"disk",90))

    def test_reset_after_gap(self):
        d=Detector(load(None))
        for i in range(25):
            d.inspect(point(i))
        r=point(300)
        d.inspect(r)
        self.assertFalse(r["ready"])
