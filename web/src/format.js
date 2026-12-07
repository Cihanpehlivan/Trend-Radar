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

// Outlier seviyesi -> renk sınıfı
export function heat(x) {
  if (x >= 10) return "h5";
  if (x >= 5) return "h4";
  if (x >= 3) return "h3";
  if (x >= 2) return "h2";
  return "h1";
}
