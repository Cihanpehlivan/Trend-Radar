"""Arama talebi: insanlar bu konuyu YouTube'da arıyor mu? Türkçe aranıyor mu?

YouTube arama kutusunun otomatik tamamlama önerileri (suggestqueries, ds=yt) kullanılır:
- Kotasız ve ücretsiz, ama resmi/belgeli bir API DEĞİL: biçimi değişebilir, hata verirse sessizce atlanır.
- Öneri listesi, o kelimeyle yapılan aramaların yaygın devamlarıdır: liste doluysa arama talebi var demektir.
- Türkçe (hl=tr, gl=TR) önerilerde Türkçe kelime geçiyorsa ("nedir", "nasıl kullanılır", "kurulum")
  konu Türkçe'de aranıyor demektir. Türkçe video yoksa bu en güçlü fırsattır.
- Konu başına en fazla RECHECK_H saatte bir, bir turda en fazla MAX_PER_RUN konu, istekler arasında bekleme.
"""
import json
import re
import time
from datetime import datetime, timedelta, timezone

import requests

from . import config
from .storage import Storage, now_iso

URL = "https://suggestqueries.google.com/complete/search"
STAGES = ("sinyal", "yukselen", "zirve")
RECHECK_H = 24
MAX_PER_RUN = 12
PAUSE_S = 1.0
# Öneriler küçük harfle gelir. re.I KULLANMA: Python'da "i" ile "İ" büyük/küçük eşi sayılır, her "i" eşleşir.
TR_WORDS = re.compile(r"(?<![a-zçğıöşü])(nedir|nasıl|kurulum|kurulumu|kullanımı|türkçe|ücretsiz|eğitim|eğitimi|indir|inceleme|"
                      r"ile|için|yapımı|ders|dersleri|anlatım|nasil|kullanimi|kurma|yapma|nereden|fiyat)(?![a-zçğıöşü])")
TR_CHARS = re.compile(r"[ığşçöü]")


def _tokens(q: str) -> list[str]:
    return [w for w in re.split(r"[\s\-]+", q) if len(w) >= 2]


def relevant(s: str, q: str) -> bool:
    """Öneri sorgunun tüm kelimelerini içeriyorsa konuyla ilgilidir ("minimax m4" için "minimax algoritması" değil)."""
    return all(w in s for w in _tokens(q))


def turkish_extra(s: str, q: str) -> bool:
    """Sorgu kelimeleri çıkarıldıktan sonra kalan kısımda Türkçe iz var mı (konu adı zaten Türkçe olabilir)."""
    rest = s
    for w in _tokens(q):
        rest = rest.replace(w, " ")
    return bool(TR_WORDS.search(rest) or TR_CHARS.search(rest))


def suggest(q: str, hl: str, gl: str) -> list[str] | None:
    try:
        r = requests.get(URL, params={"client": "firefox", "ds": "yt", "q": q, "hl": hl, "gl": gl},
                         headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
        if not r.ok:
            return None
        data = json.loads(r.content.decode("utf-8"))
        return [s for s in data[1] if isinstance(s, str)]
    except (requests.RequestException, ValueError, IndexError, TypeError):
        return None


def _query(t: dict) -> str:
    return re.sub(r"\s*\([^)]*\)", "", t["name"]).strip().lower()


def check(verbose: bool = True):
    path = config.WEB_DATA_DIR / "topics.json"
    if not path.exists():
        return
    data = json.loads(path.read_text(encoding="utf-8"))
    topics = data.get("items", [])
    db = Storage()
    cache = db.search_suggest()
    now = datetime.now(timezone.utc)

    def stale(t):
        c = cache.get(t["id"])
        return not c or datetime.fromisoformat(c["checked_at"]) + timedelta(hours=RECHECK_H) <= now

    todo = [t for t in topics if t["stage"] in STAGES and stale(t)][:MAX_PER_RUN]
    done = 0
    for t in todo:
        q = _query(t)
        tr = suggest(q, "tr", "TR")
        en = suggest(q, "en", "US")
        if tr is None and en is None:
            if verbose:
                print("  ! Arama önerileri alınamadı (ağ ya da biçim değişti); atlandı.")
            break
        tr = [s for s in (tr or []) if relevant(s, q)]
        en = [s for s in (en or []) if relevant(s, q)]
        tr_only = [s for s in tr if turkish_extra(s, q)]
        # Türkçe önerilerde Türkçe arama izi yoksa "<konu> n" ile bir kez daha yokla (nedir, nasıl…)
        if not tr_only:
            time.sleep(PAUSE_S)
            tr_only = [s for s in (suggest(f"{q} n", "tr", "TR") or []) if relevant(s, q) and turkish_extra(s, q)]
        status = "tr" if tr_only else "genel" if (tr or en) else "yok"
        db.save_search_suggest(t["id"], now_iso(), q, status, tr_only[:8], [s for s in en if s != q][:8])
        done += 1
        if verbose:
            print(f"  [{t['stage']:<8}] {t['name'][:34]:<34} arama: {status} (TR {len(tr_only)}, EN {len(en)})")
        time.sleep(PAUSE_S)
    if verbose:
        print(f"Arama önerileri: {done} konu kontrol edildi.")
