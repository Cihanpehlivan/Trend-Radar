"""Veritabanı katmanı. Tüm okuma/yazma buradan geçer.

Şimdilik SQLite. Firebase'e geçerken sadece bu dosya Firestore'a uyarlanacak.
"""
import json
import sqlite3
from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo

from .config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS channels (
    id TEXT PRIMARY KEY,
    handle TEXT,
    name TEXT,
    category TEXT,
    active INTEGER DEFAULT 1,
    subscribers INTEGER,
    video_count INTEGER,
    view_count INTEGER,
    uploads_playlist TEXT,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS videos (
    id TEXT PRIMARY KEY,
    channel_id TEXT REFERENCES channels(id),
    title TEXT,
    description TEXT,
    published_at TEXT,
    duration_s INTEGER,
    is_short INTEGER,
    live_status TEXT,      -- none / live / upcoming / was_live
    tags TEXT,             -- JSON liste
    thumbnail TEXT,
    first_seen_at TEXT,
    sponsored INTEGER DEFAULT 0,  -- YouTube "ücretli tanıtım" bayrağı
    short_checked INTEGER DEFAULT 0  -- 1: Shorts olup olmadığı youtube.com/shorts ile doğrulandı
);
CREATE INDEX IF NOT EXISTS idx_videos_channel ON videos(channel_id, published_at);
CREATE INDEX IF NOT EXISTS idx_videos_published ON videos(published_at);
CREATE TABLE IF NOT EXISTS snapshots (
    video_id TEXT REFERENCES videos(id),
    taken_at TEXT,
    views INTEGER,
    likes INTEGER,
    comments INTEGER,
    PRIMARY KEY (video_id, taken_at)
);
-- Tahmin günlüğü: her gün, konu motorunun o günkü son çıktısı (aşama + ölçüler).
-- 7 gün sonra "tuttu mu" diye collector/evaluate.py ile kontrol edilir.
CREATE TABLE IF NOT EXISTS predictions (
    day TEXT,              -- UTC tarih (YYYY-AA-GG)
    topic_id TEXT,
    recorded_at TEXT,      -- o günkü son kayıt anı: değerlendirme penceresi buradan başlar
    name TEXT,
    stage TEXT,
    terms TEXT,            -- JSON: konunun öbekleri (videoları eşlemek için)
    channels_72h INTEGER,
    channels_14d INTEGER,
    momentum_72h REAL,
    median_outlier_72h REAL,
    is_new INTEGER,
    PRIMARY KEY (day, topic_id)
);
-- Türkçe boşluk kontrolü önbelleği (collector/turkce.py): konu başına en fazla günde bir arama
CREATE TABLE IF NOT EXISTS tr_checks (
    topic_id TEXT PRIMARY KEY,
    checked_at TEXT,
    query TEXT,
    status TEXT,           -- yok / az / var
    count INTEGER,
    videos TEXT            -- JSON: bulunan Türkçe videolar
);
-- Masaüstü bildirimi (collector/notify.py): hangi konu hangi aşamada bildirildi
CREATE TABLE IF NOT EXISTS notified (
    topic_id TEXT,
    stage TEXT,
    notified_at TEXT,
    PRIMARY KEY (topic_id, stage)
);
-- İzleyici soruları (collector/yorumlar.py): patlayan videoların yorumlarındaki sorular
CREATE TABLE IF NOT EXISTS comment_qs (
    video_id TEXT PRIMARY KEY,
    fetched_at TEXT,
    status TEXT,           -- ok / kapali (yorumlar kapalı) / hata
    total INTEGER,         -- okunan yorum sayısı
    questions TEXT         -- JSON: [{text, likes}]
);
-- Arama önerileri (collector/arama.py): YouTube otomatik tamamlama, konu başına günde bir
CREATE TABLE IF NOT EXISTS search_suggest (
    topic_id TEXT PRIMARY KEY,
    checked_at TEXT,
    query TEXT,
    status TEXT,           -- tr (Türkçe aramada iz var) / genel / yok
    tr TEXT,               -- JSON: Türkçe öneriler
    en TEXT                -- JSON: İngilizce öneriler
);
-- Kapak ölçümleri (collector/kapak.py): yerel görüntü ölçümü, yapay zeka yok
CREATE TABLE IF NOT EXISTS thumbs (
    video_id TEXT PRIMARY KEY,
    measured_at TEXT,
    brightness REAL,       -- 0-1 ortalama parlaklık
    contrast REAL,         -- 0-1 parlaklık standart sapması
    saturation REAL,       -- 0-1 ortalama doygunluk
    detail REAL,           -- 0-1 kenar yoğunluğu (yazı/öğe kalabalığı)
    colors TEXT            -- JSON: baskın 3 renk (#rrggbb)
);
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT,
    started_at TEXT,
    finished_at TEXT,
    quota_used INTEGER,
    note TEXT
);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class Storage:
    def __init__(self, path=DB_PATH):
        path.parent.mkdir(parents=True, exist_ok=True)
        # Aynı anda iki süreç (saatlik tur + "Şimdi tara" ya da analiz) veritabanını kullanabilir:
        # WAL modunda okuyanlar yazanı beklemez; yazan diğerini 60 sn'ye kadar bekler.
        self.db = sqlite3.connect(path, timeout=60)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self._migrate()

    def _migrate(self):
        cols = {r["name"] for r in self.db.execute("PRAGMA table_info(videos)")}
        if "sponsored" not in cols:
            self.db.execute("ALTER TABLE videos ADD COLUMN sponsored INTEGER DEFAULT 0")
        if "short_checked" not in cols:
            self.db.execute("ALTER TABLE videos ADD COLUMN short_checked INTEGER DEFAULT 0")
        self.db.commit()

    def commit(self):
        self.db.commit()

    # --- kanallar ---
    def sync_channel_config(self, channels: list[dict]):
        """channels.yaml'daki kanalları (ad, kategori, aktiflik) veritabanına yansıt."""
        for c in channels:
            self.db.execute(
                """INSERT INTO channels (id, handle, name, category, active) VALUES (?,?,?,?,?)
                   ON CONFLICT(id) DO UPDATE SET handle=excluded.handle, category=excluded.category,
                   active=excluded.active""",
                (c["id"], c["handle"], c["ad"], c["kategori"], 1 if c.get("aktif", True) else 0),
            )
        # channels.yaml'dan silinen kanallar pasife alınır (verisi silinmez).
        ids = [c["id"] for c in channels]
        if ids:
            self.db.execute(f"UPDATE channels SET active=0 WHERE id NOT IN ({','.join('?' * len(ids))})", ids)

    def update_channel_stats(self, item: dict):
        st = item.get("statistics", {})
        self.db.execute(
            """UPDATE channels SET name=?, subscribers=?, video_count=?, view_count=?,
               uploads_playlist=?, updated_at=? WHERE id=?""",
            (
                item["snippet"]["title"],
                int(st["subscriberCount"]) if "subscriberCount" in st else None,
                int(st.get("videoCount", 0)),
                int(st.get("viewCount", 0)),
                item["contentDetails"]["relatedPlaylists"]["uploads"],
                now_iso(),
                item["id"],
            ),
        )

    def active_channels(self) -> list[sqlite3.Row]:
        return self.db.execute("SELECT * FROM channels WHERE active=1").fetchall()

    def channels_needing_stats(self, max_age_hours=24) -> list[str]:
        rows = self.db.execute(
            """SELECT id FROM channels WHERE active=1 AND (updated_at IS NULL
               OR julianday('now') - julianday(updated_at) > ?/24.0)""",
            (max_age_hours,),
        ).fetchall()
        return [r["id"] for r in rows]

    # --- videolar ---
    def known_video_ids(self, ids: list[str]) -> set[str]:
        if not ids:
            return set()
        q = f"SELECT id FROM videos WHERE id IN ({','.join('?' * len(ids))})"
        return {r["id"] for r in self.db.execute(q, ids)}

    def recent_video_ids(self, days: int) -> list[str]:
        """Takip edilecek videolar: son `days` gün + henüz yayına girmemiş/süren canlı yayınlar."""
        rows = self.db.execute(
            """SELECT v.id FROM videos v JOIN channels c ON c.id=v.channel_id
               WHERE c.active=1 AND (julianday('now') - julianday(v.published_at) <= ?
                                     OR v.live_status IN ('upcoming', 'live'))""",
            (days,),
        ).fetchall()
        return [r["id"] for r in rows]

    def upsert_video(self, v: dict, published_at: str, duration_s: int, is_short: bool, live_status: str, sponsored: bool):
        sn = v["snippet"]
        thumbs = sn.get("thumbnails", {})
        thumb = (thumbs.get("high") or thumbs.get("medium") or thumbs.get("default") or {}).get("url")
        self.db.execute(
            """INSERT INTO videos (id, channel_id, title, description, published_at, duration_s, is_short,
                                   live_status, tags, thumbnail, first_seen_at, sponsored)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(id) DO UPDATE SET title=excluded.title, description=excluded.description,
                 published_at=excluded.published_at, duration_s=excluded.duration_s,
                 is_short=CASE WHEN videos.short_checked=1 THEN videos.is_short ELSE excluded.is_short END,
                 live_status=excluded.live_status, tags=excluded.tags, thumbnail=excluded.thumbnail,
                 sponsored=excluded.sponsored""",
            (
                v["id"], sn["channelId"], sn["title"], sn.get("description", ""), published_at,
                duration_s, int(is_short), live_status, json.dumps(sn.get("tags", [])), thumb, now_iso(),
                int(sponsored),
            ),
        )

    def add_snapshot(self, video_id: str, stats: dict, taken_at: str):
        self.db.execute(
            "INSERT OR REPLACE INTO snapshots VALUES (?,?,?,?,?)",
            (
                video_id, taken_at,
                int(stats.get("viewCount", 0)),
                int(stats["likeCount"]) if "likeCount" in stats else None,
                int(stats["commentCount"]) if "commentCount" in stats else None,
            ),
        )

    # --- tahmin günlüğü ---
    def record_predictions(self, topics: list[dict], recorded_at: str):
        """Konu motorunun çıktısını günlüğe yazar. Aynı gün içindeki sonraki kayıt öncekinin yerine geçer."""
        day = recorded_at[:10]
        for t in topics:
            self.db.execute(
                """INSERT OR REPLACE INTO predictions (day, topic_id, recorded_at, name, stage, terms, channels_72h,
                   channels_14d, momentum_72h, median_outlier_72h, is_new) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (day, t["id"], recorded_at, t["name"], t["stage"], json.dumps(t["terms"], ensure_ascii=False),
                 t["channels_72h"], t["channels_14d"], t["momentum_72h"], t["median_outlier_72h"], int(t["is_new"])),
            )
        self.db.commit()

    def predictions(self) -> list[sqlite3.Row]:
        return self.db.execute("SELECT * FROM predictions ORDER BY day, stage, topic_id").fetchall()

    # --- Türkçe boşluk kontrolü ---
    def tr_checks(self) -> dict:
        return {r["topic_id"]: dict(r) for r in self.db.execute("SELECT * FROM tr_checks")}

    def save_tr_check(self, topic_id: str, checked_at: str, query: str, status: str, count: int, videos: list):
        self.db.execute(
            "INSERT OR REPLACE INTO tr_checks (topic_id, checked_at, query, status, count, videos) VALUES (?,?,?,?,?,?)",
            (topic_id, checked_at, query, status, count, json.dumps(videos, ensure_ascii=False)),
        )
        self.db.commit()

    # --- izleyici soruları, arama önerileri, kapak ölçümleri (içgörü katmanı) ---
    def comment_qs(self) -> dict:
        return {r["video_id"]: dict(r) for r in self.db.execute("SELECT * FROM comment_qs")}

    def save_comment_qs(self, video_id: str, at: str, status: str, total: int, questions: list):
        self.db.execute("INSERT OR REPLACE INTO comment_qs (video_id, fetched_at, status, total, questions) VALUES (?,?,?,?,?)",
                        (video_id, at, status, total, json.dumps(questions, ensure_ascii=False)))
        self.db.commit()

    def search_suggest(self) -> dict:
        return {r["topic_id"]: dict(r) for r in self.db.execute("SELECT * FROM search_suggest")}

    def save_search_suggest(self, topic_id: str, at: str, query: str, status: str, tr: list, en: list):
        self.db.execute("INSERT OR REPLACE INTO search_suggest (topic_id, checked_at, query, status, tr, en) VALUES (?,?,?,?,?,?)",
                        (topic_id, at, query, status, json.dumps(tr, ensure_ascii=False), json.dumps(en, ensure_ascii=False)))
        self.db.commit()

    def thumbs(self) -> dict:
        return {r["video_id"]: dict(r) for r in self.db.execute("SELECT * FROM thumbs")}

    def save_thumb(self, video_id: str, at: str, m: dict):
        self.db.execute("INSERT OR REPLACE INTO thumbs (video_id, measured_at, brightness, contrast, saturation, detail, colors) VALUES (?,?,?,?,?,?,?)",
                        (video_id, at, m["brightness"], m["contrast"], m["saturation"], m["detail"], json.dumps(m["colors"])))
        self.db.commit()

    def video_meta(self) -> dict:
        """video_id -> süre, açıklama, yayın zamanı (içgörü katmanı için)."""
        return {r["id"]: dict(r) for r in self.db.execute("SELECT id, duration_s, description, published_at FROM videos")}

    # --- bildirim ---
    def notified_keys(self) -> set:
        return {(r["topic_id"], r["stage"]) for r in self.db.execute("SELECT topic_id, stage FROM notified")}

    def mark_notified(self, keys: list, at: str):
        self.db.executemany("INSERT OR IGNORE INTO notified (topic_id, stage, notified_at) VALUES (?,?,?)",
                            [(k[0], k[1], at) for k in keys])
        self.db.commit()

    # --- çalıştırma kayıtları ---
    def log_run(self, kind: str, started_at: str, quota: int, note: str = ""):
        self.db.execute(
            "INSERT INTO runs (kind, started_at, finished_at, quota_used, note) VALUES (?,?,?,?,?)",
            (kind, started_at, now_iso(), quota, note),
        )
        self.commit()

    def quota_today(self) -> int:
        """YouTube kotası Pasifik saatiyle gece yarısı sıfırlanır; o andan beri harcanan."""
        pt = ZoneInfo("America/Los_Angeles")
        start = datetime.combine(datetime.now(pt).date(), time(0), tzinfo=pt).astimezone(timezone.utc)
        r = self.db.execute(
            "SELECT COALESCE(SUM(quota_used),0) q FROM runs WHERE julianday(started_at) >= julianday(?)",
            (start.isoformat(),),
        ).fetchone()
        return r["q"]

    # --- analiz için ---
    def videos_with_latest_snapshot(self) -> list[sqlite3.Row]:
        """Her video için son snapshot ve kanal bilgisi."""
        return self.db.execute(
            """SELECT v.*, c.name AS channel_name, c.handle, c.category, c.subscribers,
                      s.views, s.likes, s.comments, s.taken_at
               FROM videos v
               JOIN channels c ON c.id = v.channel_id
               JOIN snapshots s ON s.video_id = v.id
               WHERE c.active = 1
                 AND s.taken_at = (SELECT MAX(taken_at) FROM snapshots WHERE video_id = v.id)"""
        ).fetchall()

    def snapshot_history(self, video_id: str) -> list[sqlite3.Row]:
        return self.db.execute(
            "SELECT taken_at, views FROM snapshots WHERE video_id=? ORDER BY taken_at", (video_id,)
        ).fetchall()
