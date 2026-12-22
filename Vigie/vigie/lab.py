"""Orchestration des essais, décision et contre-épreuve."""
import difflib
import json
import re
import secrets
import tempfile
from pathlib import Path

from . import models
from .config import number, require
from .project import run_test, snapshot, target


def tune_source(original, opt):
    """Changer le seul jeton numérique visé, sans reformater le reste du JSON."""
    def unique(pairs):
        require(len(dict(pairs)) == len(pairs), "Clé JSON dupliquée.")
        return dict(pairs)
    obj = json.loads(original, object_pairs_hook=unique)
    k = opt["key"]
    require(isinstance(obj, dict) and k in obj and number(obj[k], -10**12, 10**12),
            "Clé de réglage non numérique ou introuvable.")
    pattern = r'("'+re.escape(k)+r'"\s*:\s*)(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)(?=\s*[,}])'
    found = list(re.finditer(pattern, original))
    require(len(found) == 1, "Clé JSON ambiguë ou encodée différemment.")
    def change(value):
        i, j = found[0].span(2)
        text = original[:i]+json.dumps(value)+original[j:]
        require(json.loads(text) == {**obj, k:value}, "Écart JSON inattendu.")
        return text
    return obj[k], change


def better(candidate, ref):
    if not candidate["ok"]:
        return False
    if not ref["ok"]:
        return True
    if candidate["score"] is None or ref["score"] is None:
        return False
    return candidate["score"] < ref["score"] - max(1e-10, abs(ref["score"])*.01)


def cycle(cfg, cancel, progress, skip_digest=None, runner=None, last_ok=None):
    """Toutes les tentatives repartent de la même version. Pas d'écriture du projet."""
    runner = runner or run_test
    steps = []
    opt = cfg["tune"] or cfg["code"]
    with tempfile.TemporaryDirectory(prefix="vigie-lab-") as root:
        base = Path(root)/"source"
        require(not Path(root).is_relative_to(Path(cfg["project"])),
                "Le dossier temporaire doit être en dehors du projet.")
        progress("Copie du projet", steps)
        digest = snapshot(cfg, base)
        original = None
        value = None
        if opt:
            target(cfg)
            original = (base/opt["file"]).read_bytes().decode("utf-8")
            if cfg["tune"]:
                value, change = tune_source(original, opt)
            else:
                require(len(original) <= 14000, "Mode code limité à 14 000 caractères.")
        def trial(label, text=None, val=None):
            progress(label, list(steps))
            r = runner(cfg, base, text, cancel)
            r.update(label=label, value=val)
            steps.append(r)
            progress(label, list(steps))
            return r
        first = trial("Référence", None, value)
        def finish(note, patch=None):
            return dict(steps=steps, ok=first["ok"], note=note, digest=digest), patch
        if not opt or first["reason"]:
            return finish(first["reason"] or ("Tests réussis" if first["ok"] else "Tests en échec"))
        if digest == skip_digest and (last_ok is None or last_ok == first["ok"]):
            return finish("Même version du projet. Nouvelle recherche possible avec un cycle manuel.")
        best, text, comment, new_val = first, None, "", None
        if cfg["tune"]:
            if first["ok"] and first["score"] is None:
                return finish("Tests réussis. Ajouter VIGIE_SCORE pour mesurer une amélioration.")
            obs = [(value, first)]
            for i in range(opt["max_trials"]):
                v = models.choose(opt["values"], obs)
                if v is None:
                    break
                proposal = change(v)
                r = trial(f"Essai {i+1}", proposal, v)
                obs.append((v, r))
                if better(r, first) and (best is first or (
                        r["score"] is not None and (best["score"] is None or r["score"] < best["score"]))):
                    best, text, new_val = r, proposal, v
                    if r["score"] is None:
                        break
                if r["reason"]:
                    break
            comment = f"{opt['key']} passe de {value} à {new_val}."
        elif not first["ok"]:
            prev = None
            for i in range(opt["max_trials"]):
                progress("Analyse par Ollama", list(steps))
                if cancel.is_set():
                    raise InterruptedError("Cycle interrompu.")
                try:
                    candidate, diagnosis = models.ask_model(opt["model"], opt["file"], original,
                                                            first["output"], prev)
                except ValueError as exc:
                    return finish(str(exc))
                r = trial(f"Correctif {i+1}", candidate)
                if r["ok"]:
                    text, comment, best = candidate, diagnosis, r
                    break
                prev = {"diff":"".join(difflib.unified_diff(original.splitlines(True),
                        candidate.splitlines(True)))[-3500:], "error":r["output"][-1600:]}
        else:
            return finish("Tests réussis. Aucune correction de code nécessaire.")
        if text is None:
            return finish("Aucune amélioration confirmée." if first["ok"] else "Aucun essai concluant.")
        again = trial("Confirmation", text, new_val)
        if not better(again, first):
            return finish("Résultat non reproductible. Modification rejetée.")
        if snapshot(cfg) != digest:
            return finish("Projet modifié pendant le cycle. Relancer les tests.")
        path = opt["file"]
        diff = "\n".join(difflib.unified_diff(original.splitlines(), text.splitlines(),
                 "a/"+path, "b/"+path, lineterm=""))
        require(diff, "La modification ne produit aucun écart visible.")
        patch = dict(id=secrets.token_hex(12), file=path, digest=digest, before=original, after=text,
                     diff=diff, note=comment, previous=value, proposed=new_val, score=again["score"],
                     base_score=first["score"], was_ok=first["ok"])
        return finish("Proposition confirmée par deux exécutions. Validation humaine nécessaire.", patch)
