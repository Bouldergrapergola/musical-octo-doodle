#!/usr/bin/env bash
# Workspace setup hook: installs the ZEK toolchain (Blender, Python venv, glTF-Validator).
set -euo pipefail
python3 tools/setup_env.py
