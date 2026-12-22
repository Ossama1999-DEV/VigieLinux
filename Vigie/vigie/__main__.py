"""Point d'entrée de Vigie Linux."""
import argparse
import contextlib
import json
import os
import signal
import sys
import tempfile
import threading
import time
import webbrowser
from importlib.resources import files
from pathlib import Path

from . import VERSION, config
from .engine import Engine
from .web import report, server


def demo_config(dest):
    for name in ("capture.json", "essai.py", "profil.json"):
        (dest/name).write_bytes(files("vigie").joinpath("bench").joinpath(name).read_bytes())
    return config.load(dest/"profil.json")


def arguments(argv):
    a = argparse.ArgumentParser(prog="vigie", description="Vigie • agent Linux local")
    a.add_argument("--version", action="version", version=VERSION)
    sub = a.add_subparsers(dest="mode")
    for mode, help_text in (("watch", "surveiller la machine ou un projet"),
                            ("demo", "surveiller la machine et régler le banc d’essai temporaire")):
        p = sub.add_parser(mode, help=help_text)
        if mode == "watch":
            p.add_argument("-c", "--config", help="profil JSON local de confiance")
        p.add_argument("--port", type=int, default=0, help="port local (automatique par défaut)")
        p.add_argument("--no-browser", action="store_true", help="afficher uniquement le lien de session")
        p.add_argument("--headless", action="store_true", help="service sans interface, événements JSON sur stdout")
        p.add_argument("--once", action="store_true", help="un cycle, sortie JSON, puis arrêt")
        p.add_argument("--report", metavar="FICHIER.html", help="rapport autonome du cycle avec --once")
    from .scenarios import CASES
    lab = sub.add_parser("esp32", help="superviser une carte USB ou un scénario simulé")
    source = lab.add_mutually_exclusive_group(required=True)
    source.add_argument("--usb", metavar="PORT", help="port série de la carte, ex. /dev/ttyUSB0")
    source.add_argument("--scenario", choices=CASES, help="scénario à simuler sans carte")
    source.add_argument("--check", action="store_true", help="vérifier les six scénarios sans attendre")
    lab.add_argument("--heap-kib", type=int, default=32, help="seuil mémoire ESP32 en Kio, 0 désactive")
    lab.add_argument("--port", type=int, default=8765, help="port HTTP local")
    lab.add_argument("--headless", action="store_true", help="événements JSON sans serveur HTTP")
    lab.set_defaults(once=False, report=None, no_browser=True)
    init = sub.add_parser("init", help="créer un profil .vigie.json sans écraser un profil existant")
    init.add_argument("project", help="répertoire du projet")
    init.add_argument("command", nargs=argparse.REMAINDER, help="commande et arguments, par défaut make test")
    return a.parse_args(argv or ["watch"])


def main(argv=None):
    if not sys.platform.startswith("linux") or sys.version_info < (3,10):
        print("Vigie nécessite Linux et Python 3.10 ou plus récent.", file=sys.stderr)
        return 2
    os.umask(0o077)
    args = arguments(sys.argv[1:] if argv is None else argv)
    if args.mode == "init":
        print(config.init(args.project, args.command))
        return 0
    config.require(0 <= args.port <= 65535, "Port invalide.")
    config.require(not args.report or args.once, "--report nécessite --once.")
    with contextlib.ExitStack() as stack:
        config.require(not (args.once and args.headless), "Choisir --once ou --headless.")
        if args.mode == "esp32":
            from .esp32 import BoardEngine, USB
            from .scenarios import Simulation, check
            config.require(0 <= args.heap_kib <= 4194303, "Seuil mémoire invalide.")
            if args.check:
                return check()
            source = Simulation(args.scenario) if args.scenario else USB(args.usb)
            engine = BoardEngine(source, args.heap_kib, emit=args.headless)
        else:
            demo = args.mode == "demo"
            if demo:
                dest = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="vigie-demo-")))
                cfg = demo_config(dest)
            else:
                cfg = config.load(args.config)
            engine = Engine(cfg, demo=demo, emit=args.headless)
        cfg = engine.cfg
        stack.callback(engine.close)
        time.sleep(.25)
        engine.sample()
        if args.headless:
            signal.signal(signal.SIGTERM, lambda *_: engine.stop.set())
            engine.start()
            while not engine.stop.wait(2):
                pass
            return 0
        if args.once:
            time.sleep(.25)
            engine.sample()
            result = engine.execute() if cfg["command"] else {}
            data = engine.state()
            if args.report:
                with Path(args.report).open("x", encoding="utf-8") as out:
                    out.write(report(data))
            print(json.dumps(data, ensure_ascii=False, indent=2))
            if result.get("error") or not data["rows"]:
                return 2
            return int(bool(data["alerts"]))
        httpd, url = server(engine, args.port)
        stack.callback(httpd.server_close)
        engine.start()
        print("Vigie • "+cfg["name"]+"\nLien privé de la session : "+url+"\nArrêter avec Ctrl+C.", flush=True)
        if not args.no_browser and (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
            threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()
        def shutdown(*_):
            raise KeyboardInterrupt
        signal.signal(signal.SIGTERM, shutdown)
        try:
            httpd.serve_forever(poll_interval=.3)
        except KeyboardInterrupt:
            print("\nArrêt de Vigie.", flush=True)
        return 0


def cli():
    try:
        return main()
    except (OSError, ValueError, RuntimeError) as exc:
        print("Vigie • "+str(exc), file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(cli())
