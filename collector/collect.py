"""Veri toplama: geriye dönük çekim (backfill) ve saatlik toplama (collect).

Hata toleransı: tek bir kanalın RSS'i ya da tek bir 50'lik API isteği başarısız olursa
o parça atlanır, geri kalanı kaydedilir. Kota dolarsa tur durur. Tur kaydı (runs) her
durumda yazılır, böylece harcanan kota kaybolmaz.
"""
import sys

from . import config
from .storage import Storage, now_iso
from .youtube import YouTube, YouTubeError, chunks, parse_duration

# Bir turda en fazla kaç videonun Shorts olup olmadığı doğrulanır (kotasız, ~0.8 sn/video; "Şimdi tara" uzamasın)
SHORTS_CHECK_LIMIT = 100


def _live_status(v: dict) -> str:
    content = v["snippet"].get("liveBroadcastContent", "none")
    if content in ("live", "upcoming"):
        return content
    if (v.get("liveStreamingDetails") or {}).get("actualEndTime"):
        return "was_live"
    return "none"


def _published_at(v: dict) -> str:
    """Canlı yayın/premiere için gerçek başlama anı; değilse yayın tarihi."""
    live = v.get("liveStreamingDetails") or {}
    return live.get("actualStartTime") or v["snippet"]["publishedAt"]


def _store_videos(db: Storage, items: list[dict], taken_at: str) -> int:
    for v in items:
        dur = parse_duration((v.get("contentDetails") or {}).get("duration", ""))
        live = _live_status(v)
        is_short = live == "none" and 0 < dur <= config.SHORTS_MAX_SECONDS
        sponsored = bool((v.get("paidProductPlacementDetails") or {}).get("hasPaidProductPlacement", False))
        db.upsert_video(v, _published_at(v), dur, is_short, live, sponsored)
        db.add_snapshot(v["id"], v.get("statistics") or {}, taken_at)
    db.commit()
    return len(items)


def _warn(msg: str):
    print(f"  ! {msg}", file=sys.stderr)


def _refresh_channels(db: Storage, yt: YouTube, ids: list[str]):
    for part in chunks(ids):
        try:
            for item in yt.channels(part):
                db.update_channel_stats(item)
        except YouTubeError as e:
            _warn(str(e))
            if e.quota:
                raise
        db.commit()


def _fetch_and_store(db: Storage, yt: YouTube, ids: list[str], taken_at: str, errors: list) -> int:
    """50'şer video çeker ve her parçayı hemen kaydeder. Kota dolarsa YouTubeError(quota) yükseltir."""
    n = 0
    for part in chunks(ids):
        try:
            n += _store_videos(db, yt.videos(part), taken_at)
        except YouTubeError as e:
            errors.append(str(e))
            _warn(str(e))
            if e.quota:
                raise
    return n


def classify_shorts(db: Storage, yt: YouTube, limit: int = SHORTS_CHECK_LIMIT) -> int:
    """≤180 sn videoların gerçekten Shorts olup olmadığını youtube.com/shorts ile doğrular."""
    done = 0
    for vid in db.short_candidates(config.SHORTS_MAX_SECONDS, limit):
        res = yt.is_short(vid)
        if res is None:
            continue
        db.set_short(vid, res)
        db.commit()  # hemen yaz: ağ isteği sürerken veritabanı kilitli kalmasın
        done += 1
    return done


def backfill():
    """İlk kurulum: kanal bilgileri + her kanalın son 50 videosu."""
    started = now_iso()
    db = Storage()
    yt = YouTube(config.youtube_api_key())
    total, errors = 0, []
    try:
        db.sync_channel_config(config.load_channels())
        channels = db.active_channels()
        _refresh_channels(db, yt, [c["id"] for c in channels])
        for i, c in enumerate(db.active_channels(), 1):
            if not c["uploads_playlist"]:
                _warn(f"{c['handle']}: uploads playlist bulunamadı, atlandı")
                continue
            try:
                ids = yt.playlist_video_ids(c["uploads_playlist"], config.BACKFILL_VIDEOS)
            except YouTubeError as e:
                errors.append(str(e))
                _warn(str(e))
                if e.quota:
                    raise
                continue
            n = _fetch_and_store(db, yt, ids, now_iso(), errors)
            total += n
            print(f"  [{i}/{len(channels)}] {c['name']}: {n} video")
        classify_shorts(db, yt, limit=10_000)
    except YouTubeError as e:
        if not e.quota:
            raise
        _warn("Günlük kota doldu, tur durduruldu.")
    finally:
        db.log_run("backfill", started, yt.quota_used, f"{total} video" + (f", {len(errors)} hata" if errors else ""))
    print(f"Bitti: {total} video, {yt.quota_used} kota birimi.")


def collect():
    """Saatlik: RSS ile yeni videolar + son 14 günün videoları için snapshot."""
    started = now_iso()
    db = Storage()
    yt = YouTube(config.youtube_api_key())
    new_ids, n, shorts, errors = [], 0, 0, []
    try:
        db.sync_channel_config(config.load_channels())
        _refresh_channels(db, yt, db.channels_needing_stats())

        rss_fail = 0
        for c in db.active_channels():
            rss = yt.rss_video_ids(c["id"])
            rss_fail += not rss
            known = db.known_video_ids(rss)
            new_ids += [i for i in rss if i not in known]
        if rss_fail:
            _warn(f"{rss_fail} kanalın RSS'i okunamadı (bu tur atlandı)")

        ids = list(dict.fromkeys(db.recent_video_ids(config.TRACK_DAYS) + new_ids))
        n = _fetch_and_store(db, yt, ids, now_iso(), errors)
        shorts = classify_shorts(db, yt)
    except YouTubeError as e:
        if not e.quota:
            raise
        _warn("Günlük kota doldu, tur durduruldu.")
    finally:
        note = f"{n} snapshot, {len(new_ids)} yeni video" + (f", {len(errors)} hata" if errors else "")
        db.log_run("collect", started, yt.quota_used, note)
    print(f"Bitti: {len(new_ids)} yeni video, {n} snapshot, {shorts} Shorts doğrulaması, {yt.quota_used} kota birimi "
          f"(bugün toplam {db.quota_today()}).")
