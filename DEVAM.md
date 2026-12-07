# Devam Notları

> Yeni bir sohbette Claude'a şunu yazman yeterli: **"DEVAM.md'yi oku ve kaldığımız yerden devam et."**
> (Claude bunu CLAUDE.md sayesinde zaten kendiliğinden okur.)

## Sıradaki adım

1. **Birkaç gün veri biriksin**, sonra:
   - Konu aşama eşiklerini (`collector/topics.py` → `_stage`) gerçek dalgalara bakarak ayarla.
   - Büyüme eğrisi g(saat)'i snapshot'larla kalibre et (`collector/analysis.py`).
   - Konu motorunun yanlış birleştirmelerini/gürültüsünü `config/topics.yaml` ile temizle.
2. **Faz 3: Öncü kanallar.** Geçmiş konular için her kanalın ne kadar erken girdiğini (resmi lansmana veya konunun ilk videosuna göre) ve isabetini ölç → öncülük skoru → Kanallar sekmesi + radarda ağırlık.
3. Faz 4 fikirleri: Türkçe boşluk kontrolü, günlük özet bildirimi, X/LinkedIn içerik açısı.

## Kullanıcıdan beklenenler

- [x] YouTube Data API anahtarı (`.env` içinde, çalışıyor).
- [ ] Not: YouTube anahtarı 2026-12-07'de sohbete yapıştırıldı. YouTube API'ye kısıtlı olduğu sürece risk düşük ama kullanıcıya yenisini üretmesi önerildi.

## Kararlar

- 2026-12-07: Proje adı **Trend Radarı**. Klasör `~/Projeler/trend-avcısı`, Masaüstünde kısayolu var. Masaüstünden taşındı çünkü macOS arka plan görevlerinin Masaüstüne erişimini engelliyor.
- 2026-12-07: Toplayıcı launchd ile saatte bir otomatik çalışıyor (Mac açıkken).
- 2026-12-07: **Claude API (ve ücretli yapay zeka API'leri) bu projede kullanılmayacak.** Konu bulma kural tabanlı (öbek patlama tespiti), tamamen yerel ve ücretsiz.
- 2026-12-07: Önce **lokalde** çalışacak; sonra **Firebase**'e taşınabilir.
- 2026-12-07: İlk kapsam **yalnızca YouTube**.
- 2026-12-07: Teknoloji: Python toplayıcı + SQLite + statik ön yüz (Vite + React, JSON okur).
- 2026-12-07: Kanal listesi 94 kanal, 8 kategori (`config/channels.yaml`). `resmi` kanallar (OpenAI, Anthropic, DeepMind…) outlier hesabına girmez, dalganın başlangıç zamanı olarak kullanılır. `anaakim` kanallar (MKBHD, ColdFusion…) bir konuyu işliyorsa bu "zirve" sinyalidir.

## Teknik notlar (tuzaklar)

- **Bu Mac'te Python'un SSL sertifikaları kurulu değil:** `urllib` `CERTIFICATE_VERIFY_FAILED` veriyor. Çözüm: `requests` kullan (certifi ile geliyor). Toplayıcı böyle yazıldı.
- **Sponsorlu videolar:** AI kanallarında videoların ~%17'si ücretli tanıtım (ör. Google "Gemini for business" kampanyası 200x outlier gösteriyordu). API bayrağıyla ayıklanıyor.
- **Konu motoru `/usr/share/dict/words` (macOS İngilizce sözlüğü) kullanıyor.** Firebase'e geçerken bu dosya repoya kopyalanmalı.
- **Outlier yöntemi v0:** büyüme eğrisi g(saat) sabit bir logaritmik varsayım (24s ≈ %49, 7g ≈ %78, 30g = %100). Birkaç günlük snapshot birikince kanal bazında gerçek eğriyle kalibre edilmeli.
- **Shorts tespiti** süre ≤ 180 sn ile yapılıyor; 3 dakikadan kısa normal videolar Shorts sayılabilir.
- **YouTube RSS en son 15 videoyu verir.** Günde 15'ten fazla video atan kanal yok ama geriye dönük veri için API (`playlistItems.list`) gerekiyor.
- Kanal sayfasından abone sayısı okumak güvenilmez; abone sayısını API'den al.
- Bazı tahmin edilen handle'lar başka kişilere çıktı (ör. `@t3dotgg`, `@matthewberman`). Kanal eklerken mutlaka ID ve kanal adını doğrula.

## Açık sorular

- Konu motoru v0 bazı gürültüler üretiyor: "Scott" gibi belirsiz temsilci adları, kanalların videoya özgü ama alakasız etiketleri yüzünden zaman çizelgesine karışan videolar (ör. Antigravity'de AICodeKing'in Gemini Neon videosu). Birkaç günlük gözlemden sonra karar: etiket ağırlığını azaltmak mı, `topics.yaml` ile mi düzeltmek.
- Tek kanalda patlayan "erken sinyaller" radara alınmadı (anlamsız ad üretiyordu); bunlar Outlier Akışı'nda görünüyor. Sinyal sütunu en az 2 kanal ister.

- Momentum ve aşama eşikleri ilk veriler geldikten sonra kalibre edilecek.

## Son durum

### 2026-12-07 (8) — Bağımsız test (3 ajan)
Üç ayrı ajan projenin kopyası üzerinde test etti (kota harcanmadı). Bulgular doğrulandı, henüz düzeltilmedi:
- **Konu motoru:** etiketler konuları şişiriyor (OpenRouter'ın 8 videosundan yalnız 1'inin başlığında OpenRouter var); yeni dalga MiniMax M4 "zirve"ye düşüyor (medyan 0.96 < 1); sözlük kelimesi olan konular kaçıyor ("AI cracks encryption"); "Gemini 4 Live" gibi adlar dolgu kelimesinde kesiliyor; Qwen4/Qwen 4 sayımdan önce birleşmiyor; baseline'ı olmayan kanal (Julian Goldie) momentumu domine ediyor; "Scott" adı; sinyal hiç çıkmıyor; sözlük 1934 Webster (frontend, bitcoin vb. isim sanılıyor).
- **Toplayıcı/analiz:** yaş son ölçüme göre hesaplanıyor → güncellenmeyen videolar akışta donuyor; tek hata tüm saatlik turu kaybettiriyor; API anahtarı hata mesajında URL ile loga düşebilir; RSS/HTML hata ayrıştırma çökebilir; uykudan sonra hız yanlış; mini grafik tekilleştirme hatası; canlı yayın/premiere tarihleri güncellenmiyor; Shorts ≤180s kuralı normal kısa videoları da alıyor.
- **Web:** arama Türkçe küçük harf yüzünden "AI/OpenAI" bulamıyor; bozuk JSON'da beyaz sayfa (hata sınırı yok); Kanallar sayfası mobilde taşıyor; JSON dosyaları atomik yazılmıyor.
- **Depo:** anahtar/token yok (geçmiş dahil). Commit'lerde kişisel gmail görünüyor; plist'te /Users/rng yolu var.
Outlier formülü 6 videoda elle doğrulandı: doğru.

### 2026-12-07 (7)
- Proje git deposu yapıldı (`main`, ilk commit). README eklendi. `.gitignore`'a `data/logs/` ve `.claude/settings.local.json` eklendi; anahtar taraması temiz.
- GitHub'a gönderildi: `github.com/Cihanpehlivan/Trend-Radar-` (herkese açık; kullanıcı onayladı). Yeni değişiklikler: commit + `git push`. Herkese açık olduğu için anahtar veya kişisel veri commit'lenmemeli.

### 2026-12-07 (6)
- **Faz 2 tamam (v0):** `collector/topics.py` konu motoru: kelime öbeği patlama tespiti + kümeleme + aşamalar (sinyal/yükselen/zirve/sönen/izleniyor). Çıktı `web/public/data/topics.json`. Komut: `python -m collector topics`. Saatlik göreve eklendi.
- `collector/analysis.py`'den `score_videos()` ayrıldı (tüm videolar için outlier).
- `config/topics.yaml` oluşturuldu: Google Antigravity, ChatGPT Dots, Baidu Unlimited SVG birleştirmeleri ve yok sayma listesi.
- Web'e **Radar** sekmesi eklendi ve varsayılan yapıldı: 4 aşama sütunu, konu kartları, tıklayınca zaman çizelgesi (kim ne zaman girdi, resmi/ana akım işaretli).
- İlk sonuç: Yükselen: OpenRouter, Qwen 4. Zirve: Riemann, MiniMax M4, Google Antigravity, Cloudflare/NSA şifreleme haberi. Sönen: Gemini 4 Neon, post-quantum kriptografi.
- Kullanıcı Claude API bağlanmasını istemedi; Anthropic anahtarı adımı iptal edildi.

### 2026-12-07 (5)
- **Web ekranı yapıldı** (Vite + React, `web/`). Sekmeler: Outlier Akışı (kartlar, outlier rozeti, izlenme/beklenen/hız, mini izlenme grafiği; format, yaş, min outlier, kanal büyüklüğü, kategori filtreleri, arama, sıralama, sponsorlu göster/gizle) ve Kanallar (sıralanabilir tablo). "Radar" sekmesi Faz 2 için yer tutucu.
- Analiz çıktısına her video için `history` (yayından bu yana saat, izlenme) eklendi.
- Proje kökünde `Radarı Aç.command`: çift tıklayınca web ekranını açar.
- Tarayıcıda doğrulandı, konsol hatası yok.

### 2026-12-07 (4)
- Proje `~/Projeler/trend-avcısı`'na taşındı, Masaüstüne kısayol kondu, `.venv` yeniden kuruldu.
- Saatlik launchd görevi kuruldu ve ilk çalışması başarılı (çıkış kodu 0). Log: `data/logs/hourly.log`.
- Kullanıcıya YouTube API'nin ücretsiz olduğu açıklandı (kota aşılırsa istek reddedilir, ücret çıkmaz). Ücretli olabilecekler: Anthropic API (Faz 2), Firebase Blaze planı. Bunlar için önce kullanıcıya sorulacak.

### 2026-12-07 (3)
- **Faz 1 büyük ölçüde tamam:** `collector/` paketi yazıldı (config, youtube, storage, collect, analysis). Komutlar CLAUDE.md'de.
- Backfill yapıldı: 94 kanal, 4.667 video, 190 kota. Bir `collect` turu çalıştı (16 kota). Bugünkü toplam kota ~600 / 10.000.
- `analyze` çalışıyor: 375 video sıralandı, 790 sponsorlu video ayrıldı. Çıktı `web/public/data/outliers.json` ve `channels.json`.
- İlk sonuçlarda öne çıkanlar: Magi-2 vs Seedance 2.5 (AI video), ChatGPT Dots, Claude Projects, Hermes Agent, Terry Tao/Riemann.
- Eksik: saatlik zamanlama yok (hız ölçülmüyor), web ekranı yok.

### 2026-12-07 (2)
- **Faz 0 tamam:** `config/channels.yaml` oluşturuldu, 94 kanal. Hepsinin channel ID'si kanal sayfasından doğrulandı. Son 90 günde video atmayanlar ve yanlış eşleşen handle'lar çıkarıldı. İstisna: Andrej Karpathy, seyrek paylaşıyor ama her videosu büyük sinyal olduğu için listede.
- Kategoriler: haber 24, kodlama 19, araçlar 14, görsel/video 11, resmi 9, araştırma 8, ana akım 5, otomasyon 4.

### 2026-12-07
- Plan çıkarıldı ve onaylandı (`docs/PLAN.md`).
- Klasör yapısı kuruldu: `collector/`, `web/`, `data/`, `config/`, `docs/`.
- `CLAUDE.md`, `DEVAM.md`, `.gitignore`, `.env.example` oluşturuldu.
- Henüz kod yazılmadı.
