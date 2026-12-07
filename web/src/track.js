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
