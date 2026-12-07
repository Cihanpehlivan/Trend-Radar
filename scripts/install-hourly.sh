#!/bin/bash
# Saatlik toplama görevini (launchd) bu bilgisayara kurar ya da günceller.
# Kullanım: bash scripts/install-hourly.sh
# Not: proje Masaüstü/Belgeler/İndirilenler altında olmamalı (macOS arka plan erişimini engeller).
set -euo pipefail
cd "$(dirname "$0")/.."
PROJECT_DIR="$(pwd)"
LABEL=com.trendradari.collector
DEST="$HOME/Library/LaunchAgents/$LABEL.plist"

case "$PROJECT_DIR" in
  "$HOME/Desktop"*|"$HOME/Documents"*|"$HOME/Downloads"*)
    echo "Proje $PROJECT_DIR altında: macOS arka plan görevinin buraya erişimini engeller. Önce başka bir klasöre taşı (ör. ~/Projeler)." >&2
    exit 1 ;;
esac

mkdir -p "$HOME/Library/LaunchAgents"
# Yolda & veya | olursa sed bozulmasın diye kaçışla
ESCAPED=$(printf '%s' "$PROJECT_DIR" | sed 's/[&|\\]/\\&/g')
sed "s|__PROJECT_DIR__|$ESCAPED|g" scripts/$LABEL.plist > "$DEST"

launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$DEST"
echo "Kuruldu: $DEST (saatte bir çalışır, log: data/logs/hourly.log)"
