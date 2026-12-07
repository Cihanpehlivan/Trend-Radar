// Türkçe biçimlendirme yardımcıları ve etiketler

const compact = new Intl.NumberFormat("tr-TR", { notation: "compact", maximumFractionDigits: 1 });
const rtf = new Intl.RelativeTimeFormat("tr", { numeric: "auto" });

const dec1 = new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 1, minimumFractionDigits: 1 });
const dec0 = new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 0 });

export const num = (n) => (n == null ? "—" : compact.format(n));

// Kat değeri: 5,5× / 12× (Türkçe ondalık virgülü)
export const times = (x) => (typeof x !== "number" || !isFinite(x) ? "—" : (Math.abs(x) >= 10 ? dec0 : dec1).format(x) + "×");

// Arama için harf katlama: "AI" Türkçe kuralla "aı" olur; ı/i farkını yok sayarak hem
// İngilizce başlıklar (OpenAI) hem Türkçe yazım (İstanbul) bulunur.
export const fold = (s) => (s || "").toLocaleLowerCase("tr").replace(/ı/g, "i").replace(/i̇/g, "i");

// Kanal normaline göre düz cümle: 2,0× -> "kanal normalinin 2,0 katı"
// short: rakam yanında zaten gösteriliyorsa ("2,2× kanal normalinin üstünde")
export function vsNormal(x, short = false) {
  if (typeof x !== "number" || !isFinite(x)) return "kanal normali bilinmiyor";
  if (x >= 1.3) return short ? "kanal normalinin üstünde" : `kanal normalinin ${times(x).replace("×", "")} katı`;
  if (x >= 0.8) return "kanal normali civarında";
  return "kanal normalinin altında";
}

export function ago(iso) {
  if (!iso) return "—";
  const diffMin = (Date.now() - new Date(iso).getTime()) / 60000;
  if (diffMin < 60) return rtf.format(-Math.round(diffMin), "minute");
  if (diffMin < 60 * 48) return rtf.format(-Math.round(diffMin / 60), "hour");
  return rtf.format(-Math.round(diffMin / 1440), "day");
}

export function ageLabel(hours) {
  if (hours < 24) return `${Math.round(hours)} saat`;
  return `${(hours < 72 ? dec1 : dec0).format(hours / 24)} gün`;
}

export const TIER = { kucuk: "Küçük", orta: "Orta", buyuk: "Büyük", bilinmiyor: "?" };

export const CATEGORY = {
  haber: "Haber",
  araclar: "Araçlar",
  kodlama: "Kodlama",
  otomasyon: "Otomasyon",
  gorsel_video: "Görsel/Video",
  arastirma: "Araştırma",
  resmi: "Resmi",
  anaakim: "Ana akım",
};

// Video açıları (collector/angles.py ile aynı anahtarlar)
export const ANGLE = {
  otorite: ["Otorite / konuk", "Tanınmış şirketten ya da kişiden konuşma, röportaj"],
  karsilastirma: ["Karşılaştırma", "X mi Y mi, fiyat/performans kıyası"],
  ucretsiz: ["Ücretsiz alternatif", "Bedava, açık kaynak, abonelik yok"],
  kurdum: ["Kurdum / yaptım", "Bir şeyi baştan sona kurma hikâyesi"],
  para: ["Para / fırsat", "Gelir, otomatik kazanç, iş fırsatı"],
  deney: ["Denedim / test", "Kendi deneyimi, test, inceleme"],
  lansman: ["Lansman haberi", "Yeni çıktı, duyuruldu, ilk bakış"],
  rehber: ["Rehber / kurs", "Nasıl yapılır, eksiksiz anlatım"],
  liste: ["Liste", "N araç, N yol, N ipucu"],
  uyari: ["Uyarı / tartışma", "Tehlike, hata, gerçek yüz, drama"],
  yaratici: ["Yaratıcı / anlatı", "Kısa film, klip, hikâye"],
  sok: ["Şaşırtıcı iddia", "İnanılmaz, çılgın, kimse beklemiyordu"],
  gorus: ["Görüş / analiz", "Neden, ne anlama geliyor, gelecek"],
  diger: ["Diğer", "Belirgin bir kalıba uymayan başlık"],
};
export const angleName = (a) => (ANGLE[a] || [a])[0];

// Outlier seviyesi -> renk sınıfı
export function heat(x) {
  if (x >= 10) return "h5";
  if (x >= 5) return "h4";
  if (x >= 3) return "h3";
  if (x >= 2) return "h2";
  return "h1";
}
