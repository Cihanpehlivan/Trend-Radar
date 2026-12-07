"""Konu motoru (Faz 2): yapay zeka modeli kullanmadan trend konularını bulur.

Yöntem (v0):
1. Her videonun başlığından, açıklamasının ilk cümlesinden ve videoya özgü etiketlerinden 1-3
   kelimelik öbekler çıkarılır (kanalın her videoya koyduğu sabit etiketler sayılmaz).
   Dolgu kelimeleri (the, how, new, insane…) öbeğin başında/sonunda olamaz. Öbekte en az bir
   "özel ad gibi" kelime olmalı: sayı içeren (gpt-6.3, m4, 2.5) ya da İngilizce sözlükte
   olmayan (minimax, openrouter, antigravity). Böylece "math", "plan" gibi genel kelimeler elenir.
2. Patlama: bir öbeğin son penceredeki video payı / geçmişteki payı (lift). Son 72 saatte en az
   2 kanalda ve lift >= 4, ya da son 14 günde en az 3 kanalda ve lift >= 4 olan öbekler aday olur.
   Geçmişteki videoların %3'ünden fazlasında geçen öbekler (chatgpt, claude…) "her zaman var"
   sayılır, konu değildir; onların alt ürünleri (chatgpt dots, claude ultra) konu olabilir.
3. Aynı videolarda birlikte geçen öbekler tek konuda birleştirilir (minimax m4 + m4 coding).
4. Her konu için: son 72 saatte kaç kanal, momentum (outlier toplamı), önceki haftaya göre
   ivme, ilk görülme, resmi lansman, ana akım kapsamı -> aşama.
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
WORDS_PATH = Path("/usr/share/dict/words")  # Firebase'e geçerken repoya kopyalanmalı

RECENT_H = 72
PREV_H = 240           # önceki pencere: 72-240 saat arası (7 gün)
WINDOW14_H = 336
LIFT_MIN = 4.0
EVERGREEN_SHARE = 0.03
OUTLIER_CAP = 10.0
MERGE_OVERLAP = 0.6
NEW_TOPIC_DAYS = 10
REP_CHANNEL_SHARE = 0.6

# Öbeğin başında/sonunda olamayan dolgu kelimeleri
STOP = set("""
a an the and or but if of to in on for with at by from as is are was were be been being it its this that these those
i you he she we they me my your our their his her them us what which who whom why how when where than then so too very
can could should would will just now new not no yes all any some more most much many vs via into out up down over about
after before here there do does did done get got gets make made makes use using used one two three first top best free
full ultimate guide tutorial explained review insane crazy huge massive wild shocking secret real really actually finally
everything nothing everyone anyone something way ways thing things time day days week weeks year years ai video videos
watch try tried need want know think see look let lets going go goes still even only also like better worse ever never
every own don't doesn't can't won't it's i'm you're that's what's here's there's shorts short live today ago vs. part
episode ep official update updates breaking news inside behind beginners beginner complete easy fast faster simple
gave give gives giving built build builds building tested test tests testing asked ask asks told tell tells said says
turned turn turns broke break breaks beat beats killed kills changed change changes replaced replace replaces stop stops
stopped started start starts became become becomes found find finds learn learned learns taught run runs running ran
won lost hit hits dropped drop drops launched launch launches released release releases leaked leak leaks shipped ship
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
""".split())


def _load_common_words() -> set:
    if not WORDS_PATH.exists():
        return set()
    return {w for w in WORDS_PATH.read_text().split() if w.islower()}


COMMON = _load_common_words()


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


def _segments(text: str):
    text = re.sub(r"https?://\S+", " ", text.lower())
    for seg in re.split(r"[:|()\[\]!?,\"“”‘’…/]| - | — | – |#", text):
        toks = [t.strip(".'-") for t in re.findall(r"[a-z0-9][a-z0-9.\-+']*", seg)]
        toks = [re.sub(r"'s$", "", t) for t in toks if t]
        if toks:
            yield toks


def _lead(description: str) -> str:
    """Açıklamanın ilk cümlesi (linkler, sponsor blokları ve zaman damgalarından önce)."""
    first = re.split(r"\n|https?://", description or "", maxsplit=1)[0]
    return first[:200]


def extract_terms(title: str, description: str, tags: list[str], extra_stop: set) -> set[str]:
    """Başlık + açıklamanın ilk cümlesi + videoya özgü etiketler.
    (Kanalın her videoya koyduğu sabit SEO etiketleri önceden ayıklanır, bkz. _channel_tag_filter.)"""
    stop = STOP | extra_stop
    out = set()
    segs = list(_segments(title)) + list(_segments(_lead(description))) + [t for tag in tags for t in _segments(tag)]
    for toks in segs:
        for n in (1, 2, 3):
            for i in range(len(toks) - n + 1):
                gram = toks[i : i + n]
                if gram[0] in stop or gram[-1] in stop or gram[0][0].isdigit():
                    continue
                if not any(_entityish(t) for t in gram):
                    continue
                if n == 1:
                    t = gram[0]
                    # tek kelimede 4 harften kısa olanlar belirsiz (m4, o3, nsa): ancak öbek içinde sayılır
                    if t.replace(".", "").isdigit() or len(t) < 4:
                        continue
                out.add(" ".join(gram))
    return out


CHANNEL_TAG_SHARE = 0.3


def _channel_tag_filter(rows) -> dict:
    """Her kanal için 'sabit' etiketler: kanalın videolarının %30'undan fazlasında geçenler."""
    per_channel = defaultdict(Counter)
    n_videos = Counter()
    for r in rows:
        n_videos[r["channel_id"]] += 1
        for tag in {t.lower() for t in json.loads(r["tags"] or "[]")}:
            per_channel[r["channel_id"]][tag] += 1
    return {
        cid: {t for t, c in counts.items() if c / n_videos[cid] > CHANNEL_TAG_SHARE}
        for cid, counts in per_channel.items()
    }


def _load_topic_config():
    cfg = yaml.safe_load(TOPICS_CONFIG.read_text()) if TOPICS_CONFIG.exists() else {}
    merges = {name: [a.lower() for a in aliases] for name, aliases in (cfg.get("birlestir") or {}).items()}
    ignore = {t.lower() for t in (cfg.get("yoksay") or [])}
    extra_stop = {t.lower() for t in (cfg.get("ek_dolgu_kelimeler") or [])}
    return merges, ignore, extra_stop


def _hours_ago(iso: str, now: datetime) -> float:
    return (now - datetime.fromisoformat(iso.replace("Z", "+00:00"))).total_seconds() / 3600


def _display_name(term: str, titles: list[str]) -> str:
    """Öbeğin başlıklarda en sık geçen yazılışı (MiniMax M4 gibi)."""
    pat = re.compile(r"(?<![\w-])" + r"[\s\-]+".join(re.escape(w) for w in term.split()) + r"(?![\w])", re.I)
    found = Counter(m.group(0) for t in titles for m in pat.finditer(t))
    if found:
        return found.most_common(1)[0][0]
    return " ".join(w if re.search(r"\d", w) else w.capitalize() for w in term.split())


def _stage(t: dict) -> str:
    """Aşama kuralları (v0, veri biriktikçe kalibre edilecek):
    sinyal   : yeni konu, 1-2 kanal, en az bir video kanal ortalamasının 2 katı
    yukselen : 3+ kanal, ivme >= 1.5, videolar ortalama üstü
    zirve    : 3+ kanal ama ivme düşük ya da videolar artık ortalama civarı; ya da ana akım işliyor
    sonen    : son 72 saatte video yok ama 14 günde 3+ kanal vardı; ya da ivme < 0.7 ve videolar ortalama altı
    """
    med = t["median_outlier_72h"] or 0
    if t["channels_72h"] == 0:
        return "sonen" if t["channels_14d"] >= 3 else "izleniyor"
    if t["acceleration"] < 0.7 and med < 1 and t["channels_14d"] >= 3:
        return "sonen"
    if t["mainstream"] and t["channels_72h"] >= 2:
        return "zirve"
    if t["channels_72h"] <= 2:
        if t["is_new"] and t["max_outlier_72h"] >= 2:
            return "sinyal"
        return "izleniyor"
    if t["acceleration"] >= 1.5 and med >= 1:
        return "yukselen"
    return "zirve"


def analyze_topics(verbose: bool = True):
    db = Storage()
    rows, _ = score_videos(db)
    merges, ignore, extra_stop = _load_topic_config()
    alias_to_name = {a: name for name, aliases in merges.items() for a in aliases}
    now = datetime.now(timezone.utc)

    # 1) her videonun öbekleri
    fixed_tags = _channel_tag_filter(rows)
    for r in rows:
        r["h_ago"] = _hours_ago(r["published_at"], now)
        tags = [t for t in json.loads(r["tags"] or "[]") if t.lower() not in fixed_tags.get(r["channel_id"], set())]
        terms = extract_terms(r["title"], r["description"], tags, extra_stop)
        for alias in [t for t in terms if t in alias_to_name]:
            terms.discard(alias)
            terms.add("@" + alias_to_name[alias])
        r["terms"] = terms - ignore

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
        return ch, lift

    ch72, lift72 = doc_stats(RECENT_H)
    ch14, lift14 = doc_stats(WINDOW14_H)
    all_count = Counter(t for r in creator for t in r["terms"])
    old_count = Counter(t for r in creator if r["h_ago"] > NEW_TOPIC_DAYS * 24 for t in r["terms"])
    evergreen = {t for t, c in all_count.items() if c / max(len(creator), 1) >= EVERGREEN_SHARE}

    # 2) adaylar
    cands = set()
    for t in ch72:
        if len(ch72[t]) >= 2 and lift72[t] >= LIFT_MIN:
            cands.add(t)
    for t in ch14:
        if len(ch14[t]) >= 3 and lift14[t] >= LIFT_MIN:
            cands.add(t)
    cands |= {t for t in ch14 if t.startswith("@")}  # elle tanımlı konular hep aday
    cands = {t for t in cands if t.startswith("@") or t not in evergreen}
    # "claude model" gibi: her zaman var olan ad + genel kelime = konu değil
    cands = {
        t for t in cands
        if t.startswith("@") or any(w not in evergreen and w not in GENERIC and w not in STOP for w in t.split())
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
            # ortak özel kelime + videoların çoğu ortak
            if inter and any(_entityish(w) for w in tt & uu) and inter / min(len(s), len(cv)) >= MERGE_OVERLAP:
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
        best = max(ok, key=lambda t: (sum(_entityish(w) for w in t.split()), len(ch14.get(t, ())), -len(t)))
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
        mom = lambda vs: sum(min(v["outlier"] or 1.0, OUTLIER_CAP) for v in vs)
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

        outl72 = [v["outlier"] for v in r72 if v["outlier"] is not None]
        t = {
            "id": re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-"),
            "name": name,
            "aliases": aliases[:6],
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
            "is_new": old_count[c["rep"]] <= 1,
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

    config.WEB_DATA_DIR.mkdir(parents=True, exist_ok=True)
    out = {"generated_at": now_iso(), "method": "v0-burst", "items": topics}
    (config.WEB_DATA_DIR / "topics.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))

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
