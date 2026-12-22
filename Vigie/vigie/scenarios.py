"""Scénarios reproductibles. Chaque cycle simulé dure 30 secondes."""
import json
import time

from .esp32 import PREFIX, Watchdog

CASES = {
    "normal": "Un message valide par seconde, sans incident.",
    "coupure": "Silence de 8 à 18 s, puis reprise automatique.",
    "blocage": "Répétition de la dernière trame de 8 à 18 s. Le compteur ne progresse plus.",
    "redemarrage": "La durée de fonctionnement repart de zéro à 8 s.",
    "memoire": "Mémoire libre simulée à 8 Kio de 8 à 18 s, puis retour au niveau initial.",
    "invalide": "Trames incomplètes de 8 à 18 s, puis reprise du protocole.",
}


class Simulation:
    simulated = True

    def __init__(self, case):
        self.name = case
        self.description = CASES[case]
        self.start = time.monotonic()
        self.note = ""

    def lines(self, now):
        # Une soustraction flottante peut donner 17,99999999999994 à t = 18 s.
        t = int(round(now - self.start, 6))
        phase = t % 30
        fault = 8 <= phase < 18
        self.note = f"Simulation · {self.name} · t = {phase} s · cycle de 30 s"
        if self.name == "coupure" and fault:
            return []
        if self.name == "invalide" and fault:
            return [PREFIX + b'{"seq":']
        if self.name == "blocage" and fault:
            t -= phase - 7
        if self.name == "redemarrage" and t >= 8:
            t = (t - 8) % 30
        heap = 8192 if self.name == "memoire" and fault else 204800 - (t % 9) * 256
        frame = dict(seq=t, uptime_ms=t*1000, heap=heap, reset=1)
        return [PREFIX + json.dumps(frame).encode()]

    def close(self):
        pass


def check():
    """Exécute le même décodeur avec une horloge contrôlée et vérifie tous les instants."""
    failures = 0
    for name in CASES:
        sim = Simulation(name)
        link = Watchdog(0, 32)
        errors = []
        for t in range(30):
            data, issues = link.tick(sim.lines(sim.start + t), t)
            expected = set()
            if name in ("coupure", "blocage", "invalide") and 12 <= t < 18:
                expected.add("offline")
            if name == "memoire" and 10 <= t < 18:
                expected.add("heap")
            if name == "invalide" and 10 <= t < 18:
                expected.add("invalid")
            affected = min(10, max(0, t - 7))
            missing = affected if name in ("coupure", "blocage", "invalide") else 0
            counts = dict(frames=t + 1 - missing,
                          duplicates=affected if name == "blocage" else 0,
                          invalid=affected if name == "invalide" else 0,
                          restarts=int(name == "redemarrage" and t >= 8))
            if set(issues) != expected or any(data[k] != n for k, n in counts.items()):
                errors.append(t)
        if errors:
            failures += 1
            print(f"ÉCHEC  {name} · écarts aux secondes {errors}")
        else:
            print(f"OK     {name} · {CASES[name]}")
    return int(bool(failures))
