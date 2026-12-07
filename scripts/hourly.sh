#!/bin/bash
# Saatlik toplama + analiz. launchd tarafından çalıştırılır (scripts/com.trendradari.collector.plist).
cd "$(dirname "$0")/.." || exit 1
mkdir -p data/logs
{
  echo "=== $(date '+%Y-%m-%d %H:%M:%S') ==="
  .venv/bin/python -m collector collect && .venv/bin/python -m collector analyze | head -8 && .venv/bin/python -m collector topics | head -12
} >> data/logs/hourly.log 2>&1
