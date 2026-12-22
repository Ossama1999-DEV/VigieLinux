import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from vigie import config, models
from vigie.__main__ import demo_config
from vigie.engine import Engine
from vigie.lab import better, cycle, tune_source
from vigie.project import run_test, score_from, snapshot


def quiet(*args):
    pass


def output(ok, score=None):
    return dict(ok=ok, score=score, rc=0 if ok else 1, ms=10, output="test", reason="")


class Lab(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p = Path(self.tmp.name)
        self.cfg = demo_config(self.p)
        self.cancel = threading.Event()
        self.source = self.p/"capture.json"
        self.orig = self.source.read_bytes()

    def engine(self):
        e = Engine(self.cfg, ephemeral=True)
        self.addCleanup(e.close)
        return e

    def test_search_no_duplicates(self):
        obs=[(10,output(False))]
        for i in range(3):
            val=models.choose([10,20,30,40], obs)
            self.assertNotIn(val, [x[0] for x in obs])
            obs.append((val,output(True,val)))
        self.assertIsNone(models.choose([10,20,30,40],obs))

    def test_score_format(self):
        self.assertEqual(score_from("message\nVIGIE_SCORE=-1.52e2\n"),-152.)
        self.assertIsNone(score_from("VIGIE_SCORE=1e400"))
        self.assertIsNone(score_from("VIGIE_SCORE=nan"))
        self.assertFalse(better(output(True,99.5),output(True,100)))
        self.assertTrue(better(output(True,98.5),output(True,100)))
        self.assertFalse(better(output(False,1),output(True,10)))

    def test_only_one_literal(self):
        init='{\r\n  "v": 2.0e1, "other": 9\r\n}\r\n'
        old, change=tune_source(init, {"key":"v"})
        self.assertEqual(old,20)
        self.assertEqual(change(5),init.replace("2.0e1","5"))
        for bad in ['{"v":4,"v":6}', '{"v": false}', '{"v":4,"n":{"v":5}}']:
            with self.assertRaises(ValueError):
                tune_source(bad, {"key":"v"})

    def test_real_demo_review_and_restore(self):
        e=self.engine()
        r=e.execute()
        self.assertFalse(r["ok"])
        self.assertEqual(len(r["steps"]),8)
        self.assertEqual(e.patch["proposed"],40)
        self.assertEqual(self.source.read_bytes(), self.orig)
        self.assertNotIn("before",e.state()["patch"])
        self.assertEqual(len(e.execute(manual=False)["steps"]),1)
        ident=e.patch["id"]
        with self.assertRaises(ValueError):
            e.action("apply","obsolete")
        e.action("apply",ident)
        self.assertEqual(json.loads(self.source.read_text())["capacite"],40)
        self.assertTrue(e.execute()["ok"])
        self.assertIsNone(e.patch)
        e.action("rollback",ident)
        self.assertEqual(self.source.read_bytes(), self.orig)

    def test_make_no_proposal_if_confirmation_fails(self):
        def runner(cfg,base,text,cancel):
            if text is not None and not hasattr(runner,"called"):
                runner.called=True
                return output(True)
            return output(False)
        result, proposal = cycle(self.cfg,self.cancel,quiet,runner=runner)
        self.assertIsNone(proposal)
        self.assertIn("non reproductible",result["note"])
        self.assertEqual(self.source.read_bytes(),self.orig)

    def test_concurrent_change(self):
        e=self.engine()
        e.execute()
        (self.p/"essai.py").write_text("print(5)")
        with self.assertRaisesRegex(ValueError,"modifié"):
            e.action("apply",e.patch["id"])
        self.assertEqual(self.source.read_bytes(),self.orig)
        e.action("reject",e.patch["id"])
        self.assertIsNone(e.patch)

    def test_persistent_guard_and_backups(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,XDG_STATE_HOME=tmp):
            e=Engine(self.cfg)
            try:
                with self.assertRaisesRegex(ValueError,"autre agent"):
                    Engine(self.cfg)
                e.execute()
                e.action("apply",e.patch["id"])
            finally:
                e.close()
            e=Engine(self.cfg)
            try:
                self.assertIsNotNone(e.undo)
                self.assertTrue(any("appliquée" in ev["message"] for ev in e.events))
                self.source.write_text('{"capacite":99}')
                with self.assertRaisesRegex(ValueError,"changé"):
                    e.action("rollback",e.undo["id"])
                self.assertIn("99",self.source.read_text())
            finally:
                e.close()

    def test_timeout_and_cancel(self):
        base=self.p/"standalone"
        base.mkdir()
        cfg={**self.cfg,"timeout_s":1,"command":["python3","-c","import time; time.sleep(20)"]}
        r=run_test(cfg,base,None,self.cancel)
        self.assertFalse(r["ok"])
        self.assertIn("Délai",r["reason"])
        self.cancel.set()
        with self.assertRaises(InterruptedError):
            run_test(cfg,base,None,self.cancel)

    def test_secrets_and_symlinks(self):
        with tempfile.TemporaryDirectory() as store:
            (self.p/".env.dev").write_text("TEST=ok")
            snapshot(self.cfg,Path(store))
            self.assertFalse((Path(store)/".env.dev").exists())
            (self.p/"shortcut").symlink_to(self.source)
            with self.assertRaisesRegex(ValueError,"Lien"):
                snapshot(self.cfg)

    def test_profile(self):
        with self.assertRaises(ValueError):
            config.validate(dict(project=".",command="make test"),self.p)
        with self.assertRaises(ValueError):
            config.validate(dict(sample_s=0),self.p)
        with self.assertRaises(ValueError):
            config.validate(dict(project=".", command=["make"],tune=dict(
                file="../test.json",key="v",values=[1,2])),self.p)
        conf=config.init(self.p,["make","test"])
        self.assertEqual(config.load(conf)["command"],["make","test"])
        with self.assertRaises(FileExistsError):
            config.init(self.p,[])

    def test_code_mode_requires_bubblewrap(self):
        opt=dict(project=".",command=["make","test"],code=dict(file="capteur.cpp",model="model:v1"))
        with self.assertRaisesRegex(ValueError,"bubblewrap"):
            config.validate(opt,self.p)
        cfg=config.validate({**opt,"sandbox":"bubblewrap"},self.p)
        (self.p/"capteur.cpp").write_text("int x = 1;")
        with patch("vigie.project.shutil.which",return_value=None),patch("vigie.models.ask_model") as ask:
            with self.assertRaisesRegex(ValueError,"Bubblewrap"):
                cycle(cfg,self.cancel,quiet)
            ask.assert_not_called()

    def test_reject_ambiguous_edits(self):
        for result in ({"diagnostic":"a","before":"x","after":"y"},
                       {"diagnostic":"b","before":"","after":"new"},
                       {"diagnostic":"c","before":"x x","after":"z","command":"other"}):
            with self.assertRaises(ValueError):
                models.replacement("x x",result)

    def test_llm_retry_without_running_generated_code(self):
        source=self.p/"capteur.cpp"
        source.write_text("double deg(int x){return x/1000;}")
        opt=dict(project=".",command=["make","test"],sandbox="bubblewrap",
                 code=dict(file="capteur.cpp",model="local:v1"))
        cfg=config.validate(opt,self.p)
        proposals=[("bad","diagnostic 1"),("correct","diagnostic 2")]
        def simulated_test(cfg,base,text,cancel):
            return output(text=="correct")
        with patch("vigie.models.ask_model",side_effect=proposals) as ask:
            result,p=cycle(cfg,self.cancel,quiet,runner=simulated_test)
            self.assertEqual(ask.call_count,2)
            self.assertIn("test",ask.call_args[0][-1]["error"])
            self.assertEqual(len(result["steps"]),4)
            self.assertEqual(p["note"],"diagnostic 2")
            self.assertEqual(p["after"],"correct")
            self.assertNotEqual(source.read_text(),"correct")
