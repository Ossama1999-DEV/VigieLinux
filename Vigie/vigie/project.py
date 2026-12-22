"""Instantanés de projet, tests à durée bornée et écriture sur approbation."""
import hashlib
import json
import math
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .config import excluded, require
from .models import clean

MAX_BYTES, MAX_FILES = 128*1024*1024, 8000


def snapshot(cfg, dest=None):
    """Refuse les liens, fichiers spéciaux et arbres trop grands."""
    root = Path(cfg["project"])
    h = hashlib.sha256()
    n = size = 0
    def fail(e):
        raise e
    for folder, dirs, names in os.walk(root, onerror=fail):
        base = Path(folder)
        dirs[:] = sorted(d for d in dirs if not excluded(d))
        if dest:
            (dest / base.relative_to(root)).mkdir(parents=True, exist_ok=True)
        for d in dirs:
            require(not (base/d).is_symlink(), f"Lien de dossier refusé : {d}")
        for name in sorted(names):
            src = base/name
            if excluded(name) or str(src) == cfg["log_file"]:
                continue
            rel = src.relative_to(root)
            n += 1
            info = src.lstat()
            require(stat.S_ISREG(info.st_mode), f"Lien ou fichier spécial refusé : {rel}")
            size += info.st_size
            require(n <= MAX_FILES and size <= MAX_BYTES, "Projet trop grand (128 Mio, 8 000 fichiers).")
            with os.fdopen(os.open(src, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
                data = f.read(info.st_size+1)
            require(len(data) == info.st_size, "Le projet a changé pendant la copie.")
            mode = info.st_mode & 0o777
            h.update(json.dumps([str(rel), mode, len(data)]).encode()+b"\x00")
            h.update(data)
            if dest:
                out = dest/rel
                out.write_bytes(data)
                out.chmod(mode | 0o600)
    return h.hexdigest()


def target(cfg):
    name = (cfg.get("tune") or cfg.get("code"))["file"]
    path = Path(cfg["project"])/name
    require(path.resolve(strict=True) == path and path.is_file()
            and path.stat().st_nlink == 1 and str(path) != cfg["log_file"],
            "Le fichier cible doit être ordinaire, sans lien et distinct du journal.")
    require(path.stat().st_size <= 65536, "Le fichier cible dépasse 64 Kio.")
    return path


def replace_checked(cfg, before, after):
    """Écrit dans le même dossier puis renomme. Ne suit pas les liens."""
    dst = target(cfg)
    st = dst.stat()
    require(st.st_uid == os.geteuid() and os.access(dst, os.W_OK) and not st.st_mode & 0o7000,
            "Cible non modifiable, propriétaire différent ou mode spécial.")
    require(dst.read_bytes() == before.encode(), "Le fichier a changé. Relancer les tests.")
    fd, temp = tempfile.mkstemp(prefix=".vigie-", dir=dst.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(after.encode())
            f.flush()
            os.fchmod(f.fileno(), st.st_mode & 0o777)
            os.fsync(f.fileno())
        require(target(cfg).stat().st_ino == st.st_ino and dst.read_bytes() == before.encode(),
                "Écriture interrompue, fichier modifié.")
        os.replace(temp, dst)
    finally:
        Path(temp).unlink(missing_ok=True)


LIMITER = """
import os, resource, sys
for kind, cap in [(resource.RLIMIT_CORE, 0), (resource.RLIMIT_FSIZE, 134217728),
                  (resource.RLIMIT_NOFILE, 512), (resource.RLIMIT_AS, 3221225472),
                  (resource.RLIMIT_CPU, int(sys.argv[1])+1)]:
    hard = resource.getrlimit(kind)[1]
    soft = min(cap, hard) if hard >= 0 else cap
    resource.setrlimit(kind, (soft, soft))
os.execvpe(sys.argv[2], sys.argv[2:], os.environ)
"""


def isolate(work, argv):
    exe = shutil.which("bwrap", path="/usr/bin:/bin")
    require(exe, "Bubblewrap absent, exécution isolée refusée.")
    opts = [exe, "--unshare-all", "--die-with-parent", "--new-session", "--cap-drop", "ALL",
            "--ro-bind", "/usr", "/usr", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
            "--dir", "/etc", "--bind", str(work), "/work", "--chdir", "/work",
            "--setenv", "HOME", "/tmp", "--setenv", "TMPDIR", "/tmp"]
    for path in ("/bin","/lib","/lib64","/sbin","/etc/ld.so.cache","/etc/alternatives"):
        p = Path(path)
        if p.is_symlink():
            opts.extend(["--symlink", os.readlink(p), path])
        elif p.exists():
            opts.extend(["--ro-bind", path, path])
    return opts + ["--"] + argv


def score_from(output):
    vals = re.findall(r"^VIGIE_SCORE\s*=\s*([-+.0-9eE]+)\s*$", output, re.M)
    if vals:
        try:
            x = float(vals[-1])
            if math.isfinite(x) and abs(x) <= 1e100:
                return x
        except ValueError:
            pass
    return None


def run_test(cfg, pristine, text, cancel):
    """Une nouvelle copie à chaque essai. Aucun shell implicite."""
    if cancel.is_set():
        raise InterruptedError("Cycle interrompu.")
    with tempfile.TemporaryDirectory(prefix="essai-", dir=pristine.parent) as tmp:
        work = Path(tmp)/"work"
        shutil.copytree(pristine, work)
        if text is not None:
            (work/(cfg["tune"] or cfg["code"])["file"]).write_bytes(text.encode())
        argv = cfg["command"]
        sandbox = cfg["sandbox"] == "bubblewrap"
        require(not cfg["code"] or sandbox, "Exécution de code généré sans isolation interdite.")
        if sandbox:
            argv = isolate(work, argv)
        env = dict(PATH="/usr/local/bin:/usr/bin:/bin", LANG="C.UTF-8", LC_ALL="C.UTF-8",
                   HOME=tmp, TMPDIR=tmp, PYTHONDONTWRITEBYTECODE="1")
        start = time.monotonic()
        limit = cfg["timeout_s"]
        reason = ""
        with tempfile.TemporaryFile(dir=tmp) as log:
            proc = subprocess.Popen([sys.executable, "-I", "-S", "-c", LIMITER, str(limit), *argv],
                stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env, cwd=work,
                start_new_session=True)
            try:
                while proc.poll() is None:
                    if cancel.wait(.04):
                        reason = "Annulé"
                        break
                    if time.monotonic()-start > limit:
                        reason = "Délai dépassé"
                        break
                    if os.fstat(log.fileno()).st_size > 4*1024*1024:
                        reason = "Sortie trop volumineuse"
                        break
            finally:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.wait()
            if os.fstat(log.fileno()).st_size > 4*1024*1024:
                reason = "Sortie trop volumineuse"
            log.seek(max(0, os.fstat(log.fileno()).st_size-8192))
            raw = log.read(8192).decode("utf-8", errors="replace")
        if cancel.is_set():
            raise InterruptedError("Cycle interrompu.")
        if sandbox and proc.returncode and "bwrap:" in raw:
            raise ValueError("Isolation indisponible, tests bloqués. "+clean(raw)[-350:])
        if "FileNotFoundError:" in raw and 'File "<string>"' in raw and 'execvpe' in raw:
            raise ValueError("Commande de test introuvable : "+cfg["command"][0])
        return dict(ok=proc.returncode==0 and not reason, rc=proc.returncode,
                    ms=round((time.monotonic()-start)*1000), score=score_from(raw),
                    output=clean(raw)[-2400:].strip(), reason=reason)
