import { useEffect, useState } from "react";
import { CATEGORY, TIER, ago, heat, num } from "./format.js";

const STAGES = [
  ["sinyal", "Sinyal", "Yeni konu, 1-2 kanal, ortalamanın üstünde. En erken fırsat."],
  ["yukselen", "Yükselen", "Kanal sayısı artıyor, ivme pozitif, videolar ortalama üstü."],
  ["zirve", "Zirve", "Çok kanal girmiş; yeni videolar artık ortalama civarında."],
  ["sonen", "Sönen", "İlgi düşüyor; yeni videolar ortalamanın altında ya da hiç yok."],
];

function Accel({ x }) {
  if (x >= 1.5) return <span className="acc up" title="Önceki haftaya göre ivme">↑ {x >= 10 ? Math.round(x) : x.toFixed(1)}×</span>;
  if (x < 0.7) return <span className="acc down" title="Önceki haftaya göre ivme">↓ {x.toFixed(1)}×</span>;
  return <span className="acc flat" title="Önceki haftaya göre ivme">→ {x.toFixed(1)}×</span>;
}

function TopicCard({ t, onOpen }) {
  const top = [...t.videos].filter((v) => v.category !== "resmi" && v.category !== "anaakim")
    .sort((a, b) => (b.outlier ?? 0) - (a.outlier ?? 0)).slice(0, 3);
  return (
    <button className={"topic s-" + t.stage} onClick={() => onOpen(t)}>
      <div className="topic-head">
        <h3>{t.name}</h3>
        <Accel x={t.acceleration} />
      </div>
      {t.aliases.length > 0 && <div className="aliases">{t.aliases.slice(0, 3).join(" · ")}</div>}
      <div className="topic-stats">
        <span><b>{t.channels_72h}</b> kanal / 3 gün</span>
        <span><b>{t.channels_14d}</b> kanal / 14 gün</span>
        {t.median_outlier_72h != null && (
          <span title="Son 3 gündeki videoların kanal ortalamasına göre medyan performansı">
            <b>{t.median_outlier_72h.toFixed(1)}×</b> medyan
          </span>
        )}
      </div>
      <div className="thumbs">
        {top.map((v) => (
          <span key={v.video_id} className="mini">
            {v.thumbnail && <img src={v.thumbnail} alt="" loading="lazy" />}
            {v.outlier != null && <i className={heat(v.outlier)}>{v.outlier.toFixed(1)}×</i>}
          </span>
        ))}
      </div>
      <div className="topic-foot">
        {t.is_new && <span className="flag new">Yeni</span>}
        {t.official_launch && <span className="flag off">Resmi lansman</span>}
        {t.mainstream && <span className="flag main">Ana akımda</span>}
        <span className="first">İlk görülme {ago(t.first_seen)}</span>
      </div>
    </button>
  );
}

function TopicDetail({ t, onClose }) {
  useEffect(() => {
    const k = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [onClose]);
  const stage = STAGES.find((s) => s[0] === t.stage);
  return (
    <div className="overlay" onClick={onClose}>
      <aside className="drawer" onClick={(e) => e.stopPropagation()} role="dialog" aria-label={t.name}>
        <button className="close" onClick={onClose} aria-label="Kapat">×</button>
        <div className={"stage-tag s-" + t.stage}>{stage ? stage[1] : "İzleniyor"}</div>
        <h2>{t.name}</h2>
        {t.aliases.length > 0 && <p className="aliases">Diğer adları: {t.aliases.join(" · ")}</p>}
        <div className="kpis">
          <div><b>{t.channels_72h}</b><small>kanal (3 gün)</small></div>
          <div><b>{t.channels_14d}</b><small>kanal (14 gün)</small></div>
          <div><b>{t.momentum_72h}</b><small>momentum</small></div>
          <div><b><Accel x={t.acceleration} /></b><small>ivme</small></div>
        </div>
        <h4>Zaman çizelgesi: kim, ne zaman girdi?</h4>
        <ol className="timeline">
          {t.videos.map((v) => (
            <li key={v.video_id} className={"c-" + v.category}>
              <time title={new Date(v.published_at).toLocaleString("tr-TR")}>{ago(v.published_at)}</time>
              <a href={v.url} target="_blank" rel="noreferrer">
                <span className="tl-title">{v.title}</span>
                <span className="tl-meta">
                  {v.channel}
                  {v.category === "resmi" ? <span className="flag off">Resmi</span>
                    : v.category === "anaakim" ? <span className="flag main">Ana akım</span>
                    : <span className={"tier t-" + v.channel_tier}>{TIER[v.channel_tier]}</span>}
                  <span className="cat">{CATEGORY[v.category]}</span>
                  · {num(v.views)} izlenme
                  {v.is_short && " · Shorts"}
                </span>
              </a>
              {v.outlier != null && <span className={"pill " + heat(v.outlier)}>{v.outlier.toFixed(1)}×</span>}
            </li>
          ))}
        </ol>
      </aside>
    </div>
  );
}

export default function Radar({ data }) {
  const [open, setOpen] = useState(null);
  const [showWatch, setShowWatch] = useState(false);
  const by = (s) => data.items.filter((t) => t.stage === s);
  const watching = by("izleniyor");

  return (
    <main>
      <p className="summary">
        Konular, başlık ve açıklamalarda <b>son günlerde birden çok kanalda aniden sıklaşan</b> isimlerden otomatik çıkarılır.
        Sıralama: son 3 günün momentumu (videoların kanal ortalamasına göre performans toplamı). Yanlış birleşen veya gereksiz
        konular <code>config/topics.yaml</code> ile düzeltilebilir.
      </p>
      <div className="board">
        {STAGES.map(([key, label, desc]) => (
          <section key={key} className={"col s-" + key}>
            <header title={desc}>
              <span className="dot" /> {label} <small>{by(key).length}</small>
            </header>
            <p className="col-desc">{desc}</p>
            {by(key).length === 0 ? (
              <div className="col-empty">Şu an bu aşamada konu yok.</div>
            ) : (
              by(key).map((t) => <TopicCard key={t.id} t={t} onOpen={setOpen} />)
            )}
          </section>
        ))}
      </div>

      {watching.length > 0 && (
        <section className="watch">
          <button className="link" onClick={() => setShowWatch(!showWatch)}>
            {showWatch ? "▾" : "▸"} İzlenen diğer konular ({watching.length}): henüz bir aşamaya oturmayan adaylar
          </button>
          {showWatch && (
            <div className="watch-list">
              {watching.map((t) => (
                <button key={t.id} className="chip" onClick={() => setOpen(t)}>
                  {t.name} <small>{t.channels_14d} kanal</small>
                </button>
              ))}
            </div>
          )}
        </section>
      )}

      {open && <TopicDetail t={open} onClose={() => setOpen(null)} />}
    </main>
  );
}
