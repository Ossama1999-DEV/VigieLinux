"""Mesures Linux en lecture seule et détection de dérives en ligne."""
import math
import os
import re
import shutil
import stat
import time
from collections import deque
from pathlib import Path
from statistics import median, mean

WARM = 20
ERRORS = re.compile(rb"\b(error|fatal|panic|segfault|exception|oom|critical|failed|erreur)\b", re.I)


def cpu_counters():
    with open("/proc/stat", "r", encoding="ascii") as f:
        ticks = list(map(int, f.readline().split()[1:9]))
    return sum(ticks), sum(ticks[3:5])


def cpu_usage(old, new):
    total = new[0] - old[0]
    if total <= 0:
        return 0.
    return max(0., min(100., 100 * (1 - (new[1] - old[1]) / total)))


def processes(name):
    """Nombre de processus actifs portant ce comm exact, RSS totale et threads."""
    if not name:
        return None, None, None
    count = rss = threads = 0
    for entry in os.scandir("/proc"):
        if not entry.name.isdecimal():
            continue
        try:
            d = Path(entry.path)
            if (d/"comm").read_text(errors="replace").rstrip("\n") != name:
                continue
            fields = dict(line.split(":", 1) for line in (d/"status").read_text().splitlines() if ":" in line)
            if fields["State"].strip()[0] in "ZX":
                continue
            rss += int(fields.get("VmRSS", "0").split()[0])
            threads += int(fields.get("Threads", "0"))
            count += 1
        except (OSError, KeyError, ValueError, UnicodeError):
            continue
    return count, round(rss / 1024, 2), threads


class Tail:
    """Ne mémorise que les décomptes. Démarre en fin du journal existant."""
    def __init__(self, path):
        self.path, self.identity, self.offset, self.rest = path, None, 0, b""
        if path:
            try:
                st = os.stat(path)
                self.identity, self.offset = (st.st_dev, st.st_ino), st.st_size
            except OSError:
                pass

    def read(self):
        if not self.path:
            return 0, ""
        try:
            fd = os.open(self.path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
            with os.fdopen(fd, "rb") as f:
                s = os.fstat(fd)
                if not stat.S_ISREG(s.st_mode):
                    return 0, "Le journal doit être un fichier ordinaire."
                uid = (s.st_dev, s.st_ino)
                if uid != self.identity or s.st_size < self.offset:
                    self.identity, self.offset, self.rest = uid, 0, b""
                limited = s.st_size - self.offset > 262144
                f.seek(max(s.st_size - 262144, self.offset))
                block = (b"" if limited else self.rest) + f.read(262144)
                self.offset = f.tell()
                lines = block.split(b"\n")
                self.rest = lines.pop()[-4096:]
                return sum(bool(ERRORS.search(line)) for line in lines), (
                    "Débit élevé, lecture limitée aux 256 derniers Kio." if limited else "")
        except OSError:
            return 0, "Journal introuvable ou inaccessible."


class Sampler:
    def __init__(self, cfg):
        self.cfg, self.last = cfg, cpu_counters()
        self.tail = Tail(cfg["log_file"])

    def read(self):
        ticks = cpu_counters()
        cpu, self.last = cpu_usage(self.last, ticks), ticks
        info = {l.split(":")[0]: int(l.split()[1]) for l in Path("/proc/meminfo").read_text().splitlines()}
        ram_mb = info["MemTotal"] / 1024
        avail = info["MemAvailable"] / 1024
        du = shutil.disk_usage(self.cfg["disk"])
        cnt, rss, thr = processes(self.cfg["process"])
        errors, note = self.tail.read()
        return dict(t=round(time.time(), 3), cpu=round(cpu, 3), ram=round((1-avail/ram_mb)*100, 4),
                    disk=round(du.used/du.total*100, 5), ram_mb=round(ram_mb, 2),
                    free_mb=round(avail, 2), disk_gb=round(du.total/2**30, 2),
                    free_gb=round(du.free/2**30, 2), processes=cnt, rss=rss, threads=thr,
                    errors=errors, log_note=note, load=round(os.getloadavg()[0], 2))


def forecast(rows, key, limit):
    """Projection courte, seulement pour une tendance positive assez régulière."""
    if len(rows) < 12 or rows[-1][key] >= limit:
        return None
    x = [r["t"]-rows[0]["t"] for r in rows]
    if x[-1] < 30:
        return None
    y = [r[key] for r in rows]
    mx, my = mean(x), mean(y)
    xx, yy = sum((a-mx)**2 for a in x), sum((b-my)**2 for b in y)
    xy = sum((a-mx)*(b-my) for a, b in zip(x, y))
    if not xx or not yy or xy <= 0 or xy*xy/(xx*yy) < .85:
        return None
    slope = xy/xx
    if slope*x[-1] < {"disk": .02, "ram": .4, "rss": 2}[key]:
        return None
    eta = (limit-y[-1])/slope
    if not (0 < eta <= 3600):
        return None
    return dict(metric=key, limit=limit, minutes=max(1, round(eta/60)),
                rate=round(slope*60, 4), r2=round(xy*xy/(xx*yy), 3))


def distance(point, training):
    # Moyenne des distances aux cinq voisins les plus proches.
    return mean(sorted(math.dist(point, prev) for prev in training)[:5])


class Detector:
    def __init__(self, cfg):
        self.cfg = cfg
        self.rows = deque(maxlen=120)
        self.training, self.scores = deque(maxlen=240), deque(maxlen=120)
        self.last_log = -1e20
        self.deviation = 0

    def inspect(self, row):
        cfg = self.cfg
        if self.rows and not 0 < row["t"] - self.rows[-1]["t"] <= 3*cfg["sample_s"]+3:
            self.__init__(cfg)
        issues, projections = {}, []
        labels = {"cpu":"Processeur", "ram":"Mémoire", "disk":"Disque", "rss":"Mémoire du processus"}
        for k, limit in (("cpu", cfg["cpu"]), ("ram", cfg["ram"]), ("disk", cfg["disk_pct"]),
                         ("rss", cfg["rss_mb"])):
            if not limit or row.get(k) is None:
                continue
            unit = "Mio" if k == "rss" else "%"
            if row[k] >= limit and self.rows and self.rows[-1][k] >= limit:
                issues[k] = ("critical", f"{labels[k]} au-dessus du seuil de {limit} {unit}")
            elif k != "cpu":
                pred = forecast(list(self.rows)[-59:]+[row], k, limit)
                if pred:
                    projections.append(pred)
                    issues["trend_"+k] = ("warning", f"{labels[k]} : seuil de {limit} {unit} dans environ "
                                                    f"{pred['minutes']} min si la tendance continue")
        if row.get("processes") == 0:
            issues["down"] = ("critical", f"Processus {cfg['process']} introuvable")
        if row.get("log_note"):
            issues["log"] = ("warning", row["log_note"])
        if row.get("errors"):
            self.last_log = row["t"]
        if row["t"] - self.last_log < 30:
            issues["errors"] = ("warning", "Erreurs récentes dans le journal surveillé")
        # Échelles minimales pour ne pas sur-réagir à quelques dixièmes de point.
        feat = (row["cpu"]/12, row["ram"]/2, row["disk"]/.5, (row.get("rss") or 0)/
                max(16, .08*cfg["rss_mb"]))
        ready = len(self.training) >= WARM
        score = distance(feat, self.training) if self.training else 0
        center = median(self.scores) if self.scores else 0
        mad = median(abs(s-center) for s in self.scores) if self.scores else 0
        cutoff = max(2.5, center+6*1.4826*mad)
        self.deviation = self.deviation + 1 if ready and score > cutoff else 0
        if self.deviation >= 2:
            issues["knn"] = ("warning", "Profil de ressources inhabituel sur plusieurs mesures")
        self.training.append(feat)
        self.scores.append(score)
        row.update(distance=round(score, 3), cutoff=round(cutoff, 3), ready=ready,
                   warmup=max(0, WARM+1-len(self.training)))
        self.rows.append(row)
        return issues, projections
