import { useCallback, useEffect, useRef, useState } from "react";
import { ago } from "./format.js";

// "Şimdi tara": yerel sunucudaki /api/scan uç noktasını kullanır (web/scan-api.js).
// Uç nokta yoksa (statik yayın) düğme hiç görünmez.
const API = `${import.meta.env.BASE_URL}api/scan`;

const mmss = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

export default function ScanButton({ onDone }) {
  const [st, setSt] = useState(null); // null: bilinmiyor / yok
  const [msg, setMsg] = useState(null);
  const [now, setNow] = useState(Date.now());
  const wasRunning = useRef(false);

  const refresh = useCallback(async () => {
    try {
      const r = await fetch(API, { cache: "no-store" });
      if (!r.ok || !(r.headers.get("content-type") || "").includes("json")) throw new Error();
      const s = await r.json();
      if (wasRunning.current && !s.running) {
        // tarama bitti: veriyi yenile, sonucu göster
        setMsg(s.last?.ok === false ? { err: true, text: "Tarama hatayla bitti. Ayrıntı: data/logs/hourly.log" } : { text: "Tarama bitti, veriler güncellendi." });
        onDone();
      }
      wasRunning.current = s.running;
      setSt({ ...s, _fetchedAt: Date.now() });
      setNow(Date.now());
    } catch {
      setSt(null);
    }
  }, [onDone]);

  // Tarama sürerken 3 sn'de bir, değilse dakikada bir durum sor (saatlik turu da görmek için)
  useEffect(() => {
    refresh();
    const t = setInterval(refresh, st?.running ? 3000 : 60000);
    return () => clearInterval(t);
  }, [refresh, st?.running]);

  // Geçen süre ve bekleme sayacı için saniyelik saat
  useEffect(() => {
    if (!st?.running && !(st?.cooldown_s > 0)) return;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [st?.running, st?.cooldown_s]);

  // Bilgi mesajı 8 sn sonra kaybolsun
  useEffect(() => {
    if (!msg) return;
    const t = setTimeout(() => setMsg(null), 8000);
    return () => clearTimeout(t);
  }, [msg]);

  if (!st) return null;

  const start = async () => {
    setMsg(null);
    try {
      const r = await fetch(API, { method: "POST", headers: { "X-Trend-Radar": "1" } });
      const s = await r.json();
      if (r.status === 202) {
        wasRunning.current = true;
        setSt({ ...s, running: true, started_at: s.started_at || new Date().toISOString(), _fetchedAt: Date.now() });
      } else {
        setMsg({ err: true, text: s.error || "Tarama başlatılamadı." });
        wasRunning.current = s.running;
        setSt({ ...s, _fetchedAt: Date.now() });
      }
    } catch {
      setMsg({ err: true, text: "Yerel sunucuya ulaşılamadı." });
    }
  };

  const elapsed = st.running && st.started_at ? Math.max(0, (now - Date.parse(st.started_at)) / 1000) : 0;
  const fetchedAt = st._fetchedAt ?? now;
  const cooldown = st.running ? 0 : Math.max(0, Math.ceil(st.cooldown_s - (now - fetchedAt) / 1000));

  let label = "Şimdi tara";
  if (st.running) label = `${st.trigger === "hourly" ? "Saatlik tarama" : "Taranıyor"}… ${mmss(elapsed)}`;
  else if (cooldown > 0) label = `Şimdi tara (${mmss(cooldown)})`;

  const last = st.last?.finished_at ? `Son tarama ${ago(st.last.finished_at)}${st.last.trigger === "manual" ? " (elle)" : " (saatlik)"}.` : "";
  const title = st.running
    ? "YouTube'dan yeni videolar ve izlenmeler çekiliyor, ardından analiz ve konu motoru çalışıyor. Genelde 1 dakika sürer."
    : cooldown > 0
      ? `Kotayı korumak için iki tarama arası en az 5 dakika. ${last}`
      : `Saatlik taramayı beklemeden şimdi tara (~30 kota birimi; yeni konular için Türkçe arama +100/konu). ${last}`;

  return (
    <div className="scan">
      <button className={"scan-btn" + (st.running ? " running" : "")} onClick={start} disabled={st.running || cooldown > 0} title={title}>
        <span className="scan-dot" aria-hidden="true" />
        {label}
      </button>
      <span className={"scan-msg" + (msg?.err ? " err" : "")} role="status" aria-live="polite">
        {msg?.text}
      </span>
    </div>
  );
}
