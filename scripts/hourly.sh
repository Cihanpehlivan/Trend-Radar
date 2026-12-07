#!/bin/bash
# Toplama + analiz + konu motoru. İki yerden çalışır:
#   - launchd, saatte bir (scripts/com.trendradari.collector.plist)
#   - web ekranındaki "Şimdi tara" düğmesi (SCAN_TRIGGER=manual)
# Aynı anda iki tarama çalışmasın diye data/scan.lock kilidi kullanılır.
# Sonuç data/last-scan.json'a yazılır (web ekranı buradan okur).
cd "$(dirname "$0")/.." || exit 1
mkdir -p data/logs
LOCK=data/scan.lock
TRIGGER="${SCAN_TRIGGER:-hourly}"

# Kilit: mkdir atomiktir. Kilidi tutan süreç ölmüşse (ör. Mac kapandı) kilit bayattır, kaldır.
if ! mkdir "$LOCK" 2>/dev/null; then
  pid=$(cat "$LOCK/pid" 2>/dev/null)
  if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
    echo "=== $(date '+%Y-%m-%d %H:%M:%S') [$TRIGGER] atlandı: başka bir tarama sürüyor (pid $pid) ===" >> data/logs/hourly.log
    exit 0
  fi
  rm -rf "$LOCK"
  mkdir "$LOCK" || exit 1
fi
echo $$ > "$LOCK/pid"
echo "$TRIGGER" > "$LOCK/trigger"
date -u '+%Y-%m-%dT%H:%M:%S+00:00' > "$LOCK/started_at"
trap 'rm -rf "$LOCK"' EXIT

# Python: Mac/Linux'ta .venv/bin, Windows'ta (Git Bash) .venv/Scripts
export PYTHONUTF8=1   # Windows konsolunda Türkçe karakter
PY=.venv/bin/python
[ -x "$PY" ] || PY=.venv/Scripts/python.exe

TMP=$(mktemp)
step() { "$@" > "$TMP" 2>&1; local rc=$?; head -14 "$TMP"; return $rc; }

{
  echo "=== $(date '+%Y-%m-%d %H:%M:%S') [$TRIGGER] ==="
  step "$PY" -m collector collect && step "$PY" -m collector analyze && step "$PY" -m collector topics
  # Türkçe boşluk kontrolü: hata verse de tarama başarılı sayılır (kota/ağ sorunu radarı durdurmasın)
  [ $? -eq 0 ] && { step "$PY" -m collector turkce || echo "  ! Türkçe kontrol başarısız"
                    # İçgörü katmanı: biri hata verse de diğerleri ve tarama sürer
                    step "$PY" -m collector yorumlar || echo "  ! Yorum soruları başarısız"
                    step "$PY" -m collector arama || echo "  ! Arama önerileri başarısız"
                    step "$PY" -m collector kapak || echo "  ! Kapak ölçümü başarısız"
                    step "$PY" -m collector icgoru || echo "  ! İçgörü başarısız"
                    step "$PY" -m collector notify || echo "  ! Bildirim başarısız"; true; }
} >> data/logs/hourly.log 2>&1
rc=$?
rm -f "$TMP"

ok=$([ $rc -eq 0 ] && echo true || echo false)
printf '{"finished_at": "%s", "trigger": "%s", "ok": %s}\n' "$(date -u '+%Y-%m-%dT%H:%M:%S+00:00')" "$TRIGGER" "$ok" > data/last-scan.json.tmp
mv data/last-scan.json.tmp data/last-scan.json
exit $rc
