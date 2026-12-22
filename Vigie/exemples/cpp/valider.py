import json
from pathlib import Path
import subprocess

cfg = json.loads(Path("acquisition.json").read_text())
raise SystemExit(subprocess.run(["./acquisition", str(cfg["capacite"])]).returncode)
