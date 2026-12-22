"""Construit l'exécutable autonome avec la bibliothèque standard."""
import argparse
import zipapp
from pathlib import Path

root = Path(__file__).resolve().parent


def include(path):
    if any(p == "__pycache__" or p.startswith(".") for p in path.parts):
        return False
    return (path == Path("__main__.py") or path.parts[0] == "vigie") and path.suffix not in (".pyc",".pyo")


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("destination", nargs="?", type=Path, default=root/"Vigie.pyz")
    args=parser.parse_args()
    if args.destination.exists():
        parser.error("Le fichier de destination existe déjà.")
    zipapp.create_archive(root, target=args.destination, filter=include, compressed=True,
                          interpreter="/usr/bin/env python3")
    print(args.destination)
