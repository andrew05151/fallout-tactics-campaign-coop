#!/bin/sh
set -eu
alpha02_here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
alpha02_app=$(CDPATH= cd -- "$alpha02_here/../.." && pwd)
: "${WINEPREFIX:?Set the existing game WINEPREFIX before first launch}"
: "${DISPLAY:?A local game DISPLAY is required}"
exec python3 "$alpha02_here/alpha02_launch.py" --app "$alpha02_app" --role guest --debug --prefix "$WINEPREFIX" --display "$DISPLAY"
