"""Masaüstü bildirimi: radar yeni bir Sinyal ya da Yükselen konu bulunca haber verir.

Saatlik taramada `topics` ve `turkce`'den sonra çalışır (scripts/hourly.sh).
- Bir konu bir aşamaya (sinyal / yukselen) İLK girdiğinde bir kez bildirilir. Aynı konu Sinyal'den
  Yükselen'e geçerse yeniden bildirilir (dalga büyüyor). Gidip gelirse tekrar etmez.
  Kayıt: notified tablosu (storage.py).
- Aynı turda birden fazla yeni konu varsa tek bildirimde toplanır.
- Mac: osascript (display notification). Windows: PowerShell ile yerleşik Windows bildirimi.
  Başka sistemde ya da gösterilemezse yalnızca ekrana yazar; tarama hiçbir durumda bu yüzden durmaz.
- Kapatmak için: TREND_RADAR_NOTIFY=0 ortam değişkeni.
"""
import base64
import json
import os
import platform
import subprocess
from xml.sax.saxutils import escape

from . import config
from .storage import Storage, now_iso

STAGES = {"sinyal": "Sinyal", "yukselen": "Yükselen"}
TR_SHORT = {"yok": "Türkçe'de yok", "az": "Türkçe'de az", "var": "Türkçe'de var"}
TITLE = "Trend Radarı"
MAX_LINES = 4


def _line(t: dict) -> str:
    parts = [f"{STAGES[t['stage']]}: {t['name']}", f"{t['channels_72h']} kanal/3 gün"]
    if t.get("tr"):
        parts.append(TR_SHORT.get(t["tr"]["status"], ""))
    return " · ".join(p for p in parts if p)


def _show_mac(title: str, body: str) -> bool:
    script = f"display notification {json.dumps(body)} with title {json.dumps(title)} sound name \"Glass\""
    return subprocess.run(["osascript", "-e", script], capture_output=True, timeout=15).returncode == 0


def _show_windows(title: str, body: str) -> bool:
    # ToastGeneric en fazla 3 metin satırı alır: başlık + tüm konular tek metinde (satır satır)
    lines = f"<text>{escape(title)}</text><text>{escape(body)}</text>"
    xml = f"<toast><visual><binding template='ToastGeneric'>{lines}</binding></visual></toast>"
    ps = (
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null;"
        "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null;"
        "$x = New-Object Windows.Data.Xml.Dom.XmlDocument;"
        f"$x.LoadXml('{xml.replace(chr(39), chr(39) * 2)}');"
        "$app = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe';"
        "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app).Show("
        "[Windows.UI.Notifications.ToastNotification]::new($x))"
    )
    enc = base64.b64encode(ps.encode("utf-16-le")).decode()
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", enc], capture_output=True, timeout=30)
    return r.returncode == 0


def show(title: str, body: str) -> bool:
    try:
        system = platform.system()
        if system == "Darwin":
            return _show_mac(title, body)
        if system == "Windows":
            return _show_windows(title, body)
    except (OSError, subprocess.SubprocessError):
        return False
    return False


def notify(verbose: bool = True):
    path = config.WEB_DATA_DIR / "topics.json"
    if not path.exists():
        return
    topics = json.loads(path.read_text(encoding="utf-8")).get("items", [])
    db = Storage()
    seen = db.notified_keys()
    new = [t for t in topics if t["stage"] in STAGES and (t["id"], t["stage"]) not in seen]
    if not new:
        if verbose:
            print("Bildirim: yeni Sinyal/Yükselen yok.")
        return
    # Önce Yükselen, sonra Sinyal; aynı aşamada momentuma göre
    new.sort(key=lambda t: (t["stage"] != "yukselen", -(t.get("momentum_72h") or 0)))
    lines = [_line(t) for t in new[:MAX_LINES]]
    if len(new) > MAX_LINES:
        lines.append(f"+{len(new) - MAX_LINES} konu daha")
    head = f"{len(new)} yeni konu" if len(new) > 1 else "Yeni konu"
    body = "\n".join(lines)
    enabled = os.environ.get("TREND_RADAR_NOTIFY", "1") != "0"
    shown = show(f"{TITLE}: {head}", body) if enabled else False
    db.mark_notified([(t["id"], t["stage"]) for t in new], now_iso())
    if verbose:
        state = "gösterildi" if shown else ("kapalı (TREND_RADAR_NOTIFY=0)" if not enabled else "gösterilemedi, yalnız kayıt")
        print(f"Bildirim {state}: {head}\n  " + "\n  ".join(lines))
