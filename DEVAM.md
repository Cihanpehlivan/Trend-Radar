# Devam Notları

> Yeni bir sohbette Claude'a şunu yazman yeterli: **"DEVAM.md'yi oku ve kaldığımız yerden devam et."**
> (Claude bunu CLAUDE.md sayesinde zaten kendiliğinden okur.)

## Sıradaki adım

1. **Birkaç gün veri biriksin**, sonra:
   - Konu aşama eşiklerini (`collector/topics.py` → `_stage`) gerçek dalgalara bakarak ayarla.
   - Büyüme eğrisi g(saat)'i snapshot'larla kalibre et (`collector/analysis.py`).
   - Konu motorunun yanlış birleştirmelerini/gürültüsünü `config/topics.yaml` ile temizle.
2. **Faz 3: Öncü kanallar.** Geçmiş konular için her kanalın ne kadar erken girdiğini (resmi lansmana veya konunun ilk videosuna göre) ve isabetini ölç → öncülük skoru → Kanallar sekmesi + radarda ağırlık.
3. Faz 4 fikirleri: Türkçe boşluk kontrolü, günlük özet bildirimi (kullanıcı sabah 9'da bir şey istedi: "bugün yükselenler" özeti adayı), X/LinkedIn içerik açısı.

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
- **Shorts tespiti:** önce süre ≤ 180 sn; sonra `youtube.com/shorts/<id>` adresine HEAD isteğiyle doğrulanıyor (Shorts 200, normal video 303 yönlendirme; kotasız, ~0.8 sn/video). Her turda en fazla 300 video; `short_checked` sütunu sonucu saklar. 61-180 sn videoların bir kısmı normal video çıktı.
- **API anahtarı URL'de değil `X-Goog-Api-Key` başlığında gidiyor:** hata mesajlarına/loglara sızmasın diye. Bağlantı hataları yalnızca istisna türüyle yazılır.
- **Yaş iki türlü:** outlier için son ölçüm anına göre, akış filtresi ve ekrandaki yaş için şimdiye göre. Son ölçümü 6 saatten eski videolar (silinmiş/gizlenmiş) akışa girmez.
- **JSON çıktılar atomik yazılıyor** (`config.write_json`: geçici dosya + `os.replace`).
- **YouTube RSS en son 15 videoyu verir.** Günde 15'ten fazla video atan kanal yok ama geriye dönük veri için API (`playlistItems.list`) gerekiyor.
- Kanal sayfasından abone sayısı okumak güvenilmez; abone sayısını API'den al.
- Bazı tahmin edilen handle'lar başka kişilere çıktı (ör. `@t3dotgg`, `@matthewberman`). Kanal eklerken mutlaka ID ve kanal adını doğrula.

## Açık sorular

- Açıklamanın ilk cümlesi bazen sponsor/bağlantı cümlesi; konuya alakasız video katabiliyor (ör. Grok Bot zaman çizelgesinde Riemann videosu). Gözlemle: gerekirse yalnızca başlık sayılsın.
- Aynı haberin farklı ifadeleri (encryption / cryptography) otomatik birleşmiyor; şimdilik `topics.yaml` ile birleştirildi ("Yapay zeka şifre kırma").
- Türkçe başlıklarda her kelime "özel ad" sayılır (sözlük İngilizce). Faz 4'te Türkçe kanallar eklenirse ayrı sözlük gerekecek.
- Tek kanalda patlayan "erken sinyaller" radara alınmadı (anlamsız ad üretiyordu); bunlar Outlier Akışı'nda görünüyor. Sinyal sütunu en az 2 kanal ister.

- Momentum ve aşama eşikleri ilk veriler geldikten sonra kalibre edilecek.

## Son durum

### 2026-12-07 (22) — İçgörü katmanı: "Neden patladı?" ve çekim brifi
- **Veri bulgusu** (483 uzun video, 45 patlama ≥3×): başka 3×+ videosu olan kanalda %13 (diğerleri %6), küçük kanalda %17, radar konusundaki videoda %13, 30+ dk videoda %5. Patlayanların etkileşimi **düşük** (0,82 / 0,96): soğuk kitleye ulaşıyorlar. Gün ve saat gürültü.
- **Yeni toplayıcı adımları** (`hourly.sh`'ta `turkce`'den sonra, hata taramayı durdurmaz):
  - `yorumlar` (`collector/yorumlar.py`): patlayan ve aktif konudaki videolarda `commentThreads.list` (**1 birim/video**), en çok beğenilen 100 yorumdan izleyici soruları. Video başına 72 saatte bir, tur başına en fazla 20, kota 8.500'ü geçtiyse durur.
  - `arama` (`collector/arama.py`): YouTube otomatik tamamlama (TR ve EN), kotasız. **Resmi olmayan uç nokta** (`suggestqueries.google.com`): kapanırsa yalnız "Aramada iz yok" görünür. Konu başına 24 saatte bir. Durum: tr / genel / yok.
  - `kapak` (`collector/kapak.py`, **Pillow gerekir**): kapak parlaklık, kontrast, doygunluk, detay, 3 baskın renk. Görsel saklanmaz. İlk turda 581 kapak.
  - `icgoru` (`collector/icgoru.py`): hepsini birleştirir → `outliers.json` › `insights`, `topics.json`'da `validated`, `angles`, `questions`, `search`.
- **Açı** (`collector/angles.py`): başlıktan kural tabanlı 13 açı (otorite, karşılaştırma, ücretsiz, kurdum, para, deney, lansman, rehber, liste, uyarı, yaratıcı, şok, görüş). ~%42 "diğer". Otorite = konuşmacı adı + kurum/rol.
- **Ön yüz:**
  - Kartta **"Neden?"** satırı (≥2×): dalga, erken, açı, otorite, kanal, kitle, eğri, kapak. Düşük etkileşim artık "Kitlesinin dışına çıktı" (olumlu).
  - Akışta **"Ne çalışıyor?"** (`web/src/insights.jsx`): Açılar / Başlık kalıpları / Kapaklar sekmeleri. Açı satırına tıklayınca akış süzülür.
  - Radar: **"Teyitli talep (n)"** (≥2 kanal 2×+) ve **"Türkçe'de aranıyor"** bayrakları; öneri puanına çarpan olarak girer. Konu detayında **Çekim brifi** (çalışan açı, referans videolar, izleyici soruları, TR/EN anahtar kelimeler, "Brifi kopyala").
- **Açık kalan:** Hız eğrisi (sıçrama / hızlanıyor / sönüyor / istikrarlı) en az 6 snapshot ve 12 saat ister. Windows'taki veritabanında yok; **Mac'in saatlik verisiyle** görünür. Mac'te `git pull` sonrası `.venv/bin/pip install -r requirements.txt` (Pillow). Örneklemler küçük: kapak ve açı farklarını kesin kural sayma.

### 2026-12-07 (21) — Arayüz: ilk 5 UI/UX önerisi
- **Akış filtreleri:** üstte tek satır (süre, eşik, sıralama, arama, **"Filtreler (n)"**). Biçim, kanal boyu, kategori ve sponsorlu ayarı panelde. Konu çipleri ilk 8 + "daha fazla". Filtre alanı 230 → 98 px; telefonda ilk kart 1054 → 676 px.
- **Kart:** görselin üstünde yalnız outlier, Shorts ve yaş. Sponsorlu / etkileşim / kanal yükselişte / düşük güven başlığın altında simgeli tek satır (`CardNotes`).
- **"Son bakışından beri"** (`track.js` › `useSeen`, `sinceDiff`): yeni konular, aşama değişenler, yeni 10×+ videolar. "Gördüm" o anki durumu kaydeder; ilk açılışta sessizce kaydedilir. localStorage'da.
- **Öneri kartı:** rakam dizisi yerine cümle (`pickReason`, `format.js` › `vsNormal`). "1,0× kanal normalinin üstünde" çelişkisi giderildi.
- **Pano:** 3 sütun (Sinyal, Yükselen, Zirve); Sönen altta katlanır. Yöntem metni "Nasıl çalışır?" altında, aşama açıklamalarıyla.
- Sıradaki UI adayları (yapılmadı): çift etiket (◉ Google Antigravity + Antigravity), boş "/saat" sütunu, "1,5 B" yerine "bin", kartta "fikir kutusu", Kanallar'da "Faz 3" metni ve kanala tıklayınca radardaki videoları, telefonda kısa üst çubuk ve kart listesi Kanallar, terim sözlüğü, Zirve rengi.

### 2026-12-07 (20) — Etkileşim sinyali, başlık kalıpları, kapak galerisi, konu takibi
- **Etkileşim** (`analysis.py` › `score_videos`): (beğeni + yorum) / izlenme; kanal-format normali = olgun, sponsorsuz videoların medyanı (en az 5 örnek). Video ≥ 24 saat ve outlier ≥ 2× ise oran normalin < 0,5'i → `dusuk` ("Düşük etkileşim": izlenme dış trafikten/tıklama tuzağından gelmiş olabilir), ≥ 2 katı → `yuksek`. İlk turda 16 düşük, 2 yüksek. Akışta "Sırala: Etkileşim" seçeneği. Konu skoruna henüz girmiyor (önce veride doğrulansın).
- **Başlık kalıpları** (`web/src/patterns.js`, `components.jsx` › `PatternTable`): 12 kural tabanlı kalıp (vs, I tested, just dropped, how to, in N minutes, sayılı liste, soru, abartı, free, uyarı, BÜYÜK HARF, I built). Akışta outlier eşiği HARİÇ aynı filtrelerle hesaplanır (yoksa yalnız kazananlar karşılaştırılır); konu detayında 6+ içerik üretici videosu varsa. "Diğerlerine göre" = kalıplı medyan / kalıpsız medyan. 30 günde: free 1,6×, vs 1,6×, abartı 1,5×; how-to 0,8×.
- **Kapak galerisi:** konu detayında, en çok aşan videolar önce.
- **Konu takibi** (`web/src/track.js`): detayda "Takibe al" / "Çektim"; panoda "Takibim" şeridi (işaretlendiği aşama → şimdiki aşama), kartta rozet. "Çektim" konular "Bugün ne çekmeli?"den çıkar. **localStorage'da**: yalnız o tarayıcıda, iki makine arasında taşınmaz.

### 2026-12-07 (19) — Konu hesabında etiketli videoların ağırlığı
- `topics.py` › `topic_outlier`: konu momentumu ve medyan/en iyi outlier hesabında "kanal yükselişte" videonun skoru kanal eğilimine bölünür; "düşük güven"de 1× üstü yarıya iner. Ekranda ham skor kalır.
- Etki: Google Antigravity Yükselen → **Zirve** (momentum 11 → 2,7, medyan 16,5× → 1,1×). Yükselişi büyük ölçüde tek kanaldan (Evan Burger, kanal eğilimi 13,9×, düşük güven) geliyordu; konu 212 gün önce resmi lansmanla başlamış, Türkçe'de 3 video var. Diğer konular değişmedi.
- Bilinen ödünleşim: bir kanal tam da bu konu sayesinde yükseliyorsa, bölme o konunun sinyalini de küçültür. Tahmin günlüğü bunun doğru olup olmadığını gösterecek.

### 2026-12-07 (18) — Yeni sinyal bildirimi; Alibaba ve Masterclass yok sayıldı
- `collector/notify.py` + `python -m collector notify` (saatlik taramada `turkce`'den sonra; hata taramayı durdurmaz). Bir konu Sinyal ya da Yükselen aşamasına **ilk** girdiğinde bir kez bildirilir; Sinyal → Yükselen geçişi yeniden bildirilir. Kayıt `notified` tablosu. Aynı turdaki yeni konular tek bildirimde (en fazla 4 satır), her satırda aşama, 3 günlük kanal sayısı, Türkçe durumu.
- Mac: `osascript` (display notification, "Glass" sesi). Windows: PowerShell ile yerleşik bildirim (uygulama adı "Windows PowerShell" görünür). Windows'ta denendi: gösterildi. **Mac'te denenmedi**; launchd görevinden bildirim gelmezse Sistem Ayarları › Bildirimler'de "Script Editor"/osascript izinlerine bak. Kapatmak: `TREND_RADAR_NOTIFY=0`.
- Bildirimin tıklanınca panoyu açması yok (osascript sınırı).
- `config/topics.yaml` › `yoksay`: `alibaba`, `masterclass` (genel kelimeler, ilgisiz videoları tek konu sanıyordu).

### 2026-12-07 (17) — "Bugün ne çekmeli?" kartı
- Radar sekmesinin üstünde 3 fırsat (`web/src/Radar.jsx` › `pickTopics`, yalnız ön yüz). Puan = Türkçe ağırlığı (yok 1, az 0.6, bilinmiyor 0.5, var 0.15) × aşama (Yükselen 1, Sinyal 0.85, Zirve 0.4) × (1 + ln(1 + momentum)); ana akımdakiler hariç. Kartta: aşama, Türkçe durumu, 3 günlük kanal sayısı, medyan, ivme, ilk görülme, en iyi örnek video. Tıklayınca konu detayı.
- İlk sonuç: Alibaba, Baidu Unlimited SVG, Qwen4-35B (hepsi Türkçe'de yok). "Alibaba" gibi genel şirket adları zayıf konu (en iyi videosu konu dışı): konu motoru gürültüsü, `topics.yaml` › `yoksay` ya da birleştirme ile düzeltilebilir.
- Sıradaki: yeni Sinyal/Yükselen çıkınca masaüstü bildirimi (fikir listesinde 3. madde), sabah özeti.

### 2026-12-07 (16) — Türkçe boşluk kontrolü
- `collector/turkce.py` + `python -m collector turkce` (saatlik taramada `topics`'ten sonra; hata verse de tarama başarılı sayılır). Sinyal/Yükselen/Zirve konuları için Türkçe YouTube araması (`search.list`, relevanceLanguage=tr, regionCode=TR, son 30 gün). Sorgu: konu adı + 2 diğer adı, `|` (OR) ile; parantez içi atılır.
- Video sayılması için: Türkçe (videonun dili tr ya da başlık/açıklamada ı ğ ş veya sık Türkçe kelimeler) **ve** konuyla ilgili (öbekler kesişiyor ya da konu adı geçiyor). Durum: 0 yok (fırsat), 1-2 az, 3+ var.
- Kota koruması: konu başına 24 saatte bir, tur başına en fazla 5 arama, günlük kota 8.000'i geçtiyse arama yok. Önbellek `tr_checks` tablosu. Beklenen: günde ~700 birim.
- Ön yüz: Radar kartında "Türkçe'de yok / az (n) / var (n)" etiketi; konu detayında bulunan Türkçe videolar.
- İlk sonuç: Antigravity var (3), MiniMax M4 az (2), Qwen4-35B, Alibaba, Baidu SVG, şifre kırma: yok.
- Açık: "Masterclass" gibi gürültü konular da arama harcıyor (`config/topics.yaml` › `yoksay` ile çıkar). Türkçe tespiti sezgisel; yanlış pozitif/negatif gözlemle.

### 2026-12-07 (15) — Outlier Akışı'na konu etiketleri
- `config/etiketler.yaml`: 22 etiket (Claude, ChatGPT, Gemini, Antigravity, Grok, NVIDIA, Qwen, Ajanlar…), yalnız **başlıkta** tam kelime eşleşmesi (açıklamanın sponsor cümlesi etiketi bozmasın). `analysis.py` her videoya `tags` ekler.
- Ön yüz: kartta etiketler; videonun girdiği radar konuları (İzleniyor hariç) ◉ ile ayrı renkte. Akışta "Konu" filtre satırı: en sık 24 etiket sayısıyla, çoklu seçim (herhangi biri).
- İlk sonuç: 749 videonun 362'si etiketli (Claude 182, Ajanlar 64, ChatGPT 61, Gemini 44).
- Not: aynı şey iki kez görünebilir (sabit "Antigravity" + radar "◉ Google Antigravity"). Rahatsız ederse birleştirilebilir.

### 2026-12-07 (14) — Tahmin günlüğü (doğruluk ölçümü)
- Zayıf nokta incelemesinde en büyük eksik: radarın doğru olup olmadığını ölçen bir şey yoktu. Kuruldu:
  - `predictions` tablosu (`storage.py`): `topics` her çalıştığında o günün konuları, aşamaları ve öbekleri yazılır (gün başına konu başına son kayıt).
  - `python -m collector evaluate` (`collector/evaluate.py`): 7 günü dolmuş tahminler için, konu motorundan bağımsız sonuç ölçer: sonraki 7 günde konuya giren **yeni** kanal sayısı (önceki 14 günde girmemiş), ≥2 ise "yayıldı"; sonraki videoların medyan outlier'ı. Her (konu, aşama) ilk görüldüğü günle bir kez sayılır. Sonuç `web/public/data/accuracy.json`.
  - Okuma: Yükselen/Sinyal'in yayılma oranı, kontrol grubu İzleniyor'dan belirgin yüksek olmalı; Sönen düşük olmalı. Değilse aşama eşikleri ayırt etmiyor.
- Kayıt 2026-12-07'de başladı; ilk anlamlı sonuç ~2026-12-14. **Değerlendirmeyi Mac'te yap** (saatlik çalışan, sürekli kayıt tutan makine). Birkaç hafta veriyle eşikleri (`topics.py` › `_stage`) buna göre ayarla.
- Yapılmadı (öneri listesinde 5. madde): konu momentumunda "kanal yükselişte" / "düşük güven" videolarının ağırlığını düşürmek.

### 2026-12-07 (13) — Benzer araçlarla karşılaştırma ve 3 düzeltme
- vidIQ, 1of10, ViewStats, Vamos, OutlierKit, OverseerOS yöntemleri okundu. Temel formül hepsinde aynı (video / kanal normali). Radar medyan, yaş düzeltmesi, sponsor/canlı ayrımı ve kanallar arası yayılımla önde.
- Eklendi (`collector/analysis.py`, kart etiketleri `web/src/components.jsx`):
  1. Video kendi baseline'ından çıkarılıyor (leave-one-out; 30 günlük pencereyle gerekli oldu).
  2. Baseline için en az 10 video (önce 5). "Düşük güven" etiketi: <15 video ya da baseline <5.000.
  3. "Kanal yükselişte" etiketi: kanalın son 5 videosunun medyan skoru ≥2 (ör. Evan Burger, medyan 13.9×).
- İlk sonuç: 749 videonun 203'ü düşük güven, 62'si kanal yükselişte. Bu eşikler gözlemle ayarlanabilir.
- **Kalan en önemli eksik:** yaş eğrisi g(saat) hâlâ varsayım. Snapshot birikince kanal/format bazında gerçek eğriyle kalibre et ("aynı yaştaki" karşılaştırma; ViewStats yaklaşımı). Shorts'un eğrisi ayrı olmalı.

### 2026-12-07 (12) — 3 yeni kanal, 30 günlük pencere, Shorts yalnız süreyle
- Kanal eklendi (97 kanal): Evan Burger (`@EvanBurgerAISystems`, araclar), Peter Yang (`@PeterYangYT`, araclar), Simon Scrapes (`@simonscrapes`, otomasyon). ID'ler API'den doğrulandı. Nate Herk zaten listedeydi.
- `TRACK_DAYS` 14 → **30** (kullanıcının isteği: "son bir ayda kanal normalini katlayan videolar"). Outlier Akışı ve snapshot penceresi 30 gün; akışa "30 gün" filtresi, Kanallar sekmesi metinleri 30 gün. Saatlik tarama ~16 → ~30 kota (günde ~700). Konu motorunun 72 saat / 14 gün pencereleri değişmedi.
- Shorts artık **yalnız süreyle** (≤180 sn) ayrılıyor; youtube.com/shorts HEAD kontrolü kaldırıldı (backfill 10+ dk → 1 dk). Bedeli: 61-180 sn'lik bazı normal videolar Shorts sayılabilir. Daha önce doğrulanmış (`short_checked=1`) videolar doğrulanmış değerini korur.
- İlk sonuç: Evan Burger "Google Antigravity Just Dropped 10 MASSIVE Features" 105×.

### 2026-12-07 (11) — Windows'ta çalıştırma
- Repo Windows'a klonlandı (`C:/Users/cihan2/Documents/Trend-Radar`). `.venv` (Python 3.12), web paketleri, `.env` kuruldu. Backfill (94 kanal, 2350 video, 96 kota), analyze, topics, web ekranı ve "Şimdi tara" düğmesi Windows'ta denendi: çalışıyor.
- Uyarlamalar (Mac'i bozmaz): `scripts/hourly.sh` Python'u `.venv/bin` veya `.venv/Scripts`'te arar, `PYTHONUTF8=1`. `web/scan-api.js` Windows'ta Git Bash'i tam yoluyla çalıştırır (`bash` adı WSL'e gidebilir). `collector/` dosya okuma/yazmaları `encoding="utf-8"` (Windows varsayılanı cp1254; `channels.yaml` okunamıyordu). `requirements.txt` + `tzdata` (Windows'ta saat dilimi verisi yok).
- Sözlük repoya alındı: `config/words.txt` = FreeBSD `share/dict/web2` (public domain, macOS'takiyle aynı liste). `topics.py` önce bunu, yoksa `/usr/share/dict/words`'ü okur. Firebase geçişi için de hazır.
- Windows'ta saatlik otomatik görev **yok** (launchd yalnız Mac). Veritabanı makineye özel: Windows ile Mac'in `data/radar.db`'si ayrı.
- Windows'ta PowerShell betik çalıştırmayı engelliyor: `npm` yerine `npm.cmd` kullan (`npm.cmd --prefix web run dev`).

### 2026-12-07 (10) — "Şimdi tara" düğmesi
- Üst çubuğa "Şimdi tara" düğmesi eklendi (`web/src/ScanButton.jsx` + yerel uç nokta `web/scan-api.js`). Saatlik görev kalıyor; düğme beklemeden taramak için. Kullanıcıya sabah 9 anahtarı yerine bu önerildi: günde tek tarama hız ölçümünü ve erken yakalamayı bozar.
- `scripts/hourly.sh`: kilit (`data/scan.lock`, aynı anda iki tarama yok), sonuç `data/last-scan.json`, tetikleyici (hourly/manual) logda.
- Testte "database is locked" çıktı (uzun Shorts kontrolü yazma kilidini tutuyordu). Çözüm: SQLite WAL + 60 sn bekleme, Shorts kontrolünde her videodan sonra commit, tur başına en fazla 100 kontrol. Eşzamanlı çalışmayla yeniden denendi: başarılı.
- Güvenlik: POST yalnızca aynı sayfadan (özel başlık + Origin), girdi almaz; başarılı taramadan sonra 5 dk bekleme (kota koruması).

### 2026-12-07 (9) — Test bulgularının hepsi düzeltildi
- **Konu motoru (v1):** etiketler sayılmıyor; yazılış normalleştirme (Qwen4 = Qwen 4); "vs/and" ortadaki öbekler yok; sözlükteki kişi adları (Scott) tek başına konu olamaz; sıradan kelime konuları sıkı kuralla aday ("encryption"); "live/fast" dolgu listesinden çıktı (Gemini 4 Live); momentum/medyan kanal başına bir kez, baseline'ı olmayan 0.5; taze dalga (ilk görülme ≤5 gün) "yükselen"; sinyal eşiği 1.5x; modern kelimeler GENERIC'e eklendi; kelime düzeyinde "her zaman var" filtresi. Sonuç: OpenRouter (etiketle şişmiş) düştü, MiniMax M4 yükselen, şifreleme haberi tek konu.
- **Toplayıcı:** RSS ve 50'lik API parçaları tek tek hata toleranslı; kota dolunca durur; tur kaydı her durumda yazılır; anahtar başlıkta; RSS/HTML/JSON hata ayrıştırma güvenli; Shorts URL ile doğrulanıyor; canlı yayın tarihi gerçek başlama anı; upcoming/live videolar takipte; yaml'dan silinen kanal pasif; kota günü Pasifik saati.
- **Analiz:** akış yaşı şimdiye göre, eski ölçümlü video akışta yok; hız 12 saatten eski referans kullanmaz, negatif olmaz; mini grafik tekilleştirme düzeldi; canlı yayınlar ayrı baseline.
- **Web:** arama ı/i katlamalı ("AI", "OpenAI" bulunuyor); hata sınırı + eksik/bozuk dosya mesajı; Kanallar mobilde taşmıyor; filtreler sekme değişince korunuyor; Türkçe ondalık virgül; panel odak/kaydırma kilidi; Hız sıralaması veri yokken kapalı; sponsor sayısı filtreye göre.
- **Depo:** plist şablon (`__PROJECT_DIR__`) + `scripts/install-hourly.sh`; README'ye gereksinimler; commit e-postası GitHub noreply.
- Tarayıcıda doğrulandı (masaüstü + 375px, bozuk/eksik veri senaryoları), konsol hatası yok.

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
