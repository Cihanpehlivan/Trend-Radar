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


class YouTube:
    def __init__(self, api_key: str):
        self.key = api_key
        self.quota_used = 0
        self.http = requests.Session()
        self.http.headers["User-Agent"] = "trend-radar/0.1"

    def _get(self, endpoint: str, params: dict) -> dict:
        r = self.http.get(f"{API}/{endpoint}", params={**params, "key": self.key}, timeout=30)
        self.quota_used += 1  # channels/playlistItems/videos list: 1 birim
        if not r.ok:
            msg = r.json().get("error", {}).get("message", r.text[:200])
            raise RuntimeError(f"YouTube API hatası ({endpoint}): {msg}")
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
        """Kanalın son 15 videosu. Kota harcamaz."""
        r = self.http.get(RSS, params={"channel_id": channel_id}, timeout=20)
        if not r.ok:
            return []
        root = ET.fromstring(r.content)
        return [e.find("yt:videoId", ATOM).text for e in root.findall("a:entry", ATOM)]


def parse_duration(iso: str) -> int:
    """PT1H2M3S -> saniye."""
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s
