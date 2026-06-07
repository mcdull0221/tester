#!/bin/bash
# Docker entrypoint — wait for dependencies, then exec the command.
set -e

echo "[entrypoint] 智能体自动化测试平台 starting..."

# Ensure data directories exist
mkdir -p /app/data/cases /app/data/screenshots /app/data/chroma_db /app/logs

# Wait for optional ChromaDB if configured
if [ -n "${CHROMA_HOST}" ]; then
    echo "[entrypoint] Waiting for ChromaDB at ${CHROMA_HOST}..."
    for i in $(seq 1 30); do
        if curl -s "http://${CHROMA_HOST}:8000/api/v1/heartbeat" > /dev/null 2>&1; then
            echo "[entrypoint] ChromaDB ready."
            break
        fi
        echo "[entrypoint]   attempt $i/30..."
        sleep 2
    done
fi

echo "[entrypoint] Running: $@"
exec "$@"
