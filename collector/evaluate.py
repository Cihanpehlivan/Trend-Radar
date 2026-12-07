"""Tahmin günlüğü değerlendirmesi: radarın aşamaları gerçekten bir şey söylüyor mu?

Konu motoru her çalıştığında o günün konularını `predictions` tablosuna yazar (storage.py).
Bu modül, üzerinden en az HORIZON_D gün geçmiş tahminlere bakar ve sonucu konu motorundan
BAĞIMSIZ ölçer: tahmin anından sonraki HORIZON_D günde, konunun öbeklerini kullanan videolara.

Bir tahmin için (T = kayıt anı):
- yeni kanal: T'den sonraki 7 günde konuya giren ve T'den önceki 14 günde girmemiş üretici kanal.
- yayıldı (tuttu): en az SPREAD_MIN yeni kanal.
- sonraki performans: o videoların kanal başına en iyi outlier'ının medyanı.

Aynı konu her gün yeniden kaydedilir. Aynı örneği tekrar tekrar saymamak için her (konu, aşama)
çiftinin İLK görüldüğü gün değerlendirilir.

Okuma: "Yükselen" ve "Sinyal"in yayılma oranı "İzleniyor" (kontrol grubu) oranından belirgin
yüksek değilse aşama eşikleri bir şey ayırt etmiyor demektir. "Sönen"in oranı düşük olmalı.
"""
import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from statistics import median

from . import config
from .analysis import score_videos
from .storage import Storage, now_iso
from .topics import add_video_terms

HORIZON_D = 7
BEFORE_D = 14
SPREAD_MIN = 2
STAGES = ["sinyal", "yukselen", "zirve", "sonen", "izleniyor"]
STAGE_LABEL = {"sinyal": "Sinyal", "yukselen": "Yükselen", "zirve": "Zirve", "sonen": "Sönen", "izleniyor": "İzleniyor"}


def _ts(iso: str) -> datetime:
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


def evaluate(verbose: bool = True) -> dict:
    db = Storage()
    now = datetime.now(timezone.utc)
    preds = [dict(p) for p in db.predictions()]

    # Her (konu, aşama) çiftinin ilk kaydı
    first = {}
    for p in preds:
        first.setdefault((p["topic_id"], p["stage"]), p)
    matured = [p for p in first.values() if _ts(p["recorded_at"]) + timedelta(days=HORIZON_D) <= now]
    pending = len(first) - len(matured)

    results = []
    if matured:
        rows, _ = score_videos(db)
        add_video_terms(rows, now)
        creator = [r for r in rows if r["category"] not in config.NON_CREATOR_CATEGORIES and not r["sponsored"]]
        for r in creator:
            r["pub"] = _ts(r["published_at"])
        for p in matured:
            t0 = _ts(p["recorded_at"])
            terms = set(json.loads(p["terms"]))
            hits = [r for r in creator if r["terms"] & terms]
            before = {r["channel_id"] for r in hits if t0 - timedelta(days=BEFORE_D) <= r["pub"] <= t0}
            after = [r for r in hits if t0 < r["pub"] <= t0 + timedelta(days=HORIZON_D)]
            best = defaultdict(float)
            for r in after:
                if r["outlier"] is not None:
                    best[r["channel_id"]] = max(best[r["channel_id"]], r["outlier"])
            new_channels = {r["channel_id"] for r in after} - before
            results.append({
                "day": p["day"], "topic_id": p["topic_id"], "name": p["name"], "stage": p["stage"],
                "channels_after": len({r["channel_id"] for r in after}),
                "new_channels": len(new_channels),
                "median_outlier_after": round(median(best.values()), 2) if best else None,
                "spread": len(new_channels) >= SPREAD_MIN,
            })

    summary = {}
    for s in STAGES:
        rs = [r for r in results if r["stage"] == s]
        outs = [r["median_outlier_after"] for r in rs if r["median_outlier_after"] is not None]
        summary[s] = {
            "n": len(rs),
            "spread_rate": round(sum(r["spread"] for r in rs) / len(rs), 2) if rs else None,
            "avg_new_channels": round(sum(r["new_channels"] for r in rs) / len(rs), 1) if rs else None,
            "median_outlier_after": round(median(outs), 2) if outs else None,
        }

    out = {"generated_at": now_iso(), "horizon_days": HORIZON_D, "spread_min": SPREAD_MIN,
           "first_prediction_day": preds[0]["day"] if preds else None, "pending": pending,
           "summary": summary, "items": sorted(results, key=lambda r: r["day"], reverse=True)}
    config.write_json(config.WEB_DATA_DIR / "accuracy.json", out)

    if verbose:
        days = sorted({p["day"] for p in preds})
        print(f"Tahmin günlüğü: {len(days)} gün ({days[0] if days else '—'} → {days[-1] if days else '—'}), "
              f"{len(first)} konu/aşama; {len(matured)} değerlendirildi, {pending} için {HORIZON_D} gün dolmadı.")
        if not matured:
            print(f"Henüz değerlendirilecek tahmin yok. İlk sonuçlar ilk kayıttan {HORIZON_D} gün sonra.")
            return out
        print(f"\nAşama        Örnek  Yayıldı (≥{SPREAD_MIN} yeni kanal)  Ort. yeni kanal  Sonraki medyan outlier")
        for s in STAGES:
            m = summary[s]
            if not m["n"]:
                continue
            print(f"{STAGE_LABEL[s]:<12} {m['n']:>5}  {m['spread_rate']:>8.0%}                  {m['avg_new_channels']:>6}"
                  f"           {m['median_outlier_after'] if m['median_outlier_after'] is not None else '—'}")
        print("\nKontrol grubu 'İzleniyor'. Yükselen/Sinyal oranı ondan belirgin yüksek olmalı.")
    return out
