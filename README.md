# Trend Radarı

Yabancı yapay zeka YouTube kanallarını tarayıp **yükselen** trend dalgalarını ve bu dalgaları erken yakalayan kanalları bulan yerel bir radar.

Toplam izlenme trend göstergesi sayılmaz. Bunun yerine şu sinyallere bakılır:
- kanalın kendi ortalamasına göre aşırı performans (outlier),
- izlenme hızı,
- kanallar arası yayılım,
- ivme.

- `collector/`: YouTube Data API v3 ve RSS ile toplama ve analiz yapar; konu motoru kural tabanlıdır, ücretli yapay zeka API'si kullanmaz.
- `web/`: Vite + React ön yüzü. Radar, Outlier Akışı ve Kanallar sekmeleri var.
- `config/`: kanal listesi ve konu motoru ayarları.
- `docs/PLAN.md`: metodoloji. `CLAUDE.md` / `DEVAM.md`: geliştirme notları.

## Kurulum

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env   # YOUTUBE_API_KEY değerini doldur
.venv/bin/python -m collector backfill
.venv/bin/python -m collector analyze && .venv/bin/python -m collector topics
cd web && npm install && npx vite --port 5173
```
