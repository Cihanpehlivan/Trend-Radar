"""Kullanım (proje kökünden):

    .venv/bin/python -m collector backfill   # ilk kurulum: kanallar + son 50 video
    .venv/bin/python -m collector collect    # saatlik: yeni videolar + snapshot
    .venv/bin/python -m collector analyze    # outlier analizi -> web/public/data/*.json
    .venv/bin/python -m collector topics     # konu motoru -> web/public/data/topics.json
    .venv/bin/python -m collector turkce     # Türkçe boşluk kontrolü (search.list, konu başına günde 1, tur başına en fazla 5)
    .venv/bin/python -m collector yorumlar   # izleyici soruları: patlayan videoların yorumları (commentThreads, video başına 1 birim)
    .venv/bin/python -m collector arama      # arama önerileri: YouTube otomatik tamamlama (kotasız, resmi olmayan uç nokta)
    .venv/bin/python -m collector kapak      # kapak ölçümü: parlaklık, kontrast, doygunluk, detay (yerel, kotasız)
    .venv/bin/python -m collector icgoru     # neden patladı, açı, teyit, eğri -> outliers.json + topics.json
    .venv/bin/python -m collector notify     # yeni Sinyal/Yükselen için masaüstü bildirimi (TREND_RADAR_NOTIFY=0 kapatır)
    .venv/bin/python -m collector evaluate   # tahmin günlüğü: 7 gün önceki aşamalar tuttu mu
    .venv/bin/python -m collector status     # veritabanı ve kota durumu
"""
import argparse

from .analysis import analyze
from .collect import backfill, collect
from .evaluate import evaluate
from .turkce import check as turkce
from .notify import notify
from . import arama, icgoru, kapak, yorumlar
from .storage import Storage
from .topics import analyze_topics


def status():
    db = Storage()
    q = lambda sql: db.db.execute(sql).fetchone()[0]
    print(f"Kanal (aktif): {q('SELECT COUNT(*) FROM channels WHERE active=1')}")
    print(f"Video: {q('SELECT COUNT(*) FROM videos')}")
    print(f"Snapshot: {q('SELECT COUNT(*) FROM snapshots')}")
    last = db.db.execute("SELECT kind, finished_at, note FROM runs ORDER BY id DESC LIMIT 1").fetchone()
    print(f"Son çalıştırma: {last['kind']} {last['finished_at']} ({last['note']})" if last else "Son çalıştırma: yok")
    print(f"Bugün harcanan kota: {db.quota_today()} / 10000")


def main():
    p = argparse.ArgumentParser(prog="collector", description="Trend Radarı veri toplayıcı")
    p.add_argument("komut", choices=["backfill", "collect", "analyze", "topics", "turkce", "yorumlar", "arama", "kapak", "icgoru", "notify", "evaluate", "status"])
    args = p.parse_args()
    {"backfill": backfill, "collect": collect, "analyze": analyze, "topics": analyze_topics, "turkce": turkce, "yorumlar": yorumlar.collect, "arama": arama.check, "kapak": kapak.collect, "icgoru": icgoru.enrich, "notify": notify, "evaluate": evaluate, "status": status}[args.komut]()


if __name__ == "__main__":
    main()
