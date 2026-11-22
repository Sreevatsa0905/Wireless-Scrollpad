#!/usr/bin/env bash
set -e

# Change to script directory
cd "$(dirname "$0")"

echo "========================================================"
echo "              ScrollPad Server Launcher                 "
echo "========================================================"
echo ""

# Check/create virtual environment
if [ ! -d ".venv" ]; then
    echo "[*] Creating virtual environment (.venv)..."
    python3 -m venv .venv
    .venv/bin/pip install --upgrade pip
    .venv/bin/pip install -r requirements.txt
fi

# Run server
echo "[*] Starting ScrollPad server..."
.venv/bin/python server.py
