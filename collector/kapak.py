"""Kapak ölçümü: patlayan videoların kapakları nasıl görünüyor? Yerel görüntü ölçümü, yapay zeka yok, kota yok.

Her uzun video kapağı (i.ytimg.com mqdefault, 320×180) bir kez indirilir, 160×90'a küçültülüp ölçülür:
- parlaklık: ortalama ışıklılık (0 karanlık, 1 beyaz)
- kontrast: ışıklılığın standart sapması (yüksek = keskin açık/koyu ayrımı)
- doygunluk: ortalama renk doygunluğu (0 gri, 1 canlı)
- detay: kenar yoğunluğu (yüksek = kalabalık: çok yazı, çok öğe)
- renkler: baskın 3 renk
Görsel saklanmaz; yalnız sayılar thumbs tablosuna yazılır. Bir turda en fazla MAX_PER_RUN kapak.
"""
import io
import json

import requests

from . import config
from .storage import Storage, now_iso

MAX_PER_RUN = 400
CREATOR = {"haber", "araclar", "kodlama", "otomasyon", "gorsel_video", "arastirma"}


def measure(raw: bytes) -> dict:
    from PIL import Image, ImageFilter, ImageStat  # yalnız burada gerekir

    im = Image.open(io.BytesIO(raw)).convert("RGB").resize((160, 90))
    L = im.convert("L")
    st = ImageStat.Stat(L)
    sat = ImageStat.Stat(im.convert("HSV").getchannel("S")).mean[0] / 255
    edges = L.filter(ImageFilter.FIND_EDGES)
    detail = sum(1 for p in edges.getdata() if p > 40) / (160 * 90)
    q = im.quantize(colors=5, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()
    counts = sorted(q.getcolors(), reverse=True)[:3]
    colors = ["#%02x%02x%02x" % tuple(pal[i * 3:i * 3 + 3]) for _, i in counts]
    return {"brightness": round(st.mean[0] / 255, 3), "contrast": round(min(st.stddev[0] / 128, 1), 3),
            "saturation": round(sat, 3), "detail": round(detail, 3), "colors": colors}


def collect(verbose: bool = True):
    try:
        import PIL  # noqa: F401
    except ImportError:
        print("Kapak ölçümü atlandı: Pillow kurulu değil. Kur: .venv/bin/pip install -r requirements.txt")
        return
    feed =json.loads((config.WEB_DATA_DIR / "outliers.json").read_text(encoding="utf-8"))
    items = feed.get("items", []) + feed.get("sponsored", [])
    db = Storage()
    done_ids = set(db.thumbs())
    todo = [v for v in items if not v["is_short"] and v["category"] in CREATOR and v.get("thumbnail") and v["video_id"] not in done_ids]
    todo.sort(key=lambda v: -(v["outlier"] or 0))
    http = requests.Session()
    http.headers["User-Agent"] = "trend-radar/0.1"
    ok = fail = 0
    for v in todo[:MAX_PER_RUN]:
        url = v["thumbnail"].replace("hqdefault", "mqdefault")  # hqdefault'ta siyah şeritler var
        try:
            r = http.get(url, timeout=15)
            if not r.ok:
                fail += 1
                continue
            db.save_thumb(v["video_id"], now_iso(), measure(r.content))
            ok += 1
        except (requests.RequestException, OSError, ValueError):
            fail += 1
    if verbose:
        print(f"Kapak ölçümü: {ok} yeni kapak" + (f", {fail} başarısız" if fail else "") + f" (bekleyen {max(0, len(todo) - MAX_PER_RUN)}).")
