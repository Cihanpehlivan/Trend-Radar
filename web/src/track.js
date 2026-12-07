// Konu takibi: "takipte" / "çektim" işaretleri bu tarayıcıda (localStorage) saklanır.
// Sunucu yok; başka tarayıcı ya da makinede görünmez.
import { useCallback, useEffect, useState } from "react";

const KEY = "trendRadar.tracked";
const EVENT = "trend-radar-tracked";

export const TRACK_LABEL = { takipte: "Takipte", cektim: "Çektim" };

function read() {
  try {
    return JSON.parse(localStorage.getItem(KEY)) || {};
  } catch {
    return {};
  }
}

// "Son bakışından beri": kullanıcının "Gördüm" dediği anki durum (konu aşamaları + 10×+ videolar).
// İlk açılışta sessizce o anki durum kaydedilir; sonraki açılışlarda fark gösterilir.
const SEEN_KEY = "trendRadar.seen";
export const HOT_MIN = 10;
export const ACTIVE_STAGES = ["sinyal", "yukselen", "zirve"];

export function snapshot(topics, feed) {
  return {
    at: new Date().toISOString(),
    stages: Object.fromEntries(topics.map((t) => [t.id, t.stage])),
    hot: feed.filter((v) => (v.outlier ?? 0) >= HOT_MIN).map((v) => v.video_id),
  };
}

export function sinceDiff(seen, topics, feed) {
  if (!seen) return null;
  const hot = new Set(seen.hot);
  const fresh = [], moved = [];
  for (const t of topics) {
    if (!ACTIVE_STAGES.includes(t.stage) && t.stage !== "sonen") continue;
    const before = seen.stages[t.id];
    if (ACTIVE_STAGES.includes(t.stage) && (!before || before === "izleniyor")) fresh.push(t);
    else if (before && before !== t.stage && before !== "izleniyor") moved.push({ t, before });
  }
  const videos = (feed ?? [])
    .filter((v) => (v.outlier ?? 0) >= HOT_MIN && !hot.has(v.video_id))
    .sort((a, b) => b.outlier - a.outlier);
  return { fresh, moved, videos };
}

export function useSeen() {
  const [seen, setSeenState] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem(SEEN_KEY));
    } catch {
      return null;
    }
  });
  const setSeen = useCallback((s) => {
    localStorage.setItem(SEEN_KEY, JSON.stringify(s));
    setSeenState(s);
  }, []);
  return [seen, setSeen];
}

export function useTracked() {
  const [tracked, setTracked] = useState(read);
  useEffect(() => {
    const sync = () => setTracked(read());
    window.addEventListener(EVENT, sync);
    window.addEventListener("storage", sync); // başka sekmede değişirse
    return () => (window.removeEventListener(EVENT, sync), window.removeEventListener("storage", sync));
  }, []);
  // status: "takipte" | "cektim" | null (kaldır)
  const setStatus = useCallback((topic, status) => {
    const all = read();
    if (status) all[topic.id] = { status, name: topic.name, stage: topic.stage, at: new Date().toISOString() };
    else delete all[topic.id];
    localStorage.setItem(KEY, JSON.stringify(all));
    window.dispatchEvent(new Event(EVENT));
  }, []);
  return [tracked, setStatus];
}
