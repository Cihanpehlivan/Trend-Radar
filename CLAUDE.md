# Trend Radarı

Yabancı yapay zeka YouTube kanallarını tarayıp **yükselen** trend dalgalarını ve bu dalgaları erken yakalayan **öncü kanalları** bulan bir radar. Kullanıcı Türkçe YouTube/LinkedIn/X içerik üreticisi; ana konu yapay zeka.

## Her oturumun başında

1. **`DEVAM.md`'yi oku.** Nerede kaldığımız, sıradaki adım ve açık sorular orada.
2. Metodoloji veya mimari sorusu olursa `docs/PLAN.md`'ye bak.

## Her oturumun sonunda (veya anlamlı bir adım bitince)

`DEVAM.md`'yi güncelle:
- "Son durum" bölümüne ne yapıldığını tarihle ekle (en yeni üstte).
- "Sıradaki adım"ı güncelle.
- Alınan kararları "Kararlar"a, bekleyen soruları "Açık sorular"a yaz.

Bu, yeni bir sohbette kaldığımız yerden devam edebilmenin tek yolu. Atlama.

## İletişim

- Kullanıcıyla **Türkçe** konuş. Kod, değişken adları ve commit mesajları İngilizce olabilir; yorumlar ve dokümanlar Türkçe.
- Kullanıcı geliştirici değil, içerik üreticisi: teknik adımları sade anlat, kurulum gerektiren şeyleri adım adım yaz.

## Temel ilke (değiştirmeden önce sor)

**Toplam izlenme trend göstergesi değildir.** Sinyaller: hız (izlenme/saat), kanala göre aşırı performans (outlier), kanallar arası yayılım, ivme. Ayrıntı: `docs/PLAN.md`.

## Mimari

- `collector/` — Python 3: RSS + YouTube Data API v3 ile toplama, saatlik snapshot, analiz.
- `data/radar.db` — SQLite (lokal). Git'e girmez.
- `config/channels.yaml` — taranan kanal listesi.
- `config/topics.yaml` — konu motoru ayarları: elle birleştirme (`birlestir`), yok sayma (`yoksay`).
- `collector/angles.py` — başlıktan kural tabanlı içerik açısı (otorite, karşılaştırma, ücretsiz…). `icgoru.py` bunu ve yorum, arama, kapak verisini birleştirir.
- `config/etiketler.yaml` — Outlier Akışı konu etiketleri (Claude, Gemini, Antigravity…): başlıkta tam kelime eşleşmesi. Radar konuları (İzleniyor hariç) ön yüzde ◉ ile ayrıca etiket olur.
- `web/` — statik ön yüz (Vite + React), analizin ürettiği JSON dosyalarını okur.
- `docs/PLAN.md` — tam plan ve metodoloji.

Önce **lokalde** çalışıyoruz. Sonra **Firebase**'e taşınacak (Hosting + Cloud Functions/Scheduler + Firestore). Bu yüzden:
- Veritabanı erişimi yalnızca `collector/storage.py` üzerinden olsun (SQLite → Firestore geçişi tek dosyada).
- Ön yüz sunucuya bağımlı olmasın; statik JSON okusun.

## Kurallar

- **YouTube API kotası:** günlük 10.000 birim. Yeni videolar için RSS kullan (kotasız). İstatistiklerde `videos.list` ile 50'şer video topla. `search.list` (100 birim) kullanma; tek istisna Türkçe boşluk kontrolü (`collector/turkce.py`: yalnız Sinyal/Yükselen/Zirve konuları, konu başına 24 saatte bir, tur başına en fazla 5, günlük kota 8.000'i geçtiyse durur; günde ~700 birim). İzleyici soruları `commentThreads.list` ile (1 birim/video; `collector/yorumlar.py`: tur başına en fazla 20, video başına 72 saatte bir).
- **Gizli anahtarlar** `.env` dosyasında (`.env.example`'a bak). Asla koda veya dokümana yazma, sohbette tekrarlama.
- Kapsam şimdilik **yalnızca YouTube**. X, Reddit, HN, Google Trends Faz 4.
- **Bu projede Claude API (veya başka ücretli yapay zeka API'si) kullanılmaz.** Kullanıcının kararı (2026-12-07). Konu bulma kural tabanlı ve yerel: `collector/topics.py` (kelime öbeği patlama tespiti). İnce ayar `config/topics.yaml` ile.

## Komutlar

Proje kökünden çalıştır. Python ortamı `.venv/` (Python 3.13).

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt   # ilk kurulum
.venv/bin/python -m collector backfill   # kanal bilgisi + her kanalın son 50 videosu (~190 kota)
.venv/bin/python -m collector collect    # saatlik: RSS ile yeni videolar + son 30 günün snapshot'ı (~30 kota)
.venv/bin/python -m collector analyze    # outlier analizi -> web/public/data/outliers.json, channels.json
.venv/bin/python -m collector topics     # konu motoru -> web/public/data/topics.json (aşamalar, zaman çizelgesi)
.venv/bin/python -m collector turkce     # Türkçe boşluk kontrolü -> topics.json "tr" (search.list 100 birim; konu başına günde 1, tur başına en fazla 5)
.venv/bin/python -m collector yorumlar   # patlayan videolarda izleyici soruları (commentThreads.list, 1 birim/video)
.venv/bin/python -m collector arama      # YouTube otomatik tamamlama TR/EN (kotasız, resmi olmayan uç nokta)
.venv/bin/python -m collector kapak      # kapak ölçümü: parlaklık, kontrast, doygunluk, detay, renkler (Pillow)
.venv/bin/python -m collector icgoru     # "Neden patladı?", açı, teyit, eğri, brif verisi -> outliers.json "insights", topics.json
.venv/bin/python -m collector notify     # yeni Sinyal/Yükselen için masaüstü bildirimi (Mac: osascript, Windows: PowerShell; TREND_RADAR_NOTIFY=0 kapatır)
.venv/bin/python -m collector evaluate   # tahmin günlüğü: 7 gün önceki aşamalar tuttu mu -> web/public/data/accuracy.json
.venv/bin/python -m collector status     # video/snapshot sayısı, bugünkü kota
```

### Web ekranı

```bash
cd web && npm install && npx vite --port 5173   # http://localhost:5173
```

Kullanıcı için proje kökünde **`Radarı Aç.command`** var: çift tıklayınca sunucuyu başlatır ve tarayıcıyı açar. Üst çubuktaki **"Şimdi tara"** düğmesi `web/scan-api.js`'teki yerel uç noktayı (`/api/scan`, yalnızca `npx vite` ile çalışırken var) kullanır: `scripts/hourly.sh`'ı `SCAN_TRIGGER=manual` ile başlatır. Saatlik görevle aynı kilidi (`data/scan.lock`) paylaşır, sonucu `data/last-scan.json`'a yazar; başarılı taramadan sonra 5 dk bekleme var. Firebase'e geçişte bu uç nokta bulut fonksiyonu olmalı. Ön yüz `web/public/data/*.json` okur ve 5 dakikada bir yeniler. Kod: `web/src/App.jsx` (sekmeler, Outlier Akışı, Kanallar), `Radar.jsx` (aşama panosu, konu detayı/zaman çizelgesi), `components.jsx` (kart, mini grafik, başlık kalıpları tablosu), `patterns.js` (kural tabanlı başlık kalıpları), `insights.jsx` ("Ne çalışıyor?": açı / başlık / kapak), `track.js` (konu takibi "Takipte"/"Çektim", localStorage), `format.js` (Türkçe sayı/zaman, etiketler), `styles.css`.

### Saatlik otomatik çalışma (launchd)

`scripts/hourly.sh` saatte bir `collect` + `analyze` + `topics` çalıştırır; log `data/logs/hourly.log`. Aynı anda iki tarama çalışmaz (kilit). SQLite WAL modunda ve 60 sn bekleme süreli: eşzamanlı süreçler "database is locked" vermez; uzun ağ işlemleri sırasında yazma işlemi açık tutulmamalı (her adımda commit). Görev tanımı `scripts/com.trendradari.collector.plist`, kurulu kopyası `~/Library/LaunchAgents/` altında. Mac uykudaysa uyanınca bir kez çalışır.

```bash
launchctl print gui/$(id -u)/com.trendradari.collector | grep -E "state|runs|last exit"   # durum
launchctl bootout gui/$(id -u)/com.trendradari.collector                                     # durdur
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.trendradari.collector.plist     # başlat
```

Kurulum/güncelleme: `bash scripts/install-hourly.sh`. Plist'teki `__PROJECT_DIR__` yerine projenin yolunu yazar, `~/Library/LaunchAgents/`'a kopyalar, görevi yeniden başlatır. Plist'i elle değiştirme; şablonu düzenleyip betiği çalıştır.

- **Git:** depo `github.com/Cihanpehlivan/Trend-Radar-` (herkese açık; kullanıcının onayıyla), dal `main`. `.env`, `data/` (veritabanı, loglar) ve `web/public/data/` git'e girmez; commit öncesi anahtar sızıntısı kontrol et. Commit e-postası GitHub noreply adresi (bu depoda `git config user.email` ile ayarlı); kişisel e-posta kullanma. Bu Mac'te `gh` kurulu değil; push, macOS anahtar zincirindeki GitHub girişini kullanır.
- **Proje konumu `~/Projeler/trend-avcısı`.** Masaüstü'ndeki `trend-avcısı` sadece kısayol (symlink). Proje Masaüstü'ne geri taşınmamalı: macOS, arka plan görevlerinin Masaüstü/Belgeler/İndirilenler'e erişimini engelliyor ("Operation not permitted").
- HTTP için `requests` kullan (`urllib` değil): bu Mac'te Python'un sistem SSL sertifikaları eksik, `requests` kendi sertifika paketini (certifi) getiriyor.
- Sponsorlu videolar (`paidProductPlacementDetails.hasPaidProductPlacement`) reklamla şişer: baseline'a ve sıralamaya girmez.
