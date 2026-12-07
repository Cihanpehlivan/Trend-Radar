"""İçgörü katmanı: "ne patladı"yı "neden patladı" ve "ne çekmeliyim"e çevirir. Kota harcamaz.

analyze + topics (+ turkce, yorumlar, arama, kapak) çıktılarını okur, outliers.json ve topics.json'a alan ekler:
- Video: açı (angles.py), otorite, hız eğrisi biçimi, kanal tekrarı, kapak ölçümü, izleyici soruları
  ve outlier ≥ 2× ise "neden patladı?" gerekçeleri (why).
- Konu: teyit (kaç ayrı kanalda 2×+), açılar, izleyici soruları, arama önerileri.
Gerekçeler kural tabanlı ve VERİYE dayalı: örneğin kapak gerekçesi yalnız bu 30 günde yüksek kontrastlı
kapaklar gerçekten daha sık patlıyorsa yazılır. Gerekçe ≠ kanıt: "olası sebepler" olarak gösterilir.
"""
import json
from collections import defaultdict
from datetime import datetime, timezone
from statistics import median

from . import config
from .angles import ANGLE_LABEL, authority, classify
from .storage import Storage

BREAK = 3.0             # "patladı" eşiği
WHY_MIN = 2.0           # gerekçe yazılan en düşük outlier
VALID_MIN = 2.0         # konu teyidi: kanal bu konuda en az bu kadar aştıysa sayılır
EARLY_H = 24            # dalganın ilk 24 saati = erken giriş
COLD_ENG = 0.8          # etkileşim kanal normalinin bu oranının altındaysa: kitlesinin dışına çıktı
THUMB_LIFT = 1.3        # kapak özelliği gerekçesi için en az bu kadar fark
CREATOR = {"haber", "araclar", "kodlama", "otomasyon", "gorsel_video", "arastirma"}
ACTIVE = ("sinyal", "yukselen", "zirve")


def _ts(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def curve(hist: list, published_at: str) -> dict | None:
    """İzlenme eğrisinin biçimi -> olası trafik kaynağı. En az 6 ölçüm ve 12 saatlik gözlem gerekir.
    Doğal seyirde saatlik izlenme yaşla birlikte ~1/(1+yaş) hızında düşer; buna göre beklenenden sapma ölçülür."""
    pts = [(( _ts(s["taken_at"]) - _ts(published_at)).total_seconds() / 3600, s["views"]) for s in hist]
    pts = [p for p in pts if p[0] > 0]
    if len(pts) < 6 or pts[-1][0] - pts[0][0] < 12:
        return None
    rates = []  # (orta yaş, saatlik izlenme)
    for (h0, v0), (h1, v1) in zip(pts, pts[1:]):
        if h1 - h0 >= 0.5:
            rates.append(((h0 + h1) / 2, max(0, v1 - v0) / (h1 - h0)))
    if len(rates) < 4:
        return None
    k = max(1, len(rates) // 3)
    early, late = rates[:k], rates[-k:]
    e_age, l_age = median(a for a, _ in early), median(a for a, _ in late)
    e_r, l_r = median(r for _, r in early), median(r for _, r in late)
    if e_r <= 0:
        return None
    expected = (1 + e_age) / (1 + l_age)  # doğal düşüşte beklenen geç/erken oranı
    rel = (l_r / e_r) / expected
    mid = sorted(r for _, r in rates)[len(rates) // 2]
    if mid > 0 and max(r for _, r in rates[-k:]) >= 4 * mid and rel >= 1.5:
        return {"kind": "sicrama", "label": "Ani sıçrama", "tip": "Saatlik izlenme birden katlandı: dış link (Reddit, X, haber) ya da öneri sistemi yakalamış olabilir."}
    if rel >= 2:
        return {"kind": "hizlaniyor", "label": "Hızlanıyor", "tip": "Yaşına göre beklenenden hızlı izleniyor: öneri sistemi (ana sayfa, önerilenler) videoyu daha çok kişiye gösteriyor olabilir."}
    if rel <= 0.5:
        return {"kind": "sonuyor", "label": "Hızla sönüyor", "tip": "İzlenme beklenenden hızlı düştü: ilgi ilk saatlerde (abone, bildirim) toplandı."}
    if l_age >= 72 and l_r / e_r >= 0.6:
        return {"kind": "istikrarli", "label": "İstikrarlı", "tip": "Günler sonra hâlâ düzenli izleniyor: arama trafiği olabilir (insanlar bu konuyu arıyor)."}
    return None


def _rate(vs):
    return sum((v["outlier"] or 0) >= BREAK for v in vs) / len(vs) if vs else 0


def _tertiles(base, key):
    vals = sorted(v["thumb"][key] for v in base)
    if len(vals) < 30:
        return None
    lo, hi = vals[len(vals) // 3], vals[2 * len(vals) // 3]
    groups = {"dusuk": [v for v in base if v["thumb"][key] < lo], "yuksek": [v for v in base if v["thumb"][key] >= hi]}
    return {"lo": lo, "hi": hi, "rate": {g: _rate(vs) for g, vs in groups.items()}}


THUMB_FEATURES = {"contrast": ("kontrast", "Yüksek kontrastlı kapak", "Düşük kontrastlı kapak"),
                  "saturation": ("doygunluk", "Canlı renkli kapak", "Sade/soluk renkli kapak"),
                  "brightness": ("parlaklık", "Parlak kapak", "Koyu kapak"),
                  "detail": ("detay", "Kalabalık (çok yazı/öğe) kapak", "Sade, az öğeli kapak")}


def enrich(verbose: bool = True):
    o_path, t_path = config.WEB_DATA_DIR / "outliers.json", config.WEB_DATA_DIR / "topics.json"
    feed_doc = json.loads(o_path.read_text(encoding="utf-8"))
    topics_doc = json.loads(t_path.read_text(encoding="utf-8")) if t_path.exists() else {"items": []}
    feed = feed_doc.get("items", []) + feed_doc.get("sponsored", [])
    topics = topics_doc.get("items", [])
    db = Storage()
    thumbs, cqs, sugg = db.thumbs(), db.comment_qs(), db.search_suggest()

    # --- video düzeyi: açı, otorite, kapak, sorular, eğri ---
    for v in feed:
        v["angles"] = classify(v["title"])
        v["angle"] = v["angles"][0]
        v["authority"] = authority(v["title"])
        th = thumbs.get(v["video_id"])
        v["thumb"] = ({"b": th["brightness"], "c": th["contrast"], "s": th["saturation"], "d": th["detail"],
                       "colors": json.loads(th["colors"] or "[]"), "contrast": th["contrast"], "saturation": th["saturation"],
                       "brightness": th["brightness"], "detail": th["detail"]} if th else None)
        q = cqs.get(v["video_id"])
        v["questions"] = json.loads(q["questions"] or "[]")[:5] if q and q["status"] == "ok" else []
        v["curve"] = curve(db.snapshot_history(v["video_id"]), v["published_at"]) if (v["age_hours"] or 0) >= 12 else None

    base = [v for v in feed_doc.get("items", []) if not v["is_short"] and v["category"] in CREATOR and v["outlier"] is not None]
    base_rate = _rate(base) or 1e-9
    angle_rate = {}
    by_angle = defaultdict(list)
    for v in base:
        by_angle[v["angle"]].append(v)
    for a, vs in by_angle.items():
        angle_rate[a] = (_rate(vs), len(vs))
    # kapak: hangi özellik gerçekten patlamayla birlikte gidiyor?
    with_thumb = [v for v in base if v["thumb"]]
    thumb_stats = {k: _tertiles(with_thumb, k) for k in THUMB_FEATURES}
    # kanal tekrarı: 30 günde kaç videosu 3×+
    ch_breaks = defaultdict(list)
    for v in base:
        if (v["outlier"] or 0) >= BREAK:
            ch_breaks[v["handle"]].append(v["video_id"])

    # --- konu düzeyi: teyit, açılar, sorular, arama; video -> konu eşlemesi ---
    feed_by_id = {v["video_id"]: v for v in feed}
    vid_topic = {}
    for t in topics:
        cvids = [x for x in t.get("videos", []) if x["category"] in CREATOR]
        best = defaultdict(float)
        for x in cvids:
            best[x["handle"]] = max(best[x["handle"]], x["outlier"] or 0)
        n_valid = sum(1 for b in best.values() if b >= VALID_MIN)
        t["validated"] = {"channels": n_valid, "of": len(best),
                          "status": "teyitli" if n_valid >= 2 else "tek" if n_valid == 1 else "yok"}
        for x in t.get("videos", []):
            fv = feed_by_id.get(x["video_id"])
            x["angle"] = fv["angle"] if fv else classify(x["title"])[0]
            x["authority"] = fv["authority"] if fv else authority(x["title"])
            if fv and fv.get("thumb"):
                x["thumb"] = fv["thumb"]
            if t["stage"] in ACTIVE:
                vid_topic.setdefault(x["video_id"], t)
        # açılar: konudaki içerik üreticisi videoları
        ang = defaultdict(list)
        for x in cvids:
            if x["outlier"] is not None:
                ang[x["angle"]].append(x["outlier"])
        t["angles"] = sorted(({"angle": a, "label": ANGLE_LABEL.get(a, a), "n": len(o), "median": round(median(o), 2), "best": round(max(o), 2)}
                              for a, o in ang.items()), key=lambda a: -a["median"])
        # izleyici soruları: konudaki videoların yorumlarından, beğeniye göre
        qs = []
        for x in cvids:
            c = cqs.get(x["video_id"])
            if c and c["status"] == "ok":
                qs += [{**q, "video": x["title"], "url": x["url"]} for q in json.loads(c["questions"] or "[]")]
        seen, uq = set(), []
        for q in sorted(qs, key=lambda q: -q["likes"]):
            k = q["text"].lower()[:60]
            if k not in seen:
                seen.add(k)
                uq.append(q)
        t["questions"] = uq[:10]
        s = sugg.get(t["id"])
        t["search"] = ({"status": s["status"], "query": s["query"], "tr": json.loads(s["tr"] or "[]"),
                        "en": json.loads(s["en"] or "[]"), "checked_at": s["checked_at"]} if s and t["stage"] in ACTIVE else None)

    # --- "neden patladı?" ---
    def why(v):
        out = []
        t = vid_topic.get(v["video_id"])
        if t:
            launch = t.get("official_launch") or t.get("first_seen")
            lag = (_ts(v["published_at"]) - _ts(launch)).total_seconds() / 3600 if launch else None
            val = t["validated"]
            vtxt = (f"Konu {val['channels']} ayrı kanalda 2×+ yaptı: talep teyitli." if val["status"] == "teyitli"
                    else "Konuda 2×+ yapan tek kanal bu: kanal etkisi olabilir, talep teyitsiz.")
            out.append({"k": "konu", "icon": "◉", "label": f"Dalgada: {t['name']}", "tip": f"Radar konusu ({t['stage']}). {vtxt}"})
            if lag is not None and lag <= EARLY_H:
                out.append({"k": "zaman", "icon": "⏱", "label": "Erken girdi" if lag > 1 else "Konuyu ilk açanlardan",
                            "tip": f"{'Resmi lansmandan' if t.get('official_launch') else 'Konunun ilk videosundan'} {max(0, round(lag))} saat sonra yayınlandı: dalganın ilk 24 saati."})
        a = v["angle"]
        if a not in ("diger",):
            rate, n = angle_rate.get(a, (0, 0))
            lift = rate / base_rate
            tip = f"Bu 30 günde {ANGLE_LABEL[a].lower()} açısındaki {n} videonun %{round(rate * 100)}'i 3×+ (genel %{round(base_rate * 100)})."
            out.append({"k": "aci", "icon": "✦", "label": f"Açı: {ANGLE_LABEL[a]}" + (" ↑" if lift >= 1.3 and n >= 8 else ""), "tip": tip})
        if v["authority"]:
            out.append({"k": "otorite", "icon": "★", "label": f"Otorite: {v['authority']}", "tip": "Başlıkta tanınmış bir kişi ya da şirket var: merak ve güven etkisi."})
        rep = [x for x in ch_breaks.get(v["handle"], []) if x != v["video_id"]]
        if rep:
            out.append({"k": "kanal", "icon": "↻", "label": f"Kanal sık patlatıyor ({len(rep) + 1} video)",
                        "tip": f"Bu kanalın son 30 günde {len(rep) + 1} videosu 3×+ yaptı: kanalın paketleme ya da kitle avantajı var, konu tek başına sebep olmayabilir."})
        elif v["channel_tier"] == "kucuk":
            out.append({"k": "kanal", "icon": "▵", "label": "Küçük kanal", "tip": "Kanalın normali düşük: tek bir iyi video normali kolay katlar."})
        er = v.get("engagement_ratio")
        if er is not None and er < COLD_ENG and (v["age_hours"] or 0) >= 24:
            out.append({"k": "kitle", "icon": "⇢", "label": "Kitlesinin dışına çıktı",
                        "tip": f"Beğeni + yorum oranı kanal normalinin {er:.2f} katı. Patlayan videolarda bu sık görülür: video abone olmayan, yeni izleyiciye ulaştı (öneri, arama). Tıklama tuzağı da olabilir."})
        elif v.get("engagement_flag") == "yuksek":
            out.append({"k": "kitle", "icon": "♥", "label": "İzleyici çok ilgili", "tip": "Beğeni + yorum oranı kanal normalinin 2 katından fazla."})
        if v["curve"] and v["curve"]["kind"] in ("sicrama", "hizlaniyor", "istikrarli"):
            out.append({"k": "egri", "icon": "∿", "label": v["curve"]["label"], "tip": v["curve"]["tip"]})
        if v["thumb"]:
            for key, (name, hi_label, lo_label) in THUMB_FEATURES.items():
                st = thumb_stats.get(key)
                if not st:
                    continue
                val = v["thumb"][key]
                for side, label in (("yuksek", hi_label), ("dusuk", lo_label)):
                    in_side = val >= st["hi"] if side == "yuksek" else val < st["lo"]
                    if in_side and st["rate"][side] >= THUMB_LIFT * base_rate:
                        out.append({"k": "kapak", "icon": "▣", "label": label,
                                    "tip": f"Bu 30 günde {name}ı {'yüksek' if side == 'yuksek' else 'düşük'} kapakların %{round(st['rate'][side] * 100)}'i 3×+ (genel %{round(base_rate * 100)})."})
                        break
                else:
                    continue
                break  # kapakta tek gerekçe yeter
        return out

    for v in feed:
        v["why"] = why(v) if (v["outlier"] or 0) >= WHY_MIN else []
        v.pop("thumb_raw", None)
        if v["thumb"]:
            v["thumb"] = {k: v["thumb"][k] for k in ("b", "c", "s", "d", "colors")}
    for t in topics:
        for x in t.get("videos", []):
            if x.get("thumb"):
                x["thumb"] = {k: x["thumb"][k] for k in ("b", "c", "s", "d", "colors") if k in x["thumb"]}

    feed_doc["insights"] = {
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "break": BREAK, "base_rate": round(base_rate, 4), "n": len(base),
        "thumb": {k: ({"lo": s["lo"], "hi": s["hi"], "rate": {g: round(r, 4) for g, r in s["rate"].items()}} if s else None) for k, s in thumb_stats.items()},
    }
    config.write_json(o_path, feed_doc)
    if t_path.exists():
        config.write_json(t_path, topics_doc)
    if verbose:
        n_why = sum(1 for v in feed if v["why"])
        n_curve = sum(1 for v in feed if v["curve"])
        print(f"İçgörü: {n_why} videoya gerekçe, {n_curve} hız eğrisi, {len(with_thumb)} kapak, "
              f"{sum(len(t['questions']) for t in topics)} konu sorusu, {sum(1 for t in topics if t.get('search'))} arama kaydı.")
        for k, s in thumb_stats.items():
            if s:
                print(f"  kapak {k:<10}: düşük %{s['rate']['dusuk'] * 100:.0f}  yüksek %{s['rate']['yuksek'] * 100:.0f}  (genel %{base_rate * 100:.0f})")
