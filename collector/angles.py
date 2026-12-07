"""Video açısı (hikâye kalıbı) ve otorite tespiti. Kural tabanlı, yalnız başlığa bakar (yapay zeka yok).

Açı = videonun izleyiciye verdiği vaat: "yeni ne çıktı", "hangisi daha iyi", "bedavaya nasıl", "ben kurdum"…
Bir başlık birden çok açıya uyabilir; ANGLES sırası önceliktir (ilk eşleşen birincil açıdır).
"""
import re

# (anahtar, ad, açıklama, desen)
ANGLES = [
    ("otorite", "Otorite / konuk", "Tanınmış şirketten ya da kişiden konuşma, röportaj",
     None),  # authority() ile belirlenir
    ("karsilastirma", "Karşılaştırma", "X mi Y mi, fiyat/performans kıyası",
     r"\b(vs\.?|versus|compared?|comparison|battle|showdown|which is better|beats?|better than|faster than|cheaper than)\b|\$\d+\s*vs"),
    ("ucretsiz", "Ücretsiz alternatif", "Bedava, açık kaynak, abonelik yok",
     r"\b(free|open[- ]source|no subscription|for \$?0|without paying|zero cost|local(ly)?|offline)\b"),
    ("kurdum", "Kurdum / yaptım", "Bir şeyi baştan sona kurma hikâyesi",
     r"\b(i|we) (built|rebuilt|made|created|cloned|automated|coded|replaced|vibe[- ]coded)\b|\bbuilt me\b|\bbuild(ing)? (a|an|my|your)\b|\bclone[ds]?\b"),
    ("para", "Para / fırsat", "Gelir, otomatik kazanç, iş fırsatı",
     r"\$\d+[kK]?\s*/\s*(day|month|mo|week)|\bmake (money|\$)|\bpassive income\b|\bon autopilot\b|\bside hustle\b|\bper (day|month)\b"),
    ("deney", "Denedim / test", "Kendi deneyimi, test, inceleme",
     r"\bi (tested|tried|used|let|gave|asked|spent|ran)\b|\b(tested|honest review|review|hands[- ]on|first look|first impressions?|after \d+ (days|weeks|hours))\b"),
    ("lansman", "Lansman haberi", "Yeni çıktı, duyuruldu, ilk bakış",
     r"\bjust (dropped|released|launched|announced|changed|got|killed|shipped)\b|\b(is|are) (here|out|live)\b|\b(new|introducing|announced|released|launch(es|ed)?|update|leaked?)\b|\bcan now\b|\bnow (can|has|does)\b|\b(different|changed) now\b"),
    ("rehber", "Rehber / kurs", "Nasıl yapılır, eksiksiz anlatım",
     r"\b(how to|tutorial|guide|course|learn|master(class)?|explained|step[- ]by[- ]step|for beginners|crash course|in \d+ (min|mins|minutes)|full|complete|everything you need|best way|the right way|examples|use cases|how .{3,30} (is|are) using)\b"),
    ("liste", "Liste", "N araç, N yol, N ipucu",
     r"^\s*\d+\s|\b\d+ (ways|tips|tools|things|features|hidden|reasons|apps|prompts|use cases|skills|mistakes|rules|ai tools|websites)\b"),
    ("uyari", "Uyarı / tartışma", "Tehlike, hata, gerçek yüz, drama",
     r"\b(stop|don'?t|warning|never|mistakes?|wrong|dead|is over|killed|truth|exposed|scam|slop|problem|danger(ous)?|worst|fail(ed|s)?|lied|broke)\b"),
    ("yaratici", "Yaratıcı / anlatı", "Kısa film, klip, hikâye",
     r"\b(short film|film|music video|story|trailer|animation|animated|cinematic|folk|horror)\b"),
    ("sok", "Şaşırtıcı iddia", "İnanılmaz, çılgın, kimse beklemiyordu",
     r"\b(insane|crazy|wild|ridiculous|shocking|unbelievable|mind[- ]?blowing|cracked|biggest|a mess|f\*+ed|completely|nothing like|secretly|hiding|game[- ]?changer)\b|\?!"),
    ("gorus", "Görüş / analiz", "Neden, ne anlama geliyor, gelecek",
     r"\b(why|the future of|what (happens|it means|this means)|worth it|the real|my thoughts|opinion|predictions?|the end of|era|changes everything|nobody is talking)\b"),
]
ANGLE_LABEL = {k: n for k, n, _, _ in ANGLES}
ANGLE_DESC = {k: d for k, _, d, _ in ANGLES}
_RX = [(k, re.compile(p, re.I)) for k, _, _, p in ANGLES if p]

ORGS = ["Anthropic", "OpenAI", "Google", "DeepMind", "SpaceX", "Meta", "NVIDIA", "Nvidia", "Microsoft", "Apple", "Tesla",
        "xAI", "Y Combinator", "YC", "a16z", "Stanford", "MIT", "Amazon", "AWS", "Vercel", "Cursor", "Hugging Face",
        "Mistral", "Perplexity", "Netflix", "Stripe", "Shopify", "GitHub", "Figma", "Replit", "Cognition"]
_ORG_RX = re.compile(r"\b(" + "|".join(re.escape(o) for o in ORGS) + r")\b")
# "Konuşma başlığı — Ad Soyad, Şirket" (konferans kanalları) ya da "… | Ad Soyad"
_TALK_RX = re.compile(r"[—–|]\s*([A-Z][\w'.-]+(?:\s+[A-Z][\w'.-]+){1,2})(?:\s*,\s*([^,|—–]{2,40}))?\s*$")
_NOT_PERSON = re.compile(r"\b(GPT|Claude|Gemini|Code|Agents?|Horror|Guide|Tutorial|Install|Make|Your|Own|Outage|Review|Explained|"
                         r"Update|Full|Short|Film|News|Live|Podcast|Episode|Part|Edition|Course|Free|Studio|Design)\b")
_ROLE_RX = re.compile(r"\b(engineer|ceo|cto|founder|co-?founder|researcher|scientist|head of|lead|insider|employee|ex-[A-Za-z]+|former)\b", re.I)
_INTERVIEW_RX = re.compile(r"\b(interview|podcast|fireside|keynote|talk|conversation with|with [A-Z][a-z]+ [A-Z][a-z]+)\b")


def authority(title: str) -> str | None:
    """Başlıkta otorite izi: konferans konuşması, rol + şirket, röportaj. Etiket metni döner ya da None."""
    m = _TALK_RX.search(title)
    if m:
        who, org = m.group(1), (m.group(2) or "").strip()
        # "— Claude Code", "| Folk Horror", "– EASY Install Guide" gibi ürün/tür adlarını ele
        if not (_NOT_PERSON.search(who) or re.search(r"\b[A-Z]{2,}\b", who)):
            return f"{who}, {org}" if org else who
    org = _ORG_RX.search(title)
    if org and _ROLE_RX.search(title):
        return f"{org.group(1)} {_ROLE_RX.search(title).group(1).lower()}"
    if org and _INTERVIEW_RX.search(title):
        return org.group(1)
    return None


def classify(title: str) -> list[str]:
    """Başlığa uyan açılar, öncelik sırasıyla. Hiçbiri uymazsa ["diger"]."""
    out = ["otorite"] if authority(title) else []
    out += [k for k, rx in _RX if rx.search(title)]
    return out or ["diger"]


ANGLE_LABEL["diger"] = "Diğer"
ANGLE_DESC["diger"] = "Belirgin bir kalıba uymayan başlık"
