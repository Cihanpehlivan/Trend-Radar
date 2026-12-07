"""Veri toplama: geriye dönük çekim (backfill) ve saatlik toplama (collect)."""
from . import config
from .storage import Storage, now_iso
from .youtube import YouTube, parse_duration


def _live_status(v: dict) -> str:
    content = v["snippet"].get("liveBroadcastContent", "none")
    if content in ("live", "upcoming"):
        return content
    if v.get("liveStreamingDetails", {}).get("actualEndTime"):
        return "was_live"
    return "none"


def _store_videos(db: Storage, items: list[dict], taken_at: str) -> int:
    for v in items:
        dur = parse_duration(v.get("contentDetails", {}).get("duration", ""))
        live = _live_status(v)
        is_short = live == "none" and 0 < dur <= config.SHORTS_MAX_SECONDS
        sponsored = v.get("paidProductPlacementDetails", {}).get("hasPaidProductPlacement", False)
        db.upsert_video(v, dur, is_short, live, sponsored)
        db.add_snapshot(v["id"], v.get("statistics", {}), taken_at)
    db.commit()
    return len(items)


def _refresh_channels(db: Storage, yt: YouTube, ids: list[str]):
    if not ids:
        return
    for item in yt.channels(ids):
        db.update_channel_stats(item)
    db.commit()


def backfill():
    """İlk kurulum: kanal bilgileri + her kanalın son 50 videosu."""
    started = now_iso()
    db = Storage()
    yt = YouTube(config.youtube_api_key())
    db.sync_channel_config(config.load_channels())
    channels = db.active_channels()
    _refresh_channels(db, yt, [c["id"] for c in channels])

    total = 0
    for i, c in enumerate(db.active_channels(), 1):
        if not c["uploads_playlist"]:
            print(f"  ! {c['handle']}: uploads playlist bulunamadı, atlandı")
            continue
        ids = yt.playlist_video_ids(c["uploads_playlist"], config.BACKFILL_VIDEOS)
        n = _store_videos(db, yt.videos(ids), now_iso())
        total += n
        print(f"  [{i}/{len(channels)}] {c['name']}: {n} video")
    db.log_run("backfill", started, yt.quota_used, f"{total} video")
    print(f"Bitti: {total} video, {yt.quota_used} kota birimi.")


def collect():
    """Saatlik: RSS ile yeni videolar + son 14 günün videoları için snapshot."""
    started = now_iso()
    db = Storage()
    yt = YouTube(config.youtube_api_key())
    db.sync_channel_config(config.load_channels())
    _refresh_channels(db, yt, db.channels_needing_stats())

    new_ids = []
    for c in db.active_channels():
        rss = yt.rss_video_ids(c["id"])
        known = db.known_video_ids(rss)
        new_ids += [i for i in rss if i not in known]

    ids = list(dict.fromkeys(db.recent_video_ids(config.TRACK_DAYS) + new_ids))
    n = _store_videos(db, yt.videos(ids), now_iso())
    db.log_run("collect", started, yt.quota_used, f"{n} snapshot, {len(new_ids)} yeni video")
    print(f"Bitti: {len(new_ids)} yeni video, {n} snapshot, {yt.quota_used} kota birimi "
          f"(bugün toplam {db.quota_today()}).")
