// Türkçe biçimlendirme yardımcıları ve etiketler

const compact = new Intl.NumberFormat("tr-TR", { notation: "compact", maximumFractionDigits: 1 });
const rtf = new Intl.RelativeTimeFormat("tr", { numeric: "auto" });

export const num = (n) => (n == null ? "—" : compact.format(n));

export function ago(iso) {
  if (!iso) return "—";
  const diffMin = (Date.now() - new Date(iso).getTime()) / 60000;
  if (diffMin < 60) return rtf.format(-Math.round(diffMin), "minute");
  if (diffMin < 60 * 48) return rtf.format(-Math.round(diffMin / 60), "hour");
  return rtf.format(-Math.round(diffMin / 1440), "day");
}

export function ageLabel(hours) {
  if (hours < 24) return `${Math.round(hours)} saat`;
  return `${(hours / 24).toFixed(hours < 72 ? 1 : 0)} gün`;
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
