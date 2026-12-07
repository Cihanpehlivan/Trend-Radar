"""Analiz: kanal baseline'ı, outlier skoru, hız. Çıktı: web/public/data/*.json

Yöntem (v0, gerçek veriyle kalibre edilecek):
- g(saat): bir videonun nihai izlenmesinin o yaşa kadar ne kadarına ulaştığının kaba tahmini.
  Logaritmik eğri; 30 günde (720 saat) 1'e ulaşır. 24 saatte ~0.49, 7 günde ~0.78.
- Kanal baseline'ı: kanalın 3 günden eski son 30 videosunun "tahmini nihai izlenme"
  (izlenme / g(yaş)) medyanı. Shorts ve uzun videolar ayrı hesaplanır.
- Beklenen izlenme = baseline × g(yaş). Outlier = gerçek izlenme / beklenen.
- Sponsorlu videolar (YouTube "ücretli tanıtım" bayrağı) reklamla şişebilir: baseline'a
  girmez, sıralamada yer almaz, ayrı listede tutulur.
- Hız = son snapshot ile ~6 saat önceki snapshot arasındaki saatlik izlenme artışı.
"""
import json
import math
from collections import defaultdict
from datetime import datetime
from statistics import median

from . import config
from .storage import Storage, now_iso

FULL_AGE_H = 720
BASELINE_MIN_AGE_H = 72
BASELINE_SAMPLE = 30
MIN_BASELINE_VIDEOS = 5
FEED_MIN_AGE_H = 3
FEED_MIN_VIEWS = 1000


def g(age_h: float) -> float:
    return min(1.0, math.log1p(max(age_h, 0.5)) / math.log1p(FULL_AGE_H))


def _hours(a: str, b: str) -> float:
    return (datetime.fromisoformat(b.replace("Z", "+00:00")) - datetime.fromisoformat(a.replace("Z", "+00:00"))).total_seconds() / 3600


def tier(subs) -> str:
    if subs is None:
        return "bilinmiyor"
    return "buyuk" if subs >= 1_000_000 else "orta" if subs >= 100_000 else "kucuk"


HISTORY_POINTS = 72  # ön yüzdeki mini grafik için son ~3 günlük saatlik ölçüm


def _history(hist, published_at: str) -> list:
    """[[yayından bu yana saat, izlenme], ...] Birbirine 20 dakikadan yakın ölçümler tekilleştirilir."""
    out = []
    for s in hist:
        h = _hours(published_at, s["taken_at"])
        if out and h - out[-1][0] < 1 / 3:
            out[-1] = [round(h, 2), s["views"]]
        else:
            out.append([round(h, 2), s["views"]])
    return out[-HISTORY_POINTS:]


def _velocity(hist, target_h: float = 6.0):
    if len(hist) < 2:
        return None
    last = hist[-1]
    ref = None
    for s in reversed(hist[:-1]):
        ref = s
        if _hours(s["taken_at"], last["taken_at"]) >= target_h:
            break
    span = _hours(ref["taken_at"], last["taken_at"])
    if span < 0.75:
        return None
    return round((last["views"] - ref["views"]) / span, 1)


def score_videos(db: Storage):
    """Tüm videolar için yaş, beklenen izlenme ve outlier hesaplar.

    Döner: (videolar listesi [dict], baselines {(kanal, is_short): (medyan, örnek sayısı)})
    Baseline'ı olmayan kanal/formatlarda outlier None olur.
    """
    rows = [dict(r) for r in db.videos_with_latest_snapshot() if r["live_status"] not in ("live", "upcoming")]
    groups = defaultdict(list)
    for r in rows:
        r["age_h"] = _hours(r["published_at"], r["taken_at"])
        groups[(r["channel_id"], bool(r["is_short"]))].append(r)

    baselines = {}
    for key, vids in groups.items():
        mature = sorted((v for v in vids if v["age_h"] >= BASELINE_MIN_AGE_H and not v["sponsored"]), key=lambda v: v["published_at"], reverse=True)
        mature = mature[:BASELINE_SAMPLE]
        if len(mature) >= MIN_BASELINE_VIDEOS:
            baselines[key] = (median(v["views"] / g(v["age_h"]) for v in mature), len(mature))

    for r in rows:
        b = baselines.get((r["channel_id"], bool(r["is_short"])))
        r["expected"] = b[0] * g(r["age_h"]) if b else None
        r["outlier"] = round(r["views"] / r["expected"], 2) if b and r["expected"] else None
        r["baseline_videos"] = b[1] if b else 0
    return rows, baselines


def analyze(top: int = 25):
    db = Storage()
    rows, baselines = score_videos(db)

    feed = []
    for v in rows:
        if v["outlier"] is None:
            continue
        if v["age_h"] > config.TRACK_DAYS * 24 or v["age_h"] < FEED_MIN_AGE_H:
            continue
        if v["category"] in config.NON_CREATOR_CATEGORIES or v["views"] < FEED_MIN_VIEWS:
            continue
        hist = db.snapshot_history(v["id"])
        feed.append({
            "video_id": v["id"],
            "url": f"https://www.youtube.com/watch?v={v['id']}",
            "title": v["title"],
            "thumbnail": v["thumbnail"],
            "channel": v["channel_name"],
            "handle": v["handle"],
            "category": v["category"],
            "channel_tier": tier(v["subscribers"]),
            "subscribers": v["subscribers"],
            "is_short": bool(v["is_short"]),
            "published_at": v["published_at"],
            "age_hours": round(v["age_h"], 1),
            "views": v["views"],
            "expected_views": round(v["expected"]),
            "outlier": v["outlier"],
            "views_per_hour": _velocity(hist),
            "history": _history(hist, v["published_at"]),
            "baseline_videos": v["baseline_videos"],
            "sponsored": bool(v["sponsored"]),
        })
    sponsored = sorted((f for f in feed if f["sponsored"]), key=lambda x: x["outlier"] or 0, reverse=True)
    feed = sorted((f for f in feed if not f["sponsored"]), key=lambda x: x["outlier"] or 0, reverse=True)

    # 3) kanal özeti
    channels = []
    for c in db.active_channels():
        lb = baselines.get((c["id"], False))
        sb = baselines.get((c["id"], True))
        channels.append({
            "id": c["id"], "handle": c["handle"], "name": c["name"], "category": c["category"],
            "subscribers": c["subscribers"], "tier": tier(c["subscribers"]),
            "baseline_long": round(lb[0]) if lb else None,
            "baseline_short": round(sb[0]) if sb else None,
        })

    config.WEB_DATA_DIR.mkdir(parents=True, exist_ok=True)
    meta = {"generated_at": now_iso(), "method": "v0", "track_days": config.TRACK_DAYS}
    (config.WEB_DATA_DIR / "outliers.json").write_text(json.dumps({**meta, "items": feed, "sponsored": sponsored}, ensure_ascii=False, indent=1))
    (config.WEB_DATA_DIR / "channels.json").write_text(json.dumps({**meta, "items": channels}, ensure_ascii=False, indent=1))

    print(f"{len(feed)} video sıralandı ({len(sponsored)} sponsorlu video ayrıldı), {len(baselines)} kanal/format baseline'ı. İlk {top}:\n")
    print(f"{'Outlier':>7}  {'İzlenme':>9}  {'Yaş':>5}  {'Tür':<5} {'Kanal':<22} Başlık")
    for f in feed[:top]:
        kind = "short" if f["is_short"] else "uzun"
        print(f"{f['outlier']:>6.1f}x  {f['views']:>9,}  {f['age_hours']/24:>4.1f}g  {kind:<5} {f['channel'][:22]:<22} {f['title'][:70]}")
