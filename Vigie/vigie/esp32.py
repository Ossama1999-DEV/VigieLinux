"""Surveillance ESP32. L'horloge de l'hôte décide de la perte de liaison."""
import contextlib
import fcntl
import json
import os
from pathlib import Path
import re
import select
import termios
import time

from .config import validate
from .engine import Engine

SILENCE_S = 5
PREFIX = b"VIGIE1 "
LIMITS = {"seq": 2**32, "uptime_ms": 2**53, "heap": 2**32, "reset": 65536}


def decode(line):
    """Refuser les trames incomplètes ou ambiguës. Ne jamais exécuter le contenu."""
    if len(line) > 256 or not line.startswith(PREFIX):
        return None

    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError("Clé répétée")
        return obj

    try:
        frame = json.loads(line[len(PREFIX):].decode("ascii"), object_pairs_hook=unique)
    except ValueError:
        return None
    if not isinstance(frame, dict) or frame.keys() - {"test"} != LIMITS.keys():
        return None
    test = frame.get("test", 0)
    if type(test) is not int or test not in range(6):
        return None
    if all(type(frame[k]) is int and 0 <= frame[k] < cap for k, cap in LIMITS.items()):
        return frame
    return None


class USB:
    """Récepteur série 115200 8N1. Lecture non bloquante et réouverture après débranchement."""
    simulated = False
    description = "Un message attendu par seconde. Vérifiez le câble et le port si la liaison se perd."

    def __init__(self, path):
        self.name = path
        self.fd = None
        self.partial = b""
        self.note = ""
        self.retry = 0

    def close(self):
        if self.fd is not None:
            with contextlib.suppress(OSError):
                os.close(self.fd)
        self.fd = None
        self.partial = b""

    def device(self):
        target = str(Path(self.name).resolve(strict=True))
        if not re.fullmatch(r"/dev/tty(?:USB|ACM)\d+", target):
            raise OSError("Choisissez un port ttyUSB, ttyACM ou son lien /dev/serial/by-id/.")
        return target

    def connect(self):
        self.fd = os.open(self.device(), os.O_RDONLY | os.O_NONBLOCK | os.O_NOCTTY | os.O_NOFOLLOW)
        fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        attr = termios.tcgetattr(self.fd)
        attr[:6] = [0, 0, termios.CLOCAL | termios.CREAD | termios.CS8,
                    0, termios.B115200, termios.B115200]
        attr[6][termios.VMIN] = 0
        attr[6][termios.VTIME] = 0
        termios.tcsetattr(self.fd, termios.TCSANOW, attr)
        termios.tcflush(self.fd, termios.TCIFLUSH)
        self.note = ""

    def lines(self, now):
        if now < self.retry:
            return []
        try:
            if self.fd is None:
                self.connect()
            poll = select.poll()
            poll.register(self.fd, select.POLLIN)
            events = poll.poll(0)
            if not events:
                return []
            if events[0][1] & (select.POLLERR | select.POLLNVAL | select.POLLHUP):
                raise OSError("Port déconnecté")
            data = os.read(self.fd, 16384)
            if not data:
                raise OSError("Port fermé")
            parts = (self.partial + data).split(b"\n")
            self.partial = parts.pop()[:257]
            return parts
        except BlockingIOError:
            self.note = "Port occupé. Fermez le moniteur série."
        except PermissionError:
            self.note = "Accès refusé. Vérifiez les permissions du port série."
        except FileNotFoundError:
            self.note = "Port absent. Vérifiez le câble et le nom du périphérique."
        except (OSError, termios.error, RuntimeError) as err:
            self.note = str(err)[:160]
        self.close()
        self.retry = now + 2
        return []


class Watchdog:
    def __init__(self, now, heap_kib):
        self.start = now
        self.last = self.frame = None
        self.limit = heap_kib * 1024
        self.received = self.invalid = self.duplicates = self.restarts = 0
        self.bad_run = self.low_run = 0
        self.low = False

    def tick(self, lines, now):
        for line in lines:
            if not line.startswith(PREFIX):
                continue  # Messages de démarrage et sorties de l'application.
            data = decode(line)
            if data is None:
                self.low_run = 0
                self.invalid += 1
                self.bad_run += 1
                continue
            self.bad_run = 0
            if self.frame:
                if data["uptime_ms"] == self.frame["uptime_ms"]:
                    self.duplicates += 1
                    continue
                if data["uptime_ms"] < self.frame["uptime_ms"]:
                    self.restarts += 1
                    self.low_run = 0
                elif data["seq"] == self.frame["seq"]:
                    self.duplicates += 1
                    continue
            self.frame, self.last = data, now
            self.received += 1
            if data["heap"] < self.limit:
                self.low_run += 1
                if self.low_run >= 3:
                    self.low = True
            else:
                self.low_run = 0
                if data["heap"] * 10 >= self.limit * 11:
                    self.low = False

        age = now - (self.start if self.last is None else self.last)
        status = "lost" if age >= SILENCE_S else ("wait" if self.last is None else "ok")
        issues = {}
        if status == "lost":
            issues["offline"] = ("critical", f"ESP32 · aucun nouveau message valide depuis au moins {SILENCE_S} s")
        if self.low:
            issues["heap"] = ("warning", "ESP32 · mémoire libre sous le seuil sur trois mesures")
        if self.bad_run >= 3:
            issues["invalid"] = ("warning", "ESP32 · trois messages consécutifs illisibles")
        state = dict(status=status, frames=self.received, data=self.frame, age=round(age, 1),
                     invalid=self.invalid, duplicates=self.duplicates, restarts=self.restarts,
                     heap_kib=self.limit // 1024, deadline=SILENCE_S)
        return state, issues


class BoardEngine(Engine):
    def __init__(self, source, heap_kib=32, emit=False):
        cfg = validate({"name": "Vigie ESP32", "sample_s": 1}, Path.cwd())
        super().__init__(cfg, demo=source.simulated, emit=emit)
        self.source = source
        self.link = Watchdog(time.monotonic(), heap_kib)
        self.board = {}

    def sample(self):
        super().sample()
        now = time.monotonic()
        board, issues = self.link.tick(self.source.lines(now), now)
        board.update(simulated=self.source.simulated, source=self.source.name,
                     note=self.source.note, description=self.source.description)
        with self.lock:
            if board["restarts"] > self.board.get("restarts", 0):
                self.event("warning", "esp32", "ESP32 · redémarrage possible",
                           "La durée de fonctionnement annoncée a diminué.")
            if board["frames"] and not self.board.get("frames"):
                self.event("ok", "esp32", "ESP32 · premier message reçu", board["source"])
            self.board = board
            self.update_issues(issues, "board/")

    def state(self):
        with self.lock:
            result = super().state()
            result["config"]["project"] = ""
            result["board"] = self.board
            return result

    def close(self):
        super().close()
        self.source.close()
