import { useCallback, useEffect, useRef, useState } from "react";
import { CATEGORY, TIER, ago, heat, num, times } from "./format.js";
import { PatternTable } from "./components.jsx";
import { TRACK_LABEL, useTracked } from "./track.js";

function TrackFlag({ s }) {
  return s ? <span className={"flag trk-" + s.status} title={`${TRACK_LABEL[s.status]} · ${ago(s.at)}`}>{TRACK_LABEL[s.status]}</span> : null;
}

const STAGES = [
  ["sinyal", "Sinyal", "Yeni konu, 1-2 kanal, ortalamanın üstünde. En erken fırsat."],
  ["yukselen", "Yükselen", "3+ kanal: yeni başlamış bir dalga ya da hızla ivmelenen bir konu."],
  ["zirve", "Zirve", "Daha önce de konuşulmuş, çok kanal girmiş; ivme yavaşladı ya da ana akımda."],
  ["sonen", "Sönen", "İlgi düşüyor; yeni videolar ortalamanın altında ya da hiç yok."],
];

function Accel({ x }) {
  if (typeof x !== "number" || !isFinite(x)) return null;
  if (x >= 1.5) return <span className="acc up" title="Önceki haftaya göre ivme">↑ {times(x)}</span>;
  if (x < 0.7) return <span className="acc down" title="Önceki haftaya göre ivme">↓ {times(x)}</span>;
  return <span className="acc flat" title="Önceki haftaya göre ivme">→ {times(x)}</span>;
}

// Türkçe boşluk kontrolü (collector/turkce.py): yok = fırsat
const TR_LABEL = { yok: "Türkçe'de yok", az: "Türkçe'de az", var: "Türkçe'de var" };
function TrFlag({ tr }) {
  if (!tr) return null;
  const tip = tr.status === "yok"
    ? `Son 30 günde bu konuda Türkçe video bulunamadı: fırsat. Kontrol: ${ago(tr.checked_at)}`
    : `Son 30 günde ${tr.count} Türkçe video bulundu. Kontrol: ${ago(tr.checked_at)}`;
  return (
    <span className={"flag tr-" + tr.status} title={tip}>
      {TR_LABEL[tr.status]}{tr.status !== "yok" ? ` (${tr.count})` : ""}
    </span>
  );
}

// "Bugün ne çekmeli?": Türkçe'de boşluk olan, dalganın başındaki konular öne çıkar.
// Puan = Türkçe ağırlığı × aşama ağırlığı × (1 + ln(1 + momentum)). Kural tabanlı, kolay ayarlanır.
const PICK_TR = { yok: 1.0, az: 0.6, var: 0.15 };
const PICK_TR_UNKNOWN = 0.5;
const PICK_STAGE = { yukselen: 1.0, sinyal: 0.85, zirve: 0.4 };
const PICK_COUNT = 3;

const isCreator = (v) => v.category !== "resmi" && v.category !== "anaakim";
const bestVideo = (t) =>
  [...(t.videos ?? [])].filter((v) => isCreator(v) && v.outlier != null).sort((a, b) => b.outlier - a.outlier)[0];

// tracked: "Çektim" işaretli konular öneriden çıkar (zaten çekildi)
export function pickTopics(items, tracked = {}) {
  return items
    .filter((t) => PICK_STAGE[t.stage] && !t.mainstream && bestVideo(t) && tracked[t.id]?.status !== "cektim")
    .map((t) => {
      const trw = t.tr ? PICK_TR[t.tr.status] ?? PICK_TR_UNKNOWN : PICK_TR_UNKNOWN;
      return { t, score: trw * PICK_STAGE[t.stage] * (1 + Math.log1p(Math.max(0, t.momentum_72h ?? 0))) };
    })
    .sort((a, b) => b.score - a.score)
    .slice(0, PICK_COUNT)
    .map((x) => x.t);
}

function stageName(s) {
  return (STAGES.find((x) => x[0] === s) || [, "İzleniyor"])[1];
}

function Picks({ items, onOpen, tracked }) {
  const picks = pickTopics(items, tracked);
  if (picks.length === 0) return null;
  return (
    <section className="picks" aria-label="Bugün ne çekmeli?">
      <header>
        <h2>Bugün ne çekmeli?</h2>
        <small title="Puan = Türkçe durumu (yok > az > bilinmiyor > var) × aşama (Yükselen > Sinyal > Zirve) × momentum. Ana akıma düşmüş ve “Çektim” işaretli konular hariç.">
          Dışarıda yükselen, Türkçe'de boşluk olan konular · nasıl seçiliyor?
        </small>
      </header>
      <div className="pick-list">
        {picks.map((t, i) => {
          const v = bestVideo(t);
          return (
            <button key={t.id} className={"pick s-" + t.stage} onClick={() => onOpen(t)}>
              <span className="pick-rank">{i + 1}</span>
              <div className="pick-body">
                <div className="pick-head">
                  <h3>{t.name}</h3>
                  <span className={"stage-tag s-" + t.stage}>{stageName(t.stage)}</span>
                  <TrFlag tr={t.tr} />
                  <TrackFlag s={tracked[t.id]} />
                </div>
                <p className="pick-why">
                  Son 3 günde <b>{t.channels_72h}</b> kanal
                  {t.median_outlier_72h != null && <> · medyan <b>{times(t.median_outlier_72h)}</b></>}
                  {" "}· <Accel x={t.acceleration} /> · ilk görülme {ago(t.first_seen)}
                </p>
                <div className="pick-video">
                  {v.thumbnail && <img src={v.thumbnail} alt="" loading="lazy" />}
                  <div>
                    <span className="pick-vtitle">{v.title}</span>
                    <span className="tl-meta">
                      {v.channel} · <span className={"pill " + heat(v.outlier)}>{times(v.outlier)}</span> kanal normalinin üstünde
                    </span>
                  </div>
                </div>
              </div>
            </button>
          );
        })}
      </div>
    </section>
  );
}

function TopicCard({ t, onOpen, track }) {
  const top = [...(t.videos ?? [])].filter((v) => v.category !== "resmi" && v.category !== "anaakim")
    .sort((a, b) => (b.outlier ?? 0) - (a.outlier ?? 0)).slice(0, 3);
  return (
    <button className={"topic s-" + t.stage} onClick={() => onOpen(t)}>
      <div className="topic-head">
        <h3>{t.name}</h3>
        <Accel x={t.acceleration} />
      </div>
      {t.aliases?.length > 0 && <div className="aliases">{t.aliases.slice(0, 3).join(" · ")}</div>}
      <div className="topic-stats">
        <span><b>{t.channels_72h}</b> kanal / 3 gün</span>
        <span><b>{t.channels_14d}</b> kanal / 14 gün</span>
        {t.median_outlier_72h != null && (
          <span title="Son 3 gündeki videoların kanal ortalamasına göre medyan performansı">
            <b>{times(t.median_outlier_72h)}</b> medyan
          </span>
        )}
      </div>
      <div className="thumbs">
        {top.map((v) => (
          <span key={v.video_id} className="mini">
            {v.thumbnail && <img src={v.thumbnail} alt="" loading="lazy" />}
            {v.outlier != null && <i className={heat(v.outlier)}>{times(v.outlier)}</i>}
          </span>
        ))}
      </div>
      <div className="topic-foot">
        <TrackFlag s={track} />
        <TrFlag tr={t.tr} />
        {t.is_new && <span className="flag new">Yeni</span>}
        {t.official_launch && <span className="flag off">Resmi lansman</span>}
        {t.mainstream && <span className="flag main">Ana akımda</span>}
        <span className="first">İlk görülme {ago(t.first_seen)}</span>
      </div>
    </button>
  );
}

function TopicDetail({ t, onClose, track, setTrack }) {
  const creatorVids = (t.videos ?? []).filter((v) => isCreator(v) && v.outlier != null);
  const gallery = [...creatorVids].filter((v) => v.thumbnail).sort((a, b) => b.outlier - a.outlier);
  const toggle = (status) => setTrack(t, track?.status === status ? null : status);
  const closeRef = useRef(null);
  useEffect(() => {
    const k = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", k);
    // Panel açıkken arka plan kaymasın; klavye odağı panele geçsin, kapanınca geri dönsün
    const prevFocus = document.activeElement;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    closeRef.current?.focus();
    return () => {
      window.removeEventListener("keydown", k);
      document.body.style.overflow = prevOverflow;
      prevFocus?.focus?.();
    };
  }, [onClose]);
  const stage = STAGES.find((s) => s[0] === t.stage);
  return (
    <div className="overlay" onClick={onClose}>
      <aside className="drawer" onClick={(e) => e.stopPropagation()} role="dialog" aria-modal="true" aria-label={t.name}>
        <button ref={closeRef} className="close" onClick={onClose} aria-label="Kapat">×</button>
        <div className={"stage-tag s-" + t.stage}>{stage ? stage[1] : "İzleniyor"}</div>
        <h2>{t.name}</h2>
        {t.aliases?.length > 0 && <p className="aliases">Diğer adları: {t.aliases.join(" · ")}</p>}
        <div className="kpis">
          <div><b>{t.channels_72h}</b><small>kanal (3 gün)</small></div>
          <div><b>{t.channels_14d}</b><small>kanal (14 gün)</small></div>
          <div><b>{t.momentum_72h}</b><small>momentum</small></div>
          <div><b><Accel x={t.acceleration} /></b><small>ivme</small></div>
        </div>
        <div className="track-btns" role="group" aria-label="Konu takibi">
          <button className={"chip" + (track?.status === "takipte" ? " on" : "")} aria-pressed={track?.status === "takipte"} onClick={() => toggle("takipte")}
            title="Bu konuyu izlemeye al: panonun üstündeki listede görünür">
            {track?.status === "takipte" ? "✓ Takipte" : "Takibe al"}
          </button>
          <button className={"chip cektim" + (track?.status === "cektim" ? " on" : "")} aria-pressed={track?.status === "cektim"} onClick={() => toggle("cektim")}
            title="Bu konuda video çektin: “Bugün ne çekmeli?” önerilerinden çıkar">
            {track?.status === "cektim" ? "✓ Çektim" : "Çektim"}
          </button>
          {track && <small className="tl-meta">İşaretlendi {ago(track.at)} · yalnız bu tarayıcıda saklanır</small>}
        </div>
        {t.tr && (
          <>
            <h4>Türkçe'de durum <TrFlag tr={t.tr} /></h4>
            {t.tr.videos?.length > 0 ? (
              <ul className="tr-list">
                {t.tr.videos.map((v) => (
                  <li key={v.video_id}>
                    <a href={v.url} target="_blank" rel="noreferrer">
                      <span className="tl-title">{v.title}</span>
                      <span className="tl-meta">{v.channel} · {num(v.views)} izlenme · {ago(v.published_at)}</span>
                    </a>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="tr-empty">Son 30 günde Türkçe video bulunamadı. Arama: <code>{t.tr.query}</code> · kontrol {ago(t.tr.checked_at)}</p>
            )}
          </>
        )}
        {gallery.length > 0 && (
          <>
            <h4>Kapak galerisi: en çok aşan videolar önce</h4>
            <div className="gallery">
              {gallery.map((v) => (
                <a key={v.video_id} href={v.url} target="_blank" rel="noreferrer" title={`${v.title} · ${v.channel}`}>
                  <img src={v.thumbnail} alt={v.title} loading="lazy" />
                  <i className={heat(v.outlier)}>{times(v.outlier)}</i>
                </a>
              ))}
            </div>
          </>
        )}
        {creatorVids.length >= 6 && <PatternTable videos={creatorVids} title="Bu konudaki başlık kalıpları" />}
        <h4>Zaman çizelgesi: kim, ne zaman girdi?</h4>
        <ol className="timeline">
          {(t.videos ?? []).map((v) => (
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
              {v.outlier != null && <span className={"pill " + heat(v.outlier)}>{times(v.outlier)}</span>}
            </li>
          ))}
        </ol>
      </aside>
    </div>
  );
}

export default function Radar({ data }) {
  const [open, setOpen] = useState(null);
  const close = useCallback(() => setOpen(null), []);
  const [showWatch, setShowWatch] = useState(false);
  const [tracked, setTrack] = useTracked();
  const by = (s) => data.items.filter((t) => t.stage === s);
  const watching = by("izleniyor");
  const byId = new Map(data.items.map((t) => [t.id, t]));
  const trackedList = Object.entries(tracked).sort((a, b) => (a[1].status === "cektim") - (b[1].status === "cektim") || b[1].at.localeCompare(a[1].at));

  return (
    <main>
      <p className="summary">
        Konular, video başlıklarında ve açıklamanın ilk cümlesinde <b>son günlerde birden çok kanalda aniden sıklaşan</b> ifadelerden
        otomatik çıkarılır (etiketler sayılmaz). Sıralama: son 3 günün momentumu (her kanalın o konudaki en iyi videosunun kendi
        ortalamasına göre performansı, kanal başına bir kez). Yanlış birleşen veya gereksiz
        konular <code>config/topics.yaml</code> ile düzeltilebilir.
      </p>
      {trackedList.length > 0 && (
        <section className="tracked" aria-label="Takip ettiğin konular">
          <span className="row-label">Takibim</span>
          {trackedList.map(([id, s]) => {
            const t = byId.get(id);
            return (
              <button key={id} className={"chip" + (t ? "" : " gone")} onClick={() => t && setOpen(t)} disabled={!t}
                title={t ? `${s.status === "cektim" ? "Çektim" : "Takipte"} · işaretlendiğinde: ${stageName(s.stage)} · şimdi: ${stageName(t.stage)}` : "Bu konu artık radar listesinde yok"}>
                <TrackFlag s={s} /> {s.name}
                <small>{t ? (t.stage !== s.stage ? `${stageName(s.stage)} → ${stageName(t.stage)}` : stageName(t.stage)) : "listede yok"}</small>
              </button>
            );
          })}
        </section>
      )}
      <Picks items={data.items} onOpen={setOpen} tracked={tracked} />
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
              by(key).map((t) => <TopicCard key={t.id} t={t} onOpen={setOpen} track={tracked[t.id]} />)
            )}
          </section>
        ))}
      </div>

      {watching.length > 0 && (
        <section className="watch">
          <button className="link" aria-expanded={showWatch} onClick={() => setShowWatch(!showWatch)}>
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

      {open && <TopicDetail t={open} onClose={close} track={tracked[open.id]} setTrack={setTrack} />}
    </main>
  );
}
