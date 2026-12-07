"""Konu motoru (Faz 2): yapay zeka modeli kullanmadan trend konularını bulur.

Yöntem (v0):
1. Her videonun başlığından ve açıklamasının ilk cümlesinden 1-3 kelimelik öbekler çıkarılır.
   Video etiketleri SAYILMAZ: kanallar etiketlere o an popüler her şeyi yazıyor, konuları şişiriyordu.
   Yazılışlar önce normalleşir: "Qwen4", "Qwen-4", "Qwen 4" -> "qwen 4"; "GPT-5.5" -> "gpt 5.5".
   Dolgu kelimeleri (the, how, new, insane…) öbeğin başında/sonunda olamaz; "vs", "and" gibi
   bağlaçlar iki ayrı konuyu birleştirmesin diye öbeğin ortasında da olamaz.
   "Özel ad gibi" öbek: sayı içeren (gpt 6.3, m4) ya da İngilizce sözlükte olmayan (minimax,
   openrouter) en az bir kelime. Sözlükteki kişi adları (Scott) tek başına konu olamaz.
   Sıradan kelimelerden oluşan öbekler ("encryption") ancak daha sıkı kuralla aday olur (bkz. 2).
2. Patlama: bir öbeğin son penceredeki video payı / geçmişteki payı (lift). Son 72 saatte en az
   2 kanalda ve lift >= 4, ya da son 14 günde en az 3 kanalda ve lift >= 4 olan öbekler aday olur.
   Sıradan kelime öbekleri için: son 72 saatte 3+ kanal ve 72 saatten eski en fazla 1 video,
   ya da son 14 günde 4+ kanal ve 14 günden eski en fazla 1 video.
   Geçmişteki videoların %3'ünden fazlasında geçen öbekler (chatgpt, claude…) "her zaman var"
   sayılır, konu değildir; onların alt ürünleri (chatgpt dots, claude ultra) konu olabilir.
3. Aynı videolarda birlikte geçen öbekler tek konuda birleştirilir (minimax m4 + m4 coding).
4. Her konu için: son 72 saatte kaç kanal, momentum (her kanalın en iyi videosunun outlier'ı;
   "kanal yükselişte" videoda kanal eğilimine bölünür, "düşük güven"de 1× üstü yarıya iner,
   kanal başına bir kez; baseline'ı olmayan kanal 0.5 sayılır), önceki haftaya göre ivme,
   ilk görülme, resmi lansman, ana akım kapsamı -> aşama.
config/topics.yaml ile elle birleştirme ve yok sayma yapılabilir.
"""
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import median

import yaml

from . import config
from .analysis import score_videos, tier
from .storage import Storage, now_iso

TOPICS_CONFIG = config.ROOT / "config" / "topics.yaml"
# İngilizce sözlük: önce repodaki kopya (Windows/Firebase), yoksa macOS'taki.
WORDS_PATH = next(
    (p for p in (config.ROOT / "config" / "words.txt", Path("/usr/share/dict/words")) if p.exists()),
    Path("/usr/share/dict/words"),
)

RECENT_H = 72
PREV_H = 240           # önceki pencere: 72-240 saat arası (7 gün)
WINDOW14_H = 336
LIFT_MIN = 4.0
EVERGREEN_SHARE = 0.03
OUTLIER_CAP = 10.0
MERGE_OVERLAP = 0.6
NEW_TOPIC_DAYS = 10
REP_CHANNEL_SHARE = 0.6
SIGNAL_OUTLIER_MIN = 1.5   # sinyal: yeni konu, 1-2 kanal, en iyi video bu kadar ortalama üstü
FRESH_WAVE_H = 120         # ilk görülmesi bundan yeni olan konu "taze dalga" sayılır
RISING_MEDIAN_MIN = 0.8    # yükselen: son 72 saat medyan outlier eşiği (çok yeni videolarda gürültülü)
NO_OUTLIER_VALUE = 0.5     # baseline'ı henüz olmayan kanalın videosu momentuma bu kadar katkı yapar
LOW_CONF_SHRINK = 0.5      # düşük güvenli videonun 1×'in üstündeki kısmı bu oranla sayılır
PLAIN_MIN_CHANNELS_72H = 3  # sıradan kelime öbeği için gereken kanal sayısı
PLAIN_MAX_HISTORY = 1       # ... ve 72 saatten eski en fazla bu kadar video
# Öbeğin içinde de olamayan bağlaçlar (iki ayrı konuyu tek öbekte birleştirmesin)
JOINERS = {"vs", "vs.", "versus", "and", "or", "with", "than", "&", "beats", "or"}

# Öbeğin başında/sonunda olamayan dolgu kelimeleri
STOP = set("""
a an the and or but if of to in on for with at by from as is are was were be been being it its this that these those
i you he she we they me my your our their his her them us what which who whom why how when where than then so too very
can could should would will just now new not no yes all any some more most much many vs via into out up down over about
after before here there do does did done get got gets make made makes use using used one two three first top best free
full ultimate guide tutorial explained review insane crazy huge massive wild shocking secret real really actually finally
everything nothing everyone anyone something way ways thing things time day days week weeks year years ai video videos
watch try tried need want know think see look let lets going go goes still even only also like better worse ever never
every own don't doesn't can't won't it's i'm you're that's what's here's there's shorts short today ago vs. part
episode ep official update updates breaking news inside behind beginners beginner complete easy faster simple
gave give gives giving built build builds building tested test tests testing asked ask asks told tell tells said says
turned turn turns broke break breaks beat beats killed kills changed change changes replaced replace replaces stop stops
stopped started start starts became become becomes found find finds learn learned learns taught run runs running ran
cracks won lost hit hits dropped drop drops launched launch launches released release releases leaked leak leaks shipped ship
ships quit fired hired hacked cracked solved solve solves explains explain crushes crushed destroys destroyed takes took
take shows show showed reveals revealed reveal announces announced announce wants needs means works work worked tries
let's i've we've you've i'll we'll you'll he's she's they're we're isn't aren't wasn't didn't
january february march april may june july august september october november december monday tuesday wednesday
thursday friday saturday sunday christmas thanksgiving holiday holidays black cyber deals deal sale discount
""".split())

# Genel ama modern kelimeler: öbekte olabilir ama öbeği tek başına "özel ad" yapmaz
GENERIC = set("""
online app apps website websites email youtube workflow workflows agent agents agentic coding coder code prompt prompts
model models llm llms tool tools chatbot chatbots startup startups saas api apis dev devs developers developer software
automation automations ai-powered openai's google's anthropic's vs vibe ui ux mcp rag gpu gpus cpu tech podcast interview
frontend backend fullstack bitcoin crypto cryptocurrency blockchain benchmark benchmarks dataset datasets plugin plugins
livestream livestreams smartphone smartphones laptop laptops homepage login signup webinar download downloads upload
uploads emoji metaverse fintech nft nfts deepfake deepfakes ebook hashtag subreddit vlog vlogs captcha chatgpt-like
opensource open-source powered fine-tuning finetuning dashboard dashboards chrome extension
""".split())


def _load_words():
    if not WORDS_PATH.exists():
        return set(), set()
    words = WORDS_PATH.read_text(encoding="utf-8").split()
    common = {w for w in words if w.islower()}
    # Sözlükte yalnızca büyük harfle geçenler: kişi/yer adları (Scott, Tesla). Tek başına konu olamaz.
    names = {w.lower() for w in words if w[:1].isupper()} - common
    return common, names


COMMON, NAMES = _load_words()


def _is_common(tok: str) -> bool:
    if tok in GENERIC or tok in STOP:
        return True
    if tok in COMMON:
        return True
    for suf, rep in (("ies", "y"), ("es", ""), ("s", ""), ("ed", ""), ("ed", "e"), ("ing", ""), ("ing", "e"), ("er", ""), ("ers", "")):
        if tok.endswith(suf) and tok[: -len(suf)] + rep in COMMON:
            return True
    return False


def _entityish(tok: str) -> bool:
    return bool(re.search(r"\d", tok)) or not _is_common(tok)


def _norm_tokens(raw: str) -> list[str]:
    """Bir kelimeyi normal biçime çevirir: tire ile bölünür, harf+sayı ayrılır.
    "qwen4-35b" -> qwen 4 35b, "gpt-5.5" -> gpt 5.5, "ml-kem" -> ml kem. Kısa ön ekler (m4, o3, h100) korunur."""
    out = []
    for part in raw.split("-"):
        part = part.strip(".'+")
        if not part:
            continue
        m = re.fullmatch(r"([a-z]{3,})(\d[\d.]*)", part)
        out += [m.group(1), m.group(2)] if m else [part]
    return out


def _segments(text: str):
    text = re.sub(r"https?://\S+", " ", text.lower()).replace("’", "'").replace("‘", "'")
    for seg in re.split(r"[:|()\[\]!?,\"“”…/]| - | — | – |#", text):
        toks = []
        for raw in re.findall(r"[a-z0-9][a-z0-9.\-+']*", seg):
            raw = re.sub(r"'s$", "", raw.strip(".'-"))
            toks += _norm_tokens(raw)
        if toks:
            yield toks


def _lead(description: str) -> str:
    """Açıklamanın ilk cümlesi (linkler, sponsor blokları ve zaman damgalarından önce)."""
    first = re.split(r"\n|https?://", description or "", maxsplit=1)[0]
    return first[:200]


def is_plain(term: str) -> bool:
    """Öbekte hiç "özel ad gibi" kelime yok mu (encryption, tinsel alpha)?"""
    return not term.startswith("@") and not any(_entityish(w) for w in term.split())


def extract_terms(title: str, description: str, extra_stop: set = frozenset()) -> set[str]:
    """Başlık + açıklamanın ilk cümlesinden 1-3 kelimelik öbekler (etiketler kullanılmaz)."""
    stop = STOP | extra_stop
    out = set()
    for toks in list(_segments(title)) + list(_segments(_lead(description))):
        for n in (1, 2, 3):
            for i in range(len(toks) - n + 1):
                gram = toks[i : i + n]
                if gram[0] in stop or gram[-1] in stop or gram[0][0].isdigit():
                    continue
                if any(t in JOINERS for t in gram):
                    continue
                if all(t in GENERIC or t in stop for t in gram):
                    continue
                if n == 1:
                    t = gram[0]
                    # tek kelimede 4 harften kısa olanlar belirsiz (m4, o3, nsa): ancak öbek içinde sayılır
                    if t.replace(".", "").isdigit() or len(t) < 4 or t in NAMES:
                        continue
                    if is_plain(t) and len(t) < 6:
                        continue
                out.add(" ".join(gram))
    return out


def _load_topic_config():
    cfg = yaml.safe_load(TOPICS_CONFIG.read_text(encoding="utf-8")) if TOPICS_CONFIG.exists() else {}
    merges = {name: [a.lower() for a in aliases] for name, aliases in (cfg.get("birlestir") or {}).items()}
    ignore = {t.lower() for t in (cfg.get("yoksay") or [])}
    extra_stop = {t.lower() for t in (cfg.get("ek_dolgu_kelimeler") or [])}
    return merges, ignore, extra_stop


def _hours_ago(iso: str, now: datetime) -> float:
    return (now - datetime.fromisoformat(iso.replace("Z", "+00:00"))).total_seconds() / 3600


def _display_name(term: str, titles: list[str]) -> str:
    """Öbeğin başlıklarda en sık geçen yazılışı (MiniMax M4 gibi)."""
    pat = re.compile(r"(?<![\w-])" + r"[\s\-]*".join(re.escape(w) for w in term.split()) + r"(?![\w])", re.I)
    found = Counter(m.group(0) for t in titles for m in pat.finditer(t))
    if found:
        return found.most_common(1)[0][0]
    return " ".join(w if re.search(r"\d", w) else w.capitalize() for w in term.split())


def _stage(t: dict) -> str:
    """Aşama kuralları (v0, veri biriktikçe kalibre edilecek):
    sinyal   : yeni konu, 1-2 kanal, en iyi video kanal ortalamasının 1.5 katı
    yukselen : 3+ kanal ve dalga taze (ilk görülme 5 günden yeni ya da önceki haftada neredeyse yok);
               ya da ivme >= 1.5 ve videolar ortalama civarı/üstü (medyan >= 0.8)
    zirve    : 3+ kanal, daha önce de konuşulmuş ama ivme düştü; ya da ana akım işliyor
    sonen    : son 72 saatte video yok ama 14 günde 3+ kanal vardı; ya da ivme < 0.7 ve videolar ortalama altı
    Çok yeni videoların outlier'ı gürültülü olduğu için taze bir dalga medyana bakılmadan yükselen sayılır.
    """
    med = t["median_outlier_72h"] or 0
    first_h = _hours_ago(t["first_seen"], datetime.now(timezone.utc)) if t["first_seen"] else 0
    fresh = first_h <= FRESH_WAVE_H or t["momentum_prev"] < 1
    if t["channels_72h"] == 0:
        return "sonen" if t["channels_14d"] >= 3 else "izleniyor"
    if t["acceleration"] < 0.7 and med < 1 and t["channels_14d"] >= 3:
        return "sonen"
    if t["mainstream"] and t["channels_72h"] >= 2 and not fresh:
        return "zirve"
    if t["channels_72h"] <= 2:
        if t["is_new"] and t["max_outlier_72h"] >= SIGNAL_OUTLIER_MIN:
            return "sinyal"
        return "izleniyor"
    if fresh:
        return "yukselen"
    if t["acceleration"] >= 1.5 and med >= RISING_MEDIAN_MIN:
        return "yukselen"
    return "zirve"


def topic_outlier(v: dict):
    """Konu hesabında kullanılan outlier: videonun ham skoru, iki düzeltmeyle (analysis.py etiketleri).
    - Kanal yükselişte: skor kanalın güncel eğilimine bölünür (kanalın tamamı yükseliyorsa tek video sinyali değildir).
    - Düşük güven (az örnek / küçük normal): 1×'in üstündeki kısım LOW_CONF_SHRINK ile küçültülür.
    Ekranda videonun ham skoru gösterilmeye devam eder."""
    o = v.get("outlier")
    if o is None:
        return None
    if v.get("channel_rising") and v.get("channel_trend"):
        o = o / v["channel_trend"]
    if v.get("low_confidence") and o > 1:
        o = 1 + (o - 1) * LOW_CONF_SHRINK
    return o


def add_video_terms(rows: list[dict], now: datetime):
    """Her videoya öbeklerini (r["terms"]) ve yaşını (r["h_ago"]) ekler. Konu motoru ve değerlendirme ortak kullanır."""
    merges, ignore, extra_stop = _load_topic_config()
    alias_to_name = {a: name for name, aliases in merges.items() for a in aliases}
    for r in rows:
        r["h_ago"] = _hours_ago(r["published_at"], now)
        terms = extract_terms(r["title"], r["description"], extra_stop)
        for alias in [t for t in terms if t in alias_to_name]:
            terms.discard(alias)
            terms.add("@" + alias_to_name[alias])
        r["terms"] = terms - ignore


def analyze_topics(verbose: bool = True):
    db = Storage()
    rows, _ = score_videos(db)
    now = datetime.now(timezone.utc)

    # 1) her videonun öbekleri
    add_video_terms(rows, now)

    creator = [r for r in rows if r["category"] not in config.NON_CREATOR_CATEGORIES and not r["sponsored"]]
    others = [r for r in rows if r["category"] in config.NON_CREATOR_CATEGORIES]

    def doc_stats(window_h):
        recent = [r for r in creator if r["h_ago"] <= window_h]
        older = [r for r in creator if r["h_ago"] > window_h]
        ch, n_recent, n_old = defaultdict(set), Counter(), Counter()
        for r in recent:
            for t in r["terms"]:
                ch[t].add(r["channel_id"])
                n_recent[t] += 1
        for r in older:
            for t in r["terms"]:
                n_old[t] += 1
        lift = {t: (n_recent[t] / max(len(recent), 1)) / ((n_old[t] + 0.5) / max(len(older), 1)) for t in ch}
        return ch, lift, n_old

    ch72, lift72, hist72 = doc_stats(RECENT_H)
    ch14, lift14, hist14 = doc_stats(WINDOW14_H)
    all_count = Counter(t for r in creator for t in r["terms"])
    old_count = Counter(t for r in creator if r["h_ago"] > NEW_TOPIC_DAYS * 24 for t in r["terms"])
    evergreen = {t for t, c in all_count.items() if c / max(len(creator), 1) >= EVERGREEN_SHARE}
    # kelime düzeyinde "her zaman var" (claude, gemini): unigram olarak öbek çıkmasa bile
    word_count = Counter(w for r in creator for w in {w for toks in _segments(r["title"]) for w in toks})
    evergreen_words = {w for w, c in word_count.items() if c / max(len(creator), 1) >= EVERGREEN_SHARE}

    # 2) adaylar
    cands = set()
    for t in ch72:
        if is_plain(t):
            # sıradan kelimeler: neredeyse hiç geçmişi olmayan ve 3+ kanalın aynı anda kullandığı öbekler
            if len(ch72[t]) >= PLAIN_MIN_CHANNELS_72H and hist72[t] <= PLAIN_MAX_HISTORY:
                cands.add(t)
        elif len(ch72[t]) >= 2 and lift72[t] >= LIFT_MIN:
            cands.add(t)
    for t in ch14:
        if is_plain(t):
            if len(ch14[t]) >= PLAIN_MIN_CHANNELS_72H + 1 and hist14[t] <= PLAIN_MAX_HISTORY:
                cands.add(t)
        elif len(ch14[t]) >= 3 and lift14[t] >= LIFT_MIN:
            cands.add(t)
    cands |= {t for t in ch14 if t.startswith("@")}  # elle tanımlı konular hep aday
    cands = {t for t in cands if t.startswith("@") or t not in evergreen}
    # "claude model" gibi: her zaman var olan ad + genel kelime = konu değil
    cands = {
        t for t in cands
        if t.startswith("@") or any(w not in evergreen_words and w not in GENERIC and w not in STOP for w in t.split())
    }

    # 3) birleştirme (son 14 gündeki video kümelerinin örtüşmesine göre)
    sets14 = defaultdict(set)
    for r in creator:
        if r["h_ago"] <= WINDOW14_H:
            for t in r["terms"] & cands:
                sets14[t].add(r["id"])
    order = sorted(cands, key=lambda t: (not t.startswith("@"), -len(ch14.get(t, ())), -len(t.split()), t))
    clusters = []  # [{rep, terms, vids}]

    def related(t, c):
        """Öbek t, c kümesine katılmalı mı?"""
        s, cv = sets14[t], c["vids"]
        inter = len(s & cv)
        tt = set(t.split())
        squash = lambda x: re.sub(r"[\s\-]", "", x)
        for u in c["terms"]:
            if squash(t) == squash(u):  # "qwen 4" = "qwen4" = "qwen-4"
                return True
            uu = set(u.split())
            small = tt if len(tt) <= len(uu) else uu
            # aynı adın uzun/kısa hali: "gemini neon" ⊂ "gemini 4 neon", "m4" ⊂ "minimax m4"
            if (tt <= uu or uu <= tt) and (len(small) >= 2 or any(re.search(r"\d", w) for w in small)):
                return True
            # ortak özel kelime (her zaman var olan "gemini", "4" değil) + videoların çoğu ortak
            shared = {w for w in tt & uu if _entityish(w) and w not in evergreen_words and not re.fullmatch(r"[\d.]+", w)}
            if inter and shared and inter / min(len(s), len(cv)) >= MERGE_OVERLAP:
                return True
        # ortak kelime yok: ancak videoların yarısından fazlası aynıysa (haber derlemeleri karışmasın)
        return inter >= 2 and inter / len(s | cv) >= 0.5

    for t in order:
        if not sets14[t]:
            continue
        for c in clusters:
            if related(t, c):
                c["terms"].append(t)
                c["vids"] |= sets14[t]
                break
        else:
            clusters.append({"rep": t, "terms": [t], "vids": set(sets14[t])})

    for c in clusters:
        if c["rep"].startswith("@"):
            continue
        top = max(len(ch14.get(t, ())) for t in c["terms"])
        ok = [t for t in c["terms"] if len(ch14.get(t, ())) >= REP_CHANNEL_SHARE * top]
        # önce özel ad kelimesi sayısı, sonra yenilik (geçmişi az olan), sonra yayılım, sonra daha açıklayıcı (uzun)
        best = max(ok, key=lambda t: (sum(_entityish(w) for w in t.split()), old_count[t] <= 1,
                                      len(ch14.get(t, ())), len(t.split())))
        c["terms"].remove(best)
        c["terms"].insert(0, best)
        c["rep"] = best

    # 4) konu metrikleri
    by_id = {r["id"]: r for r in rows}
    creator_ids = {r["id"] for r in creator}
    term_index = defaultdict(set)
    for r in rows:
        for t in r["terms"]:
            term_index[t].add(r["id"])

    topics = []
    for c in clusters:
        vid_ids = set().union(*(term_index[t] for t in c["terms"]))
        cv = [by_id[i] for i in vid_ids if i in creator_ids]
        cv_ids = {v["id"] for v in cv}
        r72 = [v for v in cv if v["h_ago"] <= RECENT_H]
        prev = [v for v in cv if RECENT_H < v["h_ago"] <= PREV_H]
        w14 = [v for v in cv if v["h_ago"] <= WINDOW14_H]
        def mom(vs):
            """Her kanal bir kez sayılır (en iyi videosuyla): çok video atan tek kanal konuyu şişirmesin."""
            best = {}
            for v in vs:
                o = topic_outlier(v)
                o = o if o is not None else NO_OUTLIER_VALUE
                best[v["channel_id"]] = max(best.get(v["channel_id"], 0), min(o, OUTLIER_CAP))
            return sum(best.values())
        mom72, mom_prev = mom(r72), mom(prev)
        acceleration = (mom72 + 0.5) / (mom_prev * RECENT_H / (PREV_H - RECENT_H) + 0.5)
        rep_vids = [by_id[i] for i in term_index[c["rep"]]]
        first_seen = min((v["published_at"] for v in rep_vids if v["id"] in creator_ids), default=None)

        # resmi kanal ve ana akım eşleşmesi: yanlış eşleşmeyi azaltmak için çok kelimeli öbekler + temsilci
        strict_terms = {c["rep"]} | {t for t in c["terms"] if " " in t or t.startswith("@")}
        official = sorted(v["published_at"] for v in others if v["category"] == "resmi" and v["h_ago"] <= 30 * 24 and v["terms"] & strict_terms)
        mainstream = any(v["category"] == "anaakim" and v["h_ago"] <= 7 * 24 and v["terms"] & strict_terms for v in others)

        titles = [v["title"] for v in w14] or [v["title"] for v in cv]
        name = c["rep"][1:] if c["rep"].startswith("@") else _display_name(c["rep"], titles)
        aliases = []
        for t in c["terms"][1:]:
            n = t[1:] if t.startswith("@") else _display_name(t, titles)
            if n.lower() != name.lower() and n not in aliases:
                aliases.append(n)

        # kanal başına en iyi video: tek kanalın çok sayıda videosu medyanı çarpıtmasın
        per_ch = {}
        for v in r72:
            o = topic_outlier(v)
            if o is not None:
                per_ch[v["channel_id"]] = max(per_ch.get(v["channel_id"], 0), o)
        outl72 = list(per_ch.values())
        t = {
            "id": re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-"),
            "name": name,
            "aliases": aliases[:6],
            "terms": list(c["terms"]),  # tahmin günlüğü videoları bu öbeklerle eşler
            "channels_72h": len({v["channel_id"] for v in r72}),
            "channels_14d": len({v["channel_id"] for v in w14}),
            "videos_72h": len(r72),
            "videos_14d": len(w14),
            "momentum_72h": round(mom72, 1),
            "momentum_prev": round(mom_prev, 1),
            "acceleration": round(acceleration, 2),
            "median_outlier_72h": round(median(outl72), 2) if outl72 else None,
            "max_outlier_72h": max(outl72, default=0),
            "first_seen": first_seen,
            "is_new": old_count[c["rep"]] <= 1 or any(old_count[x] <= 1 and len(ch72.get(x, ())) >= 2 for x in c["terms"]),
            "official_launch": official[0] if official else None,
            "mainstream": mainstream,
        }
        t["stage"] = _stage(t)
        t["score"] = round(mom72 if t["stage"] != "sonen" else mom(w14), 1)

        timeline_src = [by_id[i] for i in vid_ids if by_id[i]["h_ago"] <= WINDOW14_H]
        timeline_src = [v for v in timeline_src if v["id"] in cv_ids or (v["category"] in config.NON_CREATOR_CATEGORIES and v["terms"] & strict_terms)]
        t["videos"] = [
            {
                "video_id": v["id"], "url": f"https://www.youtube.com/watch?v={v['id']}", "title": v["title"],
                "thumbnail": v["thumbnail"], "channel": v["channel_name"], "handle": v["handle"],
                "category": v["category"], "channel_tier": tier(v["subscribers"]), "published_at": v["published_at"],
                "views": v["views"], "outlier": v["outlier"], "is_short": bool(v["is_short"]),
            }
            for v in sorted(timeline_src, key=lambda v: v["published_at"])
        ]
        if t["videos"]:
            topics.append(t)

    stage_order = {"sinyal": 0, "yukselen": 1, "zirve": 2, "sonen": 3, "izleniyor": 4}
    topics.sort(key=lambda t: (stage_order[t["stage"]], -t["score"]))
    # aynı id'ye düşen konuları tekilleştir
    seen, unique = set(), []
    for t in topics:
        if t["id"] not in seen:
            seen.add(t["id"])
            unique.append(t)
    topics = unique

    out = {"generated_at": now_iso(), "method": "v1-burst", "items": topics}
    config.write_json(config.WEB_DATA_DIR / "topics.json", out)
    db.record_predictions(topics, out["generated_at"])  # tahmin günlüğü (collector/evaluate.py)

    if verbose:
        counts = Counter(t["stage"] for t in topics)
        print(f"{len(topics)} konu: " + ", ".join(f"{k} {counts[k]}" for k in stage_order))
        for t in topics:
            if t["stage"] == "izleniyor":
                continue
            print(f"  [{t['stage']:<8}] {t['name'][:34]:<34} kanal72={t['channels_72h']} kanal14={t['channels_14d']} "
                  f"mom={t['momentum_72h']:<5} ivme={t['acceleration']:<5} medOut={t['median_outlier_72h']} "
                  f"{'YENİ ' if t['is_new'] else ''}{'RESMİ ' if t['official_launch'] else ''}{'ANAAKIM' if t['mainstream'] else ''}"
                  f"{'  ~ ' + ', '.join(t['aliases'][:3]) if t['aliases'] else ''}")
