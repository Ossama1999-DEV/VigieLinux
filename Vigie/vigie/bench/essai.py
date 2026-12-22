"""Banc déterministe. Une file reçoit des trames par rafales puis en traite 24 par tick."""
import json
from pathlib import Path

conf = json.loads(Path("capture.json").read_text())
capacity = conf["capacite"]
queue = drops = peak = 0
for arrivals in [8, 12, 28, 36, 16, 8, 32, 24, 4, 12, 28, 20, 12, 0] * 100:
    queue += arrivals
    drops += max(0, queue - capacity)
    queue = min(queue, capacity)
    peak = max(peak, queue)
    queue = max(0, queue-24)
print(f"Capacité {capacity} trames · Pic {peak} · Pertes {drops} · File finale {queue}")
print(f"VIGIE_SCORE={drops*1000 + capacity}")
raise SystemExit(1 if drops or queue else 0)
