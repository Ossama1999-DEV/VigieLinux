"""Validation stricte des profils locaux. Aucune commande ne vient du navigateur."""
import json
import math
import re
from pathlib import Path

DEFAULT = dict(name="Système Linux", sample_s=3, test_every_s=300, timeout_s=60,
               process="", log_file="", disk="/", cpu=90, ram=88, disk_pct=90,
               rss_mb=0, project="", command=[], sandbox="copy", tune=None, code=None)
EXCLUDED = {".git", ".svn", ".hg", ".cache", "__pycache__", "build", "dist",
            ".venv", "venv", "node_modules", ".ssh", ".aws", ".gnupg", ".netrc",
            ".npmrc", ".pypirc", ".vigie.json", ".idea", ".vscode", ".tox", ".gradle"}


def excluded(name):
    return (name in EXCLUDED or name.startswith((".env", "cmake-build-"))
            or name.lower().endswith((".key", ".pem", ".p12", ".pfx", ".pyc")))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def number(n, lo, hi):
    return type(n) in (float, int) and lo <= n <= hi and math.isfinite(n)


def validate(raw, base):
    require(isinstance(raw, dict), "Profil JSON attendu.")
    require(raw.keys() <= DEFAULT.keys(), "Options inconnues : " + ", ".join(raw.keys()-DEFAULT.keys()))
    c = {**DEFAULT, **raw}
    for key in ("name", "project", "process", "log_file", "disk"):
        require(isinstance(c[key], str) and "\x00" not in c[key], f"{key} doit être une chaîne.")
    require(0 < len(c["name"]) <= 90, "Nom vide ou trop long.")
    for key, lo, hi in (("sample_s", 1, 120), ("test_every_s", 10, 86400),
                        ("timeout_s", 1, 3600), ("cpu", 1, 100), ("ram", 1, 100),
                        ("disk_pct", 1, 100), ("rss_mb", 0, 10**9)):
        require(type(c[key]) is int and lo <= c[key] <= hi, f"{key} hors limites [{lo}, {hi}].")
    require(c["process"] or not c["rss_mb"], "Préciser process pour surveiller la mémoire RSS.")
    require(c["sandbox"] in ("copy", "bubblewrap"), "sandbox doit valoir copy ou bubblewrap.")
    cmd = c["command"]
    require(isinstance(cmd, list) and all(isinstance(s, str) and "\x00" not in s for s in cmd)
            and (not cmd or cmd[0]), "command doit être un tableau d’arguments.")
    require(not cmd or c["project"], "Préciser project pour exécuter des tests.")
    for k in ("project", "log_file", "disk"):
        if c[k]:
            c[k] = str((base / Path(c[k]).expanduser()).resolve())
    require(c["disk"] and Path(c["disk"]).exists(), "Point de mesure du disque introuvable.")
    if c["project"]:
        p = Path(c["project"])
        require(p.is_dir() and p not in (Path.home(), Path("/")), "Choisir un dossier de projet dédié.")
    require(c["tune"] is None or c["code"] is None, "Activer tune ou code, un seul par profil.")
    for key in ("tune", "code"):
        a = c[key]
        if a is None:
            continue
        required = {"file", "key", "values"} if key == "tune" else {"file", "model"}
        require(cmd and isinstance(a, dict) and required <= a.keys() <= required | {"max_trials"},
                f"Bloc {key} ou commande incomplets.")
        require(isinstance(a["file"], str) and re.fullmatch(r"[a-zA-Z0-9_+./-]{1,250}", a["file"])
                and all(part not in ("", ".", "..") and not excluded(part) for part in a["file"].split("/")),
                "Fichier cible invalide ou exclu.")
        a = c[key] = dict(a)
        a.setdefault("max_trials", 6 if key == "tune" else 2)
        require(type(a["max_trials"]) is int and 1 <= a["max_trials"] <= (16 if key == "tune" else 3),
                "Nombre d’essais hors limites.")
        if key == "tune":
            require(a["file"].endswith(".json") and isinstance(a["key"], str) and a["key"],
                    "Réglage limité à une clé JSON de premier niveau.")
            v = a["values"]
            require(isinstance(v, list) and 2 <= len(v) <= 64
                    and all(number(x, -10**12, 10**12) for x in v) and len(set(v)) == len(v),
                    "values doit contenir 2 à 64 nombres finis distincts.")
        else:
            require(c["sandbox"] == "bubblewrap", "Le mode code nécessite sandbox = bubblewrap.")
            require(Path(a["file"]).suffix in {".c", ".cpp", ".cc", ".cxx", ".h", ".hpp",
                                               ".py", ".cs", ".rs", ".go", ".java", ".ts", ".js"},
                    "Extension de code non autorisée.")
            require(isinstance(a["model"], str) and re.fullmatch(r"[a-zA-Z0-9_./:-]{1,110}", a["model"])
                    and "cloud" not in a["model"].lower(), "Utiliser un modèle Ollama local.")
    return c


def load(path):
    if path:
        p = Path(path).expanduser().resolve()
        return validate(json.loads(p.read_text(encoding="utf-8")), p.parent)
    return validate({}, Path.cwd())


def init(root, command):
    p = Path(root).expanduser().resolve()
    data = {**DEFAULT, "name": p.name, "project": ".", "command": command or ["make", "test"]}
    validate(data, p)
    dest = p / ".vigie.json"
    with dest.open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return dest
