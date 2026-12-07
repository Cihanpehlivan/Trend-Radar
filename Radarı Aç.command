#!/bin/bash
# Çift tıkla: Trend Radarı web ekranını açar. Kapatmak için bu Terminal penceresini kapat.
cd "$(dirname "$0")/web" || exit 1
[ -d node_modules ] || npm install
(sleep 2; open http://localhost:5173) &
npx vite --port 5173
