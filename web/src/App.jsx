import { useCallback, useEffect, useMemo, useState } from "react";
import { Chips, ErrorBoundary, Segmented, VideoCard } from "./components.jsx";
import { WhatWorks } from "./insights.jsx";
import Radar from "./Radar.jsx";
import ScanButton from "./ScanButton.jsx";
import { CATEGORY, TIER, ago, angleName, fold, heat, num, times } from "./format.js";

const REFRESH_MS = 5 * 60 * 1000;
const CREATOR_CATS = ["haber", "araclar", "kodlama", "otomasyon", "gorsel_video", "arastirma"];
// Site bir alt klasörde yayınlanırsa da (Firebase vb.) doğru adresi bulsun
const DATA_URL = (file) => `${import.meta.env.BASE_URL}data/${file}`;

function useData(file, reloadKey) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  useEffect(() => {
    let alive = true;
    const load = async () => {
      try {
        const r = await fetch(DATA_URL(file), { cache: "no-store" });
        // Geliştirme sunucusu eksik dosya için index.html döndürür: içerik türüne bak
        if (!r.ok || !(r.headers.get("content-type") || "").includes("json")) throw new Error("dosya yok");
        const d = await r.json();
        if (!d || !Array.isArray(d.items)) throw new Error("beklenen biçimde değil");
        if (alive) setData(d), setError(null);
      } catch (e) {
        if (alive) setError(`${file}: ${e.message}`);
      }
    };
    load();
    const t = setInterval(load, REFRESH_MS);
    return () => ((alive = false), clearInterval(t));
  }, [file, reloadKey]);
  return [data, error];
}

const TABS = [
  ["radar", "Radar"],
  ["akis", "Outlier Akışı"],
  ["kanallar", "Kanallar"],
];

export default function App() {
  const [tab, setTab] = useState("radar");
  const [reloadKey, setReloadKey] = useState(0);
  const reload = useCallback(() => setReloadKey((k) => k + 1), []);
  const [outliers, err1] = useData("outliers.json", reloadKey);
  const [channels, err2] = useData("channels.json", reloadKey);
  const [topics, err3] = useData("topics.json", reloadKey);
  const errors = [err1, err2, err3].filter(Boolean);

  return (
    <div className="app">
      <header className="top">
        <div className="brand">
          <span className="radar-logo" aria-hidden="true" />
          <h1>Trend Radarı</h1>
        </div>
        <nav className="tabs">
          {TABS.map(([k, label]) => (
            <button key={k} className={tab === k ? "on" : ""} aria-current={tab === k ? "page" : undefined} onClick={() => setTab(k)}>
              {label}
            </button>
          ))}
        </nav>
        <div className="updated">
          {outliers ? <>Son analiz <b>{ago(outliers.generated_at)}</b></> : "Yükleniyor…"}
        </div>
        <ScanButton onDone={reload} />
      </header>

      {errors.length > 0 && (
        <div className="error">
          Veri okunamadı ({errors.join("; ")}). Önce analizi çalıştır: <code>.venv/bin/python -m collector analyze</code> ve{" "}
          <code>.venv/bin/python -m collector topics</code>
        </div>
      )}

      {/* Sekmeler bir kez açılınca bellekte kalır: sekme değiştirince filtreler sıfırlanmaz */}
      <div hidden={tab !== "radar"}>
        <ErrorBoundary>{topics && <Radar data={topics} feed={outliers?.items} />}</ErrorBoundary>
      </div>
      <div hidden={tab !== "akis"}>
        <ErrorBoundary>{outliers && <Feed data={outliers} topics={topics} />}</ErrorBoundary>
      </div>
      <div hidden={tab !== "kanallar"}>
        <ErrorBoundary>{outliers && channels && <Channels channels={channels.items} feed={outliers.items} />}</ErrorBoundary>
      </div>
    </div>
  );
}

const toggler = (setter) => (v) =>
  setter((prev) => {
    const n = new Set(prev);
    n.has(v) ? n.delete(v) : n.add(v);
    return n;
  });

const TAG_CHIPS_MAX = 24;
const TAG_CHIPS_FEW = 8;

// Kart etiketleri: config/etiketler.yaml'dan gelen sabit etiketler + videonun girdiği radar konuları
function withTags(items, topicsByVideo) {
  return items.map((v) => {
    const radar = (topicsByVideo.get(v.video_id) || []).filter((n) => !(v.tags || []).includes(n));
    return { ...v, tags: v.tags || [], radar_topics: radar, all_tags: [...(v.tags || []), ...radar] };
  });
}

function Feed({ data, topics }) {
  const [format, setFormat] = useState("all");
  const [tagSel, setTagSel] = useState(new Set());
  const [angleSel, setAngleSel] = useState(null);
  const [maxAge, setMaxAge] = useState(72);
  const [minOutlier, setMinOutlier] = useState(2);
  const [tiers, setTiers] = useState(new Set());
  const [cats, setCats] = useState(new Set());
  const [sort, setSort] = useState("outlier");
  const [q, setQ] = useState("");
  const [showSponsored, setShowSponsored] = useState(false);

  // Radar konuları (İzleniyor hariç): video -> konu adları
  const topicsByVideo = useMemo(() => {
    const m = new Map();
    for (const t of topics?.items ?? []) {
      if (t.stage === "izleniyor") continue;
      for (const v of t.videos ?? []) m.set(v.video_id, [...(m.get(v.video_id) || []), t.name]);
    }
    return m;
  }, [topics]);
  const allItems = useMemo(() => withTags(data.items, topicsByVideo), [data.items, topicsByVideo]);
  const sponsoredItems = useMemo(() => withTags(data.sponsored ?? [], topicsByVideo), [data.sponsored, topicsByVideo]);
  const radarNames = useMemo(() => new Set([...topicsByVideo.values()].flat()), [topicsByVideo]);
  // Filtre çubuğu: en sık etiketler (sayıyla)
  const tagOptions = useMemo(() => {
    const c = new Map();
    for (const v of allItems) for (const t of v.all_tags) c.set(t, (c.get(t) || 0) + 1);
    return [...c.entries()]
      .sort((a, b) => b[1] - a[1])
      .slice(0, TAG_CHIPS_MAX)
      .map(([t, n]) => [t, `${radarNames.has(t) ? "◉ " : ""}${t} ${n}`]);
  }, [allItems, radarNames]);
  const hasVelocity = allItems.some((v) => v.views_per_hour != null);
  // İkincil filtreler "Filtreler" düğmesinin arkasında; seçili olanlar sayıyla görünür
  const [showMore, setShowMore] = useState(false);
  const [allTags, setAllTags] = useState(false);
  const activeFilters = (format !== "all") + tiers.size + cats.size + showSponsored;
  const resetMore = () => (setFormat("all"), setTiers(new Set()), setCats(new Set()), setShowSponsored(false));
  // Seçili etiket kısa listede yoksa yine de görünsün
  const shownTags = allTags ? tagOptions : tagOptions.filter((o, i) => i < TAG_CHIPS_FEW || tagSel.has(o[0]));

  const [items, sponsoredMatching, patternBase] = useMemo(() => {
    const query = fold(q.trim());
    // Başlık kalıpları için taban: outlier eşiği HARİÇ aynı filtreler (yoksa yalnız kazananlar karşılaştırılır)
    const passBase = (v) =>
      (format === "all" || (format === "short") === !!v.is_short) &&
      (v.age_hours ?? Infinity) <= maxAge &&
      (tiers.size === 0 || tiers.has(v.channel_tier)) &&
      (cats.size === 0 || cats.has(v.category)) &&
      (tagSel.size === 0 || v.all_tags.some((t) => tagSel.has(t))) &&
      (!query || fold(`${v.title} ${v.channel}`).includes(query));
    // Açı süzgeci tabanda yok: "Ne çalışıyor?" tablosu tüm açıları karşılaştırabilsin
    const pass = (v) => passBase(v) && (v.outlier ?? 0) >= minOutlier && (!angleSel || v.angle === angleSel);
    const sponsoredHits = sponsoredItems.filter(pass);
    const list = [...allItems.filter(pass), ...(showSponsored ? sponsoredHits : [])];
    const key = {
      outlier: (v) => v.outlier ?? -1,
      hiz: (v) => v.views_per_hour ?? -1,
      yeni: (v) => -(v.age_hours ?? Infinity),
      izlenme: (v) => v.views ?? -1,
      etkilesim: (v) => v.engagement_ratio ?? -1,
    }[sort];
    return [list.sort((a, b) => key(b) - key(a)), sponsoredHits.length, allItems.filter(passBase)];
  }, [allItems, sponsoredItems, format, maxAge, minOutlier, tiers, cats, tagSel, sort, q, showSponsored, angleSel]);

  return (
    <main>
      <section className="filters">
        <div className="row">
          <Segmented options={[[24, "24 saat"], [72, "3 gün"], [168, "7 gün"], [336, "14 gün"], [720, "30 gün"]]} value={maxAge} onChange={setMaxAge} />
          <label className="slider">
            En az <b>{times(minOutlier)}</b>
            <input type="range" min="1" max="10" step="0.5" value={minOutlier} onChange={(e) => setMinOutlier(+e.target.value)} />
          </label>
          <select value={sort} onChange={(e) => setSort(e.target.value)} aria-label="Sıralama">
            <option value="outlier">Sırala: Outlier</option>
            <option value="hiz" disabled={!hasVelocity}>
              Sırala: Hız (izlenme/saat){hasVelocity ? "" : " · ölçülüyor"}
            </option>
            <option value="yeni">Sırala: En yeni</option>
            <option value="izlenme">Sırala: İzlenme</option>
            <option value="etkilesim">Sırala: Etkileşim (kanal normaline göre)</option>
          </select>
          <input className="search" type="search" placeholder="Başlık veya kanal ara…" value={q} onChange={(e) => setQ(e.target.value)} />
          <button className={"chip more-btn" + (activeFilters ? " on" : "")} aria-expanded={showMore} onClick={() => setShowMore(!showMore)}>
            Filtreler{activeFilters ? ` (${activeFilters})` : ""} {showMore ? "▴" : "▾"}
          </button>
        </div>
        {showMore && (
          <div className="more-panel">
            <div className="row">
              <Segmented options={[["all", "Tümü"], ["long", "Uzun"], ["short", "Shorts"]]} value={format} onChange={setFormat} />
              <Chips options={Object.entries(TIER).filter(([k]) => k !== "bilinmiyor")} selected={tiers} onToggle={toggler(setTiers)} />
              <span className="sep" />
              <Chips options={CREATOR_CATS.map((c) => [c, CATEGORY[c]])} selected={cats} onToggle={toggler(setCats)} />
              <label className="switch" title={`Toplam ${sponsoredItems.length} sponsorlu video; bu filtrelere uyan ${sponsoredMatching}`}>
                <input type="checkbox" checked={showSponsored} onChange={(e) => setShowSponsored(e.target.checked)} />
                Sponsorluları göster ({sponsoredMatching})
              </label>
            </div>
            {activeFilters > 0 && (
              <button className="link" onClick={resetMore}>Bu filtreleri sıfırla</button>
            )}
          </div>
        )}
        {tagOptions.length > 0 && (
          <div className="row tag-row">
            <span className="row-label" title="Başlıktaki konu etiketleri (config/etiketler.yaml) ve ◉ radar konuları. Birden fazla seçilirse herhangi biri yeter.">Konu</span>
            <Chips options={shownTags} selected={tagSel} onToggle={toggler(setTagSel)} />
            {tagOptions.length > TAG_CHIPS_FEW && (
              <button className="link" onClick={() => setAllTags(!allTags)}>
                {allTags ? "Daha az" : `+${tagOptions.length - TAG_CHIPS_FEW} konu daha`}
              </button>
            )}
            {tagSel.size > 0 && (
              <button className="chip clear" onClick={() => setTagSel(new Set())}>Temizle</button>
            )}
          </div>
        )}
      </section>

      <p className="summary">
        <b>{items.length}</b> video, kendi kanal ortalamasının en az <b>{times(minOutlier)}</b> üstünde.
        {angleSel && (
          <button className="chip on angle-chip" onClick={() => setAngleSel(null)} title="Açı süzgecini kaldır">
            Açı: {angleName(angleSel)} ✕
          </button>
        )}
        {!hasVelocity && " İzlenme hızı, toplayıcı birkaç saat ölçüm aldıktan sonra görünecek."}
      </p>

      <WhatWorks videos={patternBase} angleSel={angleSel} onAngle={setAngleSel} />

      {allItems.length === 0 ? (
        <div className="empty">Henüz veri yok. Toplayıcı ilk ölçümleri aldıktan sonra videolar burada görünecek.</div>
      ) : items.length === 0 ? (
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
      if ((v.outlier ?? 0) >= 2) s.hits++;
      s.best = Math.max(s.best, v.outlier ?? 0);
    }
    const list = channels
      .filter((c) => cat === "all" || c.category === cat)
      .map((c) => ({ ...c, hits: stats[c.handle]?.hits ?? 0, best: stats[c.handle]?.best ?? 0 }));
    const [key, dir] = sort;
    return list.sort((a, b) => {
      const x = a[key] ?? -1, y = b[key] ?? -1;
      return (typeof x === "string" ? x.localeCompare(String(y), "tr") : x - y) * dir;
    });
  }, [channels, feed, sort, cat]);

  const th = (key, label, title) => (
    <th
      title={title}
      className={sort[0] === key ? "sorted" : ""}
      aria-sort={sort[0] === key ? (sort[1] < 0 ? "descending" : "ascending") : "none"}
      onClick={() => setSort([key, sort[0] === key ? -sort[1] : -1])}
    >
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
        <b>{rows.length}</b> kanal. <i>Öncülük skoru</i> Faz 3'te eklenecek; şimdilik son 30 günde kaç videosunun 2× üstüne çıktığı gösteriliyor.
      </p>
      {rows.length === 0 ? (
        <div className="empty">Bu kategoride kanal yok.</div>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                {th("name", "Kanal")}
                {th("category", "Kategori")}
                {th("subscribers", "Abone")}
                {th("baseline_long", "Uzun video ort.", "Bir uzun videonun tahmini nihai izlenmesi (medyan)")}
                {th("baseline_short", "Shorts ort.", "Bir Shorts'un tahmini nihai izlenmesi (medyan)")}
                {th("hits", "2×+ video", "Son 30 günde kanal ortalamasının 2 katını geçen video sayısı")}
                {th("best", "En iyi", "Son 30 gündeki en yüksek outlier")}
              </tr>
            </thead>
            <tbody>
              {rows.map((c) => (
                <tr key={c.id}>
                  <td>
                    <a href={`https://www.youtube.com/${c.handle}`} target="_blank" rel="noreferrer">{c.name}</a>
                    <span className={"tier t-" + c.tier}>{TIER[c.tier]}</span>
                  </td>
                  <td>{CATEGORY[c.category] || c.category}</td>
                  <td className="n">{num(c.subscribers)}</td>
                  <td className="n">{num(c.baseline_long)}</td>
                  <td className="n">{num(c.baseline_short)}</td>
                  <td className="n">{c.hits || "—"}</td>
                  <td className="n">{c.best ? <span className={"pill " + heat(c.best)}>{times(c.best)}</span> : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </main>
  );
}
