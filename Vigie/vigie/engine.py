"""Deux boucles indépendantes : sondage et essais. Historique local borné."""
import fcntl
import hashlib
import json
import os
import platform
import secrets
import shlex
import sqlite3
import threading
import time
from collections import deque
from pathlib import Path

from . import VERSION
from .config import require
from .lab import cycle
from .models import clean
from .monitor import Detector, Sampler
from .project import replace_checked, snapshot


class History:
    def __init__(self, cfg, temporary):
        self.guard = None
        name = ":memory:"
        if not temporary:
            base = Path(os.environ.get("XDG_STATE_HOME") or Path.home()/".local/state")/"vigie"
            if cfg["project"]:
                require(not base.resolve().is_relative_to(Path(cfg["project"])),
                        "Choisir un XDG_STATE_HOME extérieur au projet.")
            base.mkdir(parents=True, mode=0o700, exist_ok=True)
            require(not base.is_symlink() and base.stat().st_uid == os.geteuid()
                    and base.stat().st_mode & 0o077 == 0,
                    "Le dossier d’état doit être privé (0700) et vous appartenir.")
            prefix = hashlib.sha256((cfg["project"] or ("sys-"+cfg["name"])).encode()).hexdigest()[:20]
            self.guard = (base/(prefix+".lock")).open("a")
            try:
                fcntl.flock(self.guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                self.guard.close()
                raise ValueError("Un autre agent Vigie surveille déjà ce projet.") from exc
            name = base/(prefix+".sqlite3")
        self.db = sqlite3.connect(name, check_same_thread=False)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, entry TEXT);
            CREATE TABLE IF NOT EXISTS undo (id INTEGER PRIMARY KEY, entry TEXT);
        """)

    def recent(self):
        return [json.loads(r[0]) for r in self.db.execute("SELECT entry FROM events ORDER BY id DESC LIMIT 200")]

    def append(self, item):
        with self.db:
            self.db.execute("INSERT INTO events(entry) VALUES(?)", (json.dumps(item),))
            self.db.execute("DELETE FROM events WHERE id <= (SELECT MAX(id)-1000 FROM events)")

    def backup(self, entry):
        with self.db:
            self.db.execute("DELETE FROM undo")
            if entry:
                self.db.execute("INSERT INTO undo VALUES(1,?)", (json.dumps(entry),))

    def restore(self):
        r = self.db.execute("SELECT entry FROM undo").fetchone()
        return json.loads(r[0]) if r else None

    def close(self):
        self.db.close()
        if self.guard:
            self.guard.close()


def public_patch(p):
    return {k:v for k,v in p.items() if k not in ("before","after","digest")} if p else None


class Engine:
    def __init__(self, cfg, demo=False, ephemeral=False, emit=False):
        self.emit = emit
        self.cfg, self.demo = cfg, demo
        self.lock = threading.RLock()
        self.stop = threading.Event()
        self.cancel = threading.Event()
        self.wake = threading.Event()
        self.hist = History(cfg, demo or ephemeral)
        self.events = deque(self.hist.recent(), maxlen=200)
        self.rows, self.runs = deque(maxlen=900), deque(maxlen=30)
        self.alerts, self.forecasts = {}, []
        self.sampler, self.detector = Sampler(cfg), Detector(cfg)
        self.started = time.time()
        self.host = dict(name=platform.node(), kernel=platform.release(), arch=platform.machine(),
                         cores=os.cpu_count(), version=VERSION)
        self.running, self.paused, self.manual = False, False, False
        self.due, self.phase, self.steps = 0., "", []
        self.last_digest, self.patch, self.undo = None, None, self.hist.restore()
        self.last_ok, self.evidence = None, None
        self.threads = []
        self.event("ok", "agent", "Surveillance démarrée", "Profil "+cfg["name"])

    def event(self, level, kind, message, detail=""):
        item = dict(t=time.time(), level=level, kind=kind, message=clean(message)[:300],
                    detail=clean(detail)[:550])
        self.events.appendleft(item)
        if self.emit:
            print(json.dumps(item, ensure_ascii=False), flush=True)
        try:
            self.hist.append(item)
        except sqlite3.Error:
            self.alerts["db"] = dict(level="warning", message="Historique local indisponible", t=time.time())

    def update_issues(self, issues, prefix):
        old = {key for key in self.alerts if key.startswith(prefix)}
        new = {prefix+k for k in issues}
        for key in old-new:
            previous = self.alerts.pop(key)
            self.event("ok", "retour", "Retour à la normale", previous["message"])
        for key, (level, msg) in issues.items():
            ident = prefix+key
            if ident not in old:
                self.alerts[ident] = dict(t=time.time(), level=level, message=msg)
                self.event(level, "alerte", msg)
            else:
                self.alerts[ident].update(level=level, message=msg)
        return bool(new-old)

    def sample(self):
        try:
            row = self.sampler.read()
            issues, predictions = self.detector.inspect(row)
        except (OSError, KeyError, ValueError, ZeroDivisionError) as exc:
            with self.lock:
                self.update_issues({"read":("warning","Sonde indisponible : "+str(exc))}, "sensor/")
            return
        with self.lock:
            self.rows.append(row)
            self.forecasts = predictions
            self.update_issues({}, "sensor/")
            new = self.update_issues(issues, "host/")
            if new and self.cfg["command"] and not self.running and not self.paused:
                if not self.runs or time.time()-self.runs[0]["t"] >= 30:
                    self.due = 0
                    self.wake.set()

    def survey(self):
        while not self.stop.wait(self.cfg["sample_s"]):
            self.sample()

    def progress(self, title, steps):
        with self.lock:
            self.phase = title
            self.steps = list(steps)

    def execute(self, manual=True):
        with self.lock:
            self.running, self.phase, self.steps = True, "Préparation", []
            self.manual = False
            if not self.threads:
                self.cancel.clear()
            if self.stop.is_set():
                self.cancel.set()
            start = time.time()
            skip = None if manual else self.last_digest
            self.event("info", "tests", "Cycle de tests lancé", "Lancement manuel" if manual else "Lancement automatique")
        try:
            result, proposal = cycle(self.cfg, self.cancel, self.progress, skip, last_ok=self.last_ok)
        except InterruptedError:
            result, proposal = dict(steps=self.steps, ok=None, note="Cycle interrompu.", digest=None), None
        except Exception as exc:
            result, proposal = dict(steps=self.steps, ok=False, note=clean(str(exc))[:500] or
                                    type(exc).__name__, digest=None, error=True), None
        with self.lock:
            digest = result.pop("digest")
            result.update(t=time.time(), ms=round((time.time()-start)*1000), id=secrets.token_hex(5))
            if result["ok"] is not None:
                if proposal or not digest or digest != skip or (
                    self.patch and result["ok"] != self.patch["was_ok"]):
                    self.patch = proposal
                self.last_digest, self.last_ok = digest, result["ok"]
                if proposal:
                    self.evidence = result
                if not self.patch:
                    self.evidence = None
                if self.patch and not proposal:
                    result["note"] = "La proposition précédente reste à examiner."
                issues = {}
                if not result["ok"]:
                    msg = ("Cycle bloqué : "+result["note"]) if result.get("error") else (
                          "Échec des tests de référence" + (" sur le banc de démo" if self.demo else ""))
                    issues["failed"] = ("warning", msg)
                self.update_issues(issues, "test/")
            self.runs.appendleft(result)
            if proposal:
                self.event("ok", "proposition", "Correction à examiner", proposal["note"])
            else:
                level = "info" if result["ok"] is None else "ok" if result["ok"] else "warning"
                self.event(level, "tests", "Cycle terminé" if result["ok"] is not None else "Cycle interrompu",
                           result["note"])
            self.running, self.phase = False, ""
            self.due = time.time()+self.cfg["test_every_s"]
            return result

    def work(self):
        while not self.stop.is_set():
            with self.lock:
                manual = self.manual
                run = manual or (not self.paused and self.due <= time.time())
                if run:
                    self.cancel.clear()
                    self.running = True
                self.wake.clear()
                delay = min(2, max(.05, self.due-time.time())) if not self.paused else 2
            if run:
                self.execute(manual)
            else:
                self.wake.wait(delay)

    def start(self):
        self.threads = [threading.Thread(target=self.survey, daemon=True, name="sondes")]
        if self.cfg["command"]:
            self.threads.append(threading.Thread(target=self.work, daemon=True, name="tests"))
        for t in self.threads:
            t.start()

    def close(self):
        self.stop.set()
        self.cancel.set()
        self.wake.set()
        for t in self.threads:
            t.join(timeout=3)
        if not any(t.is_alive() for t in self.threads):
            self.hist.close()

    def available_undo(self):
        opt = self.cfg["tune"] or self.cfg["code"]
        return self.undo if opt and self.undo and opt["file"] == self.undo["file"] else None

    def action(self, action, ident=None):
        with self.lock:
            require(self.cfg["command"], "Aucun projet de test défini dans le profil.")
            if action in ("pause", "resume"):
                self.paused = action == "pause"
                self.event("info","agent","Tests automatiques suspendus" if self.paused else "Tests automatiques réactivés")
            elif action == "cancel":
                require(self.running, "Aucun cycle actif.")
                self.cancel.set()
            else:
                require(not self.running and not self.manual, "Un cycle est en cours.")
                if action == "run":
                    self.manual = True
                elif action in ("reject", "apply"):
                    p = self.patch
                    require(p and ident == p["id"], "Proposition expirée.")
                    if action == "apply":
                        require(snapshot(self.cfg) == p["digest"],
                                "Projet modifié depuis les tests. Relancer un cycle.")
                        backup = {k:p[k] for k in ("file", "before", "after", "id", "diff")}
                        self.hist.backup(backup)
                        try:
                            replace_checked(self.cfg, p["before"], p["after"])
                        except Exception:
                            self.hist.backup(self.undo)
                            raise
                        self.undo = backup
                        self.event("ok", "fichier", "Modification appliquée", p["file"])
                        self.manual = True
                    else:
                        self.event("info", "fichier", "Proposition écartée", p["file"])
                    self.patch = None
                elif action == "rollback":
                    b = self.available_undo()
                    require(b and ident == b["id"], "Sauvegarde introuvable ou expirée.")
                    replace_checked(self.cfg, b["after"], b["before"])
                    self.hist.backup(None)
                    self.event("info", "fichier", "Version précédente restaurée", b["file"])
                    self.patch, self.undo = None, None
                    self.manual = True
                else:
                    raise ValueError("Action inconnue.")
            self.wake.set()

    def state(self):
        with self.lock:
            cfg = {k:v for k,v in self.cfg.items() if k != "command"}
            cfg["command"] = clean(shlex.join(self.cfg["command"]))
            if self.demo:
                cfg["project"] = "Banc temporaire de démonstration"
            runs = list(self.runs)[:10]
            if self.patch and self.evidence and self.evidence not in runs:
                runs.append(self.evidence)
            return dict(now=time.time(), started=self.started, demo=self.demo, host=self.host, config=cfg,
                rows=list(self.rows), alerts=[dict(key=k, **v) for k,v in self.alerts.items()],
                forecasts=self.forecasts, events=list(self.events), runs=runs,
                running=self.running or self.manual, paused=self.paused, steps=list(self.steps) if self.running else [],
                due=self.due, phase=self.phase, patch=public_patch(self.patch),
                undo=public_patch(self.available_undo()))
