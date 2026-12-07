"""Ayarlar: .env ve config/channels.yaml okuma, JSON çıktı yazma."""
import json
import os
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "radar.db"
CHANNELS_PATH = ROOT / "config" / "channels.yaml"
TAGS_PATH = ROOT / "config" / "etiketler.yaml"
WEB_DATA_DIR = ROOT / "web" / "public" / "data"

# Kaç günlük videoları saatlik takip ediyoruz
TRACK_DAYS = 30
# Geriye dönük ilk çekimde kanal başına video sayısı (playlistItems 1 sayfa = 50)
BACKFILL_VIDEOS = 50
# Bu süreden kısa videolar Shorts sayılır (YouTube Shorts 3 dakikaya kadar)
SHORTS_MAX_SECONDS = 180
# Outlier hesabına girmeyen kategoriler (bkz. docs/PLAN.md)
NON_CREATOR_CATEGORIES = {"resmi", "anaakim"}


def load_env() -> dict:
    env = {}
    path = ROOT / ".env"
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip()
    return env


def youtube_api_key() -> str:
    key = load_env().get("YOUTUBE_API_KEY", "")
    if not key:
        raise SystemExit("YOUTUBE_API_KEY .env dosyasında yok. .env.example'a bak.")
    return key


def load_channels() -> list[dict]:
    data = yaml.safe_load(CHANNELS_PATH.read_text(encoding="utf-8"))
    return data["kanallar"]


def load_tags() -> list[tuple[str, "re.Pattern"]]:
    """config/etiketler.yaml -> [(etiket, başlıkta tam kelime arayan desen)]."""
    if not TAGS_PATH.exists():
        return []
    data = yaml.safe_load(TAGS_PATH.read_text(encoding="utf-8")) or {}
    tags = []
    for name, words in (data.get("etiketler") or {}).items():
        alt = "|".join(re.escape(str(w).lower()) for w in words)
        tags.append((str(name), re.compile(rf"(?<![a-z0-9])(?:{alt})(?![a-z0-9])")))
    return tags


def write_json(path: Path, data) -> None:
    """Önce geçici dosyaya yazıp sonra yerine koyar: web ekranı yarım yazılmış dosya okumaz."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)
