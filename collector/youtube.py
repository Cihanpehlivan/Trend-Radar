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

    def _get(self, endpoint: str, params: dict, cost: int = 1) -> dict:
        try:
            r = self.http.get(f"{API}/{endpoint}", params=params, headers=self._api_headers, timeout=30)
        except requests.RequestException as e:
            # İstisnanın kendisi istek ayrıntılarını taşıyabilir: yalnızca türünü yaz, zinciri kopar.
            raise YouTubeError(f"YouTube API bağlantı hatası ({endpoint}): {type(e).__name__}") from None
        self.quota_used += cost  # channels/playlistItems/videos list: 1 birim, search.list: 100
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

    def search_videos(self, q: str, published_after: str, language: str = "tr", region: str = "TR", limit: int = 15) -> list[dict]:
        """search.list: 100 KOTA BİRİMİ. Yalnız Türkçe boşluk kontrolünde kullanılır (collector/turkce.py)."""
        data = self._get(
            "search",
            {"part": "snippet", "q": q, "type": "video", "relevanceLanguage": language, "regionCode": region,
             "publishedAfter": published_after, "maxResults": min(limit, 50), "order": "relevance"},
            cost=100,
        )
        return data.get("items", [])

    def comment_threads(self, video_id: str, limit: int = 100) -> list[dict]:
        """commentThreads.list: 1 kota birimi. En alakalı üst düzey yorumlar: [{text, likes}].
        Yorumları kapalı videoda YouTubeError (mesajında 'disabled') yükselir."""
        data = self._get(
            "commentThreads",
            {"part": "snippet", "videoId": video_id, "order": "relevance", "maxResults": min(limit, 100), "textFormat": "plainText"},
        )
        out = []
        for it in data.get("items", []):
            sn = (it.get("snippet") or {}).get("topLevelComment", {}).get("snippet", {})
            out.append({"text": sn.get("textDisplay") or sn.get("textOriginal") or "", "likes": int(sn.get("likeCount") or 0)})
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


def parse_duration(iso: str) -> int:
    """P1W2DT1H2M3S -> saniye."""
    m = re.fullmatch(r"P(?:(\d+)W)?(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    w, d, h, mi, s = (int(x or 0) for x in m.groups())
    return w * 604800 + d * 86400 + h * 3600 + mi * 60 + s
