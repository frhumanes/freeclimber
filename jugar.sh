#!/bin/sh
# Lanza FreeClimber. La primera vez prepara el entorno en .venv.
# Los argumentos pasan al juego: ./jugar.sh --window
set -e
cd "$(dirname "$(readlink -f "$0")")"

python=.venv/bin/python
if ! "$python" -c "import pygame._sdl2" >/dev/null 2>&1; then
    echo "Preparando el juego (solo la primera vez)..."
    python3 -m venv .venv
    "$python" -m pip install --quiet -e .
fi
exec "$python" -m freeclimber "$@"
