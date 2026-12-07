# Trend Radarı: Proje Planı ve Metodoloji

## Amaç

Yabancı (İngilizce) yapay zeka YouTube kanallarını düzenli tarayıp **yükselen** trend dalgalarını erken yakalamak, bu dalgaları erken yakalayan **öncü kanalları** belirlemek. Kullanıcı Türkçe YouTube, LinkedIn ve X içeriği üretiyor; radarın çıktısı ona "şimdi ne çekmeliyim" sorusunun cevabını vermeli.

## Temel sorun

Toplam izlenme geçmişi gösterir, şimdiyi değil. 2 milyon izlenmiş bir "Opus 5.5" videosu o dalganın bittiğini gizler. Radar toplam izlenmeye **bakmaz**; aşağıdaki sinyallere bakar.

## Sinyaller

| Sinyal | Tanım | Not |
|---|---|---|
| Hız (velocity) | Son 6–24 saatte saat başına gelen izlenme | Snapshot'lar arasındaki fark / geçen saat |
| Aşırı performans (outlier) | Video izlenmesi / kanalın son ~30 videosunun **aynı yaştaki** medyan izlenmesi | Küçük kanalın patlaması büyük kanalın normal videosundan daha güçlü sinyal. Video kendi baseline'ına girmez, en az 10 video gerekir; az örnek/küçük baseline "düşük güven", kanalın son videoları da yüksekse "kanal yükselişte" (2026-12-07, benzer araçlarla karşılaştırma sonrası) |
| Yayılım | 72 saatlik pencerede aynı konuya giren kanal sayısı ve onların outlier skoru | Tek video şans olabilir, çoklu kanal dalgadır |
| İvme | Bu pencerenin momentumu / önceki pencerenin momentumu | Yükselen mi sönen mi |

### Konu momentum skoru (ilk sürüm, kalibre edilecek)

```
momentum(konu) = Σ (outlier_skoru × kanal_ağırlığı)   son 72 saatteki videolar için
ivme(konu)     = momentum(son 72s) / momentum(önceki 7 gün, 72s'ye normalize)
```

Kanal ağırlığı başlangıçta 1; Faz 3'ten sonra öncülük skoruyla artar.

### Aşamalar

- 🟢 **Sinyal:** yeni konu, 1–2 kanal, en iyi video ≥1.5x. En erken fırsat.
- 🟡 **Yükselen:** 3+ kanal ve dalga taze (ilk görülme ≤5 gün ya da önceki haftada neredeyse yok); ya da ivme ≥1.5 ve medyan outlier ≥0.8. Çok yeni videoların outlier'ı gürültülü olduğundan taze dalgada medyana bakılmaz.
- 🔴 **Zirve:** daha önce de konuşulmuş, 3+ kanal; ivme yavaşlamış ya da ana akım işliyor.
- ⚫ **Sönen:** son 72 saatte video yok (14 günde 3+ kanal vardı) ya da ivme < 0.7 ve medyan < 1x.

Momentum ve medyan kanal başına bir kez sayılır (kanalın o konudaki en iyi videosu); baseline'ı olmayan kanal 0.5 katkı yapar. Eşikler `collector/topics.py` başında; veri biriktikçe ayarlanacak.

### Kanal kategorilerinin rolü (`config/channels.yaml`)

- **Üretici kategorileri** (haber, araçlar, kodlama, otomasyon, görsel/video, araştırma): outlier ve momentum hesabına girer.
- **resmi** (OpenAI, Anthropic, DeepMind, NVIDIA…): outlier hesabına girmez. Bir konunun resmi lansman videosu dalganın **başlangıç zamanıdır**; öncü kanal analizinde "lansmandan kaç saat sonra girdi" ölçüsü buna göre hesaplanır.
- **anaakim** (MKBHD, ColdFusion, NetworkChuck…): bir konuyu bunlar işlemeye başladıysa dalga **zirveye yakındır**. Aşama tespitinde ek sinyal.

## Öncü kanal analizi

- Geçmiş her trend dalgası için: hangi kanal ilk videoyu **zirveden kaç gün önce** attı, o video nasıl performans gösterdi.
- Kanal başına **öncülük skoru** = erken girme sıklığı × erken girdiğinde isabet (outlier).
- Bu analiz yalnızca yayın tarihi + başlık + güncel izlenme ister, snapshot geçmişi gerekmez. Geriye dönük çekilen veriyle ilk günden yapılabilir.
- Öncü kanallar erken uyarı sistemi olur: biri yeni bir konuya girip outlier verirse radar hemen "Sinyal" işaretler.

## Veri toplama

- **Yeni videolar:** kanal RSS'i `https://www.youtube.com/feeds/videos.xml?channel_id=...` (kota harcamaz).
- **İstatistikler:** YouTube Data API v3 `videos.list` (50 video = 1 birim). Günlük kota 10.000 birim.
- **Geriye dönük:** `channels.list` → uploads playlist → `playlistItems.list` (1 birim / 50 video). Her kanalın son ~50 videosu ilk kurulumda çekilir, baseline hemen hesaplanır.
- **YASAK/KAÇIN:** `search.list` (100 birim). Sadece Türkçe boşluk kontrolünde (Faz 4), günde birkaç kez.
- **Snapshot:** son 30 gündeki videoların izlenme/beğeni/yorum sayıları saatlik kaydedilir (2026-12-07'ye kadar 14 gün). Hız ve ivme ancak bu zaman serisiyle ölçülür.
- **Konu çıkarma (Faz 2), yapay zeka API'si olmadan:** başlık + açıklamanın ilk cümlesinden 1-3 kelimelik öbekler çıkarılır. Video etiketleri kullanılmaz (kanallar etiketlere popüler her şeyi yazıp konuları şişiriyordu). Yazılışlar normalleşir (Qwen4 = Qwen 4, GPT-5.5 = gpt 5.5). "Özel ad gibi" öbekler (sayı içeren ya da sözlükte olmayan): son 72 saatte 2+ kanalda ya da son 14 günde 3+ kanalda geçen ve geçmişe göre en az 4 kat sıklaşanlar aday olur. Sıradan kelime öbekleri ("encryption") daha sıkı kuralla: 72 saatte 3+ kanal (ya da 14 günde 4+) ve neredeyse hiç geçmişi yok. Geçmişteki videoların %3'ünden fazlasında geçenler (ChatGPT, Claude) "her zaman var" sayılır. Aynı konunun öbekleri birleştirilir: yazım farkı, kelime alt kümesi ya da ortak videolar. Ayrıntı: `collector/topics.py` başındaki açıklama. Elle düzeltme: `config/topics.yaml`.

## Ekranlar

1. **Radar:** konular aşamalarına göre, momentum, kanal sayısı, öne çıkan videolar.
2. **Konu detayı:** hangi kanal ne zaman girdi (zaman çizelgesi), izlenme eğrileri, tutan başlık/thumbnail kalıpları.
3. **Kanallar:** öncülük skoru, isabet oranı, ortalama outlier.
4. **Outlier akışı:** son 48 saatte kanal ortalamasının 3x+ üstündeki videolar.
5. **Türkçe boşluk (Faz 4):** yükselen konu Türkçe YouTube'da işlenmiş mi.

## Mimari

**Lokal (şimdi):**
- `collector/` — Python 3. Toplama (RSS + API), snapshot, analiz.
- `data/radar.db` — SQLite.
- Analiz çıktısı statik JSON dosyalarına yazılır (`web/public/data/*.json`).
- `web/` — statik ön yüz (Vite + React), JSON'ları okur. Sunucu gerekmez.

**Firebase (sonra):**
- Hosting → `web/` statik build.
- Cloud Functions (Python) + Cloud Scheduler → saatlik toplayıcı.
- Firestore (veya Cloud Storage'da JSON) → depolama.
- Veritabanı erişimi `collector/storage.py` arkasında tutulur ki SQLite → Firestore geçişi tek dosyada olsun.

## Fazlar

| Faz | İçerik | Çıktı |
|---|---|---|
| 0 | Kanal listesi (80–150, büyük/orta/küçük karışık) + API anahtarı | `config/channels.yaml` |
| 1 | Toplayıcı: RSS + API, saatlik snapshot, geriye dönük 50 video, kanal baseline'ı | Outlier akışı |
| 2 | Kural tabanlı konu bulma (öbek patlaması), kümeleme, momentum + aşama | Radar ekranı |
| 3 | Geriye dönük öncü kanal analizi | Kanallar ekranı, erken uyarı |
| 4 | Türkçe boşluk, HN/Reddit/Google Trends, X/LinkedIn içerik açısı, günlük özet bildirimi | Tam radar |

Kapsam kararı: **İlk sürüm yalnızca YouTube.** Diğer kaynaklar Faz 4.
