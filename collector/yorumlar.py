"""İzleyici soruları: patlayan videoların yorumlarındaki sorular = karşılanmamış merak = video fikri.

- Aday: içerik üreticisi kanallarda, sponsorsuz, ≥ 24 saatlik, outlier ≥ MIN_OUTLIER uzun videolar
  ve Sinyal/Yükselen/Zirve konularındaki ≥ 2× videolar. Büyük outlier önce.
- commentThreads.list (1 kota birimi), en alakalı 100 yorum. Video başına en fazla REFRESH_H saatte bir;
  14 günden eski videolar yenilenmez. Bir turda en fazla MAX_PER_RUN video; günlük kota QUOTA_GUARD'ı geçtiyse durur.
- Soru seçimi kural tabanlı: "?" ile biten ya da soru kelimesiyle başlayan cümleler. Beğeniye göre sıralanır.
"""
import json
import re
from datetime import datetime, timedelta, timezone

from . import config
from .storage import Storage, now_iso
from .youtube import YouTube, YouTubeError

MIN_OUTLIER = 3.0
TOPIC_MIN_OUTLIER = 2.0
REFRESH_H = 72
MAX_AGE_D = 14
MAX_PER_RUN = 20
QUOTA_GUARD = 8500
KEEP = 12
CREATOR = {"haber", "araclar", "kodlama", "otomasyon", "gorsel_video", "arastirma"}

# "?" olmadan yalnız açık soru kelimeleriyle başlayanlar ("Do NOT use…" gibi emirleri alma)
Q_START = re.compile(r"^(how|what|why|where|which|when|who|can (you|i|it|we)|could (you|i|it)|would (you|it)|will (it|you|this)|"
                     r"nasıl|neden|niye|hangi|ne zaman|nerede)\b", re.I)
TR_Q = re.compile(r"\b\w+\s+(mı|mi|mu|mü|mısın|misin|mıyız)\b", re.I)
NOISE = re.compile(r"\b(who('?s| is) (here|watching)|anyone else|who else|first\b|am i the only|like if|sub(scribe)? to me|"
                   r"check out my|my channel)\b", re.I)


def questions(comments: list[dict]) -> list[dict]:
    out, seen = [], set()
    for c in comments:
        text = re.sub(r"https?://\S+", "", c["text"]).strip()
        for s in re.split(r"(?<=[.!?])\s+|\n+", text):
            s = s.strip(" -•*\"'“”")
            if not (12 <= len(s) <= 220) or NOISE.search(s) or s.startswith("@"):
                continue
            if not (s.endswith("?") or Q_START.match(s) or TR_Q.search(s)):
                continue
            if sum(ch.isalpha() for ch in s) < len(s) * 0.55:  # emoji/sembol yığını
                continue
            key = re.sub(r"\W+", " ", s.lower()).strip()
            if key in seen:
                continue
            seen.add(key)
            out.append({"text": s, "likes": c["likes"]})
            break  # yorum başına bir soru: tek kişi listeyi doldurmasın
    out.sort(key=lambda q: -q["likes"])
    return out[:KEEP]


def collect(verbose: bool = True):
    now = datetime.now(timezone.utc)
    feed = json.loads((config.WEB_DATA_DIR / "outliers.json").read_text(encoding="utf-8")).get("items", [])
    topics_path = config.WEB_DATA_DIR / "topics.json"
    topics = json.loads(topics_path.read_text(encoding="utf-8")).get("items", []) if topics_path.exists() else []

    cand = {}
    for v in feed:
        if (v["category"] in CREATOR and not v["sponsored"] and not v["is_short"] and (v["age_hours"] or 0) >= 24
                and (v["outlier"] or 0) >= MIN_OUTLIER):
            cand[v["video_id"]] = v["outlier"]
    for t in topics:
        if t["stage"] in ("sinyal", "yukselen", "zirve"):
            for v in t.get("videos", []):
                if v["category"] in CREATOR and not v["is_short"] and (v["outlier"] or 0) >= TOPIC_MIN_OUTLIER:
                    cand[v["video_id"]] = max(cand.get(v["video_id"], 0), v["outlier"])

    db = Storage()
    cache, meta = db.comment_qs(), db.video_meta()

    def due(vid):
        c = cache.get(vid)
        pub = (meta.get(vid) or {}).get("published_at")
        if pub and datetime.fromisoformat(pub.replace("Z", "+00:00")) < now - timedelta(days=MAX_AGE_D) and c:
            return False
        return not c or datetime.fromisoformat(c["fetched_at"]) + timedelta(hours=REFRESH_H) <= now

    todo = [vid for vid, _ in sorted(cand.items(), key=lambda x: -x[1]) if due(vid)][:MAX_PER_RUN]
    if not todo:
        if verbose:
            print(f"Yorum soruları: yenilenecek video yok ({len(cand)} aday).")
        return
    if db.quota_today() > QUOTA_GUARD:
        print(f"Yorum soruları atlandı: bugünkü kota {db.quota_today()} > {QUOTA_GUARD}.")
        return
    started, yt, n_q = now_iso(), YouTube(config.youtube_api_key()), 0
    for vid in todo:
        try:
            comments = yt.comment_threads(vid)
            qs = questions(comments)
            db.save_comment_qs(vid, now_iso(), "ok", len(comments), qs)
            n_q += len(qs)
        except YouTubeError as e:
            if e.quota:
                print(f"  ! {e}")
                break
            db.save_comment_qs(vid, now_iso(), "kapali" if "disabled" in str(e).lower() else "hata", 0, [])
    db.log_run("yorumlar", started, yt.quota_used, f"{len(todo)} video, {n_q} soru")
    if verbose:
        print(f"Yorum soruları: {len(todo)} video, {n_q} soru, {yt.quota_used} kota birimi.")
