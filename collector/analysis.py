"""Analiz: kanal baseline'ı, outlier skoru, hız. Çıktı: web/public/data/*.json

Yöntem (v0, gerçek veriyle kalibre edilecek):
- g(saat): bir videonun nihai izlenmesinin o yaşa kadar ne kadarına ulaştığının kaba tahmini.
  Logaritmik eğri; 30 günde (720 saat) 1'e ulaşır. 24 saatte ~0.49, 7 günde ~0.78.
- Kanal baseline'ı: kanalın 3 günden eski son 30 videosunun "tahmini nihai izlenme"
  (izlenme / g(yaş)) medyanı. Shorts, uzun video ve geçmiş canlı yayınlar ayrı hesaplanır.
  Video kendi baseline'ına girmez (leave-one-out). En az 10 video gerekir.
- Düşük güven: baseline 15'ten az videodan geliyorsa ya da 5.000 izlenmenin altındaysa
  (küçük payda, yüksek skor kırılgan).
- Kanal yükselişte: kanalın (aynı format) 24 saatten eski son 5 videosunun medyan skoru ≥2.
  Tek video patlaması değil, kanalın tamamı yükseliyor; baseline eski döneme ait kalmıştır.
- Yaş, outlier için son ölçüm anına göre; akışa girme ve ekrandaki yaş için şimdiye göre.
  Son ölçümü 6 saatten eski (artık güncellenmeyen: silinmiş, gizlenmiş) videolar akışa girmez.
- Beklenen izlenme = baseline × g(yaş). Outlier = gerçek izlenme / beklenen.
- Sponsorlu videolar (YouTube "ücretli tanıtım" bayrağı) reklamla şişebilir: baseline'a
  girmez, sıralamada yer almaz, ayrı listede tutulur.
- Hız = son snapshot ile ~6 saat önceki snapshot arasındaki saatlik izlenme artışı.
  Referans en fazla 12 saat geriden seçilir (Mac uykudan uyanınca uzun boşluk ortalamayı bozmasın).
"""
import math
from collections import defaultdict
from datetime import datetime, timezone
from statistics import median

from . import config
from .storage import Storage, now_iso

FULL_AGE_H = 720
BASELINE_MIN_AGE_H = 72
BASELINE_SAMPLE = 30
MIN_BASELINE_VIDEOS = 10   # diğer araçlar da en az 10 video ister; 5 videoluk normal kırılgan
# Güven: normal az videodan geliyorsa ya da çok küçükse yüksek skor kırılgandır (küçük payda)
LOW_CONF_VIDEOS = 15
LOW_CONF_BASELINE = 5000   # kanalın tahmini nihai izlenme medyanı
# Kanal eğilimi: kanalın son videolarının medyan skoru bu eşiği geçerse kanalın tamamı yükseliyordur;
# tek video patlaması değil, normal eski döneme ait kalmıştır.
TREND_RECENT = 5
TREND_MIN_AGE_H = 24
TREND_RISING = 2.0
# Etkileşim: (beğeni + yorum) / izlenme, kanalın (aynı format) medyan oranına göre.
# Çok izlenip az etkileşim alan video tıklama tuzağı ya da dış trafikle şişmiş olabilir.
ENG_MIN_VIEWS = 100
ENG_MIN_SAMPLE = 5
ENG_MIN_AGE_H = 24          # ilk saatlerde izleyenler abonelerdir, oran doğal olarak yüksek
ENG_LOW = 0.5
ENG_HIGH = 2.0
ENG_FLAG_MIN_OUTLIER = 2.0  # etiket yalnız normalin üstündeki videolarda anlamlı
FEED_MIN_AGE_H = 3
FEED_MIN_VIEWS = 1000
STALE_SNAPSHOT_H = 6     # son ölçümü bundan eski videolar akışa girmez
VELOCITY_MAX_SPAN_H = 12  # hız için referans ölçüm en fazla bu kadar geriden


def g(age_h: float) -> float:
    return min(1.0, math.log1p(max(age_h, 0.5)) / math.log1p(FULL_AGE_H))


def _hours(a: str, b: str) -> float:
    return (datetime.fromisoformat(b.replace("Z", "+00:00")) - datetime.fromisoformat(a.replace("Z", "+00:00"))).total_seconds() / 3600


def _age_now(ts: str) -> float:
    return (datetime.now(timezone.utc) - datetime.fromisoformat(ts.replace("Z", "+00:00"))).total_seconds() / 3600


def _format(r) -> str:
    if r["live_status"] == "was_live":
        return "live"
    return "short" if r["is_short"] else "long"


def tier(subs) -> str:
    if subs is None:
        return "bilinmiyor"
    return "buyuk" if subs >= 1_000_000 else "orta" if subs >= 100_000 else "kucuk"


HISTORY_POINTS = 72  # ön yüzdeki mini grafik için son ~3 günlük saatlik ölçüm


def _history(hist, published_at: str) -> list:
    """[[yayından bu yana saat, izlenme], ...] Birbirine 20 dakikadan yakın ölçümler tekilleştirilir."""
    out, anchor = [], None
    for s in hist:
        h = _hours(published_at, s["taken_at"])
        if anchor is not None and h - anchor < 1 / 3:
            out[-1] = [round(h, 2), s["views"]]  # aynı 20 dakikalık pencere: son değeri tut
        else:
            anchor = h
            out.append([round(h, 2), s["views"]])
    return out[-HISTORY_POINTS:]


def _velocity(hist, target_h: float = 6.0):
    if len(hist) < 2:
        return None
    last = hist[-1]
    if _age_now(last["taken_at"]) > STALE_SNAPSHOT_H:
        return None
    ref = None
    for s in reversed(hist[:-1]):
        if _hours(s["taken_at"], last["taken_at"]) > VELOCITY_MAX_SPAN_H:
            break
        ref = s
        if _hours(s["taken_at"], last["taken_at"]) >= target_h:
            break
    if ref is None:
        return None
    span = _hours(ref["taken_at"], last["taken_at"])
    if span < 0.75:
        return None
    # YouTube bazen sahte izlenmeleri geri alır; negatif hız anlamsız.
    return max(0.0, round((last["views"] - ref["views"]) / span, 1))


def score_videos(db: Storage):
    """Tüm videolar için yaş, beklenen izlenme ve outlier hesaplar.

    Döner: (videolar listesi [dict], baselines {(kanal, format: long/short/live): (medyan, örnek sayısı)})
    Baseline'ı olmayan kanal/formatlarda outlier None olur.
    """
    rows = [dict(r) for r in db.videos_with_latest_snapshot() if r["live_status"] not in ("live", "upcoming")]
    groups = defaultdict(list)
    for r in rows:
        r["age_h"] = _hours(r["published_at"], r["taken_at"])  # outlier ölçüm anına göre
        r["age_now_h"] = _age_now(r["published_at"])
        r["stale"] = _age_now(r["taken_at"]) > STALE_SNAPSHOT_H
        groups[(r["channel_id"], _format(r))].append(r)

    baselines = {}
    for key, vids in groups.items():
        # BASELINE_SAMPLE + 1 aday: video kendi normalinden çıkarılınca da örnek BASELINE_SAMPLE kalsın
        mature = sorted((v for v in vids if v["age_h"] >= BASELINE_MIN_AGE_H and not v["sponsored"]), key=lambda v: v["published_at"], reverse=True)
        mature = mature[: BASELINE_SAMPLE + 1]
        if len(mature) - 1 >= MIN_BASELINE_VIDEOS:
            sample = mature[:BASELINE_SAMPLE]
            baselines[key] = (median(v["views"] / g(v["age_h"]) for v in sample), len(sample), mature)

    for r in rows:
        b = baselines.get((r["channel_id"], _format(r)))
        if b:
            base, n, mature = b
            if any(v is r for v in mature):
                # Video kendi normalinin içinde olmasın (leave-one-out)
                sample = [v for v in mature if v is not r][:BASELINE_SAMPLE]
                base, n = median(v["views"] / g(v["age_h"]) for v in sample), len(sample)
            r["expected"] = base * g(r["age_h"])
            r["outlier"] = round(r["views"] / r["expected"], 2) if r["expected"] else None
            r["baseline_videos"] = n
            r["low_confidence"] = n < LOW_CONF_VIDEOS or base < LOW_CONF_BASELINE
        else:
            r["expected"] = r["outlier"] = None
            r["baseline_videos"] = 0
            r["low_confidence"] = True

    # Kanal eğilimi: kanalın (aynı format) son TREND_RECENT videosunun medyan skoru
    trends = {}
    for key, vids in groups.items():
        recent = sorted((v for v in vids if v["outlier"] is not None and v["age_h"] >= TREND_MIN_AGE_H and not v["sponsored"]),
                        key=lambda v: v["published_at"], reverse=True)[:TREND_RECENT]
        if len(recent) >= 3:
            trends[key] = round(median(v["outlier"] for v in recent), 2)
    for r in rows:
        t = trends.get((r["channel_id"], _format(r)))
        r["channel_trend"] = t
        r["channel_rising"] = t is not None and t >= TREND_RISING

    # Etkileşim oranı ve kanal normaline göre katı
    for r in rows:
        r["eng_rate"] = ((r["likes"] or 0) + (r["comments"] or 0)) / r["views"]             if r["likes"] is not None and (r["views"] or 0) >= ENG_MIN_VIEWS else None
    eng_base = {}
    for key, vids in groups.items():
        sample = [v["eng_rate"] for v in vids if v["eng_rate"] and v["age_h"] >= BASELINE_MIN_AGE_H and not v["sponsored"]]
        if len(sample) >= ENG_MIN_SAMPLE:
            eng_base[key] = median(sample)
    for r in rows:
        base = eng_base.get((r["channel_id"], _format(r)))
        r["eng_ratio"] = round(r["eng_rate"] / base, 2) if base and r["eng_rate"] is not None else None
        flag = None
        if r["eng_ratio"] is not None and r["age_h"] >= ENG_MIN_AGE_H and (r["outlier"] or 0) >= ENG_FLAG_MIN_OUTLIER:
            flag = "dusuk" if r["eng_ratio"] < ENG_LOW else "yuksek" if r["eng_ratio"] >= ENG_HIGH else None
        r["eng_flag"] = flag

    baselines = {k: (b[0], b[1]) for k, b in baselines.items()}
    return rows, baselines


def analyze(top: int = 25):
    db = Storage()
    rows, baselines = score_videos(db)

    tags = config.load_tags()
    feed = []
    for v in rows:
        if v["outlier"] is None:
            continue
        if v["stale"] or v["age_now_h"] > config.TRACK_DAYS * 24 or v["age_h"] < FEED_MIN_AGE_H:
            continue
        if v["category"] in config.NON_CREATOR_CATEGORIES or v["views"] < FEED_MIN_VIEWS:
            continue
        hist = db.snapshot_history(v["id"])
        feed.append({
            "video_id": v["id"],
            "url": f"https://www.youtube.com/watch?v={v['id']}",
            "title": v["title"],
            "tags": [name for name, rx in tags if rx.search(v["title"].lower())],
            "thumbnail": v["thumbnail"],
            "channel": v["channel_name"],
            "handle": v["handle"],
            "category": v["category"],
            "channel_tier": tier(v["subscribers"]),
            "subscribers": v["subscribers"],
            "is_short": bool(v["is_short"]),
            "published_at": v["published_at"],
            "age_hours": round(v["age_now_h"], 1),
            "views": v["views"],
            "expected_views": round(v["expected"]),
            "outlier": v["outlier"],
            "views_per_hour": _velocity(hist),
            "history": _history(hist, v["published_at"]),
            "baseline_videos": v["baseline_videos"],
            "low_confidence": v["low_confidence"],
            "channel_trend": v["channel_trend"],
            "channel_rising": v["channel_rising"],
            "engagement_rate": round(v["eng_rate"], 4) if v["eng_rate"] is not None else None,
            "engagement_ratio": v["eng_ratio"],
            "engagement_flag": v["eng_flag"],
            "sponsored": bool(v["sponsored"]),
        })
    sponsored = sorted((f for f in feed if f["sponsored"]), key=lambda x: x["outlier"] or 0, reverse=True)
    feed = sorted((f for f in feed if not f["sponsored"]), key=lambda x: x["outlier"] or 0, reverse=True)

    # 3) kanal özeti
    channels = []
    for c in db.active_channels():
        lb = baselines.get((c["id"], "long"))
        sb = baselines.get((c["id"], "short"))
        channels.append({
            "id": c["id"], "handle": c["handle"], "name": c["name"], "category": c["category"],
            "subscribers": c["subscribers"], "tier": tier(c["subscribers"]),
            "baseline_long": round(lb[0]) if lb else None,
            "baseline_short": round(sb[0]) if sb else None,
        })

    meta = {"generated_at": now_iso(), "method": "v0", "track_days": config.TRACK_DAYS}
    config.write_json(config.WEB_DATA_DIR / "outliers.json", {**meta, "items": feed, "sponsored": sponsored})
    config.write_json(config.WEB_DATA_DIR / "channels.json", {**meta, "items": channels})

    print(f"{len(feed)} video sıralandı ({len(sponsored)} sponsorlu video ayrıldı), {len(baselines)} kanal/format baseline'ı. İlk {top}:\n")
    print(f"{'Outlier':>7}  {'İzlenme':>9}  {'Yaş':>5}  {'Tür':<5} {'Kanal':<22} Başlık")
    for f in feed[:top]:
        kind = "short" if f["is_short"] else "uzun"
        print(f"{f['outlier']:>6.1f}x  {f['views']:>9,}  {f['age_hours']/24:>4.1f}g  {kind:<5} {f['channel'][:22]:<22} {f['title'][:70]}")
