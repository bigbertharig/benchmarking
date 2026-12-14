#!/bin/bash
set -eu
umask 077
cd "$(dirname "$0")"
export PYTHONPATH="$HOME/llm-gateway/src:$HOME/llm-gateway/tools"
exec "$HOME/llm-gateway/.venv/bin/python" -B terminal.py "$@"
