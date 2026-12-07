"""YouTube Data API v3 ve RSS istemcisi. Her API çağrısının kota maliyetini sayar."""
import re
import xml.etree.ElementTree as ET

import requests

API = "https://www.googleapis.com/youtube/v3"
RSS = "https://www.youtube.com/feeds/videos.xml"
ATOM = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}


def chunks(items, n=50):
    for i in range(0, len(items), n):
        yield items[i : i + n]


class YouTubeError(RuntimeError):
    """API hatası. Mesajında anahtar bulunmaz. quota=True ise günlük kota dolmuştur."""

    def __init__(self, msg: str, quota: bool = False):
        super().__init__(msg)
        self.quota = quota


class YouTube:
    def __init__(self, api_key: str):
        self.quota_used = 0
        self.http = requests.Session()
        self.http.headers["User-Agent"] = "trend-radar/0.1"
        # Anahtar URL'de değil başlıkta gider: hata mesajlarına ve loglara sızmaz.
        self._api_headers = {"X-Goog-Api-Key": api_key}

    def _get(self, endpoint: str, params: dict) -> dict:
        try:
            r = self.http.get(f"{API}/{endpoint}", params=params, headers=self._api_headers, timeout=30)
        except requests.RequestException as e:
            # İstisnanın kendisi istek ayrıntılarını taşıyabilir: yalnızca türünü yaz, zinciri kopar.
            raise YouTubeError(f"YouTube API bağlantı hatası ({endpoint}): {type(e).__name__}") from None
        self.quota_used += 1  # channels/playlistItems/videos list: 1 birim
        if not r.ok:
            try:
                err = r.json().get("error", {})
            except ValueError:
                err = {}
            reasons = {e.get("reason") for e in err.get("errors", [])}
            msg = err.get("message") or f"HTTP {r.status_code}"
            raise YouTubeError(f"YouTube API hatası ({endpoint}): {msg}", quota=bool(reasons & {"quotaExceeded", "dailyLimitExceeded"}))
        return r.json()

    def channels(self, ids: list[str]) -> list[dict]:
        out = []
        for part in chunks(ids):
            out += self._get(
                "channels",
                {"part": "snippet,statistics,contentDetails", "id": ",".join(part), "maxResults": 50},
            ).get("items", [])
        return out

    def playlist_video_ids(self, playlist_id: str, limit: int = 50) -> list[str]:
        data = self._get(
            "playlistItems", {"part": "contentDetails", "playlistId": playlist_id, "maxResults": min(limit, 50)}
        )
        return [it["contentDetails"]["videoId"] for it in data.get("items", [])]

    def videos(self, ids: list[str]) -> list[dict]:
        out = []
        for part in chunks(ids):
            out += self._get(
                "videos",
                {"part": "snippet,contentDetails,statistics,liveStreamingDetails,paidProductPlacementDetails", "id": ",".join(part)},
            ).get("items", [])
        return out

    def rss_video_ids(self, channel_id: str) -> list[str]:
        """Kanalın son 15 videosu. Kota harcamaz. Herhangi bir hatada boş liste döner."""
        try:
            r = self.http.get(RSS, params={"channel_id": channel_id}, timeout=20)
            if not r.ok:
                return []
            root = ET.fromstring(r.content)
        except (requests.RequestException, ET.ParseError):
            return []
        ids = (e.find("yt:videoId", ATOM) for e in root.findall("a:entry", ATOM))
        return [x.text for x in ids if x is not None and x.text]

    def is_short(self, video_id: str):
        """youtube.com/shorts/<id> Shorts için 200 döner, normal videoyu /watch'a yönlendirir (303).
        Kota harcamaz. Belirlenemezse None."""
        try:
            r = self.http.head(f"https://www.youtube.com/shorts/{video_id}", allow_redirects=False, timeout=15)
        except requests.RequestException:
            return None
        if r.status_code == 200:
            return True
        if r.status_code in (301, 302, 303, 307, 308):
            return False
        return None


def parse_duration(iso: str) -> int:
    """P1W2DT1H2M3S -> saniye."""
    m = re.fullmatch(r"P(?:(\d+)W)?(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    w, d, h, mi, s = (int(x or 0) for x in m.groups())
    return w * 604800 + d * 86400 + h * 3600 + mi * 60 + s
