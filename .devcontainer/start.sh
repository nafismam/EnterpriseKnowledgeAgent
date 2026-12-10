#!/usr/bin/env bash
set -euo pipefail

log_dir="${XDG_CACHE_HOME:-$HOME/.cache}/polimi-chat"
mkdir -p "$log_dir"

if ! curl -fsS http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
    # Keep Ollama private to the container and forward only the chat port.
    OLLAMA_HOST=127.0.0.1:11434 OLLAMA_NO_CLOUD=1 nohup ollama serve >"$log_dir/ollama.log" 2>&1 &
    for attempt in $(seq 1 30); do
        if curl -fsS http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
            break
        fi
        sleep 1
    done
    curl -fsS http://127.0.0.1:11434/api/tags >/dev/null
fi

if ! ollama show qwen3:8b >/dev/null 2>&1; then
    ollama pull qwen3:8b
fi

if ! curl -fsS http://127.0.0.1:8501/_stcore/health >/dev/null 2>&1; then
    nohup python -m streamlit run app.py --server.address 0.0.0.0 --server.port 8501 \
        --server.headless true --browser.gatherUsageStats false --theme.base light >"$log_dir/streamlit.log" 2>&1 &
fi
