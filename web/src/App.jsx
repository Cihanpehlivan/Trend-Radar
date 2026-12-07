import { useEffect, useMemo, useState } from "react";
import { Chips, Segmented, VideoCard } from "./components.jsx";
import Radar from "./Radar.jsx";
import { CATEGORY, TIER, ago, heat, num } from "./format.js";

const REFRESH_MS = 5 * 60 * 1000;
const CREATOR_CATS = ["haber", "araclar", "kodlama", "otomasyon", "gorsel_video", "arastirma"];

function useData(path) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  useEffect(() => {
    let alive = true;
    const load = () =>
      fetch(path, { cache: "no-store" })
        .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
        .then((d) => alive && (setData(d), setError(null)))
        .catch((e) => alive && setError(String(e)));
    load();
    const t = setInterval(load, REFRESH_MS);
    return () => ((alive = false), clearInterval(t));
  }, [path]);
  return [data, error];
}

export default function App() {
  const [tab, setTab] = useState("radar");
  const [outliers, err1] = useData("/data/outliers.json");
  const [channels, err2] = useData("/data/channels.json");
  const [topics, err3] = useData("/data/topics.json");
  const error = err1 || err2 || err3;

  return (
    <div className="app">
      <header className="top">
        <div className="brand">
          <span className="radar" aria-hidden="true" />
          <h1>Trend Radarı</h1>
        </div>
        <nav className="tabs">
          <button className={tab === "radar" ? "on" : ""} onClick={() => setTab("radar")}>Radar</button>
          <button className={tab === "akis" ? "on" : ""} onClick={() => setTab("akis")}>Outlier Akışı</button>
          <button className={tab === "kanallar" ? "on" : ""} onClick={() => setTab("kanallar")}>Kanallar</button>
        </nav>
        <div className="updated">
          {outliers ? <>Son analiz <b>{ago(outliers.generated_at)}</b></> : "Yükleniyor…"}
        </div>
      </header>

      {error && (
        <div className="error">
          Veri okunamadı ({error}). Önce analizi çalıştır: <code>.venv/bin/python -m collector analyze</code> ve <code>.venv/bin/python -m collector topics</code>
        </div>
      )}

      {topics && tab === "radar" && <Radar data={topics} />}
      {outliers && tab === "akis" && <Feed data={outliers} />}
      {outliers && channels && tab === "kanallar" && <Channels channels={channels.items} feed={outliers.items} />}
    </div>
  );
}

function Feed({ data }) {
  const [format, setFormat] = useState("all");
  const [maxAge, setMaxAge] = useState(72);
  const [minOutlier, setMinOutlier] = useState(2);
  const [tiers, setTiers] = useState(new Set());
  const [cats, setCats] = useState(new Set());
  const [sort, setSort] = useState("outlier");
  const [q, setQ] = useState("");
  const [showSponsored, setShowSponsored] = useState(false);

  const toggle = (set, setter) => (v) => {
    const n = new Set(set);
    n.has(v) ? n.delete(v) : n.add(v);
    setter(n);
  };

  const items = useMemo(() => {
    const query = q.trim().toLocaleLowerCase("tr");
    let list = showSponsored ? [...data.items, ...data.sponsored] : data.items;
    list = list.filter(
      (v) =>
        (format === "all" || (format === "short") === v.is_short) &&
        v.age_hours <= maxAge &&
        v.outlier >= minOutlier &&
        (tiers.size === 0 || tiers.has(v.channel_tier)) &&
        (cats.size === 0 || cats.has(v.category)) &&
        (!query || (v.title + " " + v.channel).toLocaleLowerCase("tr").includes(query))
    );
    const key = {
      outlier: (v) => v.outlier,
      hiz: (v) => v.views_per_hour ?? -1,
      yeni: (v) => -v.age_hours,
      izlenme: (v) => v.views,
    }[sort];
    return [...list].sort((a, b) => key(b) - key(a));
  }, [data, format, maxAge, minOutlier, tiers, cats, sort, q, showSponsored]);

  const hasVelocity = data.items.some((v) => v.views_per_hour != null);

  return (
    <main>
      <section className="filters">
        <div className="row">
          <Segmented options={[["all", "Tümü"], ["long", "Uzun"], ["short", "Shorts"]]} value={format} onChange={setFormat} />
          <Segmented options={[[24, "24 saat"], [72, "3 gün"], [168, "7 gün"], [336, "14 gün"]]} value={maxAge} onChange={setMaxAge} />
          <label className="slider">
            En az <b>{minOutlier}×</b>
            <input type="range" min="1" max="10" step="0.5" value={minOutlier} onChange={(e) => setMinOutlier(+e.target.value)} />
          </label>
          <select value={sort} onChange={(e) => setSort(e.target.value)} aria-label="Sıralama">
            <option value="outlier">Sırala: Outlier</option>
            <option value="hiz">Sırala: Hız (izlenme/saat)</option>
            <option value="yeni">Sırala: En yeni</option>
            <option value="izlenme">Sırala: İzlenme</option>
          </select>
          <input className="search" type="search" placeholder="Başlık veya kanal ara…" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        <div className="row">
          <Chips options={Object.entries(TIER).filter(([k]) => k !== "bilinmiyor")} selected={tiers} onToggle={toggle(tiers, setTiers)} />
          <span className="sep" />
          <Chips options={CREATOR_CATS.map((c) => [c, CATEGORY[c]])} selected={cats} onToggle={toggle(cats, setCats)} />
          <label className="switch">
            <input type="checkbox" checked={showSponsored} onChange={(e) => setShowSponsored(e.target.checked)} />
            Sponsorluları göster ({data.sponsored.length})
          </label>
        </div>
      </section>

      <p className="summary">
        <b>{items.length}</b> video, kendi kanal ortalamasının en az <b>{minOutlier}×</b> üstünde.
        {!hasVelocity && " İzlenme hızı, toplayıcı birkaç saat ölçüm aldıktan sonra görünecek."}
      </p>

      {items.length === 0 ? (
        <div className="empty">Bu filtrelerle video yok. Filtreleri gevşetmeyi dene.</div>
      ) : (
        <div className="grid">
          {items.map((v) => (
            <VideoCard key={v.video_id} v={v} />
          ))}
        </div>
      )}
    </main>
  );
}

function Channels({ channels, feed }) {
  const [sort, setSort] = useState(["hits", -1]);
  const [cat, setCat] = useState("all");

  const rows = useMemo(() => {
    const stats = {};
    for (const v of feed) {
      const s = (stats[v.handle] ??= { hits: 0, best: 0 });
      if (v.outlier >= 2) s.hits++;
      s.best = Math.max(s.best, v.outlier);
    }
    const list = channels
      .filter((c) => cat === "all" || c.category === cat)
      .map((c) => ({ ...c, hits: stats[c.handle]?.hits ?? 0, best: stats[c.handle]?.best ?? 0 }));
    const [key, dir] = sort;
    return list.sort((a, b) => {
      const x = a[key] ?? -1, y = b[key] ?? -1;
      return (typeof x === "string" ? x.localeCompare(y, "tr") : x - y) * dir;
    });
  }, [channels, feed, sort, cat]);

  const th = (key, label, title) => (
    <th title={title} className={sort[0] === key ? "sorted" : ""} onClick={() => setSort([key, sort[0] === key ? -sort[1] : -1])}>
      {label} {sort[0] === key ? (sort[1] < 0 ? "↓" : "↑") : ""}
    </th>
  );

  return (
    <main>
      <section className="filters">
        <div className="row">
          <Segmented options={[["all", "Tümü"], ...Object.entries(CATEGORY)]} value={cat} onChange={setCat} />
        </div>
      </section>
      <p className="summary">
        <b>{rows.length}</b> kanal. <i>Öncülük skoru</i> Faz 3'te eklenecek; şimdilik son 14 günde kaç videosunun 2× üstüne çıktığı gösteriliyor.
      </p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              {th("name", "Kanal")}
              {th("category", "Kategori")}
              {th("subscribers", "Abone")}
              {th("baseline_long", "Uzun video ort.", "Bir uzun videonun tahmini nihai izlenmesi (medyan)")}
              {th("baseline_short", "Shorts ort.", "Bir Shorts'un tahmini nihai izlenmesi (medyan)")}
              {th("hits", "2×+ video", "Son 14 günde kanal ortalamasının 2 katını geçen video sayısı")}
              {th("best", "En iyi", "Son 14 gündeki en yüksek outlier")}
            </tr>
          </thead>
          <tbody>
            {rows.map((c) => (
              <tr key={c.id}>
                <td>
                  <a href={`https://www.youtube.com/${c.handle}`} target="_blank" rel="noreferrer">{c.name}</a>
                  <span className={"tier t-" + c.tier}>{TIER[c.tier]}</span>
                </td>
                <td>{CATEGORY[c.category]}</td>
                <td className="n">{num(c.subscribers)}</td>
                <td className="n">{num(c.baseline_long)}</td>
                <td className="n">{num(c.baseline_short)}</td>
                <td className="n">{c.hits || "—"}</td>
                <td className="n">{c.best ? <span className={"pill " + heat(c.best)}>{c.best.toFixed(1)}×</span> : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </main>
  );
}
