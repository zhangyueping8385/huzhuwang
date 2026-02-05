#!/usr/bin/env bash
set -euo pipefail

PYTHON_BIN="${PYTHON_BIN:-python3}"
APP_NAME="HuzhuAssistant"

echo "[1/4] install deps..."
"$PYTHON_BIN" -m pip install -U pip
"$PYTHON_BIN" -m pip install -r requirements_gui.txt

echo "[2/4] clean build dirs..."
rm -rf build dist

echo "[3/4] build .app ..."
"$PYTHON_BIN" -m PyInstaller \
  --noconfirm \
  --windowed \
  --name "$APP_NAME" \
  --add-data "config:config" \
  run_gui.py

echo "[4/4] done: dist/$APP_NAME.app"

