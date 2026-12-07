"""Türkçe boşluk kontrolü (Faz 4): yurt dışında yükselen bir konu Türkçe YouTube'da var mı?

Fırsat = dışarıda dalga var, Türkçe'de yok ya da az. Konu motorundan (topics.json) sonra çalışır:
- Sinyal / Yükselen / Zirve aşamasındaki konular için Türkçe arama yapılır (search.list).
- search.list 100 kota birimi: her konu en fazla RECHECK_H saatte bir aranır, bir turda en fazla
  MAX_CHECKS_PER_RUN yeni arama yapılır, günlük kota QUOTA_GUARD'ı geçtiyse arama yapılmaz.
  Sonuçlar tr_checks tablosunda saklanır; her turda topics.json'a "tr" alanı olarak eklenir.
- Bulunan video ancak (1) Türkçe ise ve (2) konuyla gerçekten ilgiliyse sayılır:
  (1) videonun dil bilgisi tr, ya da başlık/açıklamada Türkçe'ye özgü harf (ı ğ ş İ) veya sık Türkçe kelime;
  (2) başlık + açıklamadan çıkan öbekler konunun öbekleriyle kesişiyor, ya da konu adı metinde geçiyor.
- Durum: 0 video -> "yok" (fırsat), 1-2 -> "az", 3+ -> "var".
"""
import json
import re
from datetime import datetime, timedelta, timezone

from . import config
from .storage import Storage, now_iso
from .topics import add_video_terms
from .youtube import YouTube, YouTubeError

STAGES = ("sinyal", "yukselen", "zirve")
STAGE_ORDER = {s: i for i, s in enumerate(STAGES)}
RECHECK_H = 24
MAX_CHECKS_PER_RUN = 5
QUOTA_GUARD = 8000
WINDOW_D = 30
FEW_MAX = 2
KEEP_VIDEOS = 6

TR_CHARS = re.compile(r"[ığşİĞŞ]")
TR_WORDS = re.compile(
    r"(?<![a-zçğıöşü])(ve|bir|için|ile|nasıl|nedir|yapay zeka|yapay zekâ|türkçe|inceleme|kullanımı|"
    r"geldi|yeni|neler|bu|çok|daha|oldu|ücretsiz)(?![a-zçğıöşü])"
)


def _is_turkish(item: dict, detail: dict) -> bool:
    sn = detail.get("snippet") or {}
    lang = (sn.get("defaultAudioLanguage") or sn.get("defaultLanguage") or "").lower()
    if lang.startswith("tr"):
        return True
    if lang and not lang.startswith("tr"):
        return False  # dil açıkça başka bir dil olarak işaretli
    text = f"{item['snippet'].get('title', '')} {item['snippet'].get('description', '')}"
    if TR_CHARS.search(text):
        return True
    return len(TR_WORDS.findall(text.lower())) >= 2


def _query(t: dict) -> str:
    """Konu adı + en fazla 2 diğer adı, YouTube'un OR (|) işleciyle: "Qwen4-35B|Qwen4"."""
    clean = lambda x: re.sub(r"\s*\([^)]*\)", "", x).strip()  # "Şifre kırma (kriptografi)" -> "Şifre kırma"
    names = [clean(t["name"])] + [clean(a) for a in (t.get("aliases") or []) if a.lower() != t["name"].lower()][:2]
    return "|".join(dict.fromkeys(n for n in names if n))


def check(verbose: bool = True):
    path = config.WEB_DATA_DIR / "topics.json"
    if not path.exists():
        print("topics.json yok: önce `python -m collector topics` çalıştır.")
        return
    data = json.loads(path.read_text(encoding="utf-8"))
    topics = data.get("items", [])
    db = Storage()
    cache = db.tr_checks()
    now = datetime.now(timezone.utc)
    started = now_iso()

    def stale(t):
        c = cache.get(t["id"])
        return not c or datetime.fromisoformat(c["checked_at"]) + timedelta(hours=RECHECK_H) <= now

    todo = sorted((t for t in topics if t["stage"] in STAGES and stale(t)),
                  key=lambda t: (STAGE_ORDER[t["stage"]], -(t.get("score") or 0)))[:MAX_CHECKS_PER_RUN]

    yt, done, errors = None, 0, []
    if todo and db.quota_today() > QUOTA_GUARD:
        print(f"Türkçe kontrol atlandı: bugünkü kota {db.quota_today()} > {QUOTA_GUARD}.")
        todo = []
    if todo:
        yt = YouTube(config.youtube_api_key())
        after = (now - timedelta(days=WINDOW_D)).strftime("%Y-%m-%dT%H:%M:%SZ")
        for t in todo:
            q = _query(t)
            try:
                items = yt.search_videos(q, after)
                details = {d["id"]: d for d in yt.videos([i["id"]["videoId"] for i in items if i.get("id", {}).get("videoId")])}
            except YouTubeError as e:
                errors.append(str(e))
                print(f"  ! {e}")
                if e.quota:
                    break
                continue
            found = []
            for it in items:
                vid = it.get("id", {}).get("videoId")
                d = details.get(vid)
                if not d or not _is_turkish(it, d):
                    continue
                sn = d["snippet"]
                row = {"title": sn.get("title", ""), "description": sn.get("description", ""), "published_at": sn.get("publishedAt")}
                add_video_terms([row], now)
                text = f"{row['title']} {row['description'][:500]}".lower()
                if not (row["terms"] & set(t.get("terms") or []) or t["name"].lower() in text):
                    continue
                found.append({
                    "video_id": vid, "url": f"https://www.youtube.com/watch?v={vid}", "title": sn.get("title", ""),
                    "channel": sn.get("channelTitle", ""), "published_at": sn.get("publishedAt"),
                    "views": int((d.get("statistics") or {}).get("viewCount", 0) or 0),
                    "thumbnail": ((sn.get("thumbnails") or {}).get("medium") or {}).get("url"),
                })
            found.sort(key=lambda v: v["views"], reverse=True)
            status = "yok" if not found else "az" if len(found) <= FEW_MAX else "var"
            db.save_tr_check(t["id"], now_iso(), q, status, len(found), found[:KEEP_VIDEOS])
            done += 1
            if verbose:
                print(f"  [{t['stage']:<8}] {t['name'][:34]:<34} Türkçe: {status} ({len(found)} video, {len(items)} sonuçtan)")
        db.log_run("turkce", started, yt.quota_used, f"{done} konu" + (f", {len(errors)} hata" if errors else ""))

    # Önbellekteki sonuçları (yeni + eski) konulara ekle
    cache = db.tr_checks()
    for t in topics:
        c = cache.get(t["id"])
        if c and t["stage"] in STAGES:
            t["tr"] = {"status": c["status"], "count": c["count"], "checked_at": c["checked_at"],
                       "query": c["query"], "videos": json.loads(c["videos"] or "[]")}
        else:
            t.pop("tr", None)
    config.write_json(path, data)
    if verbose:
        q = yt.quota_used if yt else 0
        print(f"Bitti: {done} yeni Türkçe arama, {q} kota birimi (bugün toplam {db.quota_today()}).")
