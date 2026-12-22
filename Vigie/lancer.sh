#!/bin/sh
set -eu
dossier=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
if [ "$#" -eq 0 ]; then
    set -- demo
fi
exec python3 "$dossier" "$@"
